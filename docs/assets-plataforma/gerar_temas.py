"""Gera as miniaturas dos temas do envio da foto (Natal, GTA VI).

Uso, a partir da raiz:
    apps/backend/.venv/Scripts/python.exe -I docs/assets-plataforma/gerar_temas.py gerar
    apps/backend/.venv/Scripts/python.exe -I docs/assets-plataforma/gerar_temas.py \
        finalizar christmas-pet-1 gta6-person-2

`gerar` passa fotos sintéticas das categorias (`categorias/geracao/<variação>-foto.png`, pessoas
e pets fictícios) pelo prompt de produção com o tema (`apps/backend/catalog/prompts.py`), como o
worker faz. Grava em `temas/geracao/`, com `folha.jpg` e `resultado.json`.

`finalizar` recorta a margem branca da miniatura escolhida em cada tema, reduz e grava
`temas/<tema>-v<versao>.webp`, que vai para o bucket público (`provision_s3.py --upload-assets`).
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import gerar_categorias as G  # noqa: E402  (Runware, normalização e recorte)
from gerar_categorias import P  # noqa: E402

# Versão das miniaturas de cada tema. GTA VI v2: com a logo na base (03/12/2026).
VERSOES = {"christmas": 1, "gta6": 2}
SAIDA = BASE / "temas"
GERACAO = SAIDA / "geracao"
TEMAS = list(VERSOES)
# Variação de `categorias/geracao` que virou a miniatura de cada categoria (o card "Padrão").
VARIACOES = ["person-1", "pet-1", "couple-1", "person_pet-1"]


def anteriores() -> dict[str, dict]:
    arquivo = GERACAO / "resultado.json"
    if not arquivo.exists():
        return {}
    return {r["id"]: r for r in json.loads(arquivo.read_text(encoding="utf-8"))["resultados"]}


def rodar(tema: str, variacao: str, anterior: dict | None = None) -> dict:
    vid = f"{tema}-{variacao}"
    categoria = variacao.rsplit("-", 1)[0]
    prompt = P.photo_prompt(category=categoria, theme=tema)
    resultado = {
        "id": vid,
        "tema": tema,
        "categoria": categoria,
        "prompt_version": P.PROMPT_VERSION,
        "prompt": prompt,
    }
    destino = GERACAO / f"{vid}.png"
    if destino.exists():
        print(f"--  {vid:<22} já gerada")
        return anterior or {**resultado, "reaproveitada": True}
    try:
        foto = (G.GERACAO / f"{variacao}-foto.png").read_bytes()
        mini, modelo, custo = G.gerar_com_reserva(prompt, G.para_png(foto))
        destino.write_bytes(mini)
        resultado.update(modelo=modelo, custo_usd=custo)
        print(f"ok  {vid:<22} {modelo}")
    except Exception as exc:  # noqa: BLE001
        resultado["erro"] = str(exc)
        print(f"ERR {vid:<22} {exc}")
    return resultado


def folha(resultados: list[dict]) -> None:
    lado = 300
    cols = len(VARIACOES)
    linhas = (len(resultados) + cols - 1) // cols
    img = Image.new("RGB", (cols * lado, linhas * (lado + 28)), "white")
    d = ImageDraw.Draw(img)
    for i, r in enumerate(resultados):
        x, y = (i % cols) * lado, (i // cols) * (lado + 28)
        arquivo = GERACAO / f"{r['id']}.png"
        if arquivo.exists():
            im = Image.open(arquivo).convert("RGB")
            im.thumbnail((lado - 6, lado - 6))
            img.paste(im, (x + (lado - im.width) // 2, y + 26))
        d.text((x + 6, y + 6), r["id"], fill="black")
    img.save(GERACAO / "folha.jpg", quality=85)


def gerar() -> None:
    GERACAO.mkdir(parents=True, exist_ok=True)
    antes = anteriores()
    tarefas = [(tema, v, antes.get(f"{tema}-{v}")) for tema in TEMAS for v in VARIACOES]
    with ThreadPoolExecutor(3) as pool:
        resultados = list(pool.map(lambda t: rodar(*t), tarefas))
    resumo = {
        "data": time.strftime("%Y-%m-%d"),
        "versoes": VERSOES,
        "geradas": sum("modelo" in r for r in resultados),
        "custo_total_usd": round(sum(r.get("custo_usd") or 0 for r in resultados), 4),
    }
    (GERACAO / "resultado.json").write_text(
        json.dumps({"resumo": resumo, "resultados": resultados}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    folha(resultados)
    print(json.dumps(resumo, ensure_ascii=False, indent=1))


def finalizar() -> None:
    for tema in TEMAS:
        for variacao in VARIACOES:
            vid = f"{tema}-{variacao}"
            categoria = variacao.rsplit("-", 1)[0]
            im = G.recortar(Image.open(GERACAO / f"{vid}.png"))
            im = im.resize((G.LADO_FINAL, G.LADO_FINAL), Image.LANCZOS)
            destino = SAIDA / f"{tema}-{categoria}-v{VERSOES[tema]}.webp"
            im.save(destino, "WEBP", quality=88, method=6)
            tamanho = destino.stat().st_size // 1024
            print(f"{vid} -> {destino.relative_to(G.RAIZ)} ({tamanho} KB)")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("gerar", "finalizar"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "gerar":
        gerar()
    else:
        finalizar()
