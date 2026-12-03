# 13 — Acompanhamento do Paper 1

Fonte única do estado do Paper 1 (DEC-080). O [plano](11-plano-execucao-pesquisa.md) define fases, validações V e experimentos X. As [decisões e o registro de evidências](06-decisoes-e-pendencias.md) guardam o histórico. Atualizar esta tabela ao concluir etapas, iniciar frentes ou encontrar bloqueios.

Status: **concluído e validado**, **aguardando validação**, **em andamento**, **pendente**, **bloqueado** ou **aguardando aprovação**.

**Situação em 03/12/2026, 20h58 UTC.** Nenhuma evidência científica foi produzida até aqui. Tudo o que existe é desenvolvimento e validação. A primeira frente científica possível é numérica (X1 e X2), porque não depende da trava de clocks.

| Etapa macro | Subetapa | Atividade | Status | Evidências produzidas | Próximo passo |
|---|---|---|---|---|---|
| M0 Planejamento | Programa e plano | DEC-078, DEC-079, [plano](11-plano-execucao-pesquisa.md), [programa](12-programa-cientifico-mestrado.md), matriz de cobertura | concluído e validado | `3c82c1a` | Atualizar a matriz a cada evidência |
| M0 | Governança | DEC-080: fases, códigos V/X, critérios G1–G7, este acompanhamento | concluído e validado | Plano, [validações](../validations/index.qmd), [diário](../lab-notebook/index.qmd) | — |
| M1 Desenvolvimento | Infraestrutura | Correções do ReproHPC (afinidade, escrita delimitada, trava pareada, readback, preparo por aplicação) | concluído e validado | 495 testes do ReproHPC; smoke v4 18/18 | — |
| M1 | Infraestrutura | Sondas de clock sem campos finais (`bf02639`) | concluído e validado | `841694.43`: checksum igual com e sem campo final nas duas cargas | — |
| M1 | Análise em R | Motivo da adequação indeterminada; perda na soma vs. na escrita | concluído e validado | `bb4750a`; 170 testes | — |
| M1 | Análise | Finalização de execuções congeladas depois da realocação | concluído e validado | `3b428a7`; teste de regressão; V06 finalizada | — |
| M1 | Ferramentas | HPCAtlas: Grid'5000 invisível com acesso não renovado | concluído e validado | `e153613`, `88e8144`, `4e76d8a`; 133 + 500 testes; estado real: 951 nós marcados em cache, 535 acessíveis após reverificação | — |
| M1 | Ferramentas | Executor de encadeamentos no nó alocado, sem VS Code | concluído e validado | `3dc81e5`, `0795690`, `008e4ca` (`--after`); filas V06→V07 e V12→V11 em `841694` | — |
| M1 | Infraestrutura | Regime de orçamento de potência (DEC-081, em vigor) | concluído e validado | ReproHPC `d878050`, `3362fd7` e `b8df9c5`; estudo `f434bc6` e `20f852a`; duas emendas ao critério 4 registradas antes das novas coletas. Smokes aprovados nos cinco critérios: `tupi2` `842925` (18/18, 2.775/10.251 MHz a 450 W, recibos `63943e46…`) e `grace2` `842924` (18/18, 2.490/9.001 MHz a 350 W, 14 linhas no limite de potência, recibos `22ec8eb9…`) | R5 e X sob o orçamento |
| M1 | Estratégias novas | A1, A2, B1, C1, C2, C4 | pendente | — | Priorizar pelo experimento que habilitam |
| M1 | Tensor Cores | Auditoria do estado da arte e ablação `tc16faces` | em andamento | [Auditoria](precision-implementation.md#auditoria-de-tensorização-do-paper-1); `tc16faces` mais lento | V10: coalescência, mapeamento, 2:4 |
| M2 Ambiente | Tupi (RTX 4090) | V02 smoke nativo completo | concluído e validado | `841694.31`: 18/18, recibos idênticos em duas cópias, trava gráfica 2.490 MHz | — |
| M2 | Tupi | V12 trava pareada memória + gráfico | concluído e validado | Correção do PCAD; `841694.49`: 10.251/2.490 MHz em 162 de 162 amostras; `gpu_powerlimit` OK; ReproHPC `3af5f6e` | — |
| M2 | Grace (L40S) | V18 smoke | concluído e validado | `841690` e `841744`: 4/4 linhas; trava pareada 2.490/9.001 MHz verificada e reverificada na retomada; recibos idênticos nas duas cópias | — |
| M2 | Grace (L40S) | V02 smoke nativo ARM64 | concluído e validado | `841752`: CTest 31/31 e 18/18; recibos idênticos (`a71a6c19…`); trava de 885/9.001 MHz; varredura `841760`: HotSpot3D FP32 1024² atinge 350 W até 1.050 MHz, Fletcher segura 2.100 MHz; calibração corrigida (`a510f77`) e conferida no `841761` (900/9.001 MHz verificada nas nove linhas, 18/18) | Trava por carga descartada; orçamento de potência validado no `842924` (DEC-081) |
| M2 | A100 | V03 aceite no `chuc` | concluído e validado | `2255146` no `chuc-1`: 4/4 linhas, só a GPU 0, build SM80, controles de CPU aplicados e restaurados, recibo `dcdbc8b9…` em duas cópias. Antes: `2255142` parou na frequência nominal da AMD (corrigida no ReproHPC `1104e91`); `2253875`: solver recusado pelo intérprete; driver corrigido `1e9b672`. Ensaio na V100: `2254076` sem driver (`debian13-big` só tem módulos abertos, CC ≥ 7,5); `2255132` com `debiannvlegacy13-big` (driver `6b4aecd`): implantação, provisionamento, CPython fixado, imagem, build SM70 e controles de CPU OK; 1º ensaio inválido pela corrida de afinidade na partida do contêiner (corrigida no ReproHPC `93c0877`; o driver fixava `8a56cc7`); as duas GPUs entraram no contêiner. `2255135` (driver `bda0199`, ReproHPC `d878050`, só a GPU 0): 4/4 linhas, controles restaurados, recibo `1584662f…` em duas cópias | V15 em SM80 numa alocação própria |
| M2 | H200 | V19 aceite no `chicoree` | pendente | — | Planejar janela `exotic` |
| M2 | Custódia | V16 duas cópias verificadas | em andamento | V02 (Tupi e Grace), V05–V09 e V18: recibos idênticos local × PCAD; V03 e ensaios na V100: recibos idênticos local × Lille (manifesto `80904f1b…`); smokes do orçamento `842925` e `842924`: recibos idênticos local × PCAD | V11b e piloto de energia |
| M3 Validação numérica | Corretude | V15, 31 testes CUDA | em andamento | SM89 aprovado no Tupi (`.17`, `.31`, `.54`) e no Grace ARM64 (`841752`) | SM80 (A100) e SM90 (H200) |
| M3 | Referências | V05 refinamento horizontal | concluído e validado | Oráculo analítico; ordem 1,0001 e 1,9981 | — |
| M3 | Referências | V06 refinamento temporal | concluído e validado | `841694.39`; HotSpot ordem 1,0000; Fletcher 1,19 (`p`, `q`); edição `755153c2`; V06b `842900` (DEC-082): modelo de dois termos validado (viés 3,3% em `p` e `q`; ordem 1,19 → 1,10), recibos `0b2238c6…` em duas cópias | — |
| M3 | Triagem | V07 adequação nas cargas âncora | concluído e validado | `841694.40`: 23/23; DEC-046 atendida por 7 políticas do Fletcher e 2 do HotSpot3D; edição `54eda4d3` | Base da seleção de políticas dos X |
| M3 | Instrumentação | V08 sonda de incrementos | concluído e validado | 40/40; zero armazenamentos divergentes | Base do X2 |
| M4 Desempenho | Perfil | V09 harness Nsight | concluído e validado | 10/10; controle `fp32mixed` reproduz o tráfego do FP32 | Base do X3 |
| M4 | Baselines | V11 forma de bloco | concluído e validado | HotSpot: `128×1` FP64 −34,9% na malha pequena; Fletcher (`841694.44`): `16×8` −49% no FP64 de 40³, `32×4` −25% no FP64 de 184³, bits iguais; perfis (`.55` e `.57`): distribuição de CTAs e equilíbrio dos SMs nas duas aplicações, sem limite de registradores | DEC-083 implementada (`fd32565`); V11b (162 ensaios) rodando no `tupi2` (`842948`, desde 20h46 UTC) |
| M5 Método | Piloto | V13 R5 | pendente | Trava pareada validada no Tupi (V12) e no Grace (V18). Ensaio `841694.53`: 36/36 ensaios, regiões a 2.505/10.251 MHz. Envio em cadeia testado a seco. Emenda de 03/12 (orçamento, formas ajustadas, clock e potência como desfechos descritivos) validada com 108 ensaios | Registrar e enviar as três alocações no `tupi2` depois do V11b |
| M5 | Energia | V14 M1 | em andamento | Piloto `841694.60`: contador × integral até 2,4% com 10 s e 0,5% com 60 s; com 2 s, até 34% | DEC-084: regiões ≥ 30 s e concordância ≤ 2%; piloto sob o orçamento rodando no `grace2` (`842926`, desde 20h47 UTC) |
| M6 Ciência | X1–X8 | Experimentos do Paper 1 | pendente | Nenhuma evidência científica | Critérios G1–G7 |
| M7 Síntese | Artigo e artefato | — | pendente | — | — |
