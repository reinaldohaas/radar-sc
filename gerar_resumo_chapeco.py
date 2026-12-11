# -*- coding: utf-8 -*-
"""Gera relatorio/Resumo_Radar_Chapeco_DCSC.pdf: resumo enxuto do diagnóstico do radar de Chapecó para a
Defesa Civil de SC, com a proposta de mapa de clutter calculado com o relevo do SIGSC.
Mesmo formato de gerar_resumo_dcsc.py (Araranguá)."""
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, SimpleDocTemplate, Spacer

import gerar_resumo_dcsc as base
from gerar_resumo_dcsc import P, caixa, figura, h1, lista, peq, sub, tabela, tit

FIG = base.FIG
SAIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else base.REL / "Resumo_Radar_Chapeco_DCSC.pdf"


def rodape(c, doc):
    c.saveState()
    c.setFont("DV", 7.5)
    c.setFillColor(colors.HexColor("#666666"))
    c.drawString(2 * cm, 1.2 * cm, "Radar meteorológico de Chapecó — resumo do diagnóstico para a Defesa Civil de SC")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"página {doc.page}")
    c.restoreState()


def main():
    doc = SimpleDocTemplate(str(SAIDA), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=1.8 * cm, title="Radar de Chapecó — resumo do diagnóstico",
                            author="Dr. Reinaldo Haas", subject="Diagnóstico do radar meteorológico de Chapecó (SC)")
    s = [P("Radar meteorológico de Chapecó", tit),
         P("Resumo do diagnóstico e proposta de ajuste do filtro de clutter<br/>Defesa Civil de Santa Catarina — "
           "10/12/2026<br/>Autor: Dr. Reinaldo Haas", sub),
         Spacer(1, 8)]

    s += [P("Os mesmos testes do diagnóstico do radar de Araranguá (21/11/2026) foram aplicados ao radar de Chapecó "
            "(Leonardo/Selex Rainbow, banda S), no âmbito do <b>Termo de Cooperação Técnica nº 007/SDC/2025</b>. "
            "Foram usados 31 volumes de 04/11/2026 (12–15 UTC), durante uma tempestade forte; os resultados são "
            "indicativos e devem ser confirmados com outros dias. Relatório técnico completo: "
            "<i>github.com/reinaldohaas/radar-sc</i> (relatorio/RELATORIO_CHAPECO.md)."),
          P("<b>O radar de Chapecó está em bom estado e não tem os problemas de Araranguá.</b> Não há indício de "
            "defeito nem necessidade de manutenção corretiva. O principal ajuste recomendado é no <b>filtro de "
            "clutter</b>, que hoje atua em todo o alcance e retira chuva onde não há eco do relevo. A UFSC pode "
            "calcular, com o relevo de 1 m do SIGSC, onde o filtro deve atuar.", caixa)]

    s += [P("1. Situação, comparada com Araranguá", h1),
          tabela([
              ["Item", "Araranguá (banda X)", "Chapecó (banda S)"],
              ["Sensibilidade a 50 km", "~41 dBZ (muito abaixo do esperado)", "−8,5 dBZ (normal para banda S)"],
              ["Velocidade radial", "aleatória (Nyquist 3,2 m/s)", "coerente; ~2,5% de erros pontuais"],
              ["Bloqueio do feixe", "oeste bloqueado; farol", "desprezível (ponto alto, horizonte ±0,2°)"],
              ["RhoHV em chuva", "0,88–0,93", "0,992 (esperado > 0,97)"],
              ["Calibração de Z", "não verificável", "consistente dentro de ~1 dB"],
              ["ZDR", "negativo em chuva", "aceitável; diferença de ~0,2 dB entre pulsos"],
              ["Filtro de clutter", "apaga 44% dos raios com chuva", "atua em todo lugar; perde chuva com V ≈ 0"],
              ["Volumes no FTP", "37% do tempo sem dados em 20/11", "mais de 99%"],
          ], [4.0 * cm, 6.0 * cm, 7.0 * cm])]

    s += [P("2. Ajustes recomendados", h1),
          lista([
              "<b>Filtro de clutter (prioridade média):</b> aplicar só onde há eco do relevo, com o mapa descrito "
              "na seção 3.",
              "<b>Velocidade (média):</b> usar duas PRF (800/600 Hz) nas elevações de 5,1° e 6,4°, hoje com PRF "
              "única e velocidade máxima de 21 m/s; rever com o fabricante a correção de erros de duas PRF.",
              "<b>ZDR (média-baixa):</b> calibração por varredura vertical (antena a 90°) em chuva fraca, para cada "
              "largura de pulso, repetida após manutenções.",
              "<b>Vistoria (baixa):</b> verificar um possível obstáculo perto da antena a 336–337° (norte-noroeste) "
              "e o estado do radome.",
          ])]

    s += [P("3. Filtro de clutter: onde e como aplicar", h1),
          P("<b>Situação atual.</b> O filtro, que remove o eco fixo do relevo, de prédios e da vegetação, está "
            "ligado em todos os pontos das 14 elevações, sem mapa de clutter. Ele age sobre os ecos com velocidade "
            "radial perto de zero e, por isso, retira também a chuva que se move perpendicularmente ao feixe: na "
            "faixa de ±2 m/s sobram só 10–40% dos pontos de chuva esperados, e os que sobram ficam 1–2 dB mais "
            "fracos. Mas o eco fixo que existe é pouco e localizado: a 0,5°, até ~40 km, sobretudo nos morros a "
            "nordeste (direção de Xanxerê); de 0,9° a 2,4°, só nos primeiros ~5 km; acima disso e mais longe, "
            "nenhum. <b>Em mais de 95% dos pontos o filtro atua onde não há clutter.</b>"),
          P("<b>Primeiro cálculo, com o SRTM (relevo de 30 m).</b> O feixe de cada elevação foi traçado sobre o "
            "relevo, marcando onde ele atinge terreno visível da antena, e o resultado foi comparado com o eco fixo "
            "observado (pontos com eco não meteorológico em pelo menos metade dos 31 volumes):"),
          tabela([
              ["Onde", "Eco fixo explicado pelo relevo", "Conclusão"],
              ["Morros a nordeste (Xanxerê), 5–60 km, a 0,5° e 0,9°", "76–87%",
               "relevo atingido pelo feixe; o filtro deve ficar ligado ali"],
              ["Primeiros 5 km, todas as elevações baixas", "0–1%",
               "prédios, torres, vegetação e lóbulos laterais da antena, que o SRTM não contém: precisa do SIGSC"],
              ["Sul e noroeste, 30–60 km, a 0,5°", "terreno previsto, sem eco fixo",
               "borda do feixe nas encostas dos vales; verificar com o dBuZ"],
              ["1,3° e acima, além de 5 km", "não há terreno no feixe", "o filtro só retira chuva; pode ser desligado"],
          ], [5.2 * cm, 3.6 * cm, 8.2 * cm]),
          Spacer(1, 6),
          figura(FIG / "chp_visibilidade.png", 14.5, "Terreno no feixe calculado com o SRTM × eco fixo observado, "
                 "até 60 km, a 0,5°, 0,9°, 1,3° e 2,4°. Vermelho escuro: eco fixo onde o relevo explica; azul: eco "
                 "fixo sem relevo previsto (junto ao radar); laranja: terreno previsto sem eco fixo depois do filtro."),
          P("<b>O filtro está funcionando?</b> Sim, mas está mal distribuído: atua demais onde não há clutter e de "
            "menos onde há."),
          lista([
              "<b>Está ligado e agindo:</b> a velocidade da chuva tem um vazio em torno de 0 m/s (±2 a ±2,7 m/s), "
              "com pontos acumulados na borda, que é a marca do filtro em todas as elevações.",
              "<b>Onde atrapalha:</b> em mais de 95% dos pontos não há relevo no feixe (de 1,3° para cima, além dos "
              "primeiros 5 km); ali o filtro não tem clutter a remover e só retira chuva com velocidade perto de zero.",
              "<b>Onde não remove tudo:</b> nos morros a nordeste e nos primeiros 5 km sobra eco fixo. Causas "
              "prováveis: clutter mais forte que a supressão configurada; vegetação balançando com o vento forte de "
              "04/11, que dá ao eco do chão uma velocidade diferente de zero e escapa do filtro; e, junto ao radar, "
              "eco do chão recebido pelos lóbulos laterais da antena.",
              "<b>Onde parece funcionar:</b> a sul e a noroeste o relevo prevê terreno na borda do feixe e não sobra "
              "eco fixo.",
              "<b>O que ainda não se sabe:</b> quanto clutter existia antes do filtro, porque os dados usados não têm "
              "a refletividade sem filtro (dBuZ). Alguns volumes com dBZ e dBuZ permitem medir isso diretamente.",
          ]),
          P("Por isso a proposta não é ligar ou desligar o filtro, mas <b>concentrá-lo</b>: mais forte nos morros a "
            "nordeste e junto ao radar, onde há clutter, e desligado no resto, onde só causa perda de chuva. "
            "Enquanto isso, quem usa os dados remove o eco fixo restante com uma máscara de RhoHV ≥ 0,85–0,9."),
          P("<b>O que o relevo e a superfície de 1 m do SIGSC acrescentam.</b> O SRTM, de 30 m, já delimita os setores "
            "e explica 76–87% do eco fixo a nordeste, mas não vê o que está junto ao radar. O modelo de terreno (MDT) "
            "e o modelo de superfície (MDS) de 1 m do SIGSC incluem prédios, torres, árvores e bordas de mata, e "
            "permitem melhorar ainda mais o filtro:"),
          lista([
              "explicar o eco fixo dos primeiros 5 km, hoje sem explicação pelo SRTM, e marcar ponto a ponto onde "
              "o filtro deve atuar perto da antena;",
              "localizar com precisão as encostas e bordas de mata que o feixe atinge a nordeste, incluindo a "
              "vegetação que balança com o vento e escapa do filtro, que pode receber filtragem mais forte;",
              "identificar o obstáculo de 336–337°;",
              "chegar a um <b>mapa de clutter por elevação, azimute e distância</b>, conferido com o eco fixo "
              "observado, que indica exatamente onde ligar o filtro e com que intensidade.",
          ]),
          P("O mesmo cálculo, feito para Araranguá, identificou a mata e os obstáculos do Morro dos Conventos."),
          P("<b>Como aplicar no radar.</b>"),
          lista([
              "<b>Mapa de clutter do Rainbow</b> (opção recomendada): o operador gera o mapa em céu claro, e a UFSC o "
              "confere com o cálculo do SIGSC, apontando pontos faltando ou sobrando. O filtro passa a atuar só "
              "nos pontos marcados.",
              "<b>Por setores</b> (solução imediata, enquanto o mapa não fica pronto): filtro a 0,5° até ~60 km, "
              "de 0,9° a 2,4° até ~20 km e desligado nas demais elevações.",
              "<b>Verificação</b>: comparar a refletividade com e sem filtro (dBZ e dBuZ, já publicados no FTP) em "
              "alguns dias de céu claro e de chuva fraca, antes e depois da mudança.",
          ]),
          P("<b>Vantagens.</b>"),
          lista([
              "recupera a chuva com velocidade radial perto de zero (chuva estratiforme com vento fraco, faixa "
              "perpendicular ao vento), hoje enfraquecida ou apagada em faixas radiais;",
              "elimina a perda de 1–2 dB nesses pontos, o que melhora a estimativa de chuva;",
              "a velocidade radial deixa de ser deslocada para as bordas do filtro, o que melhora a detecção de "
              "rotação e de rajadas descendentes junto à linha de velocidade nula;",
              "remove melhor o eco fixo que hoje passa a nordeste, porque o filtro fica concentrado onde ele "
              "existe;",
              "é uma mudança de configuração, sem custo de equipamento, documentada e reversível, e o mesmo cálculo "
              "localiza o obstáculo de 336–337°.",
          ]),
          P("<b>Para fazer o cálculo, a UFSC precisa</b> das folhas do MDT e do MDS do SIGSC em volta do radar "
            "(cerca de 5 km em todas as direções e o setor nordeste até ~40 km; o download exige login no portal "
            "do SIGSC) e de alguns volumes com dBuZ em céu claro.")]

    s += [Spacer(1, 8),
          P("Contato técnico: Dr. Reinaldo Haas. Relatório completo, dados derivados e scripts em "
            "github.com/reinaldohaas/radar-sc.", ParagraphStyle("fim", parent=peq, fontName="DV-I"))]
    doc.build(s, onFirstPage=rodape, onLaterPages=rodape)
    print(SAIDA)


if __name__ == "__main__":
    main()
