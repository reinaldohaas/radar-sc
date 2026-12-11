# -*- coding: utf-8 -*-
"""Gera relatorio/Resumo_Radar_Chapeco_DCSC.pdf: resumo executivo do diagnóstico do radar de Chapecó
para a Defesa Civil de Santa Catarina. Mesmo formato de gerar_resumo_dcsc.py (Araranguá)."""
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import KeepTogether, ListFlowable, ListItem, SimpleDocTemplate, Spacer

import gerar_resumo_dcsc as base
from gerar_resumo_dcsc import P, caixa, figura, h1, lista, peq, sub, tabela, tit

FIG = base.FIG
SAIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else base.REL / "Resumo_Radar_Chapeco_DCSC.pdf"
h3 = ParagraphStyle("h3", parent=h1, fontSize=10, spaceBefore=6)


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
    s = []
    s += [P("Radar meteorológico de Chapecó", tit),
          P("Diagnóstico de configuração, calibração e qualidade dos dados<br/>Resumo para a Defesa Civil de "
            "Santa Catarina — 10/12/2026<br/>Autor: Dr. Reinaldo Haas", sub),
          Spacer(1, 10)]

    s += [P("1. Contexto", h1),
          P("Depois do diagnóstico do radar de Araranguá (21/11/2026), que encontrou PRF inadequada, sensibilidade "
            "muito baixa e bloqueios, os mesmos testes foram aplicados ao radar de Chapecó (Leonardo/Selex Rainbow, "
            "banda S, 217BRS), para saber se ele tem problemas parecidos. O trabalho foi feito no âmbito do "
            "<b>Termo de Cooperação Técnica nº 007/SDC/2025</b> entre a SDC e a UFSC (acesso aos dados do radar via "
            "FTP; atividades 1.2 e 2.1 do Plano de Ação). O relatório técnico completo, com métodos, figuras e "
            "scripts, está no repositório <i>github.com/reinaldohaas/radar-sc</i> "
            "(relatorio/RELATORIO_CHAPECO.md)."),
          P("<b>Período de observação.</b> Foram usados 31 volumes de 04/11/2026, das 12:00 às 15:00 UTC, a cada "
            "6 min, durante uma tempestade forte que passou sobre o radar. Os resultados são <b>indicativos</b>: um "
            "único dia de tempestade não representa chuva estratiforme, céu claro nem outras estações, e devem ser "
            "confirmados com mais dias de dados e com os testes de calibração indicados abaixo.")]

    s += [P("2. Conclusão principal", h1),
          P("<b>O radar de Chapecó não tem os problemas do radar de Araranguá.</b> A sensibilidade é a esperada para "
            "um radar de banda S, o relevo praticamente não bloqueia o feixe, a qualidade polarimétrica é boa, a "
            "calibração da refletividade é consistente dentro de ~1 dB e a velocidade radial é utilizável. "
            "<b>Não há indício de defeito de equipamento nem necessidade de manutenção corretiva.</b> Os pontos "
            "encontrados são ajustes de configuração (filtro de clutter e PRF de duas elevações) e a calibração "
            "fina do ZDR.", caixa)]

    s += [P("3. O que está bom", h1),
          lista([
              "<b>Sensibilidade normal.</b> O radar detecta −8,5 dBZ a 50 km e +7 dBZ a 200 km (−42 dBZ "
              "reduzido a 1 km), o mesmo nível dos radares de banda S de referência. Chuva fraca, de 10 dBZ, é vista "
              "até ~200 km. O radar de Araranguá, para comparação, só detecta a partir de ~41 dBZ a 50 km.",
              "<b>Bloqueio desprezível.</b> O radar está a 822 m, num ponto alto do planalto; o horizonte fica entre "
              "−0,2° e +0,2° em todas as direções. A simulação com o relevo (SRTM) dá no máximo ~13% de bloqueio do "
              "feixe de 0,5° a leste e nordeste, e nos dados a diferença entre as elevações de 0,5° e 0,9° varia só "
              "±0,3 dB entre azimutes.",
              "<b>Polarimetria boa.</b> RhoHV em chuva com mediana de 0,992 (esperado acima de 0,97); KDP com ruído "
              "baixo (±0,13 °/km em chuva fraca).",
              "<b>Refletividade calibrada.</b> A comparação entre refletividade, ZDR e KDP em chuva indica desvio de "
              "Z de cerca de +0,8 dB, dentro da incerteza do método (~1 dB).",
              "<b>Varredura adequada.</b> 14 elevações (0,5° a 19,5°) a cada 6 min, alcance de 240 km e velocidade "
              "máxima sem ambiguidade de 31 m/s nas elevações baixas (em Araranguá, 6,4 m/s).",
              "<b>Transmissão completa.</b> Mais de 99% dos volumes esperados estavam no FTP em 17–19/11.",
          ])]

    s += [figura(FIG / "chp_sensibilidade.png", 13, "Menor refletividade detectada em função da distância (linhas "
                 "contínuas), comparada com a referência de banda S (tracejado lilás) e com o radar de Araranguá "
                 "(tracejado marrom).")]

    s += [P("4. O que precisa de ajuste", h1),
          lista([
              "<b>Filtro de clutter aplicado em todo lugar.</b> O filtro que remove ecos fixos (relevo, prédios) "
              "atua em todos os pontos de todas as elevações, sem mapa de clutter. Ele remove também a chuva cuja "
              "velocidade em direção ao radar é quase zero (menos de ~2 m/s): nessa faixa sobram só 10–40% dos "
              "pontos de chuva esperados, e os que sobram ficam 1–2 dB mais fracos. Em 04/11 o vento era forte e o "
              "efeito foi pequeno; em chuva com vento fraco, aparecem faixas mais fracas ou vazias. Nas elevações "
              "altas, onde não há relevo no caminho, o filtro só causa perda. É o mesmo tipo de problema de "
              "Araranguá, mas muito menor.",
              "<b>Erros de velocidade.</b> Nas elevações baixas, ~2,5% dos pontos de chuva têm saltos de ±21 ou "
              "±31 m/s, típicos do modo de duas PRF; nas elevações de 5,1° e 6,4°, que usam uma PRF só (800 Hz), "
              "ventos acima de 21 m/s aparecem dobrados. O campo de vento é coerente, mas precisa de filtragem antes "
              "de uso automático.",
              "<b>ZDR com diferença entre larguras de pulso.</b> O radar usa um pulso nas elevações de 0,5–4,0° e "
              "outro nas de 5,1–19,5°, e o ZDR medido nos mesmos alvos difere ~0,2 dB entre eles. O desvio absoluto "
              "fica entre −0,1 e +0,3 dB: aceitável para uso qualitativo, insuficiente para estimativa de chuva com "
              "ZDR, que pede ±0,1 dB. Quando chove sobre o radar, o radome molhado reduz o ZDR em ~0,15 dB.",
              "<b>Pequenos pontos locais.</b> Ecos fixos residuais a nordeste, de 5 a 30 km, nos morros em direção "
              "a Xanxerê; uma queda de ~2 dB num setor estreito a 336–337° (norte-noroeste), só na elevação mais "
              "baixa, que indica um obstáculo perto da antena (torre, árvore ou estrutura).",
          ])]

    s += [figura(FIG / "chp_velocidade.png", 16.5, "Esquerda: número de pontos de chuva por velocidade, relativo "
                 "a 4–6 m/s; o vale em torno de zero é a chuva removida pelo filtro de clutter. Direita: saltos de "
                 "velocidade em relação aos vizinhos; os picos em ±21 e ±31 m/s são erros do modo de duas PRF e "
                 "dobramento.")]

    s += [KeepTogether([P("5. Ações recomendadas, por prioridade", h1),
          tabela([
              ["Item", "O que fazer", "Responsável", "Prioridade / custo"],
              ["Filtro de clutter", "Aplicar só onde há clutter (mapa de clutter de céu claro ou decisão por ponto); "
               "desligar nas elevações ≥ 5,1°", "Operador / fabricante", "Média / configuração, sem custo"],
              ["Velocidade", "Duas PRF (800/600 Hz) em 5,1° e 6,4°, mantendo o alcance de 187 km; rever os parâmetros "
               "da correção de erros de duas PRF", "Operador / fabricante", "Média / configuração, sem custo"],
              ["ZDR", "Calibração por varredura vertical (antena a 90°) em chuva fraca, para cada largura de pulso; "
               "repetir após manutenções e a cada estação", "Operador / fabricante", "Média-baixa / baixo"],
              ["Ecos fixos a NE", "Resolvidos com o mapa de clutter do primeiro item", "Operador", "Baixa"],
              ["Setor 336–337°", "Verificar no local se há obstáculo nessa direção", "DCSC", "Baixa / vistoria"],
              ["Ruído no RhoHV e no ZDR", "Conferir se a correção de ruído está ativa (afeta só ecos fracos e "
               "distantes)", "Operador", "Baixa"],
              ["Radome", "Verificar limpeza e revestimento na manutenção de rotina", "DCSC", "Baixa"],
          ], [3.0 * cm, 7.4 * cm, 3.2 * cm, 3.4 * cm])])]

    s += [KeepTogether([P("6. Comparação com Araranguá", h1),
          tabela([
              ["Item", "Araranguá (banda X)", "Chapecó (banda S)"],
              ["Velocidade radial", "aleatória (Nyquist 3,2 m/s)", "coerente; ~2,5% de erros pontuais"],
              ["Sensibilidade a 50 km", "~41 dBZ (22–29 dB abaixo da especificação)", "−8,5 dBZ (normal)"],
              ["Bloqueio do feixe", "oeste bloqueado; farol a 141–153°", "desprezível; pequeno obstáculo a 336–337°"],
              ["Filtro de clutter", "apaga 44% dos raios com chuva a 0,5°", "perda pequena perto de velocidade zero"],
              ["RhoHV em chuva", "0,88–0,93", "0,992"],
              ["ZDR", "negativo em chuva", "desvio de −0,1 a +0,3 dB; 0,2 dB entre pulsos"],
              ["Volumes no FTP", "37% do tempo sem dados em 20/11", "mais de 99%"],
          ], [4.0 * cm, 6.5 * cm, 6.5 * cm])])]

    s += [P("7. Orientação para quem usa os dados hoje", h1),
          lista(["a refletividade, o RhoHV e o KDP podem ser usados como estão, em todo o alcance;",
                 "aplicar máscara de RhoHV ≥ 0,85–0,9 para remover ecos fixos e de céu claro;",
                 "usar a velocidade radial com filtro de pontos isolados e correção de dobramento;",
                 "usar o ZDR com cautela em cálculos quantitativos (incerteza de ±0,2–0,3 dB);",
                 "lembrar que, além de ~130–150 km, o feixe mais baixo já passa na camada de derretimento ou acima "
                 "dela, o que limita a estimativa de chuva à superfície (limite da geometria, comum a todo radar)."]),
          P("<b>Próximo passo:</b> repetir a análise com alguns dias de chuva estratiforme e de céu claro, incluindo a "
            "refletividade sem filtro (dBuZ) e a fase diferencial (uPhiDP), que o FTP publica mas não estavam nos "
            "dados usados, para medir diretamente a perda do filtro e verificar a fase do sistema.")]

    s += [Spacer(1, 10),
          P("Contato técnico: Dr. Reinaldo Haas. Relatório completo, dados derivados e scripts em "
            "github.com/reinaldohaas/radar-sc.", ParagraphStyle("fim", parent=peq, fontName="DV-I"))]
    doc.build(s, onFirstPage=rodape, onLaterPages=rodape)
    print(SAIDA)


if __name__ == "__main__":
    main()
