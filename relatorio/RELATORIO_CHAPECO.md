# Radar meteorológico de Chapecó: diagnóstico de configuração, calibração e qualidade dos dados

**Autor:** Dr. Reinaldo Haas. Análises e scripts desenvolvidos com auxílio do Claude (Anthropic).

Relatório técnico no âmbito do Termo de Cooperação Técnica nº 007/SDC/2025 entre a Secretaria de Estado da Proteção e Defesa Civil (SDC) e a Universidade Federal de Santa Catarina (UFSC). Complementa o diagnóstico do radar de Araranguá (`RELATORIO_ARARANGUA.md`, 21/11/2026), com os mesmos testes aplicados ao radar de Chapecó.

Versão 1, 10/12/2026.

**Período de observação.** Este diagnóstico usa um único episódio: 31 volumes de 04/11/2026, das 12:00 às 15:00 UTC, a cada 6 min, durante uma tempestade forte que passou sobre o radar. Os arquivos têm dBZ, V, W, ZDR, KDP e RhoHV; não têm dBuZ (refletividade sem filtro) nem ΦDP. Os resultados são **indicativos**: um dia de tempestade não representa chuva estratiforme, céu claro nem outras estações, e alguns números (sobretudo o ZDR) dependem do tipo de chuva. Devem ser confirmados com mais dias e com os testes do fabricante indicados abaixo.

Relevo: SRTM (tiles Terrarium, ~30 m) até 160 km. O MDT de 1 m do SIGSC não está disponível localmente para a região de Chapecó (folha SG-22-Y-C-III-2).

Scripts: `diagnostico_chapeco.py` e `diagnostico_chapeco_2.py` (estatísticas dos 31 volumes), `bloqueio_chapeco.py` (feixe × relevo), `visibilidade_chapeco.py` (terreno no feixe × eco fixo) e `figuras_relatorio_chapeco.py` (figuras), no repositório `radar-sc`.

## Resumo

**O radar de Chapecó não tem os problemas do radar de Araranguá.** A sensibilidade é a esperada para um radar de banda S, o bloqueio pelo relevo é desprezível, o RhoHV em chuva é alto, a calibração de Z é consistente com o KDP dentro de ~1 dB e a PRF é adequada. Não há indício de defeito de hardware. Os pontos encontrados são de **configuração e calibração fina**:

| # | O que foi encontrado | Efeito para o usuário | O que mudar | Quem | Prioridade |
|---|---|---|---|---|---|
| 1 | Filtro de clutter FFT ligado em todos os pontos, de todas as elevações, sem mapa de clutter (seção 5) | chuva com velocidade radial perto de zero (linha de velocidade nula, chuva estratiforme com vento fraco) perde pontos e fica 1–2 dB mais fraca; nas elevações altas, onde não há clutter, o filtro só causa perda | aplicar o filtro só onde há clutter (mapa de clutter ou decisão por ponto) e desligá-lo nas elevações ≥ 5,1° | operador / fabricante | média |
| 2 | Erros de dual-PRF em ~2,5% dos pontos de chuva nas elevações 0,5–4,0°, e dobramento a 5,1–6,4° (Nyquist de 20,8 m/s com PRF única) (seção 6) | velocidade com pontos isolados errados de ±21 e ±31 m/s; ventos acima de 21 m/s dobrados nas elevações intermediárias | dual-PRF 800/600 Hz em 5,1° e 6,4°; rever a correção de erros de dual-PRF; dealiasing no pós-processamento | operador | média |
| 3 | ZDR difere ~0,2 dB entre as duas larguras de pulso; desvio absoluto entre −0,1 e +0,3 dB, conforme o método (seção 4.1) | ZDR das elevações altas ~0,2 dB acima das baixas; estimativa de chuva por ZDR com viés | calibração por varredura vertical (*birdbath*), separada para cada largura de pulso, e repetida periodicamente | operador / fabricante | média-baixa |
| 4 | Clutter residual persistente a NE, 5–30 km, a 0,5° (seção 3.2) | ecos fixos na refletividade perto de Xanxerê | mapa de clutter; para o usuário, máscara de RhoHV | operador / usuário | baixa |
| 5 | Queda de ~2 dB a 336–337°, só a 0,5° (seção 3.1) | raio de 2° um pouco mais fraco a NNW | verificar no local se há torre, árvore ou estrutura nessa direção | Defesa Civil | baixa |
| 6 | RhoHV e ZDR enviesados abaixo de ~17 dB de SNR (seção 4.3) | ecos fracos e distantes com RhoHV baixo e ZDR negativo | verificar se a correção de ruído do RhoHV e do ZDR está ativa | operador | baixa |
| 7 | Radome molhado reduz o ZDR em ~0,15 dB quando chove sobre o radar (seção 4.1) | ZDR mais baixo durante chuva no local | levar em conta na calibração; checar o estado do radome na manutenção | Defesa Civil | baixa |

**Utilidade dos dados hoje:** a refletividade, o RhoHV e o KDP podem ser usados como estão em todo o alcance; a velocidade, com dealiasing e filtro de pontos isolados; o ZDR, com cuidado em estimativas quantitativas (incerteza de ±0,2–0,3 dB). A estimativa de chuva é limitada pela geometria, não pelo equipamento: além de ~120–150 km o feixe de 0,5° já está na camada de fusão ou acima dela (seção 1).

## 1. Estratégia de varredura

| Item | Valor (XML do Rainbow 5.49.9) |
|---|---|
| Equipamento | Leonardo (Selex/Gematronik), receptor GDRX, banda S, λ = 10,417 cm, feixe de 1,0° |
| Posição | −27,04879, −52,60374; altitude do sensor 822 m (chão a ~800 m no SRTM: antena ~20 m acima do terreno) |
| Tarefa | `vol_240km_11ele`, 14 elevações, 360 raios de 1°, bins de 250 m; volume de 5 min 11 s, repetido a cada 6 min |

| Elevações | PRF | Nyquist | Alcance | Pulso | Velocidade da antena |
|---|---|---|---|---|---|
| 0,5; 0,9; 1,3; 1,8; 2,4; 3,1; 4,0° | dual 600/400 Hz (3:2) | 15,6 / 10,4 m/s; estendido 31,3 m/s | 240 km (sem ambiguidade até 250 km) | índice 1 | 14°/s |
| 5,1; 6,4° | 800 Hz (única) | 20,8 m/s | 187,5 km | índice 0 | 20°/s |
| 8,0; 10; 12,5; 15,6; 19,5° | 1150 Hz (única) | 30,0 m/s | 130 km | índice 0 | 28°/s |

![Estratégia de varredura](figuras/chp_varredura.png)

A estratégia é adequada: elevações baixas densas, PRF compatível com o alcance de 240 km, Nyquist estendido de 31 m/s nas elevações baixas, e PRF mais alta (Nyquist maior) onde o alcance é menor. A diferença em relação a Araranguá é grande: lá a PRF de 400/267 Hz em banda X dava Nyquist de 3,2 m/s; aqui, em banda S, 600/400 Hz dá 15,6/10,4 m/s, com a mesma faixa de PRF.

Dois pontos menores:
- **5,1° e 6,4° com PRF única de 800 Hz:** Nyquist de 20,8 m/s, o menor do volume, nas alturas (2–6 km a 20–50 km) onde o vento costuma ser mais forte. Em 04/11 houve dobramento nessas elevações (seção 6). Com dual-PRF 800/600 Hz (4:3) o alcance de 187,5 km se mantém e o Nyquist estendido passa a 62,5 m/s.
- **Camada de fusão:** em 04/11 o RhoHV teve mínimo a 3,75–4,0 km e a transição do ZDR ficou entre ~3,0 e 4,3 km. O centro do feixe de 0,5° chega a 3 km a ~135 km; além disso, a estimativa de chuva usa gelo ou fusão. É limite da geometria, comum a todo radar.

O cabeçalho geral do volume traz 600/480 Hz (5:4), mas todas as fatias usam 600/400 Hz (3:2); vale conferir com o operador qual é a configuração pretendida.

Volumes no FTP: em 17–19/11 havia 6353 arquivos em `/CHP/VOL`, ~706 volumes de 9 variáveis para ~710 esperados, mais de 99% (em Araranguá faltaram 37% do tempo em 20/11). Os 31 volumes de 04/11 estão completos.

## 2. Sensibilidade

A menor refletividade detectada (percentil 0,1 de todos os pontos com eco, por distância) segue a lei de 1/r² em todo o alcance:

| Distância | 0,5° (pulso 1) | 5,1° (pulso 0) |
|---|---|---|
| 10 km | −17 dBZ | −18 dBZ |
| 20 km | −16 dBZ | −12 dBZ |
| 50 km | −8,5 dBZ | −3 dBZ |
| 100 km | −1,5 dBZ | +4 dBZ |
| 150 km | +3,5 dBZ | — |
| 200 km | +7 dBZ | — |
| **Reduzido a 1 km** | **−42 dBZ** | **−37 dBZ** |

![Sensibilidade](figuras/chp_sensibilidade.png)

- O medido coincide com a referência de banda S do WSR-88D (−7,5 dBZ a 50 km) e fica ~6 dB acima do ruído que o próprio processador informa no XML (−48,3 dBZ a 1 km no pulso 1, −43,0 no pulso 0). Esses 6 dB são o limiar de detecção (LOG de 2 dB e SQI), normal.
- O pulso 0 (elevações ≥ 5,1°) é ~5 dB menos sensível, como esperado para um pulso mais curto.
- Em Araranguá o limite era de ~+8 dBZ a 1 km: o radar de Chapecó é ~50 dB mais sensível, em parte pela banda e pelo tamanho da antena, mas sobretudo porque Araranguá está 22–29 dB abaixo da própria especificação.

Na prática: chuva de 10 dBZ é detectada até ~200 km, e ecos de céu claro (insetos, gradientes de umidade) aparecem em quase todo o círculo de 50 km.

**Conclusão: sensibilidade normal; nada a corrigir.**

## 3. Bloqueio do feixe e clutter

### 3.1 Bloqueio

O radar está num ponto alto (822 m) do planalto do oeste catarinense; o relevo em volta desce para os vales do Uruguai, a sul e a oeste, e sobe para a Serra a nordeste e leste. O ângulo do horizonte, pelo SRTM, fica entre −0,2° e +0,2° em todas as direções. O bloqueio simulado do feixe de 0,5° a 100 km chega no máximo a ~13%, a 50–110° (terras altas entre Xanxerê, Joaçaba e Caçador), e é nulo a 0,9° e acima.

![Relevo, bloqueio simulado e diferença entre elevações](figuras/chp_bloqueio.png)

Teste observado: em chuva (Z ≥ 15 dBZ, RhoHV ≥ 0,95, 20–80 km, 31 volumes), a diferença Z(0,5°) − Z(0,9°) por azimute varia só ±0,3 dB (desvio-padrão) em torno da média, inclusive no setor de 50–110°: 13% de bloqueio corresponde a −0,6 dB, dentro do ruído. A única exceção é **336–337°, com −2,2 e −1,6 dB, só a 0,5°**. Um setor de 2° que o SRTM não mostra indica um obstáculo próximo da antena (torre, árvore, prédio, para-raios) nessa direção, cortando a borda inferior do feixe. Também a frequência de eco a 0,5° é menor nesses dois raios. O efeito é pequeno; basta verificar no local.

### 3.2 Clutter

Fração dos 31 volumes com eco de RhoHV < 0,8 (não meteorológico) a 0,5°, já depois do filtro de clutter:

![Clutter persistente](figuras/chp_clutter.png)

O clutter residual se concentra a nordeste e leste, de 5 a 30 km, nos morros em direção a Xanxerê, e nos primeiros quilômetros em volta do radar. De 5 a 20 km, 4% dos pontos têm eco não meteorológico em pelo menos 80% dos volumes; além de 60 km, nenhum. É pouco, mas o filtro, que age em todo lugar (seção 5), não remove esses ecos fixos por completo: um mapa de clutter resolveria as duas coisas. Para o usuário, a máscara de RhoHV ≥ 0,85–0,9 elimina quase todo esse eco.

### 3.3 De onde vem o eco fixo: mapa de visibilidade com o SRTM

Para cada elevação e azimute, o feixe foi traçado sobre o SRTM. Um ponto do terreno é candidato a clutter quando é visível da antena (nenhum terreno anterior, no mesmo azimute, está mais alto em ângulo) e está dentro do feixe: elevação aparente maior que a elevação da antena menos 0,5° (lóbulo principal) ou menos 1,0° (borda do feixe). O resultado foi comparado com o eco fixo observado (RhoHV < 0,8 em pelo menos metade dos 31 volumes), com tolerância de 1° e 250 m.

![Terreno no feixe (SRTM) e eco fixo observado](figuras/chp_visibilidade.png)

| Elevação | Distância | Pontos com eco fixo | Explicados pelo SRTM | Pontos com terreno previsto no feixe | Com eco fixo depois do filtro |
|---|---|---|---|---|---|
| 0,5° | 0–5 km | 1827 | 1% | 4 | — |
| 0,5° | 5–20 km | 1888 | 76% | 998 | 88% |
| 0,5° | 20–60 km | 1035 | 87% | 3013 | 26% |
| 0,9° | 0–5 km | 1723 | 0% | 0 | — |
| 0,9° | 5–20 km | 517 | 35% | 224 | 75% |
| 0,9° | 20–60 km | 262 | 82% | 512 | 69% |
| 1,3° | 0–60 km | 1833 (1553 até 5 km) | 0% | 0 | — |
| 2,4° | 0–60 km | 1347 (1224 até 5 km) | 0% | 0 | — |

O que o mapa mostra:
- **Morros a nordeste (5–40 km, para Xanxerê), a 0,5° e 0,9°:** o SRTM explica 76–87% do eco fixo. É relevo que o feixe atinge e que passa pelo filtro atual; ali o filtro precisa ser mantido e, com mapa de clutter, pode ser mais forte.
- **Primeiros 5 km, em todas as elevações:** o eco fixo não é explicado pelo SRTM (0–1%). Vem de alvos que o modelo de 30 m não contém (prédios, torres, árvores e a vegetação em volta do radar) e dos lóbulos laterais da antena, que perto do radar recebem eco forte do chão. É aqui que o MDS de 1 m do SIGSC faz diferença.
- **Sul e noroeste a 0,5° (30–60 km):** o SRTM prevê terreno na borda do feixe, nas encostas dos vales do Uruguai e de seus afluentes, mas não há eco fixo depois do filtro. Ou o filtro remove esse eco, ou a borda do feixe é fraca demais para ele aparecer; só o dBuZ (sem filtro) permite distinguir.
- **De 1,3° para cima:** nenhum terreno no feixe além dos primeiros quilômetros. O filtro nessas elevações só tira chuva, exceto perto do radar.

Isso confirma a aplicação por setores sugerida na seção 5 e dá a base do mapa de clutter: filtro a 0,5° nos morros a nordeste e nas encostas ao sul e noroeste até ~60 km, a 0,9° a nordeste até ~40 km, e em todas as elevações baixas nos primeiros ~5 km. O contorno fino perto do radar deve vir do MDS do SIGSC.

## 4. Polarimetria

Chuva: pontos abaixo de 2,5 km (abaixo da camada de fusão), a 15–120 km. Neve seca: 6–8 km (ou 5,5–10 km).

### 4.1 Calibração do ZDR

![ZDR em chuva, na neve por elevação e ao longo do tempo](figuras/chp_zdr.png)

Três testes, com resultados diferentes:

| Teste | Medido | Esperado | Desvio indicado |
|---|---|---|---|
| Chuva fraca, 20–28 dBZ, RhoHV ≥ 0,98 | 0,58 dB (0,44–0,76 conforme o horário) | 0,23–0,46 dB (Ryzhkov et al., 2005) | +0,2 a +0,3 dB |
| Neve seca, 15–30 dBZ, elevações 0,5–4,0° (pulso 1) | 0,05–0,10 dB | 0,1–0,3 dB | 0 a −0,2 dB |
| Neve seca, elevações 5,1–19,5° (pulso 0) | 0,25–0,28 dB | 0,1–0,3 dB | 0 a +0,15 dB |

- **Diferença entre pulsos: ~0,2 dB, robusta.** Na neve, a 4,0° (pulso 1) o ZDR médio é 0,10 dB, e a 5,1° (pulso 0), 0,25 dB: elevações vizinhas, mesmos alvos. Em todos os horários o pulso 0 fica 0,10–0,23 dB acima. Fisicamente o ZDR na neve deveria diminuir um pouco com a elevação, não aumentar. As constantes do radar H e V no XML também diferem por pulso (0,40 dB no pulso 0, 0,26 no pulso 1), o que mostra que a calibração é feita por pulso; a diferença observada indica que os valores de pelo menos um dos pulsos precisam de ajuste.
- **Desvio absoluto: inconclusivo.** A chuva de 04/11 era de tempestade, com gotas grandes e separação por tamanho na borda das células, o que eleva o ZDR em 20–28 dBZ; a neve indica desvio próximo de zero no pulso 1. O ZDR está, portanto, entre ~−0,1 e +0,3 dB do correto: aceitável para uso qualitativo, insuficiente para estimativa de chuva por ZDR, que pede ±0,1 dB.
- **Radome molhado:** entre 13:06 e 13:50 UTC, com chuva forte sobre o radar (Z de 25–46 dBZ a 1–5 km), o ZDR na neve caiu ~0,15 dB no pulso 1 e ~0,08 dB no pulso 0, e voltou depois. É o efeito esperado da água no radome.

**O que fazer:** calibração do ZDR por varredura vertical em chuva fraca (*birdbath*, antena a 90° girando), separada para cada largura de pulso, repetida periodicamente; o Rainbow tem esse modo. Até lá, comparar com dias de chuva estratiforme.

### 4.2 ΦDP e KDP

Os arquivos baixados não incluem ΦDP nem uPhiDP (o FTP publica os dois). **O ΦDP do sistema não pôde ser verificado**; fica para uma próxima análise, com dados baixados com o login do termo.

O KDP é bom:
- Em chuva fraca (10–26 dBZ), a mediana fica entre −0,02 e +0,01 °/km e a dispersão (percentis 16–84) é de ±0,13 °/km: ruído baixo, típico de um KDP filtrado em banda S.
- O KDP cresce com Z como esperado (0,38 °/km a 42–46 dBZ; 1,4 °/km a 50–54 dBZ).

![RhoHV em chuva, RhoHV × SNR e KDP × Z](figuras/chp_rhohv_kdp.png)

### 4.3 RhoHV

- Em chuva de 25–50 dBZ: mediana **0,992**, percentil 5 de 0,965; 7% dos pontos abaixo de 0,97 e 3% abaixo de 0,95 (granizo, bordas de célula, mistura com a fusão). Dentro do esperado (> 0,97–0,98). Em Araranguá, 0,88–0,93.
- Na neve, o RhoHV cai com o SNR: mediana 0,984 com SNR de 20 dB, 0,965 com 15 dB, ~0,92 com 10 dB. O ZDR médio também fica negativo abaixo de ~10 dB (−0,4 dB a 6 dB). É o viés de ruído de estimadores sem correção (ou com correção incompleta). Afeta só ecos fracos e distantes (por exemplo, menos de ~10 dBZ além de ~100 km); vale verificar se a correção de ruído está ativa. O XML informa ruído diferente para o processamento polarimétrico (−45,7 dBZ) e para o canal H (−48,3 dBZ), o que deve ser considerado nessa correção.

### 4.4 Consistência Z–ZDR–KDP (calibração de Z)

Em chuva, o KDP esperado a partir de Z e ZDR (relação de autoconsistência para banda S, Ryzhkov et al., 2005) foi comparado com o KDP medido, somando todos os pontos de 35–50 dBZ com RhoHV ≥ 0,98 abaixo de 2,5 km (470 mil pontos):

| Hipótese de desvio do ZDR | Desvio de Z indicado |
|---|---|
| −0,3 dB | +0,2 dB |
| 0 | **+0,8 dB** |
| +0,2 dB | +1,2 dB |

Por intervalo de Z, o desvio varia de +0,1 a +1,4 dB. **Z está calibrado dentro de ~1 dB**, talvez um pouco alto, dentro da incerteza do método (~1 dB para um dia). Não há indício de perda de potência do transmissor. Acima de 50 dBZ o KDP medido fica abaixo do esperado, por granizo e pela suavização do KDP em núcleos estreitos; esses pontos foram excluídos.

## 5. Filtro de clutter: perda de chuva perto de velocidade zero

A configuração aplica o filtro FFT (`fftfilter On`, largura 6) com filtro espacial, sem mapa de clutter (`gdrx_cluttermap Off`) e sem decisão por ponto (`cmd Off`): o entalhe em torno de V = 0 é aplicado em **todos os pontos de todas as elevações**. A chuva cuja velocidade radial cai no entalhe perde potência; quando a perda é grande, o ponto é eliminado.

![Entalhe do filtro e saltos de velocidade](figuras/chp_velocidade.png)

No histograma das velocidades da chuva (RhoHV ≥ 0,9, Z ≥ 10 dBZ), relativo à densidade em 4–6 m/s:

| Elevações | Largura do entalhe | Pontos dentro do entalhe | Z dos pontos que sobram, comparado com os vizinhos |
|---|---|---|---|
| 0,5–4,0° (600/400 Hz) | ~±2 m/s | ~40% do esperado | −0,9 dB |
| 5,1–6,4° (800 Hz) | ±1,9 m/s | ~15–20% | −1,2 dB |
| 8,0–19,5° (1150 Hz) | ±2,7 m/s | ~10% | −2,0 dB |

Logo fora do entalhe os pontos se acumulam (até 3,5× o normal a ±2,8 m/s a 1150 Hz): a velocidade dos pontos filtrados é deslocada para a borda do entalhe.

Em 04/11 o vento era forte e pouca chuva tinha velocidade radial perto de zero, por isso o efeito total foi pequeno. Em chuva estratiforme com vento fraco, ou ao longo da linha de velocidade nula (perpendicular ao vento), a perda é maior e aparece como faixas radiais mais fracas ou vazias. Nas elevações ≥ 5,1°, onde quase não há clutter além dos primeiros quilômetros, o filtro só causa perda.

### 5.1 O filtro está funcionando?

Sim, mas está mal distribuído: atua demais onde não há clutter e de menos onde há.

- **Está ligado e agindo.** O vazio na distribuição da velocidade em torno de 0 m/s (±2 a ±2,7 m/s, conforme a PRF), com pontos acumulados na borda, é a marca do filtro FFT, e aparece em todas as elevações.
- **Onde atrapalha.** Em mais de 95% dos pontos não há relevo no feixe (seção 3.3): de 1,3° para cima, além dos primeiros 5 km, e a 0,5–0,9° fora dos setores com morros. Ali o filtro não tem clutter a remover e só retira chuva com velocidade perto de zero.
- **Onde não remove tudo.** Nos morros a nordeste (5–40 km, a 0,5° e 0,9°) e nos primeiros 5 km sobra eco fixo em pelo menos metade dos volumes. Causas prováveis: clutter mais forte que a supressão configurada; vegetação balançando com o vento forte de 04/11, o que dá ao eco do chão velocidade diferente de zero e espectro largo, fora do entalhe; e, junto ao radar, eco do chão recebido pelos lóbulos laterais da antena.
- **Onde parece funcionar.** A sul e a noroeste, a 0,5°, o SRTM prevê terreno na borda do feixe e não sobra eco fixo: ou o filtro o remove, ou o eco é fraco demais para aparecer.
- **O que ainda não se sabe.** Quanto clutter existia antes do filtro: os dados usados não têm a refletividade sem filtro (dBuZ). Alguns volumes com dBZ e dBuZ, de céu claro e de chuva fraca, permitem medir a remoção ponto a ponto.

Por isso a proposta não é ligar ou desligar o filtro, mas **concentrá-lo**: mais forte nos morros a nordeste e junto ao radar, onde há clutter, e desligado no resto, onde só causa perda de chuva. Enquanto isso, o eco fixo restante tem RhoHV baixo e é removido pelo usuário com uma máscara de RhoHV ≥ 0,85–0,9.

### 5.2 Como o relevo e a superfície de 1 m do SIGSC melhoram o filtro

O SRTM, de 30 m, já delimita os setores e explica 76–87% do eco fixo a nordeste (seção 3.3), mas não vê o que está junto ao radar. O MDT e o MDS de 1 m do SIGSC incluem prédios, torres, árvores e bordas de mata, e permitem:

- explicar o eco fixo dos primeiros 5 km, hoje sem explicação pelo SRTM, e marcar ponto a ponto onde o filtro deve atuar perto da antena;
- localizar com precisão as encostas e bordas de mata que o feixe atinge a nordeste, incluindo a vegetação que balança com o vento e escapa do filtro, que pode receber filtragem mais forte;
- identificar o obstáculo de 336–337° (seção 3.1);
- chegar a um mapa de clutter por elevação, azimute e distância, conferido com o eco fixo observado, que diz onde ligar o filtro e com que intensidade.

O mesmo cálculo, feito para Araranguá, identificou a mata e os obstáculos do Morro dos Conventos. As folhas necessárias (cerca de 5 km em volta do radar e o setor nordeste até ~40 km, na folha SG-22-Y) não estão na cópia local do SIGSC; o download exige login no portal.

### 5.3 O que mudar

- **Mapa de clutter do Rainbow** (recomendado): gerado pelo operador em céu claro e conferido pela UFSC com o cálculo do SIGSC.
- **Por setores**, enquanto o mapa não fica pronto: filtro a 0,5° até ~60 km, de 0,9° a 2,4° até ~20 km e desligado nas demais elevações.
- **Verificação**: comparar dBZ e dBuZ (o FTP já publica os dois) em dias de céu claro e de chuva fraca, antes e depois da mudança.

É o mesmo tipo de problema de Araranguá, mas muito menor: lá a PRF baixa fazia o entalhe cobrir a maior parte do intervalo de Nyquist e apagava 44% dos raios com chuva.

## 6. Velocidade radial

Saltos entre cada ponto e a mediana dos 8 vizinhos, em chuva (figura da seção 5, à direita):

| Elevações | Pontos com salto > 10 m/s | > 15 m/s | Origem dos saltos |
|---|---|---|---|
| 0,5–4,0° (dual-PRF 600/400 Hz) | 3,9% | 2,5% | erros de dual-PRF: picos em ±20,8 m/s (2·Va de 400 Hz) e ±31,3 m/s (2·Va de 600 Hz) e uma faixa larga entre eles |
| 5,1–6,4° (800 Hz) | 3,6% | 3,5% | dobramento: ventos acima de 20,8 m/s, picos em ±21 e ±42 m/s |
| 8,0–19,5° (1150 Hz) | 1,2% | 1,1% | dobramento ocasional (pico em ±30 m/s) |

A velocidade é coerente e utilizável (ver o PPI abaixo, com o padrão do vento bem definido), muito diferente de Araranguá. Os defeitos são os típicos de dual-PRF e de Nyquist moderado:
- **Erros de dual-PRF** (2,5% dos pontos, até ~50 mil por volume): pontos isolados com o sinal ou o valor trocados. A correção de erros de dual-PRF está ligada (`prfcorron On`, mediana, limiar 2), mas deixa esses resíduos; vale ver com o fabricante se a janela ou o limiar podem ser ajustados. No pós-processamento, um filtro de mediana e um dealiasing por região resolvem.
- **Dobramento a 5,1–6,4°**: a única faixa de elevações sem dual-PRF e com o menor Nyquist. Recomenda-se dual-PRF 800/600 Hz (seção 1).

Largura espectral em chuva: mediana de 1,1–1,6 m/s, percentil 90 de 2,9–3,6 m/s, normal para tempestade.

![PPI de 0,9° às 14:00 UTC](figuras/chp_ppi_1400.png)

## 7. Comparação com Araranguá

| Item | Araranguá (banda X, EEC Ranger) | Chapecó (banda S, Leonardo Rainbow) |
|---|---|---|
| Nyquist | 3,2 / 2,1 m/s (estendido 6,4) | 15,6 / 10,4 m/s (estendido 31,3) |
| Velocidade | aleatória | coerente; ~2,5% de erros de dual-PRF |
| Sensibilidade a 1 km | ~+8 dBZ (22–29 dB abaixo da especificação) | −42 dBZ (normal) |
| Bloqueio | 0,5° e 1,4° bloqueados a oeste; farol a 141–153° | desprezível; pequeno obstáculo a 336–337° |
| Filtro de clutter | apaga 44% dos raios com chuva a 0,5° | entalhe de ±2 m/s; perda pequena no dia analisado |
| RhoHV em chuva | 0,88–0,93 | 0,992 |
| ZDR | negativo em chuva | desvio entre −0,1 e +0,3 dB; 0,2 dB entre pulsos |
| Calibração de Z | não verificável | consistente com KDP (+0,8 dB) |
| Volumes no FTP | 37% do tempo sem dados em 20/11 | > 99% |

## 8. O que mudar, por prioridade

1. **Filtro de clutter (média):** concentrar o filtro onde há clutter (morros a nordeste e primeiros 5 km), com mapa de clutter de céu claro conferido com o cálculo do SIGSC de 1 m, e desligá-lo no resto; até lá, filtro por setores (seção 5.3). Mudança de configuração, sem custo.
2. **Velocidade (média):** dual-PRF 800/600 Hz em 5,1° e 6,4°; rever com o fabricante os parâmetros da correção de erros de dual-PRF.
3. **ZDR (média-baixa):** varredura vertical de calibração para cada largura de pulso, repetida periodicamente (por exemplo, após cada manutenção e a cada estação). Conferir se a diferença de ~0,2 dB entre pulsos desaparece.
4. **Clutter residual (baixa):** resolvido pelo item 1, se o mapa de clutter for feito.
5. **Obstáculo a 336–337° (baixa):** verificar no local.
6. **Correção de ruído do RhoHV e do ZDR (baixa):** conferir se está ativa.
7. **Radome (baixa):** checar o estado (sujeira, hidrofobicidade) na manutenção.

Nenhum item exige manutenção corretiva de hardware. Para confirmar estes resultados, o próximo passo é repetir as análises com alguns dias de chuva estratiforme e de céu claro, incluindo dBuZ e uPhiDP, que o FTP publica (para medir a perda do filtro diretamente e o ΦDP do sistema).

## Referências

- Ryzhkov, A. V., Giangrande, S. E., Melnikov, V. M., Schuur, T. J., 2005: Calibration issues of dual-polarization radar measurements. *J. Atmos. Oceanic Technol.*, 22, 1138–1155.
- Bech, J., Codina, B., Lorente, J., Bebbington, D., 2003: The sensitivity of single polarization weather radar beam blockage correction to variability in the vertical refractivity gradient. *J. Atmos. Oceanic Technol.*, 20, 845–855.
- Haas, R., 2026: Radar meteorológico de Araranguá: diagnóstico, bloqueios do feixe e posição alternativa. Relatório técnico, UFSC (`RELATORIO_ARARANGUA.md`).
