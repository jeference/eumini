# Imagens da plataforma

Imagens que a própria plataforma mostra, no bucket público `eumini-assets`, carregadas direto pelo navegador ([ARQUITETURA §15](../ARQUITETURA.md#imagens-da-plataforma-bucket-público)).

## Categorias da home

| | |
|---|---|
| **Data** | 23/11/2026 |
| **Onde aparecem** | Na vitrine da home (`CategoryPicker`), no lugar dos ícones |
| **Arquivos** | `categorias/<categoria>-v1.webp`, 256 px, enviados para `categories/` do bucket |
| **Escolhidas** | `person-1`, `pet-1`, `couple-1`, `person_pet-1` |
| **Custo** | US$ 0,44 pelas 12 variações (foto e miniatura) |

### Como foram feitas

- **Fotos de entrada sintéticas:** cada foto foi gerada por texto na Runware, com pessoas e pets fictícios. Assim não há direito de imagem de ninguém na home.
- **Miniatura:** cada foto passou pelo prompt de produção (`catalog/prompts.py`, versão `2026-11-19`), na Runware, como o worker faz.
- **Escolha:** foram 3 variações por categoria. A folha com foto e miniatura lado a lado está em [`categorias/geracao/folha.jpg`](categorias/geracao/folha.jpg), e os prompts e custos em `categorias/geracao/resultado.json`.
- **Acabamento:** a margem branca foi recortada e a imagem ficou quadrada, em WebP de 256 px.

### Para trocar ou refazer

A partir da raiz:

```
apps/backend/.venv/Scripts/python.exe -I docs/assets-plataforma/gerar_categorias.py gerar
apps/backend/.venv/Scripts/python.exe -I docs/assets-plataforma/gerar_categorias.py finalizar person-1 pet-1 couple-1 person_pet-1
```

O cache dessas imagens é permanente. Para trocar uma imagem:

1. Suba a `VERSAO` no script e gere `-v2`.
2. Aponte `image()` em `apps/web/consumer/src/features/catalog/categories.ts` para o nome novo.
3. Depois do `aws login`, envie a partir de `apps/backend`:

```
.venv/Scripts/python.exe scripts/provision_s3.py --upload-assets
```

O bucket é o mesmo em todos os ambientes, então não há nada a fazer no lançamento.

## Temas do envio da foto

| | |
|---|---|
| **Data** | 03/12/2026 (a primeira versão, de 25/11, tinha uma imagem só por tema) |
| **Onde aparecem** | Nos cards de tema, que aparecem abaixo da foto depois que ela é enviada, na página da categoria (`PromptStep`). Cada card mostra o tema na categoria da página; "Padrão" (sem tema) usa a miniatura da própria categoria |
| **Arquivos** | `temas/<tema>-<categoria>-v<versão>.webp`, 256 px, 8 no total, enviados para `themes/` do bucket. Natal está na v1; GTA VI na v2, com a logo na base (03/12) |
| **Fotos de entrada** | As mesmas das miniaturas das categorias (`person-1`, `pet-1`, `couple-1`, `person_pet-1`), para o card do tema mostrar a mesma figura do card "Padrão" |
| **Custo** | Natal: US$ 0,04 pelas 2 imagens novas, mais 2 da rodada de 25/11. GTA VI v2: US$ 0,10 pelas 4 |

As fotos de entrada passam pelo prompt de produção com o tema (versão `2026-11-25`). A folha está em [`temas/geracao/folha.jpg`](temas/geracao/folha.jpg), e o prompt de cada imagem, com a versão, em `temas/geracao/resultado.json`. Para refazer, a partir da raiz (o `gerar` pula as imagens que já existem em `temas/geracao/`):

```
apps/backend/.venv/Scripts/python.exe -I docs/assets-plataforma/gerar_temas.py gerar
apps/backend/.venv/Scripts/python.exe -I docs/assets-plataforma/gerar_temas.py finalizar
```

Um tema novo precisa de uma entrada em `VERSOES` no script, em `IMAGE_VERSION` e em `THEMES` (`apps/web/consumer/src/features/catalog/themes.ts`). Trocar as imagens de um tema: tirar as PNGs dele de `temas/geracao/`, subir a versão em `VERSOES` (script) e em `IMAGE_VERSION` (`themes.ts`), rodar `gerar` e `finalizar`, e `provision_s3.py --upload-assets`.
