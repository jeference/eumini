# Arquitetura do MVP da EuMini

| | |
|---|---|
| **Status** | Rascunho para validação |
| **Data** | 04/11/2026, revisado em 05/11/2026 (compra direto do 2D, sem 3D) e em 19/11/2026 (categorias, classificador e estilo único) |
| **Documento irmão** | [PRD do MVP](PRD.md) (o quê e por quê). Este documento trata do como |

> **[Proposta]** marca uma escolha inicial que ainda precisa de validação. **[Verificar]** marca algo que a documentação do fornecedor não esclarece e precisa de teste ou contato.

---

## 1. Visão geral e princípios

Um **monólito modular** em Django atende por API aos apps Next.js. O MVP tem um app, o do cliente, e os apps Staff e de parceiros entram depois sobre o mesmo backend e os mesmos dados. Um worker separado executa as gerações de IA, que são lentas. **O MVP só gera imagens:** o cliente compra a partir do 2D, e o modelo 3D fica para a preparação de impressão, depois do pagamento. **Funcionalidades de operação não existem neste app nem em painel à parte:** ficam nos apps [Staff](PRD-staff.md) e [de parceiros](PRD-parceiros.md).

```mermaid
flowchart LR
    C[Navegador do cliente] --> W[App do cliente<br/>Next.js]
    W -->|/api, mesma origem| A[API Django]
    W -->|/bff, cookies| A
    A --> DB[(PostgreSQL)]
    K[Worker de geração] --> DB
    S[Tarefas agendadas] --> DB
    K --> R[Runware<br/>GPT Image 2, reserva Nano Banana Pro]
    K --> CL[Classificador<br/>a definir no teste comparativo]
    K --> ST[(Storage S3)]
    A --> ST
    A --> P[Gateway PIX e cartão]
    P -->|webhook| A
    A --> F[Cotação de frete]
    A --> E[E-mail]
    PA[App de parceiros<br/>futuro] -.-> A
    SF[App Staff<br/>futuro] -.-> A
```

### Regras do projeto

1. **O backend decide tudo.** O frontend mostra estado e dispara ações. Regra de negócio e autorização ficam no servidor.
2. **Lógica em `services.py`.** Views só orquestram. Um app Django por domínio.
3. **Toda mudança de status passa pela máquina de estados**, em transação, com evento imutável.
4. **Dinheiro é sagrado.** Valores em centavos inteiros, lançamentos append-only e só o módulo `payments` escreve dinheiro.
5. **Toda capacidade externa fica atrás de um port**, com adapter escolhido por configuração e stub para testes.
6. **Duplo id.** A chave interna é usada em FK e nunca é exposta. A API expõe um UUID (`globalid`) como `id`.
7. **Serializers explícitos**, nunca `fields = "__all__"`. Dados pessoais só saem por regra de visibilidade.
8. **Autorização negada por padrão.** Cada endpoint declara quem pode acessar.
9. **Tipos gerados, nunca escritos à mão.** O contrato OpenAPI gera os tipos do frontend.
10. **Português na interface, inglês no código.** Cor e tipografia só por design tokens. TypeScript sem `any`.
11. **Não abstrair antes da 3ª repetição.**
12. **Sem microsserviços, Redis, Celery ou WebSocket no MVP.** Postgres, processos simples e polling dão conta.

---

## 2. Topologia

| Aplicação | Público | Situação |
|---|---|---|
| `apps/backend` | API, webhooks, worker e tarefas agendadas | MVP |
| `apps/web/consumer` | Clientes | MVP |
| `apps/web/partners` | Parceiros que imprimem ([PRD](PRD-parceiros.md)), em `parceiros.eumini.com` | Construído |
| `apps/web/staff` | Equipe da EuMini, toda a operação interna ([PRD](PRD-staff.md)), em `equipe.eumini.com` | Construído |

Cada app web tem domínio próprio, portanto cookies e sessões são independentes. O Next reescreve `/api/*` para o Django, então o navegador fala sempre com a mesma origem e não há CORS a configurar.

---

## 3. Stack

| Camada | Escolha |
|---|---|
| **Backend** | Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, drf-spectacular, django-filter, django-environ, structlog, requests, boto3, Pillow |
| **Banco** | PostgreSQL 16 |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript estrito, Tailwind 3, componentes Radix no padrão shadcn, TanStack Query 5, Zustand 5, React Hook Form + Zod, sonner, lucide |
| **Contrato** | drf-spectacular → openapi-typescript → openapi-fetch |
| **Ferramentas** | pnpm (workspace, via `npx`), uv, Makefile, ruff, pytest + factory_boy + freezegun + responses, ESLint, Vitest + Testing Library, GitHub Actions |
| **Serviços externos** | Runware (IA), TypeSafe (classificador Jev 1.14) [Proposta], AbacatePay (PIX e cartão), Melhor Envio (frete) [Proposta], storage compatível com S3, Mail API da Hostinger (e-mail transacional) |

As versões exatas ficam nos arquivos de lock. PostGIS não é necessário, porque nenhuma regra do MVP depende de geolocalização.

---

## 4. Repositório

```
apps/
  backend/
  web/
    consumer/                 app do cliente
    partners/                 app de parceiros
    staff/                    app Staff
    packages/
      ui/                     componentes visuais, nunca importa web-core
      web-core/               sessão, auth, BFF, guards, helpers comuns (lib/)
      analytics/              eventos de produto
packages/
  api-types/                  schema.yaml e tipos gerados, nunca editados à mão
  api-client/                 cliente tipado e renovação de sessão
  design-tokens/              paleta, tokens CSS e preset do Tailwind
docs/
prototipo/                    removido quando houver paridade
Makefile
pnpm-workspace.yaml
```

- Os apps consomem os pacotes como código-fonte (`transpilePackages`), sem etapa de build própria.
- Um pacote `features`, com domínios compartilhados entre apps, só nasce quando existir o segundo app.
- Comandos do Makefile: `dev`, `backend`, `frontend`, `worker`, `types`, `migrate`, `makemigrations`, `test`, `lint`, `fmt`.

---

## 5. Módulos do backend

Cada módulo segue o formato `models.py`, `services.py`, `serializers.py`, `views.py`, `urls.py`, `tests/`.

| Módulo | Responsabilidade |
|---|---|
| `common` | `BaseModel`, `AppendOnlyModel`, engine da máquina de estados, erros, permissões, identificação do ator, paginação, request id |
| `accounts` | Usuário, papéis, autenticação, códigos por e-mail, visitante, transferência para conta, perfil, exclusão |
| `catalog` | Categorias, tamanhos, preços por categoria e tamanho, filamentos, prompts versionados |
| `creations` | Criações, classificações, versões de imagem, tarefas de IA, cotas, teto de gasto, lista de espera, worker |
| `media` | `Asset`, upload, URLs assinadas e retenção |
| `orders` | Carrinho, pedido, itens, endereço, link de acompanhamento |
| `payments` | Cobrança, webhook, lançamentos, reembolso. Único a escrever dinheiro |
| `shipping` | Cotação de frete, snapshot e rastreio |
| `fulfillment` | Parceiro, membros, tarefa de produção, arquivos de produção e envio |
| `notifications` | E-mails transacionais e registro de envio |
| `analytics` | Eventos de produto do funil, fora do alcance do `DomainEvent` |
| `audit` | `DomainEvent` genérico |
| `integrations` | Ports, adapters e credenciais renováveis de fornecedores |

**Direção das dependências:** `orders` depende de `catalog`, `creations` e `shipping`. `payments` depende de `orders`, e `fulfillment` é acionado pelo pagamento. Nenhum módulo importa views de outro, só services.

---

## 6. Identidade

Dois tipos de ator convivem. A API resolve quem é o ator em `request.actor`, e a posse de um recurso é sempre verificada contra ele.

### Visitante

- Token opaco e aleatório, **guardado em cookie httpOnly** `eumini_visitor` (`SameSite=Lax`, `Secure` em produção, validade de 1 ano). No banco fica apenas o hash.
- A rota `/bff/visitor` do Next cria o visitante no primeiro acesso e grava o cookie. Nas chamadas seguintes, o rewrite de `/api/*` repassa o cookie ao Django, lido pela classe `VisitorAuthentication`.
- **Proteção contra CSRF:** como esse cookie autentica sozinho, escritas de visitante exigem também o cabeçalho `X-EuMini-Client`, que um formulário de outro site não consegue enviar.
- A criação do visitante não consome nada.

### Conta

- E-mail e senha, com **access token JWT de 30 minutos guardado só em memória** e **refresh de 7 dias, rotativo e com blacklist, em cookie httpOnly** `eumini_refresh`.
- O cookie é gravado pelo BFF do Next. Cada app expõe `bff/auth/{login,refresh,logout,verify-email}`, reexportando o handler compartilhado de `web-core`.
- Ao carregar a página, o `SessionBootstrap` chama o refresh e depois `/api/me/`. O cliente de API repete a chamada uma vez em caso de 401, renovando a sessão antes.
- O cadastro não retorna tokens: envia um código de 6 dígitos, e a verificação entrega os tokens.
- **Códigos:** guardados com hash, uso único, 15 minutos de validade, 5 tentativas e 60 segundos entre reenvios.
- **Recuperação de senha:** por código, invalida todos os refresh tokens e não revela se a conta existe.

### Transferência para a conta

Ao verificar o e-mail ou entrar com conta, `POST /api/me/claim/` faz, em uma transação:

1. Move as criações e o carrinho do visitante atual para o usuário.
2. Vincula os pedidos sem dono cujo `customer_email` seja igual ao e-mail **verificado**.

Só o e-mail verificado dá direito a pedidos antigos. A operação é idempotente.

### Convidado

Cada pedido tem um token aleatório, com hash no banco, enviado no e-mail como link para `/acompanhar/[token]`. Esse link dá **apenas leitura**: status, itens, rastreio e endereço mascarado. A página usa `Referrer-Policy: no-referrer`.

Quem ainda está com a sessão de visitante que fez o pedido também pode vê-lo.

---

## 7. Papéis e autorização

- **Tabela `Role`:** uma linha por usuário e papel.

| Papel | Situação | Uso |
|---|---|---|
| `staff` | Em uso | Entra no app Staff. Criado e removido pelo comando `staff_user` |
| `admin` | Reservado | Inclui `staff`. Gerencia preços e parâmetros (P1) |

- **Cliente não é papel.** Ser dono de uma criação ou de um pedido deriva da relação.
- **Parceiro também não é papel.** Vem de `PartnerMember`: a conta ligada a um `Partner` ativo entra no app de parceiros. `IsPartnerMember` confere isso a cada requisição, então desativar o parceiro corta o acesso na hora, mesmo com o token ainda válido.
- **Uma tabela `User` para todos.** Não há tipos de conta separados. Papéis são concedidos por ação administrativa, e o token não carrega papéis: eles vêm de `/api/me/`.

**Camadas no backend:**

1. Padrão global `DenyAll`.
2. Classes de capacidade por endpoint: `IsActor` e `IsAuthenticatedUser` no app do cliente, `IsPartnerMember` no de parceiros e `IsStaff` no Staff. `IsStaff` confere o papel a cada requisição, então tirar o papel corta o acesso na hora.
3. Escopo no service, que limita cada consulta ao que o ator pode ver (`orders_for`, `partner_orders`). Recurso de outro ator responde 404.
4. Guards da máquina de estados nos services.
5. Regras de visibilidade de dados pessoais nos serializers.

**No frontend:** rotas de conta usam `AuthGuard`, e o middleware só confere a existência do cookie. Isso melhora a navegação, mas não é segurança: quem decide é o backend.

---

## 8. Modelo de dados

Todo modelo herda `BaseModel` (`id` interno, `globalid` UUID, `created_at`, `updated_at`). Na coluna **Uso**, ● significa preenchido no MVP e ○ significa tabela criada para o futuro.

### Identidade (`accounts`)

| Entidade | Campos principais | Uso |
|---|---|---|
| `User` | email, senha, verificado em, anonimizado em | ● |
| `Role` | user, name, único por par | ● |
| `Profile` | user, nome, telefone | ● |
| `VerificationCode` | email, finalidade, hash, expira em, tentativas | ● |
| `Visitor` | hash do token, primeira e última atividade, hash do IP, user (quando transferido) | ● |

### Criação (`creations`, `media`)

| Entidade | Campos principais | Uso |
|---|---|---|
| `Creation` | user **ou** visitor, status, categoria pedida (da página), categoria da foto, motivo da recusa, versão atual, excluída em | ● |
| `CreationInput` | creation, tema opcional, foto (`Asset`, obrigatória), versão dos termos | ● |
| `ImageVersion` | creation, parent (árvore de versões), origem (`photo`, `edit`), instrução, asset, tarefa, categoria ou motivo de recusa (os dois vazios até ser classificada) | ● |
| `Classification` | creation, versão (nula quando é a foto), tarefa, categoria pedida, resultado (categoria vendida ou motivo de recusa), confiança e probabilidades por classe de quem aparece, probabilidade de personagem, decisão (`accepted`, `rejected`), modelo, versão do conjunto de perguntas | ● |
| `WaitlistEntry` | e-mail, classificação que recusou, motivo, ator, consentimento (versão do texto e data), avisado em | ● |
| `ProviderTask` | creation, tipo (`classify`, `generate`, `edit`), provedor, modelo, status, tentativas, próxima tentativa, prompt renderizado, versão do prompt, parâmetros, custo em USD, início e fim, erro, trava (`locked_until`) | ● |
| `QuotaReservation` | ator, hash do IP, tipo, dia, estado (`reserved`, `consumed`, `released`), tarefa | ● |
| `Asset` | bucket, chave, tipo, MIME, tamanho, sha256, visibilidade, classe de retenção, expurgado em | ● |
| `AssetDownload` | asset, usuário, contexto. Append-only: cada download de arquivo de produção (RN-PAR-10) | ● |

### Catálogo (`catalog`)

| Entidade | Campos principais | Uso |
|---|---|---|
| `ProductSize` | código, rótulo, maior dimensão em mm, peso e dimensões da embalagem, ativo, ordem | ● |
| `ProductPrice` | categoria, tamanho, preço em centavos, ativo; único por par. Só existem as combinações vendidas (RN-11) | ● |
| `Filament` | nome, hex, marca, ativo | ○ Hoje só orienta prompts |

**Categorias são um enum em código:** `person`, `pet`, `couple`, `person_pet`. Os motivos de recusa também: `three_or_more_people`, `multiple_pets`, `group_with_pets`, `no_subject`, `protected_character`. Os quatro primeiros seguem a taxonomia da Pockella.

**O estilo e os prompts ficam em código** (`catalog/prompts.py`), com uma versão explícita, montados em camadas: o estilo único, mais o bloco da categoria, mais o bloco do tema, se houver ([PRD](PRD.md#temas)). **Temas também são um enum em código** (`catalog/themes.py`: `christmas`, `gta6`), com um bloco e um plano de cores por categoria em `catalog/prompts.py`. O envio da foto não tem pedido em texto. Mudar um prompt exige novo deploy e reteste contra as referências, e cada `ProviderTask` guarda o texto final enviado. O estilo único é o que hoje se chama Pixar no código: o nome interno não importa, porque o cliente nunca vê o estilo. Os estilos Livre, Mini Pop e Chibi saem do código, sem camada de compatibilidade.

### Pedido (`orders`, `shipping`)

| Entidade | Campos principais | Uso |
|---|---|---|
| `Cart`, `CartItem` | ator; creation, versão da imagem, tamanho, quantidade. A categoria vem da versão, e só versões de categoria vendida entram | ● |
| `Address` | user, CEP, rua, número, complemento, bairro, cidade, UF | ● Só para contas |
| `Order` | número, user (nulo), `customer_email`, nome, CPF criptografado, endereço congelado, status, subtotal, frete, total, serviço de frete, prazo prometido, hash do token de acompanhamento, chave de idempotência | ● |
| `OrderItem` | order, creation, versão comprada, categoria, tamanho, quantidade, preço unitário e prompt congelados | ● |
| `ShippingQuote` | ator, CEP de origem e destino, itens, serviço, preço, prazo, resposta bruta, válido até | ● |

### Dinheiro (`payments`)

| Entidade | Campos principais | Uso |
|---|---|---|
| `Charge` | order, gateway, id externo, método (PIX ou cartão), status, valor, código PIX, QR Code, expira em (só PIX), bandeira e 4 últimos dígitos (só cartão), pago em | ● |
| `WebhookEvent` | provedor, id do evento, único por par; tipo, carga, status de processamento | ● |
| `LedgerEntry` | order, charge, tipo, conta de débito, conta de crédito, valor, referência. Append-only | ● |

**Tipos de lançamento:** `product_revenue`, `shipping_collected`, `refund`. Correções são sempre lançamentos compensatórios e saldos são sempre derivados. O que o parceiro tem a receber não fica aqui: o `LedgerEntry` pertence a uma cobrança do cliente, e o ganho é por item. Ele fica no extrato do parceiro (`PartnerEntry`, abaixo).

### Produção (`fulfillment`)

| Entidade | Campos principais | Uso |
|---|---|---|
| `Partner` | nome, status, CEP de origem, chave PIX, interno | ● O interno (a própria EuMini) dá a origem do frete |
| `PartnerMember` | partner, user | ● O login do parceiro |
| `ProductionJob` | order item, partner (nulo, atribuível), status, atribuído em, prazo de postagem, ganho congelado na atribuição | ● |
| `ProductionFile` | job, tipo (3MF), versão, asset. A versão mais alta é a que vale | ● Subido pela equipe |
| `Shipment` | order, partner, transportadora, código de rastreio, etiqueta (PDF), postado em, entregue em | ● O cliente só vê depois de postado |
| `ProductionPhoto` | order, partner, asset: as peças prontas | ● |
| `ProductionIssue` | order, partner, texto, foto, resolvido em, nota | ● |
| `PartnerRate` | categoria, tamanho, valor por peça; único por par | ● |
| `PartnerEntry` | partner, tipo (`earning`, `adjustment`), job, valor com sinal, nota, repasse. Um ganho por job | ● |
| `PartnerPayout` | partner, pago em, valor, comprovante, nota | ● |

O extrato do parceiro segue a regra do dinheiro: o valor de um `PartnerEntry` nunca muda e correção é um novo ajuste. O repasse só liga os lançamentos que quita. A receber é a soma dos lançamentos sem repasse.

### Auditoria e apoio

| Entidade | Campos principais | Uso |
|---|---|---|
| `DomainEvent` | `aggregate_type`, `aggregate_id`, evento, estado de origem e destino, ator, carga, request id. Append-only | ● |
| `EmailLog` | destinatário, modelo, status, erro | ● |
| `ProductEvent` | ator, nome, propriedades, data | ● |

---

## 9. Máquinas de estado

O engine (`common/fsm.py`) é uma tabela de transições permitidas e uma função `apply_transition`, que executa em uma única transação: bloqueia a linha (`select_for_update`), valida a transição, executa o guard, grava o status, grava o `DomainEvent` e executa os efeitos. Transições ilegais retornam 409 `illegal_transition`. Falha de guard retorna 422 `guard_failed`.

O evento usa `aggregate_type` + `aggregate_id`, então qualquer modelo pode usar o engine sem alterar a tabela de eventos. E-mails são disparados com `transaction.on_commit`, para nunca saírem de uma transação desfeita.

### `Creation`

```mermaid
stateDiagram-v2
    [*] --> classifying
    classifying --> generating_image: foto aceita
    classifying --> rejected: fora das categorias
    classifying --> failed: erro do classificador, ou cota de imagem esgotada
    generating_image --> ready: imagem pronta e classificada
    generating_image --> failed: falha ou recusa
    failed --> classifying: tentar de novo, se falhou a classificação
    failed --> generating_image: tentar de novo, se falhou a geração
```

`rejected` é final: outra foto é uma nova criação. Em `ready`, a compra já está aberta. Editar não muda o status da criação: a tarefa de edição produz uma nova `ImageVersion`, e só **concluir** altera a versão atual. Itens do carrinho guardam a própria versão, então uma edição posterior não os altera nem invalida. A exclusão é um campo à parte, não um estado.

### `ProviderTask`

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker pegou
    running --> succeeded
    running --> failed
    failed --> queued: nova tentativa
    queued --> cancelled
    running --> cancelled
```

### `Order`

```mermaid
stateDiagram-v2
    [*] --> pending_payment
    pending_payment --> paid: pagamento confirmado
    pending_payment --> expired: PIX venceu
    expired --> paid: pagamento tardio, com alerta
    expired --> pending_payment: novo PIX, até 24 horas depois
    paid --> in_production
    paid --> refunded: cancelar e reembolsar
    in_production --> shipped
    in_production --> refunded: cancelar e reembolsar
    shipped --> delivered
    shipped --> refunded: defeito ou extravio
    delivered --> refunded: defeito
```

### `Charge` e `ProductionJob`

| Modelo | Transições |
|---|---|
| `Charge` | `pending → paid`, `pending → expired`, `pending → failed`, `paid → refunded`, `expired → paid` (tardio). Disputa é marcada com um campo e gera alerta, sem liquidar nem desfazer automaticamente |
| `ProductionJob` (`fulfillment/fsm.py`) | `unassigned →assign→ assigned →start→ in_production →mark_ready→ ready_to_ship →post→ shipped`. `assigned →refuse→ unassigned`. `cancel` a partir de qualquer estado anterior a `shipped` |

O pagamento cria os jobs em `unassigned`, com o prazo de postagem. As ações valem para o pedido inteiro, em todos os jobs dele, e movem o pedido ([RN-PAR-02 e RN-PAR-03](PRD-parceiros.md#6-regras-de-negócio)): iniciar leva o pedido a `in_production`, postar a `shipped`, e o reembolso cancela os jobs não postados. A equipe também atribui, retira e reatribui (`unassign`, de qualquer estado antes de `shipped`, volta a `unassigned` e descarta a etiqueta não postada), anexa a etiqueta e marca a entrega. Essas operações ficam em `fulfillment/operations.py`.

**Rótulos para o cliente:** `pending_payment` = Aguardando pagamento · `paid` = Confirmado · `in_production` = Em produção · `shipped` = Enviado · `delivered` = Entregue · `expired` = Expirado · `refunded` = Reembolsado.

---

## 10. Pipeline de geração

A geração de imagem pode levar até 90 segundos e não pode prender um processo da API. Por isso **a API só cria a tarefa e um worker a executa**.

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as API
    participant B as Postgres
    participant W as Worker
    participant C as Classificador
    participant R as Runware
    participant S as Storage
    F->>A: POST /api/creations/ (foto e categoria pedida)
    A->>B: valida limite de classificação e teto; cria tarefa classify
    A-->>F: 202 com a criação
    loop a cada 2 s
        F->>A: GET /api/creations/{id}/
    end
    W->>B: pega tarefa classify (SKIP LOCKED)
    W->>C: classifica a foto
    C-->>W: categoria ou motivo de recusa
    W->>B: grava Classification; se aceita, reserva cota e cria tarefa generate
    W->>B: pega tarefa generate
    W->>R: envia
    R-->>W: imagem
    W->>S: grava
    W->>B: cria versão sem categoria, debita cota, cria tarefa classify da versão
    W->>B: pega tarefa classify da versão
    W->>C: classifica a versão
    W->>B: grava a categoria da versão; na primeira, muda o status para ready
```

### Classificação

- **A foto** é classificada com duas perguntas numa chamada só: quem aparece (as quatro categorias vendidas e quatro motivos de recusa) e se há personagem ou marca. Se aceita, a categoria da foto define o prompt.
- **Cada versão** gerada ou editada passa pelas mesmas duas perguntas, com a descrição de quem aparece adaptada a uma miniatura. A categoria da versão define o preço (RN-34). Se a imagem já está no storage e o classificador falhar, a tarefa repete só a classificação, sem gerar a imagem de novo.
- **Recusa na foto:** a criação vai para `rejected`, sem reservar cota de geração. A classificação conta só no próprio limite (RN-33): `classify` em `QUOTA_PER_DAY` [Proposta: 30 por sessão ou conta e 120 por IP]. O envio confere antes se ainda há cota de imagem, para quem esgotou não gastar a leitura.
- **Cota na leitura da foto:** a cota de imagem só é reservada quando a foto é aceita. Se ela acabou entre o envio e a leitura, a criação vai para `failed` com `quota_exceeded`.
- **Versão como tarefa própria:** a classificação de cada versão é uma `ProviderTask` `classify` com `source_version`. Ela não usa cota do cliente e herda o hash do IP da tarefa que gerou a imagem. Se falhar de vez, a primeira versão leva a criação a `failed`, e tentar de novo repete só a leitura; uma versão de edição fica sem categoria, sem poder ser comprada.
- **Custo:** o custo de cada classificação fica na `ProviderTask` e entra no teto global.
- **Tempo:** a classificação roda no worker, como a geração, para não prender a API. O frontend já faz polling, então a resposta aparece em segundos.

### Worker

- Comando `python manage.py run_generation_worker`, em processo próprio, com várias threads [Proposta: 8].
- Pega tarefas com `SELECT ... FOR UPDATE SKIP LOCKED` e grava `locked_until` como concessão de tempo. Se o processo morrer, a concessão vence e outro worker assume.
- **2D e edição** são chamadas síncronas no provedor, com timeout de 90 s.
- **Modelo:**
  - **Imagem nova:** usa o principal (`RUNWARE_IMAGE_MODEL`, GPT Image 2). Se ele falhar por qualquer motivo, a mesma tentativa repete no reserva (`RUNWARE_IMAGE_FALLBACK_MODEL`, Nano Banana Pro), com o mesmo prompt.
  - **Edição:** usa só o modelo que gerou a imagem de origem, sem reserva.
  - **Registro:** `ProviderTask.model_name` guarda o modelo que de fato gerou.
  - **Concessão:** a de 200 s cobre as duas chamadas.

### Fluxo de cada resultado

1. Gravar a imagem no storage imediatamente. A Runware não guarda resultados a longo prazo.
2. Em uma transação, gravar a `ImageVersion` ainda sem categoria, o custo informado pelo provedor, debitar a cota e criar a tarefa de classificação da versão.
3. Na tarefa de classificação, gravar a `Classification` e a categoria da versão. Na primeira versão, ela vira a atual e a criação avança para `ready`.

### Falhas

| Situação | Tratamento |
|---|---|
| Falha do modelo principal numa imagem nova (recusa ou qualquer erro) | Repete no modelo reserva, na mesma tentativa. O erro final é o do reserva |
| Erro temporário (timeout, 5xx, 429) | Até 3 tentativas, com espera crescente. Cada tentativa recomeça pelo principal |
| Conteúdo recusado (no reserva também, ou numa edição) | Sem nova tentativa. Código próprio e mensagem amigável. Cota liberada |
| Tarefa sem conclusão muito além do limite (2 × 5 min [Proposta]) | A varredura de tarefas presas encerra com código de timeout. Cota liberada |
| Edição cancelada pelo cliente | Tarefa marcada `cancelled`, resultado ignorado. Se já enviada, o custo é registrado e a cota, consumida |

### Cota e teto de gasto

- **Em uma transação na criação da tarefa:** contar `QuotaReservation` de hoje por ator (reservadas + consumidas), aplicar também o limite por IP (com hash) e o limite de tarefas simultâneas e reservar.
- **Teto global:** soma de `ProviderTask.cost_usd` do dia mais a estimativa das tarefas em andamento. Ao ultrapassar o limite, novas gerações recebem 503 `generation_paused`, e um alerta interno é gerado. Os valores ficam em `settings.BUSINESS`.
- **Tarefa presa:** a varredura `reconcile_stuck_tasks` trata tarefas com concessão vencida ou sem atualização.

---

## 11. Ports e adapters

Os ports ficam em `integrations/ports/`, e cada adapter é escolhido por um caminho em settings (por exemplo, `PAYMENT_GATEWAY_ADAPTER=integrations.adapters.abacatepay.AbacatePayAdapter`). O padrão é sempre o fornecedor real. Os testes fixam os stubs, sem rede.

| Port | Operações | Adapter do MVP | Stub |
|---|---|---|---|
| `ImageGenerationPort` | gerar de foto, editar; recebe o modelo de cada chamada | Runware (`openai:gpt-image@2`, reserva `google:4@2`) | Sim |
| `ImageClassificationPort` | classificar foto, classificar versão; devolve resultado, confiança, probabilidades e a versão do conjunto de perguntas | Jev 1.14 (TypeSafe); reserva de outro provedor a definir | Sim |
| `PaymentGatewayPort` | criar cobrança (PIX ou cartão), consultar; reembolsar com o app Staff | AbacatePay | Sim |
| `ShippingPort` | cotar | Melhor Envio | Sim |
| `MediaStoragePort` | URL de upload, URL de download, gravar, apagar | S3 | Disco local |
| `EmailPort` | enviar | Mail API da Hostinger | Console |
| `AddressLookupPort` (P1) | buscar endereço por CEP | ViaCEP [Proposta] | Sim |
| `PrintPreparationPort` | gerar o 3D a partir da imagem do pedido, analisar, reparar, multicolor | **Futuro**, só descrito aqui | - |

`GenerationPort` e o adapter da Runware do protótipo são o ponto de partida do `ImageGenerationPort`.

---

## 12. Pagamento

### Fluxo do PIX

1. `POST /api/orders/` com `Idempotency-Key` valida carrinho, tamanhos ativos e frete. Cria o `Order` em `pending_payment` e os itens congelados. A mesma chave retorna o mesmo pedido.
2. `POST /api/orders/{id}/pay/` sem corpo (ou `method: "PIX"`) cria a `Charge` via `POST /v2/transparents/create` (`method: "PIX"`, 30 min). Se já houver um PIX pendente, reaproveita.
3. O frontend mostra QR Code e copia e cola, e consulta o pedido a cada 3 s.
4. O webhook confirma, e o pedido vira `paid`.

### Fluxo do cartão

1. Na etapa Pagar, com Crédito escolhido, o `abacatepay.js` (`https://abacatepay.com/abacatepay.js`, chave pública `NEXT_PUBLIC_ABACATEPAY_PUBLIC_KEY`) desenha os campos do cartão num iframe dele. Número e CVV nunca passam pelo nosso frontend nem pelo backend. O formulário é montado com o total do resumo e recriado se o total mudar.
2. Ao concluir, o frontend cria o pedido (mesma `Idempotency-Key`), confere que o total do pedido é o valor montado e chama `tokenize()`. O token `ctok_` vale 60 s, serve para uma cobrança e fica preso ao valor. Se o banco pedir 3DS, o modal é do SDK.
3. `POST /api/orders/{id}/pay/` com `{method: "CARD", card_token, cellphone}` cria a cobrança com `method: "CARD"` e `customer` completo (nome, e-mail, CPF e celular, que o cartão exige). O celular só vai para o gateway e não é salvo. Não guardamos o `cardToken` devolvido.
4. **Aprovado na hora** (`APPROVED`): o pedido vira `paid` na mesma requisição, porque o gateway não manda webhook para isso. O frontend vai para `/pedidos/{id}`.
5. **Em análise** (`PENDING`): a cobrança fica pendente, sem prazo. O pedido mostra "Pagamento em análise" e novas cobranças são recusadas (`409 payment_in_review`) até o gateway decidir. O webhook ou o `reconcile_pending_charges` liquidam ou marcam a cobrança como `failed`, liberando o cliente para pagar de outro jeito.
6. **Recusado** (HTTP 4xx com `success: false`): `422 card_declined`, sem cobrança criada. O cliente corrige o cartão ou troca para Pix no mesmo pedido.

Só à vista e só Visa e Mastercard. O cartão precisa estar ativo na loja (sem isso a API responde "CARD_TRANSPARENTS is not available"), e a chave pública e a API key do backend precisam ser do mesmo ambiente.

### Webhook (`/api/webhooks/abacatepay/`)

1. **Autenticar:** conferir o `webhookSecret` da query, em comparação de tempo constante. **[Verificar]** A assinatura `X-Webhook-Signature` não é conferida: a documentação usa uma chave pública fixa no exemplo, então ela não prova nada além do segredo. Confirmar com o suporte antes de produção.
2. **Registrar:** inserir `WebhookEvent`, único por (provedor, id do evento). Evento repetido retorna 200 sem efeito.
3. **Localizar** a `Charge` pelo id externo. Sem correspondência: registra, gera alerta interno e retorna 200.
4. **Reconsultar** o status no gateway antes de liquidar: `/v2/transparents/check` no PIX, `/v2/transparents/get` no cartão.
5. **Liquidar em uma transação:** `Charge` paga, lançamentos no ledger, `Order` em `paid` e `ProductionJob` criado para cada item.

**Regras práticas, conforme a documentação do gateway:**

- Responder 2xx em até 30 s. O gateway repete em caso de timeout, erro de rede, 5xx, 408 e 429, com até 7 tentativas em cerca de 18 horas.
- **Outros 4xx não são repetidos.** Por isso, gateway indisponível na reconsulta retorna 502, para que o evento volte.
- **Nunca responder 410:** isso desativa o webhook.
- **O reenvio manual pelo painel usa um novo `id`.** O status da `Charge` e a existência do lançamento também funcionam como proteção contra duplicidade.
- Eventos tratados: `transparent.completed`, `transparent.refunded`, `transparent.disputed`. Eventos desconhecidos retornam 200 e geram log.

**Status do gateway:** no PIX, somente `PAID` e `REDEEMED` liquidam; `APPROVED`, `UNDER_DISPUTE` e status desconhecidos nunca liquidam. No cartão, `APPROVED` também liquida (é o cartão aprovado), e `FAILED` ou `CANCELLED` marcam a cobrança como `failed`.

### Casos especiais

| Caso | Tratamento |
|---|---|
| PIX não pago | `expire_pending_charges` marca cobrança e pedido como expirados. O carrinho é mantido. Cartão não expira |
| Webhook perdido | `reconcile_pending_charges` consulta periodicamente cobranças pendentes |
| Pagamento depois de expirar | `expired → paid`, com alerta |
| Segundo pagamento no mesmo pedido (dois PIX, ou PIX e cartão) | Cobrança marcada como paga, **sem novo lançamento de receita**, com alerta para devolução |

### Reembolso

Este app não tem tela nem endpoint de reembolso. Até o app Staff ganhar o reembolso, o reembolso é feito **direto no painel do gateway**. O webhook `transparent.refunded` registra o lançamento compensatório e leva a cobrança e o pedido a `refunded`.

Quando o app Staff tiver o reembolso, ele chamará `POST /v2/transparents/refund`, observando que:

- **Só há reembolso integral**: a API não aceita valor parcial.
- É preciso tratar `TRANSACTION_NOT_REFUNDABLE`, `TRANSACTION_UNDER_DISPUTE` e `INSUFFICIENT_FUNDS` (saldo insuficiente), mostrando o erro sem alterar o pedido.

**[Verificar]** Taxas por transação, prazo máximo para reembolso e limites de valor por PIX não constam nas páginas consultadas. Confirmar com a AbacatePay.

**Dados enviados ao gateway:** no PIX, `customer` é opcional e não enviamos CPF nem dados do cliente, salvo se a conta ou a nota fiscal exigir [Verificar]. No cartão, `customer` é obrigatório: nome, e-mail e CPF do pedido, mais o celular pedido na etapa Pagar.

---

## 13. Frete

- **Cotação:** `POST /api/v2/me/shipment/calculate` no Melhor Envio. A origem é o CEP do `Partner`, e o destino é o informado pelo cliente. Cada item envia largura, altura, comprimento, peso, valor segurado e quantidade, a partir do `ProductSize`.
- **Usar `custom_price` e `custom_delivery_time`**, que refletem as condições da conta, em vez de `price` e `delivery_time`.
- **Prazo mostrado:** `custom_delivery_time` somado ao prazo de produção em `settings.BUSINESS` (RN-16), e gravado no pedido como prazo prometido.
- **Snapshot:** cada opção vira uma `ShippingQuote`, válida por 30 minutos [Proposta].
- **No fechamento:** o backend cota de novo. Se o valor mudou, retorna 409 `shipping_changed` com o novo valor, e o cliente confirma.
- **Indisponibilidade:** retorna 503 `shipping_unavailable`, e o checkout não avança. Sem tabela de contingência no MVP.
- **Autenticação:** OAuth 2.0 com token de 30 dias. A tarefa `refresh_shipping_token` o renova antes do vencimento. A API exige `User-Agent` com nome da aplicação e e-mail técnico de contato, configurado por variável de ambiente.
- **Fora do MVP:** compra e impressão de etiqueta, e registro do rastreio. No app Staff, a etiqueta é comprada no painel do Melhor Envio e anexada ao pedido; o parceiro a imprime e posta.

**[Verificar]** A referência da API tem inconsistências (como `heigth` e `lenght` em `volumes`). Testar em sandbox e usar `products`.

---

## 14. Preço sem medir a peça

O cliente compra a partir da imagem, sem malha, então **não há estimativa de custo por peça antes da compra** e nenhum tamanho é bloqueado por criação. O preço vem de `ProductPrice`, pela categoria da versão e pelo tamanho, e precisa cobrir as peças mais pesadas de cada combinação. O servidor calcula o preço no carrinho e o congela no `OrderItem`. O navegador nunca envia preço nem categoria.

A tabela é conferida com impressões reais antes do lançamento ([PRD](PRD.md#condições-para-lançar)). Uma medida de volume e custo volta a fazer sentido na preparação de impressão, depois do pagamento, quando a malha existir: ali ela pode alertar a operação sobre pedidos com margem baixa, sem mudar o que o cliente pagou.

---

## 15. Storage e acesso

**Um bucket privado por ambiente** (`eumini-media-dev` e `eumini-media-prod`, em `sa-east-1`): fotos, imagens e arquivos de produção, sempre por URL assinada. O adapter local, com arquivos servidos por `/api/media/<token>/` e token assinado, continua disponível para os testes.

### O que fica em cada prefixo

| Prefixo | O que é | Quem grava | Expurgo |
|---|---|---|---|
| `original/` | Foto enviada, como veio (sem metadados) | API, no envio | Pela retenção abaixo |
| `photo/` | Foto normalizada (PNG até 1.024 px), usada na geração e na classificação | API, no envio | Pela retenção abaixo |
| `image/` | Imagens geradas da figura | Worker | Pela retenção abaixo |
| `backups/db/` | `pg_dump` diário criptografado | `infra/server/backup.sh` | 30 dias, pelo próprio script |

### Imagens da plataforma: bucket público

As imagens que a própria plataforma mostra ficam em outro bucket, **`eumini-assets`** (`sa-east-1`). Hoje são as miniaturas das categorias na home, em `categories/<categoria>-v<n>.webp`.

- **Público só para leitura:** a política libera `GetObject`, sem listagem e sem ACLs. O navegador carrega direto de `https://eumini-assets.s3.sa-east-1.amazonaws.com/...` (`env.assetsUrl` em `@eumini/web-core`), sem passar pela API.
- **Nunca recebe arquivo de cliente.** A aplicação não tem acesso a ele: só o `provision_s3.py --upload-assets` grava, com a sessão do `aws login`.
- **Um só para todos os ambientes:** as imagens são as mesmas em desenvolvimento e produção.
- **Cache permanente:** cada arquivo vai com `Cache-Control: public, max-age=31536000, immutable`. Como o nome leva versão, trocar uma imagem é subir `-v2` e apontar o frontend para ele.
- **Originais:** os arquivos e o script que gerou os das categorias ficam em [`docs/assets-plataforma/`](assets-plataforma/).

O script `apps/backend/scripts/provision_s3.py` cria e mantém essa configuração:

- **Sem acesso público:** Block Public Access completo e ACLs desligadas (`BucketOwnerEnforced`).
- **Criptografia:** AES256 em repouso, SSE-C bloqueado e acesso negado sem TLS.
- **Versionamento:** versões antigas expiram em 7 dias, para que o expurgo apague o arquivo de verdade.
- **Acesso da aplicação:** um usuário IAM por ambiente (`eumini-app-<env>`), limitado ao bucket do próprio ambiente.

Como as URLs assinadas mudam a cada resposta, o frontend reaproveita a URL de cada imagem enquanto ela vale, para o polling não baixar tudo de novo.

- **Upload de foto:** o frontend envia à API, que valida o tipo real, corrige a orientação e grava duas versões sem metadados (EXIF, GPS, XMP): o **original**, na resolução e no formato enviados, e a **normalizada**, em PNG de no máximo 1.024 px, usada na geração e na classificação. Imagens com o menor lado abaixo de 280 px são ampliadas até esse mínimo, porque o classificador as recusa. O caminho é mais simples que um upload pré-assinado e garante a validação no servidor. A limitação de 10 MB fica no servidor e no Next.
- **Leitura:** a API verifica a posse e devolve URLs assinadas de curta duração (5 min [Proposta]) nos detalhes da criação. O original nunca é entregue ao cliente.
- **Produção:** arquivos e downloads só pelos apps Staff e de parceiros, com acesso registrado. Nenhum endpoint deste app os entrega.

### Retenção [Proposta, depende de validação jurídica]

| Dado | Sem pedido | Com pedido |
|---|---|---|
| Foto enviada (original e normalizada) | 90 dias, ou até 30 dias após exclusão | Até o fim do prazo legal e de garantia |
| Foto recusada na classificação | 30 dias | - |
| Classificações | Mantidas, sem a foto depois do expurgo | Mantidas |
| Lista de espera | Até o aviso da categoria, ou até o pedido de remoção | - |
| Imagens geradas | Mantidas, ou até 30 dias após exclusão | Mantidas (RN-28) |
| Prompts, custos e metadados de tarefas | Mantidos. Texto e dados pessoais são removidos a pedido | Mantidos |
| Dados do pedido | - | Conforme obrigações fiscais |
| Visitante inativo | Removido após 12 meses | Relação do pedido preservada |

A tarefa `purge_expired_assets` aplica essas regras e nunca apaga arquivos ligados a um `OrderItem`. Depois do expurgo, a versão antiga do arquivo some do bucket em até 7 dias.

**Volume esperado:** cerca de 1 a 2 MB por imagem PNG de 1.024 px, então o custo de storage não é preocupação inicial.

---

## 16. Frontend

### Estrutura do app

```
apps/web/consumer/src/
  app/
    (public)/              início, criações, carrinho, checkout, acompanhar, institucionais
    (auth)/                entrar, cadastro, verificar-email, recuperar-senha
    (account)/             pedidos, conta (com AuthGuard)
    bff/                   auth e visitor
  components/layout/       app shell, cabeçalho, navegação
  features/
    creations/             {components, hooks, schemas, lib}
    cart/
    checkout/
    orders/
    account/
  middleware.ts
```

### Rotas

| Rota | Função |
|---|---|
| `/` | Início, com as quatro categorias logo na primeira dobra |
| `/criar/[categoria]` | Página da categoria (`pessoa`, `pet`, `casal`, `pessoa-e-pet`), com exemplos, preço "a partir de" e o envio de foto. O tema é escolhido em cards que aparecem abaixo da foto depois que ela é enviada; temas podem ganhar rotas próprias sobre o mesmo componente |
| `/criacoes` | Minhas criações |
| `/criacoes/[id]` | **Hub:** mostra a geração ou, com a imagem pronta, a compra ao lado dela |
| `/carrinho`, `/checkout` | Carrinho e checkout. `?item=` limita o checkout a um item (Comprar agora). `?etapa=` guarda a etapa (dados, entrega, pagar) |
| `/pedidos`, `/pedidos/[id]` | Pedidos da conta ou da sessão. O hub muda conforme o status, inclusive o pagamento PIX e o cartão em análise |
| `/acompanhar/[token]` | Acompanhamento do convidado |
| `/entrar`, `/cadastro`, `/verificar-email`, `/recuperar-senha` | Conta |
| `/conta` | Perfil e exclusão |
| `/termos`, `/privacidade`, `/trocas`, `/ajuda` | Institucionais |

**Etapas da máquina de estados não viram sub-rotas.** O hub de cada recurso decide o que mostrar. Assim, links de e-mail e recarregamentos sempre chegam ao ponto certo.

### Padrões

- **Dados:** `unwrap(await api.GET("/api/..."))`, chaves só pela fábrica `qk`, tipos por `Schemas["X"]`. `staleTime` de 30 s, sem repetição em 400, 401, 403, 404, 409 e 422.
- **Estado cliente:** Zustand só para a sessão. Criações e pedidos vivem no TanStack Query e no servidor.
- **Polling:** 2 s em criações em andamento, 3 s em PIX pendente, 30 s em pedidos ativos. Para em estados finais.
- **Formulários:** RHF + Zod, com `handleFormError` levando erros do servidor aos campos.
- **Status:** `Record<Enum, {label, tone}>` tipado, para que um status novo sem rótulo seja erro de compilação.
- **PWA:** manifesto básico [P1]. Sem service worker no lançamento.

### Design tokens (`packages/design-tokens`)

| Arquivo | Conteúdo |
|---|---|
| `src/palette.ts` | Cores em hex |
| `styles/tokens.css` | Variáveis CSS em canais RGB e semânticas no padrão shadcn |
| `src/tokens.ts` | Tokens sem cor (raios, sombras) |
| `src/tailwind-preset.ts` | Mapeamento para classes do Tailwind |

Valores vêm do protótipo: `accent #7C3AED`, `accent-soft #F0E9FF`, `highlight #FAFF00`, `highlight-hover #F0F500`, `ink #141414`, `muted #6B6B6B`, `line #E5E5E5`, `sunken #F4F4F4`, `danger #C82828`, fontes Inter e Space Grotesk, raios de 14 e 20 px. **Regra mantida:** amarelo neon só como preenchimento ou sobre roxo, nunca como texto em fundo branco.

### O que migra do protótipo

| Origem em `prototipo/` | Destino | Mudança |
|---|---|---|
| `features/creator/components/prompt-step.tsx` | `features/creations` | Cria a criação na API e abre o hub |
| `features/creator/components/studio.tsx` (inclui `ProgressNotice`) | `features/creations` | Estado vem da API por polling, em vez de memória |
| `features/creator/components/edit-modal.tsx` | `features/creations` | Versões persistidas, cancelamento real |
| `features/creator/components/model-viewer.tsx` | `features/creations` | Mesma configuração de cena; recebe URL assinada |
| `features/creator/components/purchase-panel.tsx` | `features/creations` | Tamanhos e preços da API, bloqueios, carrinho funcional |
| `components/ui/{button,card,popover}.tsx` | `apps/web/packages/ui` | Sem mudança |
| `backend/integrations/ports.py`, `adapters/runware*.py` | `integrations` | Dividido em dois ports. Confirmar o formato de `getResponse` em tarefa real |
| `backend/config/settings.py` (`GENERATION`, `_COLOR_RULE`, `_COLOR_PLAN`, `FILAMENT_COLORS`) | `catalog/prompts.py` | Prompts mantidos, com versão explícita |

**Não migram:** popover de créditos (expunha o saldo do provedor), selo "protótipo", `/models-comparison` e o app `comparison`.

---

## 17. API

**Convenções:**

- Prefixo `/api/`, sem versionamento, com barra final e sem envelope de resposta.
- Paginação por página, 20 por padrão e 100 no máximo: `{count, next, previous, results}`.
- Erros de domínio: `{"detail": "...", "code": "..."}`. Erros de campo seguem o padrão do DRF.
- Ações da máquina de estados: `POST /api/<recurso>/{id}/<ação>/`.
- Dinheiro em centavos inteiros.
- Tarefas longas retornam 202.
- Swagger em `/api/docs/` só fora de produção.
- `make types` regenera `schema.yaml` e os tipos; o CI falha se estiverem desatualizados.

### Endpoints do MVP

| Método e caminho | Ator | Função |
|---|---|---|
| `POST /api/visitors/` | BFF | Cria visitante |
| `POST /api/auth/{register,login,refresh,logout}/` | Público | Conta |
| `POST /api/auth/verify-email/`, `POST /api/auth/verify-email/resend/` | Público | Verificação por código |
| `POST /api/auth/password/{reset,reset/confirm}/` | Público | Recuperação |
| `POST /api/auth/password/change/` | Conta | Troca de senha |
| `GET, PATCH /api/me/` | Conta | Perfil |
| `POST /api/me/delete/` | Conta | Exclusão, com a senha no corpo |
| `POST /api/me/claim/` | Conta | Transferência do visitante |
| `GET /api/me/addresses/` | Conta | Endereços salvos, para o checkout |
| `GET /api/quota/` | Ator | Cota restante |
| `GET /api/catalog/products/` | Público | Categorias, com tamanhos ativos e preços |
| `GET, POST /api/creations/` | Ator | Listar e criar (foto e categoria pedida obrigatórias, tema opcional) |
| `POST /api/waitlist/` | Ator | Entrar na lista de espera a partir de uma criação recusada; o envio é o consentimento |
| `GET, DELETE /api/creations/{id}/` | Dono | Detalhe (status, versões, edições) e exclusão |
| `POST /api/creations/{id}/retry/` | Dono | Tentar de novo |
| `POST /api/creations/{id}/edits/` | Dono | Pedir edição a partir de uma versão |
| `POST /api/creations/{id}/edits/{task_id}/cancel/` | Dono | Cancelar edição |
| `POST /api/creations/{id}/apply-version/` | Dono | Concluir com a versão escolhida |
| `GET /api/cart/` | Ator | Carrinho |
| `POST /api/cart/items/`, `PATCH, DELETE /api/cart/items/{id}/` | Ator | Itens |
| `POST /api/shipping/quotes/` | Ator | Cotar por CEP |
| `GET /api/shipping/address/{cep}/` | Público | Preencher o endereço pelo CEP |
| `GET, POST /api/orders/` | Ator | Listar e criar, com `Idempotency-Key` |
| `GET /api/orders/{id}/` | Dono | Detalhe |
| `POST /api/orders/{id}/pay/` | Dono | Sem corpo: criar ou reaproveitar o PIX; em pedido expirado há menos de 24 horas, gera um novo. Com `method: "CARD"`, `card_token` e `cellphone`: cobra no cartão (seção 12) |
| `GET /api/orders/track/{token}/` | Token | Leitura do convidado |
| `POST /api/orders/track/resend/` | Público | Reenviar link |
| `POST /api/webhooks/abacatepay/` | Gateway | Webhook |
| `POST /api/events/` | Ator | Evento de produto |

### Endpoints do app de parceiros

Todos com `IsPartnerMember`, menos o aceite do convite. Pedido de outro parceiro responde 404. Nenhum devolve e-mail, CPF, telefone, endereço, preço pago nem a foto original ([RN-PAR-09](PRD-parceiros.md#6-regras-de-negócio)).

| Método e caminho | Função |
|---|---|
| `POST /api/partner/invite/accept/` | Público: e-mail, código do convite e senha. Depois, login normal |
| `GET /api/partner/me/` | Nome, CEP de origem, chave PIX mascarada. 403 se a conta não é de parceiro ativo |
| `GET /api/partner/orders/?group=` | Fila por grupo: `to_print`, `in_production`, `awaiting_label`, `to_post`, `posted`, `cancelled` |
| `GET /api/partner/orders/summary/` | Contagem por grupo e atrasados |
| `GET /api/partner/orders/{id}/` | Itens, 3MF, etiqueta, fotos e problemas |
| `POST /api/partner/orders/{id}/items/{item_id}/download/` | URL assinada do 3MF ou da imagem, com registro em `AssetDownload` |
| `POST /api/partner/orders/{id}/label/download/` | URL assinada da etiqueta, com registro |
| `POST /api/partner/orders/{id}/{refuse,start,ready,post}/` | Ações. `ready` recebe de 1 a 5 fotos |
| `POST /api/partner/orders/{id}/issues/` | Reportar problema, com foto opcional |
| `GET /api/partner/earnings/`, `GET /api/partner/earnings/entries/`, `GET /api/partner/payouts/` | Saldo, extrato e repasses |

### Endpoints do app Staff

Todos com `IsStaff`, em `/api/staff/` (app Django `staff`: só views, serializers e consultas; as regras ficam em `fulfillment`). A equipe vê os dados do cliente, com o CPF mascarado.

| Método e caminho | Função |
|---|---|
| `GET orders/summary/` | Fila do dia: a atribuir, sem 3MF, aguardando etiqueta, atrasados, com problema e a confirmar entrega |
| `GET orders/?fila=&status=&q=&parceiro=&desde=&ate=` | Lista com filtros. `q` busca no número e no e-mail |
| `GET orders/{id}/`, `GET orders/{id}/events/` | Pedido completo e histórico (`DomainEvent` do pedido, jobs, cobranças e envios) |
| `POST orders/{id}/items/{item_id}/download/` | Imagem, foto original ou 3MF, com registro em `AssetDownload` |
| `POST orders/{id}/items/{item_id}/files/` | Sobe o 3MF (até 100 MB) |
| `POST orders/{id}/{assign,unassign,deliver}/` | Atribuir ou reatribuir, retirar com motivo, marcar entregue |
| `POST orders/{id}/label/`, `POST orders/{id}/label/download/` | Anexar ou substituir a etiqueta, baixar |
| `POST issues/{id}/resolve/` | Resolver problema reportado |
| `GET, POST partners/`, `GET, PATCH partners/{id}/` | Parceiros: lista, cadastro com convite, edição |
| `POST partners/{id}/{invite,deactivate,reactivate}/` | Reenviar convite, desativar (sem pedidos ativos), reativar |
| `GET partners/{id}/entries/?aberto=1`, `GET, POST partners/{id}/payouts/`, `POST partners/{id}/adjustments/` | Extrato, repasses e ajustes. O repasse precisa bater com a soma dos lançamentos |
| `GET, PUT rates/` | Tabela de ganhos por categoria e tamanho |

---

## 18. Temas transversais

### Sem painel de operação

Não há Django Admin. A operação é o app Staff. O que ele ainda não cobre (P1 no [PRD](PRD-staff.md)):

- **Preços e tamanhos do cliente** vêm de migração de dados e mudam por novo deploy.
- **Alertas internos** ficam no log, marcados com `alert=true`. Ninguém é avisado automaticamente: é preciso consultar o log.
- **Reembolsos** são feitos no painel do gateway (seção 12).

### Tarefas agendadas

Comandos idempotentes, executados pelo container `scheduler` (`manage.py run_scheduler`).

| Comando | Frequência | Função |
|---|---|---|
| `expire_pending_charges` | 1 min | Expira PIX e pedidos |
| `reconcile_stuck_tasks` | 1 min | Recupera tarefas presas |
| `reconcile_pending_charges` | 5 min | Cobre webhooks perdidos |
| `refresh_shipping_token` | Diária | Renova o token de frete |
| `purge_expired_assets` | Diária | Aplica retenção |

### E-mail

Envio síncrono, melhor esforço e fora da transação, com modelos Django e `EmailLog`. Falha não desfaz o pagamento: fica em `EmailLog` e gera alerta interno.

### Segurança

- Rate limit por IP e por e-mail (com hash) em autenticação, **incluindo o refresh**; por visitante em geração, cotação e criação de pedidos.
- **Contadores em cache compartilhado** (`DatabaseCache`), porque o cache padrão por processo não funciona com vários workers.
- Em produção: HTTPS obrigatório e HSTS na borda (Cloudflare), cookies seguros, Referrer-Policy e CSP.
- **IP do visitante:** em produção vem de `CF-Connecting-IP`, que a Cloudflare sobrescreve. O `TrustedClientIpMiddleware` grava esse IP em `REMOTE_ADDR` (`CLIENT_IP_HEADER`, com `NUM_PROXIES=0`), então o `client_ip` e os limites do DRF enxergam o mesmo valor. O BFF repassa o cabeçalho em todas as chamadas, inclusive no refresh.
- Segredos só em variáveis de ambiente, com `.env.example` por app.
- Uploads: tipo real verificado e imagem reprocessada no servidor.

### LGPD e dados pessoais

- CPF criptografado no nível do campo e mascarado na interface.
- Logs sem dados pessoais: IPs e e-mails só com hash.
- Exclusão de conta: anonimiza o usuário, aplica a retenção a criações sem pedido e preserva o que a obrigação fiscal exige.
- Aceites de termos ficam registrados com versão e data.
- Fotos seguem para provedores no exterior, inclusive o classificador, o que deve constar da política de privacidade.
- O e-mail da lista de espera só é gravado quando a pessoa o envia no formulário do aviso, que diz a finalidade, e só serve para o aviso da categoria.
- **Parceiros:** não veem dados do cliente na tela; nome e endereço chegam só impressos na etiqueta ([RN-PAR-09](PRD-parceiros.md#6-regras-de-negócio)). Os serializers de `fulfillment` garantem isso, e um teste confere a ausência desses campos.

### Observabilidade

- `structlog` **configurado** para JSON, com `request_id`, `user_id` e `visitor_id` por contextvars, a partir de um middleware de `X-Request-ID`.
- Erros da API e do worker ficam no log. Não há rastreamento de erros externo.
- Trilha de negócio: `DomainEvent`. Funil: `DomainEvent` + `ProductEvent`. Custo: `ProviderTask`.
- Alertas internos, só no log e sem tela neste app: teto de gasto, webhook sem correspondência, PIX duplicado, disputa, muitas falhas de geração.

### Testes

- **Backend:** um arquivo de teste por endpoint, com matriz de permissões (anônimo, outro visitante, dono, conta), regras de negócio e `code` do erro. `conftest.py` fixa adapters offline.
- **Críticos:** idempotência de webhook, corrida entre workers, reserva de cota, teto de gasto, transferência para conta e acesso cruzado a recursos de outro visitante.
- **Estimativa de volume:** testes com malhas conhecidas (esfera íntegra, esfera com furo).
- **Frontend:** Vitest + Testing Library, com testes próximos ao código. Sem E2E automatizado no MVP; o fluxo completo é conferido manualmente antes do lançamento.
- **Fluxo de cada mudança:** tipos → service → endpoint/UI → teste. Conventional Commits e PRs pequenos.

### Ambientes e deploy

| Item | Decisão |
|---|---|
| **Ambientes** | Local (desenvolvimento e homologação) e produção. Uma homologação em servidor próprio pode vir depois, com os mesmos arquivos, nunca na máquina da produção |
| **Hospedagem** | Um VPS (Hostinger KVM 2, Campinas, Ubuntu 26.04 LTS) com Docker Compose: `postgres`, `web` (gunicorn), `worker`, `scheduler`, `consumer`, `partners` e `staff` (Next) e `cloudflared`. Arquivos em [`infra/`](../infra/) |
| **Exposição** | O firewall da Hostinger só deixa entrar a porta 22 (SSH só com chave, só o usuário `deploy`, sem root). O site não usa porta: chega pelo Cloudflare Tunnel (`eumini.com`, e `www` redireciona; `parceiros.eumini.com` vai para o serviço `partners` e `equipe.eumini.com` para o `staff`). HTTPS obrigatório, TLS 1.2+ e HSTS na zona da Cloudflare |
| **Antes do lançamento** | A produção roda aberta com as mesmas chaves e serviços do desenvolvimento (AbacatePay dev, Gmail, bucket `kubo-media-dev`, frete simulado). O teto diário de IA e os limites por IP contêm abuso. No lançamento: zerar o banco e trocar as chaves |
| **Servidor** | Criado do zero pelo `infra/server/post-install.sh` (post-install script da Hostinger): patches automáticos (reboot às 04:00), Docker com `live-restore`, swap e usuário `deploy`. Segredos da aplicação gerados no próprio servidor (`bootstrap-secrets.sh`) |
| **Banco** | Postgres no mesmo VPS. Um gerenciado na mesma região quando o faturamento justificar: muda só a `DATABASE_URL` |
| **Deploy** | Automático: quando o CI passa num push na `main`, o workflow `Deploy` (environment `production`, liberado só para a `main`) envia o commit testado por SSH e o servidor gera as imagens (`eumini-backend`, `eumini-consumer`, `eumini-partners` e `eumini-staff`, com os `NEXT_PUBLIC_*` no build), aplica as migrações e sobe a versão, esperando ficar saudável. Um deploy por vez. A chave do GitHub é própria e restrita no servidor: só roda o `receive.sh`, sem shell nem túnel. `make deploy` faz o mesmo do PC, para emergência. Imagens dos últimos 7 dias ficam para voltar versão |
| **Backup** | Diário às 03:00: `pg_dump` criptografado com `age` (o servidor só tem a chave pública; a privada fica com o dono) em `backups/db/` do bucket da aplicação, com 30 dias de retenção. No lançamento, um bucket próprio com credencial que só grava |
| **CI** | Em todo PR e push na `main`. Backend: ruff, verificação contra `__all__`, migrações, pytest, geração de schema. Web: lint, typecheck, teste, build |
| **Teste local da produção** | `make prod-local` constrói as imagens e sobe tudo, menos o túnel, em `http://127.0.0.1:3100` (cliente), `http://127.0.0.1:3101` (parceiros) e `http://127.0.0.1:3102` (Staff) |
| **Desenvolvimento** | `make db` sobe um Postgres local sem Docker, na porta 5433 |

**Para escalar:** primeiro um plano maior de VPS; com mais de uma máquina, as imagens passam a ser geradas no CI e publicadas num registro; depois mais réplicas de `worker` (já dividem as tarefas com `SKIP LOCKED`), o banco gerenciado e mais máquinas atrás da Cloudflare. As mídias já ficam no S3, fora do servidor.

---

## 19. Apps Staff e de parceiros

Os dois apps estão construídos: `apps/web/partners` (`/api/partner/...`) e `apps/web/staff` (`/api/staff/...`). Os dois usam `CoreProviders` no modo `account`, que não cria visitante nem traz criações de visitante ao entrar, e compartilham com o consumer os helpers de `web-core/lib` (`safeNext`, `stableUrl`, `messageOf`) e o `PasswordResetForm`.

**Ciclo de um pedido pago:** a equipe sobe o 3MF e atribui → o parceiro inicia e marca pronta, com foto → a equipe anexa a etiqueta → o parceiro posta → a equipe marca entregue e registra o repasse. O cliente acompanha Confirmado, Em produção, Enviado e Entregue.

**Primeiro acesso:** a conta da equipe nasce pelo comando `staff_user add` e define a senha em "Esqueci a senha". O parceiro nasce pelo cadastro no app Staff, que envia o convite.

**Ainda fora (P1):** reembolso pela API do gateway, tela de alertas, preços e tamanhos do cliente, subir o mesmo 3MF em vários itens e avançar o pedido no lugar do parceiro.

---

## 20. Decisões em aberto

| # | Questão | Situação |
|---|---|---|
| 1 | Como a imagem vira peça (provedor 3D, reparo, cores e fatiamento), já que a preparação ficou fora do MVP | Depende do teste de impressão |
| 2 | Chave usada na assinatura do webhook; taxas, limites e prazo de reembolso do gateway. Hoje o webhook autentica só pelo segredo: a chave de assinatura documentada é pública e não prova nada além dele | Confirmar com a AbacatePay |
| 3 | Dados de cliente exigidos pelo gateway e pela nota fiscal | Confirmar |
| 4 | Conta no Melhor Envio e serviços oferecidos (PAC, SEDEX, transportadoras) | Definir e testar em sandbox |
| 5 | Prazos de retenção e redação de termos | Revisão jurídica |
| 6 | Hospedagem e domínios definitivos | Decidido: VPS da Hostinger com Cloudflare Tunnel em `eumini.com` (seção [Ambientes e deploy](#ambientes-e-deploy)). Falta subir e verificar |
| 7 | Limites de cota e teto de gasto | Ajustar com dados reais |
| 8 | Modelo e provedor do classificador, e modelo de reserva | Jev 1.14, direto na TypeSafe, aprovado no [teste de 19/11](classificador/README.md): 46 de 47 casos certos. Faltam o modelo de reserva, a comparação com OpenAI e Google, e um segundo conjunto de casos |
| 9 | Valores da tabela de preços por categoria | Provisórios no PRD; definitivos antes de produção |
| 10 | Embalagem de Casal e Pessoa + Pet, mais largos que uma figura do mesmo tamanho | Medir nas amostras impressas |

---

## 21. Glossário técnico

| Interface (pt) | Código (en) |
|---|---|
| Criação | `Creation` |
| Versão | `ImageVersion` |
| Tarefa de IA | `ProviderTask` |
| Visitante | `Visitor` |
| Cota | `QuotaReservation` |
| Categoria | `Category` (enum) |
| Classificação | `Classification` |
| Lista de espera | `WaitlistEntry` |
| Tamanho | `ProductSize` |
| Preço | `ProductPrice` |
| Pedido, item | `Order`, `OrderItem` |
| Cobrança | `Charge` |
| Lançamento | `LedgerEntry` |
| Parceiro | `Partner` |
| Tarefa de produção | `ProductionJob` |
| Envio | `Shipment` |
| Evento de domínio | `DomainEvent` |

### Referências de fornecedores

- [AbacatePay: webhooks](https://docs.abacatepay.com/pages/webhooks) e [reembolso de checkout transparente](https://docs.abacatepay.com/pages/transparents/refund)
- [Melhor Envio: autenticação](https://docs.melhorenvio.com.br/docs/autenticacao) e [cálculo de frete](https://docs.melhorenvio.com.br/reference/calculo-de-fretes-por-produtos)
- [Runware: termos](https://runware.ai/terms)
