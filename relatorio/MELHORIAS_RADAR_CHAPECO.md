# Radar meteorológico de Chapecó: possíveis melhorias na operação, nos dados e nos produtos

**Autor:** Dr. Reinaldo Haas. Análises e scripts desenvolvidos com auxílio do Claude (Anthropic).

Relatório técnico no âmbito do Termo de Cooperação Técnica nº 007/SDC/2025 entre a Secretaria de Estado da Proteção e Defesa Civil (SDC) e a Universidade Federal de Santa Catarina (UFSC). Complementa o diagnóstico do radar de Chapecó (`RELATORIO_CHAPECO.md`, 10/12/2026).

Versão 1, 11/12/2026. **Documento de proposta para discussão.** Nenhuma das sugestões foi testada no radar. As que mudam a configuração do equipamento dependem da equipe de operação e, em alguns casos, do fabricante.

## Resumo

O diagnóstico de 10/12 mostrou que o radar de Chapecó está em bom estado. As melhorias propostas aqui são de quatro tipos:

| # | Melhoria | Por quê | Quem | Custo | Prioridade |
|---|---|---|---|---|---|
| 1 | Guardar os volumes por pelo menos 60 dias | O FTP guarda ~3 dias. Os volumes de 20/11/2026 foram apagados antes do pedido de análise | SDC (TI) | ~270 GB em disco | alta |
| 2 | Mapa de clutter no lugar do filtro em todo o alcance | O filtro retira parte da chuva com velocidade radial perto de zero | operação; UFSC calcula e confere | sem custo | média |
| 3 | Duas PRF (800/600 Hz) a 5,1° e 6,4° | Essas elevações têm o menor Nyquist (20,8 m/s), e houve dobramento em 04/11 | operação | sem custo | média |
| 4 | Calibração do ZDR por varredura vertical, para cada largura de pulso | Diferença de ~0,2 dB entre pulsos; desvio absoluto incerto | operação / fabricante | sem custo | média-baixa |
| 5 | Repetir a elevação de 0,5° no meio do volume durante tempo severo | Com volume a cada 6 min, uma linha rápida anda ~13 km entre varreduras | operação / fabricante (a confirmar) | sem custo, se o Rainbow permitir | média |
| 6 | Novo produto para a página (BBB), no lugar do GIF | Mostrar assinaturas de tempo severo, deslocamento e chegada prevista, não só a refletividade | UFSC | sem custo | média |
| 7 | Validação com pluviômetros e relatos de dano | Calibrar a chuva estimada e os limiares do produto | UFSC, Defesa Civil, INMET, Epagri | sem custo | média |

## 1. Retenção dos dados

**Situação.** O FTP da SDC apaga os volumes depois de cerca de 3 dias. A página radar-sc guarda apenas imagens PNG da elevação de 0,5°.

**Consequência.** No vendaval de 20/11/2026 em Chapecó, com rajada de 38,5 m/s (138,6 km/h) na estação do INMET e indícios de microexplosão em Linha Baronesa da Limeira (Relatório Técnico nº 1026/2026 da Defesa Civil de Chapecó), os volumes já tinham sido apagados quando o pedido de análise foi feito. Restam imagens prontas: as de 0,5° da página radar-sc, de 06:18 às 14:12 UTC, anteriores à tempestade, que passou por volta das 15 UTC; e as do site radarsc da Defesa Civil (CAPPI de 2 km, CAPPI de 3 km e PPI, a cada 6 min), que cobrem a passagem. Essas imagens mostram a refletividade, mas não têm a velocidade radial nem todas as elevações. Por isso não é possível verificar se houve BWER ou rotação nesse dia.

**Proposta.** Guardar todos os volumes por pelo menos 60 dias e, por tempo indeterminado, os dias com ocorrência registrada no S2iD.

| Item | Valor |
|---|---|
| Volume de 6 variáveis | ~12,7 MB |
| Um dia (240 volumes) | até ~4,5 GB |
| 60 dias | ~270 GB |

Um disco externo comum resolve. A UFSC pode manter uma cópia, se a SDC preferir. O pedido já foi encaminhado à SDC por e-mail.

## 2. Configuração do radar

Resumo das recomendações do diagnóstico de 10/12 (detalhes em `RELATORIO_CHAPECO.md`):

1. **Filtro de clutter.** Hoje ele atua em todos os pontos de todas as elevações, sem mapa de clutter, e retira parte da chuva com velocidade radial perto de zero (1–2 dB mais fraca ou eliminada). Proposta: a equipe de operação gera o mapa de clutter do Rainbow em céu claro. A UFSC confere esse mapa com o eco fixo observado e com o relevo e a superfície de 1 m do SIGSC. Até lá, o filtro pode ser aplicado por setores: a 0,5° até ~60 km, de 0,9° a 2,4° até ~20 km, e desligado nas demais elevações.
2. **Duas PRF a 5,1° e 6,4°.** Com 800/600 Hz (4:3), o alcance de 187,5 km se mantém e o Nyquist estendido passa a ~62 m/s.
3. **Configuração de PRF.** O cabeçalho do volume informa 600/480 Hz (5:4), mas as fatias usam 600/400 Hz (3:2). Vale confirmar qual é a configuração pretendida.
4. **ZDR.** Calibração por varredura vertical em chuva fraca, separada para cada largura de pulso, repetida após manutenções e a cada estação. Observação: o artigo da UFSC sobre o evento de 04/11 usou uma correção de 0,6 dB, medida em chuva de tempestade; o diagnóstico indica desvio entre −0,1 e +0,3 dB. A varredura vertical resolve essa diferença.
5. **Menor prioridade.** Verificar no local o obstáculo a 336–337°; conferir se a correção de ruído do RhoHV e do ZDR está ativa; checar o radome na manutenção.

## 3. Frequência das varreduras em tempo severo

**Situação.** O volume completo, com 14 elevações, leva 5 min 11 s e se repete a cada 6 min. A elevação mais baixa, que é a mais próxima do solo, também só é vista a cada 6 min.

**O que se viu em 04/11/2026.** A linha andava a 35–40 m/s, ou seja, ~13 km entre duas varreduras. Um núcleo de 5 km de largura passa sobre um ponto em 2–3 min. Na estação do INMET em Chapecó, a chuva estimada pelo radar de 10:00 a 11:00 local foi de 6,4 mm, contra 12 mm medidos. O núcleo foi amostrado de forma incompleta. O mesmo efeito deixa falhas no rastro de vento forte e de granizo.

**Proposta, a confirmar com o fabricante.** Durante tempo severo, repetir a elevação de 0,5° no meio do volume, como fazem os radares do serviço meteorológico dos Estados Unidos (WSR-88D, modo SAILS). Isso daria uma varredura perto do solo a cada ~3 min, com pouca perda nas elevações altas. Se o Rainbow não permitir, uma alternativa é uma tarefa de tempo severo com menos elevações altas.

**Do lado da UFSC.** Interpolar a chuva e os rastros entre varreduras, deslocando o eco com o vetor de movimento (correção por advecção). Isso reduz o erro sem mudar a operação.

## 4. Dados publicados no FTP

O FTP já publica dBuZ (refletividade sem filtro) e ΦDP/uPhiDP, mas a página radar-sc não os baixa. A UFSC vai incluí-los, para:

- medir diretamente a perda de chuva causada pelo filtro de clutter (dBZ × dBuZ);
- verificar o ΦDP do sistema, que não pôde ser checado no diagnóstico.

## 5. Novo produto para a página: BBB (Bom, Bonito e Barato)

**Objetivo.** Substituir o GIF da página por uma figura que mostre, além da refletividade, as assinaturas de tempo severo e onde a tempestade vai chegar. O produto é calculado em ~8 s por volume, num computador comum.

**O que mostra, a cada volume:**

| Item | Critério |
|---|---|
| Refletividade máxima na coluna | paleta com cinza abaixo de 40 dBZ, para destacar os núcleos |
| Vento forte perto do solo | \|V\| ≥ 25 m/s (≥ 90 km/h) até 1 km de altura |
| Possível rotação | cisalhamento azimutal ≥ 40 m/s em ≥ 3 elevações, até 3 km de altura, isolado ao longo do feixe (para separar rotação de cisalhamento linear da frente de rajada) |
| Possíveis detritos | RhoHV < 0,85 com Z ≥ 45 dBZ junto da rotação |
| Divergência forte (possível explosão descendente) | ΔV radial ≥ 30 m/s a 0,5° |
| Granizo provável no chão | MESH ≥ 15 mm onde há sinal de granizo perto do solo (Z ≥ 55 dBZ e HDR > 10 dB) |
| Deslocamento | seta de 30 min, por correlação da refletividade entre volumes seguidos |
| Chegada prevista | hora em que a área severa chega a cada cidade, até 60 min, supondo velocidade e forma constantes |

Uma lista ao lado do mapa descreve as assinaturas em texto, com a localização em relação às cidades (por exemplo, "3 km a ENE do Aeroporto de Chapecó").

**Teste com 04/11/2026** (protótipo):

- **Chegada prevista a Chapecó.** O evento foi às ~10:30. Do volume das 10:00 ao das 10:24, o produto previu a chegada entre 10:28 e 10:36; às 10:12, com 18 min de antecedência, previu 10:30. A primeira previsão, às 9:48, foi de 10:42. A antecedência útil é menor, porque o horário é o do início do volume, que leva ~5 min, mais o tempo de transferência e de cálculo.
- **Chegada prevista a Xanxerê.** A Defesa Civil confirmou um tornado às 10:48. A chegada da área severa foi prevista para 10:54 no volume das 10:12, para 10:52 nos das 10:18 e 10:24 e para 10:46 no das 10:30; nos das 10:36 e 10:42 a previsão falhou. O produto previu a chegada da tempestade, não o tornado: a rotação ali (ΔV de 22–33 m/s) ficou abaixo do limiar de 40 m/s, e um limiar mais baixo daria alarmes falsos, porque nessa faixa o cisalhamento anticiclônico é quase tão frequente quanto o ciclônico.
- **Falsos alarmes.** Na primeira versão, a chuva estratiforme atrás da linha gerava previsões de um segundo impacto em Chapecó. Exigir eco de 40 dBZ entre 5 e 9 km acima do radar eliminou a maior parte; restam três volumes, entre 10:54 e 11:24, com uma chegada prevista que não ocorreu (rajada de 10,6 m/s no INMET na hora seguinte).
- **Rotação.** Possível rotação forte perto do aeroporto às 10:30 local (13:30 UTC), com pontos de CC baixo.

**Limitações conhecidas:**

- O radar mede só a componente do vento ao longo do feixe. Onde a tempestade anda perpendicular ao feixe (ao norte e ao sul do radar, em 04/11), o vento forte fica invisível.
- Uma única seta por área severa não acompanha linhas longas que mudam de direção ao longo do comprimento.
- O MESH usa isotermas fixas; na operação, elas devem vir do modelo do dia.
- A chuva estimada subestimou em ~50% a hora do evento (seção 3).
- Os limiares vêm de um único evento e precisam ser ajustados com outros casos.

**Uso.** O produto mostra assinaturas **possíveis**, calculadas automaticamente. Não é aviso; os avisos continuam com a Defesa Civil.

**Próximos passos.**
1. Testar o produto com outros eventos, o que depende da retenção da seção 1.
2. Incluir um teste combinado por tempestade (forma de linha ou de eco em arco, BWER, gancho, rotação em níveis médios e baixos, CC baixo), para indicar se a ameaça principal é vento em linha reta, tornado de linha ou supercélula.
3. Calcular o deslocamento por trechos de ~30 km ao longo das linhas.
4. Gerar um resumo diário com os rastros de vento e granizo e a chuva acumulada, para anexar aos relatórios técnicos.

## 6. Validação

- **Chuva.** Comparar com as estações do INMET, da Epagri/Ciram e do Cemaden, para ajustar as relações de chuva por KDP e por Z.
- **Vento e granizo.** Comparar os rastros com os registros do S2iD e com os relatórios técnicos municipais.
- **Retorno da Defesa Civil.** Indicar quais informações da figura são úteis no plantão e quais sobram.

## Referências

- Aydin, K., Seliga, T. A., Balaji, V., 1986: Remote sensing of hail with a dual linear polarization radar. *J. Climate Appl. Meteor.*, 25, 1475–1484.
- Chrisman, J. N., 2013: Dynamic scanning. *NEXRAD Now*, 22, 1–3 (modo SAILS do WSR-88D).
- Ryzhkov, A. V., Giangrande, S. E., Melnikov, V. M., Schuur, T. J., 2005: Calibration issues of dual-polarization radar measurements. *J. Atmos. Oceanic Technol.*, 22, 1138–1155.
- Witt, A., Eilts, M. D., Stumpf, G. J., Johnson, J. T., Mitchell, E. D., Thomas, K. W., 1998: An enhanced hail detection algorithm for the WSR-88D. *Wea. Forecasting*, 13, 286–303.
- Haas, R., 2026: Radar meteorológico de Chapecó: diagnóstico de configuração, calibração e qualidade dos dados. Relatório técnico, UFSC (`RELATORIO_CHAPECO.md`).
