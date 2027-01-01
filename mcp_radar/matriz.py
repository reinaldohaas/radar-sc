"""Contagem da matriz de hipóteses concorrentes (Heuer) para T, S, L e G, com as regras do roteiro.

Marcas por hipótese: "+F", "+M", "+f" (a favor, forte, médio, fraco), "-F", "-M", "-f" (contra), "0" (neutro) e
"fora" (fora da contagem). Regras aplicadas, cada uma registrada na saída:

1. Fora da contagem: relatos sem dados publicados e taxa de base (coluna `tipo` = "relato" ou "taxa_base").
2. Diagnosticidade: um aspecto com a mesma marca nas quatro hipóteses não distingue nenhuma; vira neutro.
3. Só descarta a supercélula (coluna `so_descarta_supercelula` = sim): neutro para S, L e G.
4. Aninhamento L ⊃ G: G é vento em linha reta mais um vórtice, logo não pode ser mais provável que L.
   Um aspecto não pode ser a favor de G e contra L; e G nunca fica à frente de L no resumo.
5. As contagens não são probabilidades: os aspectos não são independentes.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

HIPOTESES = ("T", "S", "L", "G")
NOMES = {"T": "tornado supercelular", "S": "tornado de QLCS", "L": "vento em linha reta",
         "G": "vento em linha reta com gustnado"}
PESO = {"F": "forte", "M": "médio", "f": "fraco"}
SIM = {"sim", "s", "1", "true", "x", "yes"}


def _norm(m: str) -> str:
    m = (m or "0").strip().replace("−", "-").replace(" ", "")
    if m.lower() in ("fora", "out"):
        return "fora"
    if m in ("", "0", "n"):
        return "0"
    if m[0] in "+-" and len(m) == 2 and m[1] in "FMf":
        return m
    raise ValueError(f"marca inválida: {m!r} (use +F, +M, +f, -F, -M, -f, 0 ou fora)")


def ler_csv(caminho: str | Path) -> list[dict]:
    """CSV com colunas aspecto, fonte, T, S, L, G e, opcionais, tipo e so_descarta_supercelula."""
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def contar(aspectos: list[dict]) -> dict:
    linhas, regras = [], Counter()
    avisos = []
    for i, a in enumerate(aspectos, 1):
        marcas = {h: _norm(str(a.get(h, "0"))) for h in HIPOTESES}
        origem = dict(marcas)
        tipo = str(a.get("tipo", "")).strip().lower()
        nota = []
        if tipo in ("relato", "taxa_base") or all(v == "fora" for v in marcas.values()):
            marcas = {h: "fora" for h in HIPOTESES}
            nota.append("fora da contagem (relato sem dados publicados ou taxa de base)")
            regras["fora"] += 1
        else:
            if str(a.get("so_descarta_supercelula", "")).strip().lower() in SIM:
                for h in "SLG":
                    if marcas[h] != "0":
                        nota.append(f"{h}: {marcas[h]} → 0 (só descarta a supercélula)")
                    marcas[h] = "0"
                regras["so_supercelula"] += 1
            if len(set(marcas.values())) == 1 and marcas["T"] != "0":
                nota.append("mesma marca nas quatro hipóteses: não diagnóstico, vira neutro")
                marcas = {h: "0" for h in HIPOTESES}
                regras["nao_diagnostico"] += 1
            if marcas["G"].startswith("+") and marcas["L"].startswith("-"):
                avisos.append(f"aspecto {i}: a favor de G e contra L é incoerente (G contém L); corrigido para L = 0")
                marcas["L"] = "0"
                regras["aninhamento"] += 1
        linhas.append({"n": i, "aspecto": a.get("aspecto", ""), "fonte": a.get("fonte", ""), "marcas": marcas,
                       "marcas_originais": origem, "notas": nota})

    resumo = {}
    for h in HIPOTESES:
        col = [l["marcas"][h] for l in linhas]
        fav = Counter(m[1] for m in col if m.startswith("+"))
        con = Counter(m[1] for m in col if m.startswith("-"))
        resumo[h] = {"nome": NOMES[h], "a_favor": sum(fav.values()), "contra": sum(con.values()),
                     "a_favor_por_peso": {PESO[k]: fav[k] for k in "FMf" if fav[k]},
                     "contra_por_peso": {PESO[k]: con[k] for k in "FMf" if con[k]},
                     "neutros": col.count("0"), "fora": col.count("fora")}

    # Heuer: a hipótese preferida é a com menos evidência contra (pesada), não a com mais a favor
    pc = {"F": 3, "M": 2, "f": 1}

    def peso(h, sinal):
        return sum(pc[l["marcas"][h][1]] for l in linhas if l["marcas"][h].startswith(sinal))

    def chave(h):
        return (peso(h, "-"), -peso(h, "+"))
    ordem = sorted(HIPOTESES, key=chave)
    if ordem.index("G") < ordem.index("L"):
        ordem.remove("G")
        ordem.insert(ordem.index("L") + 1, "G")
        avisos.append("G ficaria à frente de L; recolocado logo após L (G não pode ser mais provável que L)")
        regras["aninhamento"] += 1
    empate = peso("L", "-") == peso("G", "-")
    # regra de sobreposição: o que favorece G é subconjunto do que favorece L? algo distingue G de L?
    fav_g = {l["n"] for l in linhas if l["marcas"]["G"].startswith("+")}
    fav_l = {l["n"] for l in linhas if l["marcas"]["L"].startswith("+")}
    distingue = [l["n"] for l in linhas if (l["marcas"]["G"].startswith("+") and not l["marcas"]["L"].startswith("+"))
                 or (l["marcas"]["L"].startswith("-") and not l["marcas"]["G"].startswith("-"))
                 or (l["marcas"]["G"].startswith("-") and not l["marcas"]["L"].startswith("-"))]
    sobreposicao = {"favor_G_subconjunto_de_favor_L": fav_g <= fav_l, "aspectos_que_distinguem_G_de_L": distingue,
                    "conclusao": ("nenhuma assinatura polarimétrica ou cinemática distingue G de L" if not distingue
                                  else f"aspectos {distingue} distinguem G de L")}
    contados = sum(1 for l in linhas if l["marcas"]["T"] != "fora")
    saida = [f"{h}: {resumo[h]['a_favor']} a favor, {resumo[h]['contra']} contra" for h in HIPOTESES]
    return {"aspectos": linhas, "resumo": resumo, "linhas_de_saida": saida, "ordem_heuer": ordem, "peso_contra": {h: peso(h, "-") for h in HIPOTESES},
            "empate_L_G": bool(empate), "sobreposicao_L_G": sobreposicao, "contados": contados, "total": len(linhas), "regras_aplicadas": dict(regras),
            "avisos": avisos,
            "leitura": ("As contagens não são probabilidades: os aspectos não são independentes. "
                        "Pela regra de Heuer, prefere-se a hipótese com menos evidência contra. "
                        + ("L e G empatam na evidência contra: L é preferida por ser mais simples; G só se testa com levantamento de campo detalhado."
                           if empate else ""))}
