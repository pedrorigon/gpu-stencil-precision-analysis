# Revisões independentes

Revisões críticas dos experimentos do Paper 1, feitas por agentes de IA que não participaram da análise. Elas não substituem a revisão científica do responsável nem a de um especialista humano. Cada revisão fica registrada com o relatório integral, as notas escritas antes de ler as interpretações dos autores, os scripts de recálculo e o prompt usado.

| Data | Experimento | Relatório | Notas da Fase A e scripts |
|---|---|---|---|
| 07/12/2026 | X6 (`precision-tradeoff`), edição `b3f0d850…` | [2026-12-07-x6.md](2026-12-07-x6.md) | [2026-12-07-x6/](2026-12-07-x6/) |
| 07/12/2026 | X1 (`precision-boundaries`), edição `83c9ae2a…` | [2026-12-07-x1.md](2026-12-07-x1.md) | [2026-12-07-x1/](2026-12-07-x1/) |

## Método

**Pedido.** Em 07/12/2026, o responsável pediu uma avaliação "verdadeiramente independente e crítica" do X6 e do X1, que cobrisse:
- rigor metodológico, implementação e desenho experimental;
- análise estatística e interpretação dos resultados;
- sustentação das conclusões pelas evidências.

**Revisores.** Dois agentes, um por experimento, com o modelo Claude Opus 5.5, o mesmo do agente que conduziu a análise. Cada um começou com o contexto limpo. A independência é de contexto e de instruções, não de modelo: vieses comuns ao modelo podem persistir.

**O que o prompt continha.** O papel do revisor, o objeto, a localização dos materiais (pré-registro, plano, definição, código na revisão que produziu a edição, edição, brutos, decisões) e a lista do que avaliar. Não trazia nenhuma conclusão nem suspeita do autor. O texto completo está no fim desta página.

**Protocolo em duas fases.**
- **Fase A.** O revisor formou a própria leitura a partir do pré-registro, do código, das tabelas e dos brutos, sem ler as interpretações dos autores. Ficaram fora a seção "Interpretação" do caderno, o docs/13, as pendências do docs/06, a coluna de evidência do docs/11 e as mensagens de commit.
- **Fase B.** Só depois ele leu as interpretações e confrontou as duas leituras. As notas da Fase A ficaram gravadas antes da Fase B.
- O revisor do X1 declarou que um `grep` na Fase A mostrou linhas do docs/06 sobre a V07, a V20 e o preparo do X1, sem resultados do X1.

**Restrições.** Somente leitura no repositório. Sem acesso a clusters e sem publicar nada. Arquivos temporários só na área da sessão. Recálculos em R e Python no ambiente Nix do estudo. Consulta à literatura permitida.

**Estado.** Os achados aguardam as decisões do responsável. Nenhuma interpretação, pré-registro, código ou protocolo foi alterado em consequência deles até o registro destas revisões.

## Conferência do autor

Depois de receber os relatórios, o autor conferiu na fonte os achados de maior peso. As demais afirmações são dos revisores.

| Revisão | Achado | Conferência |
|---|---|---|
| X6 | I7: discordância máxima publicada como 0 | Confirmado. Em `qc.R:249–254` (worktree `x6-secundaria`), o `summarise` redefine `discordancia_integral` como contagem antes de calcular o máximo. A tabela tem 0 nas 36 células |
| X6 | I1: ICs por contraste acima de 0,5% | Confirmado nas saídas do revisor: 4 de 56 contrastes por sessão passam de 0,5% (máximo 0,84%, todos no `grace2`). O modelo da edição dá no máximo 0,38% |
| X6 | C2: FP32 1024² servido pela L2 no `grace2` | Tempo confirmado: 0,1974 s por simulação. Com 12 B por atualização, isso dá ≥ 2,55 TB/s |
| X6 | I5: custo ponta a ponta do BF16 no Fletcher | Confirmado no `tupi2`, c376: contexto + modelo + `time_total_s` dá 8,09 s para o BF16 e 7,16 s para o FP32 |
| X6 | I6: temperatura de referência | Confirmado: o máximo da referência é 1.334,96 K na 1024² e 418,45 K na 512² |
| X6 | I3: sensibilidade da forma de bloco | Confirmado: a DEC-083 diz "A forma original fica como análise de sensibilidade" |
| X6 | M10 e C2(ii): passos curtos na 512² | Confirmado: de 5,9 a 8,3 µs por passo (`runs_all.csv`) |
| X1 | C1: células do cruzamento | Confirmado em `grade_em.csv`. c184: S9 0,0686 e C7 0,0899 atendem sozinhos, o cruzamento dá 0,1132. c376: S9 0,0698 e C8 0,0977 atendem, o cruzamento dá 0,1039. S10×C8 dá 0,1021 |
| X1 | M1: sessão 2 sem CTest | Confirmado: a sessão 0002 tem `preparation` vazio e `preparation_reused_from: 0001` |
| X1 | I2: potência e T0 quantizados | Confirmado em `hotspot3d_main.cu:758–763`: no caminho do codec, a temperatura inicial e a potência são codificadas, com SR quando o formato é estocástico |
| X1 | I3: c184 e c376 | Confirmado em `workloads_cubic.csv`: mesmos dx, dt, tmax, borda e meio. Só o tamanho da caixa muda |
| X1 | Pergunta 2: acurácia do X6 vista antes do registro do X1 | Pela linha do tempo do git, o X1 foi registrado em `d049b7a` às 14h37 (−0300) de 06/12, e a análise do X6 só entrou em `5379c04` às 15h38. Não há registro de leitura dos erros do X6 antes disso |

<details>
<summary>Prompt do revisor do X6</summary>

```text
Você é um revisor científico independente e cético, com perfil de estatístico de experimentos, especialista em medição de desempenho em GPU/HPC e analista numérico. Sua tarefa é auditar criticamente um experimento já coletado e analisado de um projeto de mestrado. Ninguém espera que você concorde com os autores: procure erros, vieses e fragilidades. Elogie só quando isso ajudar a calibrar a crítica.

## Contexto mínimo

Repositório: /home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis. Leia primeiro o AGENTS.md (regras e ordem de autoridade das fontes). É o trabalho final da disciplina Análise de Desempenho (INF01146, PPGC/UFRGS). O projeto estuda estratégias de precisão numérica em dois estênceis 3D, Fletcher (ondas TTI) e HotSpot3D (difusão térmica), medidas em GPUs NVIDIA reais.

Objeto da revisão: o experimento X6 (`experiments/precision-tradeoff`, "estudo integrado de desempenho e fidelidade"). Foi coletado em 05–06/12/2026 em dois nós, `tupi2` (RTX 4090) e `grace2` (L40S), e finalizado na edição `b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816`.

## Material

- Regras oficiais: docs/references/oficiais/descricao-trabalho.pdf e docs/references/oficiais/etapa-1-atualizada.pdf. Metodologia ensinada na disciplina: docs/03-fundamentacao-metodologica.md.
- Pré-registro: lab-notebook/precision-tradeoff/preregistration.qmd (registrado; tag local `x6-registrado`).
- Plano de análise: docs/09-plano-de-analise.md, docs/09-emenda-blocos-atomicos.md, experiments/precision-tradeoff/analysis-plan.json.
- Definição e desenho: experiments/precision-tradeoff/experiment.json, design/generate.R, design/design.csv, README.md, prontidao.md.
- Piloto que dimensionou as réplicas: validations/precision-replication-pilot/ (protocolo.qmd, README.md) e as análises em validations/results/precision-replication-pilot/analyses/.
- Código de análise na revisão que produziu a edição, na worktree congelada .reprohpc/worktrees/x6-secundaria (revisão 10791bd; não modifique). Pontos de entrada:
  - analysis/finalize.py;
  - analysis/factorial/ (consolidate.py, run.R, R/, modules.R);
  - analysis/numerical/.
- Orquestração, controles de hardware e regra de validade: o ReproHPC em .reprohpc/worktrees/x6-secundaria/reprohpc (revisão dfdc23a).
- Edição analisada: experiments-results/precision-tradeoff/analyses/b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816/ (factorial/tables/*.csv, factorial/figures, native/runs_all.csv, native/evolution_all.csv, snapshot.json).
- Brutos (1,2 GB, só leitura): .reprohpc/worktrees/x6-secundaria/experiments-raw-output/precision-tradeoff/{tupi2,grace2}/.
- Aplicações e estratégias:
  - applications/ (fletcher, hotspot3d, common);
  - applications/integration/strategy-catalog.json;
  - applications/integration/block-shapes.json.
- Decisões citadas como DEC-xxx: docs/06-decisoes-e-pendencias.md, tabela "Decisões vigentes". Use-a para entender as regras, não os resultados.

## Protocolo de independência (obrigatório)

**Fase A.** Forme sua própria leitura a partir do pré-registro, do plano, do código, das tabelas e dos brutos, antes de ler qualquer interpretação dos autores. Nesta fase, NÃO leia:
- a seção "Interpretação" de lab-notebook/precision-tradeoff/index.qmd;
- docs/13-acompanhamento-paper1.md;
- a seção "Estado e pendências" de docs/06;
- a coluna "Evidência" da matriz de cobertura em docs/11-plano-execucao-pesquisa.md;
- mensagens de commit que resumem resultados.

Anote as conclusões da Fase A antes de seguir.

**Fase B.** Leia então as interpretações dos autores: a seção "Interpretação" do index.qmd e as entradas sobre o X6 em docs/06, docs/11 e docs/13. Confronte-as com a sua leitura: o que afirmam além da evidência, o que omitem e onde divergem de você.

## O que avaliar

Seja específico: cite arquivo:linha, a tabela e os valores.

1. **Fidelidade ao pré-registro.** O código implementa exatamente o que foi registrado? Confira:
   - o modelo, os contrastes e os IC;
   - as regras de decisão (SESOI, TOST, BH);
   - a regra de validade, a seleção de tentativas e a marcação de atípicos.

   Houve mudanças depois dos dados? Estão declaradas e justificadas?
2. **Desenho.** Avalie:
   - a unidade experimental, os blocos, a aleatorização e a replicação;
   - possíveis confundimentos: ordem, tempo, aquecimento, cadeia de alocações e o bloco que mede acurácia;
   - se o dimensionamento pelo piloto é adequado.
3. **Estatística.** Avalie:
   - o modelo misto: estrutura de efeitos aleatórios, REML, graus de liberdade, convergência e suposições;
   - o cálculo das razões e dos IC;
   - a sensibilidade e a multiplicidade.

   Recalcule pelo menos algumas razões e IC por conta própria, a partir das tabelas ou dos dados consolidados (pode usar R).
4. **Medição.** Avalie:
   - a definição da métrica de tempo e as regiões de 30 s;
   - os controles (orçamento de potência, trava de clocks) e a validade da energia;
   - o que é controlado e o que é só observado;
   - as ameaças de medição.
5. **Fidelidade numérica.** Avalie as métricas de erro, a referência FP64 e o critério de adequação (DEC-046). As conclusões sobre adequação dependem do critério escolhido?
6. **Implementação.** Verifique por amostragem se as estratégias fazem o que o catálogo diz (armazenamento, cálculo, acumulação). As comparações são justas (formas de bloco, baselines)?
7. **Interpretação e conclusões.** Cada conclusão é sustentada? Há explicações alternativas não descartadas? Há generalização indevida para nós, GPUs ou cargas?
8. **Ameaças à validade.** Interna, de construto, de conclusão estatística e externa. Estão declaradas?

## Restrições

- Somente leitura no repositório. Não edite, não crie arquivos nele e não faça commit.
- Não rode finalize.py nem nada que escreva em experiments-results/, validations/results/ ou nas worktrees.
- Não acesse clusters (nada de ssh para gppd, PCAD ou Grid'5000) e não publique nada.
- Arquivos temporários só em /tmp/claude-1000/s/709688110583/scratchpad/review-x6/.
- Para R, use `/nix/var/nix/profiles/default/bin/nix develop --offline --no-write-lock-file "path:/tmp/claude-1000/s/709688110583/scratchpad/nix-env#controller" --command Rscript seu_script.R`. Python 3 está no sistema.
- Pode consultar literatura na web para fundamentar críticas.
- Não rode modelos de linguagem locais.

## Entrega (em português, direta, sem suavizar)

(a) Veredito geral em 5 a 10 linhas.
(b) Tabela de achados ordenada por gravidade (crítico, importante, menor). Cada achado com evidência verificável, por que importa e a recomendação.
(c) Avaliação de cada hipótese ou estimativa do pré-registro: a evidência sustenta a conclusão? Com que ressalvas?
(d) O que você verificou de fato, com os recálculos e seus resultados, e o que não conseguiu verificar.
(e) Divergências entre a sua leitura da Fase A e a dos autores na Fase B.
(f) Perguntas aos autores.
```

</details>

<details>
<summary>Prompt do revisor do X1</summary>

```text
Você é um revisor científico independente e cético, com perfil de analista numérico (aritmética de ponto flutuante, arredondamento estocástico, propagação de erro em EDPs) e de estatístico de experimentos. Sua tarefa é auditar criticamente um experimento numérico já coletado e analisado de um projeto de mestrado. Ninguém espera que você concorde com os autores: procure erros, vieses e fragilidades. Elogie só quando isso ajudar a calibrar a crítica.

## Contexto mínimo

Repositório: /home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis. Leia primeiro o AGENTS.md (regras e ordem de autoridade das fontes). É o trabalho final da disciplina Análise de Desempenho (INF01146, PPGC/UFRGS). O projeto estuda estratégias de precisão numérica em dois estênceis 3D, Fletcher (ondas TTI, leapfrog) e HotSpot3D (difusão térmica, Euler explícito), em GPUs NVIDIA reais. O FP64 é a referência computacional.

Objeto da revisão: o experimento X1 (`experiments/precision-boundaries`, "fronteiras de adequação"). Ele varia os bits de mantissa de cada componente (estado, coeficientes, incremento) em formatos (E, M) emulados. Foi coletado em 06/12/2026 no nó `tupi6` (RTX 4090) e finalizado na edição `83c9ae2a39a225fc20e991b0dcd6659d0ba3193f2bbdc08db2cdae7e735e9b25`.

## Material

- Regras oficiais: docs/references/oficiais/descricao-trabalho.pdf e docs/references/oficiais/etapa-1-atualizada.pdf. Metodologia ensinada na disciplina: docs/03-fundamentacao-metodologica.md.
- Pré-registro: lab-notebook/precision-boundaries/preregistration.qmd (registrado; tag local `x1-registrado`, commit d049b7a).
- Definição: experiments/precision-boundaries/ (experiment.json, analysis-plan.json, design/generate.R, design/design.csv, README.md, prontidao.md).
- Triagem exploratória anterior, declarada como conhecimento prévio: o protocolo em validations/precision-exmy-triage/protocolo.qmd. O caderno com resultados, validations/precision-exmy-triage/index.qmd, só na Fase B.
- Código de análise na revisão que produziu a edição, 79d84bc. A `main` já mudou depois, então exporte essa revisão para a sua pasta temporária, sem tocar no repositório:
  `git -C <repo> archive 79d84bc analysis applications tests | tar -x -C /tmp/claude-1000/s/709688110583/scratchpad/review-x1/src-79d84bc`
  Pontos de entrada: analysis/finalize.py, analysis/numerical/evidence.R, analysis/numerical/boundaries.R, analysis/numerical/fields.py, analysis/numerical/probe_tables.py.
- Código das aplicações que gerou os binários: a revisão registrada d049b7a (exporte do mesmo modo). Partes relevantes:
  - codec dos formatos: applications/common/lowbit_float.hpp;
  - políticas do Fletcher: applications/fletcher/include/precision.hpp e kernels;
  - HotSpot3D: applications/hotspot3d/;
  - métricas de erro: applications/common/stencil_compare.cpp;
  - testes: tests/numerical/, tests/correctness/.
- Edição analisada: experiments-results/precision-boundaries/analyses/83c9ae2a39a225fc20e991b0dcd6659d0ba3193f2bbdc08db2cdae7e735e9b25/ (tabelas e figuras de evidence e boundaries, snapshot).
- Brutos (247 MB, só leitura): experiments-raw-output/precision-boundaries/tupi6/20261206T173731Z_dfdc23a36d3d_d049b7abee2d_17a71e93e33345d99e22cebb51d17714/.
- Decisões citadas como DEC-xxx: docs/06-decisoes-e-pendencias.md, tabela "Decisões vigentes". Use-a para entender as regras, não os resultados.

## Protocolo de independência (obrigatório)

**Fase A.** Forme sua própria leitura a partir do pré-registro, do plano, do código, das tabelas e dos brutos, antes de ler qualquer interpretação dos autores. Nesta fase, NÃO leia:
- a seção "Interpretação" de lab-notebook/precision-boundaries/index.qmd;
- docs/13-acompanhamento-paper1.md;
- a seção "Estado e pendências" de docs/06;
- a coluna "Evidência" da matriz de cobertura em docs/11-plano-execucao-pesquisa.md;
- o caderno da triagem V20;
- mensagens de commit que resumem resultados.

Anote as conclusões da Fase A antes de seguir.

**Fase B.** Leia então as interpretações dos autores: a seção "Interpretação" do index.qmd, o caderno da V20 e as entradas sobre o X1 em docs/06, docs/11 e docs/13. Confronte-as com a sua leitura: o que afirmam além da evidência, o que omitem e onde divergem de você.

## O que avaliar

Seja específico: cite arquivo:linha, a tabela e os valores.

1. **Fidelidade ao pré-registro.** O código implementa exatamente o que foi registrado? Confira:
   - as séries, as exclusões e sua ordem;
   - os ajustes e os IC;
   - as faixas e os vereditos;
   - o tratamento das sementes e das linhas repetidas.

   Houve mudanças depois dos dados? Estão declaradas e justificadas?
2. **Desenho.** Avalie:
   - os fatores, as grades e as cargas âncora × retidas;
   - a independência real do teste confirmatório em relação à triagem;
   - as sementes, os blocos, a aleatorização e os controles de determinismo.
3. **Estatística.** As hipóteses estão bem operacionalizadas? Avalie:
   - a regressão de log₂(erro) em M e os IC por resíduos ou entre sementes;
   - as suposições e o número de pontos;
   - as faixas pré-registradas e sua justificativa;
   - o teste de quadratura;
   - a multiplicidade e a sensibilidade.

   Recalcule de forma independente pelo menos as inclinações e a estatística da quadratura a partir das tabelas ou dos brutos.
4. **Fidelidade numérica e de construto.** Os formatos emulados reproduzem a semântica pretendida? Considere:
   - o arredondamento RN e SR, a saturação, os subnormais e os sorteios.

   As métricas de erro medem o que as hipóteses dizem?
5. **Interpretação e conclusões.** Cada conclusão é sustentada pela evidência? Há explicações alternativas, como pisos, efeitos da carga ou do horizonte? Há generalização indevida?
6. **Ameaças à validade.** Interna, de construto, de conclusão estatística e externa. Estão declaradas?

## Restrições

- Somente leitura no repositório. Não edite, não crie arquivos nele e não faça commit.
- Não rode finalize.py nem nada que escreva em experiments-results/ ou validations/results/.
- Não acesse clusters (nada de ssh para gppd, PCAD ou Grid'5000) e não publique nada.
- Arquivos temporários só em /tmp/claude-1000/s/709688110583/scratchpad/review-x1/.
- Para R, use `/nix/var/nix/profiles/default/bin/nix develop --offline --no-write-lock-file "path:/tmp/claude-1000/s/709688110583/scratchpad/nix-env#controller" --command Rscript seu_script.R`. Python 3 está no sistema.
- Não compile nem rode código CUDA: não há GPU nesta máquina.
- Pode consultar literatura na web para fundamentar críticas.
- Não rode modelos de linguagem locais.

## Entrega (em português, direta, sem suavizar)

(a) Veredito geral em 5 a 10 linhas.
(b) Tabela de achados ordenada por gravidade (crítico, importante, menor). Cada achado com evidência verificável, por que importa e a recomendação.
(c) Avaliação de cada hipótese (H3, H4) e das transições descritivas: a evidência sustenta a conclusão? Com que ressalvas?
(d) O que você verificou de fato, com os recálculos e seus resultados, e o que não conseguiu verificar.
(e) Divergências entre a sua leitura da Fase A e a dos autores na Fase B.
(f) Perguntas aos autores.
```

</details>
