# -*- coding: utf-8 -*-
"""Gera index.html com as imagens de radar baixadas por baixar_recentes.py (pasta recentes/).

Uso:
  python gerar_pagina.py
"""
import csv
import html
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LOCAL = timedelta(hours=-3)
NOMES = {"chp": "Chapecó (Defesa Civil SC)", "lon": "Lontras (Defesa Civil SC)", "ara": "Araranguá (Defesa Civil SC)",
         "mi": "Morro da Igreja, Urubici (DECEA)", "sg": "Santiago (DECEA)", "ct": "Curitiba (DECEA)"}
PRODUTOS = {"bbb": "tempo severo e chegada prevista", "ppi": "refletividade, elevação mais baixa", "maxcappi": "MaxCAPPI"}


BBB_TEXTO = ("Produto experimental da UFSC. As assinaturas são possíveis, calculadas automaticamente, e não são aviso; "
             "os avisos são da Defesa Civil. A chegada supõe que a tempestade mantém velocidade e forma.")


def rotulo(texto):
    t = datetime.strptime(texto, "%Y-%m-%d %H:%M:%S")
    return f"{t + LOCAL:%d/%m %H:%M} local · {t:%H:%M} UTC"


def lacos():
    itens, com_bbb = [], set()      # "bbb" vem antes de "ppi" na ordem e o substitui
    for q in sorted((AQUI / "recentes").glob("*/*/quadros.csv")):
        with open(q, encoding="utf-8") as f:
            linhas = [r for r in csv.DictReader(f) if (q.parent / r["arquivo"]).exists()]
        if not linhas:
            continue
        area, produto = q.parent.parent.name, q.parent.name
        if produto == "bbb":
            com_bbb.add(area)
        elif produto == "ppi" and area in com_bbb:
            continue
        nota = q.parent / "nota.txt"
        itens.append({
            "largo": produto == "bbb", "nota": nota.read_text(encoding="utf-8").strip() if nota.exists() else "",
            "titulo": f"{NOMES.get(area, area)} · {PRODUTOS.get(produto, produto)}",
            "quadros": [{"src": (q.parent / r["arquivo"]).relative_to(AQUI).as_posix(), "rotulo": rotulo(r["data_utc"])}
                        for r in linhas],
        })
    return sorted(itens, key=lambda i: not i["largo"])


def cartao(it):
    e = html.escape
    q = it["quadros"]
    if not q:
        return (f'<figure class="cartao"><div class="vazio">Nenhum quadro baixado.</div>'
                f'<figcaption><h2>{e(it["titulo"])}</h2></figcaption></figure>')
    ultimo = q[-1]
    dados = e(json.dumps(q, ensure_ascii=False), quote=True)
    return (f'<figure class="cartao laco{" largo" if it["largo"] else ""}" data-quadros="{dados}">'
            f'<div class="quadro"><img src="{e(ultimo["src"])}" alt="{e(it["titulo"])}"></div>'
            f'<div class="controles"><button type="button" class="tocar" aria-label="Tocar">▶</button>'
            f'<input type="range" min="0" max="{len(q) - 1}" value="{len(q) - 1}" aria-label="Quadro">'
            f'<select aria-label="Velocidade"><option value="900">lento</option><option value="450" selected>normal</option>'
            f'<option value="180">rápido</option></select><output>{e(ultimo["rotulo"])}</output></div>'
            f'<figcaption><h2>{e(it["titulo"])}</h2><p>{len(q)} quadro{'s' if len(q) > 1 else ''}, de {e(q[0]["rotulo"])} a {e(ultimo["rotulo"])}.'
            f' <a class="abrir" href="{e(ultimo["src"])}" target="_blank" rel="noopener">Abrir a imagem deste quadro</a></p>'
            + (f'<p>{BBB_TEXTO}</p>' if it["largo"] else "") + (f'<p class="nota">{e(it["nota"])}</p>' if it["nota"] else "") +
            f'</figcaption></figure>')


def main():
    itens = lacos()
    corpo = "".join(cartao(it) for it in itens) or (
        '<p class="vazio">Nenhuma imagem ainda. Rode <code>python baixar_ftp_sc.py</code>.</p>')
    agora = datetime.now(timezone.utc).replace(tzinfo=None)
    (AQUI / "index.html").write_text(TEMPLATE.format(
        corpo=corpo, atualizado=f"{agora + LOCAL:%d/%m/%Y %H:%M} local ({agora:%H:%M} UTC)"), encoding="utf-8")
    print(f"index.html: {len(itens)} radares, {sum(len(i['quadros']) for i in itens)} quadros")


TEMPLATE = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radar SC, últimas 6 horas</title>
<style>
:root {{ --fundo: #f6f7f9; --superficie: #fff; --texto: #1b1f24; --suave: #5b6470; --borda: #dde1e6;
  --destaque: #0b6bcb; --quadro: #0e1116; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ --fundo: #0e1116; --superficie: #171b21;
  --texto: #e6e9ed; --suave: #9aa4b0; --borda: #2a3038; --destaque: #5aa9ff; }} }}
:root[data-theme="dark"] {{ --fundo: #0e1116; --superficie: #171b21; --texto: #e6e9ed; --suave: #9aa4b0;
  --borda: #2a3038; --destaque: #5aa9ff; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--fundo); color: var(--texto); font: 16px/1.5 system-ui, "Segoe UI", Roboto, sans-serif; }}
header, main {{ max-width: 1200px; margin: 0 auto; padding: 0 16px; }}
header {{ padding-top: 32px; padding-bottom: 16px; }}
h1 {{ margin: 0 0 6px; font-size: clamp(1.5rem, 4vw, 2.1rem); }}
header p {{ margin: 0; color: var(--suave); }}
main {{ display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 480px), 1fr)); padding-bottom: 40px; }}
.cartao {{ margin: 0; background: var(--superficie); border: 1px solid var(--borda); border-radius: 10px; overflow: hidden; }}
.largo {{ grid-column: 1 / -1; }}
.largo .quadro {{ background: #fff; }}
.nota {{ margin-top: 6px !important; font-weight: 600; color: var(--texto) !important; }}
a {{ color: var(--destaque); }}
.quadro {{ background: var(--quadro); display: flex; justify-content: center; cursor: pointer; }}
.quadro img {{ display: block; max-width: 100%; max-height: 75vh; height: auto; }}
.controles {{ display: flex; gap: 10px; align-items: center; padding: 10px 14px 0; flex-wrap: wrap; }}
.controles input {{ flex: 1 1 180px; accent-color: var(--destaque); }}
.controles button, .controles select {{ font: inherit; color: var(--texto); background: var(--fundo);
  border: 1px solid var(--borda); border-radius: 6px; padding: 4px 10px; cursor: pointer; }}
.controles button {{ min-width: 44px; }}
.controles output {{ font-variant-numeric: tabular-nums; font-size: 0.9rem; color: var(--suave); }}
figcaption {{ padding: 10px 14px 14px; }}
figcaption h2 {{ margin: 0 0 2px; font-size: 1.05rem; }}
figcaption p {{ margin: 0; color: var(--suave); font-size: 0.9rem; }}
.vazio {{ padding: 40px 16px; color: var(--suave); text-align: center; }}
footer {{ max-width: 1200px; margin: 0 auto; padding: 16px 16px 32px; color: var(--suave); font-size: 0.85rem; }}
</style>
</head>
<body>
<header>
  <h1>Radar SC, últimas 6 horas</h1>
  <p>Radares de Santa Catarina: volumes do FTP da Defesa Civil de SC desenhados por <code>baixar_ftp_sc.py</code>. Abre no quadro mais recente.</p>
</header>
<main>{corpo}</main>
<footer>Atualizado em {atualizado}. Fonte: Defesa Civil de SC.</footer>
<script>
document.querySelectorAll('.laco').forEach(fig => {{
  const q = JSON.parse(fig.dataset.quadros), img = fig.querySelector('img'), faixa = fig.querySelector('input'),
        botao = fig.querySelector('.tocar'), vel = fig.querySelector('select'), rot = fig.querySelector('output'), abrir = fig.querySelector('.abrir');
  let i = q.length - 1, timer = null;
  const mostrar = n => {{ i = (n + q.length) % q.length; img.src = abrir.href = q[i].src; faixa.value = i; rot.textContent = q[i].rotulo;
    new Image().src = q[(i + 1) % q.length].src; }};
  const parar = () => {{ clearInterval(timer); timer = null; botao.textContent = '▶'; botao.setAttribute('aria-label', 'Tocar'); }};
  const tocar = () => {{ parar(); timer = setInterval(() => mostrar(i + 1), +vel.value); botao.textContent = '❚❚';
    botao.setAttribute('aria-label', 'Pausar'); }};
  botao.addEventListener('click', () => timer ? parar() : tocar());
  faixa.addEventListener('input', () => {{ parar(); mostrar(+faixa.value); }});
  vel.addEventListener('change', () => {{ if (timer) tocar(); }});
  fig.querySelector('.quadro').addEventListener('click', () => timer ? parar() : tocar());
}});
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
