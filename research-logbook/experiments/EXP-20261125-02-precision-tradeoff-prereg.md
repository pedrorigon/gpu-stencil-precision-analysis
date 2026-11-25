# Pré-registro do `precision-tradeoff` (decisões tomadas, a registrar)

**[Não registrado.]** Este documento reúne o que o pré-registro do `experiments/precision-tradeoff` fixa antes da primeira linha científica (P0.4 do roteiro da auditoria metodológica de 25/11/2026). **Decisões D1 a D8: aprovadas pelo usuário em 25/11/2026** (DEC-075). Onde o rascunho listava opções, vale a recomendada, indicada em cada seção. O registro aguarda só o piloto R5, que fixa as réplicas (D4), depois da validação de campo. Nenhuma medição do experimento existe.

**Registro.** Depois das decisões, este arquivo deixa de mudar. O commit dele vira a revisão registrada, e o `experiment.json` passa a ter `protocol.status: "registered"` e `protocol.preregistration` apontando para cá. O ReproHPC grava o SHA-256 deste arquivo em cada execução e recusa uma versão diferente da revisão. Emendas e resultados vão em registros posteriores que citam este.

## 1. Perguntas e hipóteses

Três séries de rótulos coexistem e se repetem (H1 a H5 no `docs/02`, H2a a H4 no `docs/09`, H1 a H7 no `docs/11`). Este pré-registro usa prefixos de origem para que um rótulo nunca mude de sentido:

| ID | Origem | Enunciado (resumo) | Testável neste experimento? |
|---|---|---|---|
| E1-H1 a E1-H5 | `docs/02` §9, Etapa 1 (candidatas) | tempos distintos por componente; armazenamento × pico de memória; erro × passos; interações; falhas | parcialmente: E1-H1 (só kernel e total), E1-H3, E1-H4 (precisão × aplicação × carga) e E1-H5 |
| P9-Q1 | `docs/09` §1 | razão de tempo de cada estratégia contra FP64 e FP32, por carga e nó, com IC de 95% | sim |
| P9-H2a, P9-H2b | `docs/09` §1 | erro cresce com os passos; aprovação pelo critério da aplicação | P9-H2b sim; P9-H2a exige amostras de evolução |
| P9-H3 | `docs/09` §1 | ganho do armazenamento compacto cresce fora da L2 | sim no HotSpot3D; no Fletcher as duas cargas ficam na DRAM em todas as precisões (§5) |
| P9-H4 | `docs/09` §1 | mesma ordenação de custo nos dois nós | sim, com tupi e grace |
| D11-H1 a D11-H7 | `docs/11` | mecanismos de erro, colocação, emulação, Tensor Cores | não: exigem os fatoriais E3 a E8, fora deste desenho |

**[DECIDIDO] D1.**

- **Estimativa principal:** P9-Q1.
- **Confirmatórias:** P9-H2b e P9-H3. A P9-H3 vale só no HotSpot3D, pelo cálculo da §5.
- **Descritivas:** P9-H4 e E1-H5.
- **Fora do escopo:** as demais.

Regra de decisão para tempo (`docs/09` §5):

- "mais rápida" quando o IC de 95% inteiro fica abaixo de 1 − SESOI;
- "mais lenta" quando fica acima de 1 + SESOI;
- "equivalente" quando o IC de 90% fica dentro de ±SESOI (TOST).

A P9-H3 se confirma quando a razão da interação (cargas grandes contra pequenas, `h3_interacao_carga`) tem IC de 95% inteiro abaixo de 1. A P9-H2b se confirma pela aprovação de cada estratégia e carga segundo o critério da D2. Os contrastes confirmatórios ficam fora da correção BH, que vale para os exploratórios (`docs/09` §5).

## 2. Respostas

- **Primária:** `kernel_time_per_sim_s` (s, mediana dos tempos de kernel por repetição interna da região medida; `docs/09` §2). Direção: razão `R = T(s)/T(ref)`, menor é melhor. A Etapa 1 fala em speedup, que é `1/R`.
- **Secundárias:** `time_total_s` (definição própria de cada aplicação; reportar separado por aplicação), `energy_region_mj` (descritiva até a validação M1 fixar a duração mínima, `docs/09` §6), fidelidade (`relative_l2_error`, `max_abs_error`, `max_abs_error_rel_running_plane_max_interior`).
- **SESOI:** 5% em tempo e energia (`plan.json`).

## 3. Critério de adequação numérica

**[DECIDIDO] D2 = (a).** Antes havia quatro versões em vigor:

| Fonte | Critério |
|---|---|
| `plan.json` e `docs/09` §2 (DEC-046) | HotSpot3D: `max_abs_error ≤ 0,001 K`; Fletcher: `max_abs_error_rel_running_plane_max_interior ≤ 0,1` em `p` e `q` |
| `docs/11` e DEC-050 | κ = RMSE de precisão / RMSE de discretização ≤ 0,1, com "indeterminado" quando a convergência não sustenta a estimativa |
| `docs/06` (estado de 17/11) | κ ainda não é calculável nas cargas atuais |
| `docs/08` (texto antigo, corrigido em 25/11) | descrição global do critério do Fletcher, que a análise não usa |

Vale o critério da DEC-046, o que a análise já aplica (`plan.json`), como confirmatório. O κ da DEC-050 é descritivo, reportado onde for calculável. Isso foi recomendado porque o κ não é calculável nas cargas atuais e, como confirmatório, deixaria todas as aprovações indeterminadas. A fronteira de Pareto (Q4) usa a aprovação pela DEC-046.

## 4. Unidade experimental, desenho e réplicas

- **Hierarquia:** nó (GPU) > sessão (alocação) > bloco (réplica completa dos 18 tratamentos, atômico) > ensaio. Cada bloco cabe numa sessão (`design.blocks: atomic`, DEC-065), e uma sessão contém vários blocos. A unidade dos contrastes entre estratégias é o bloco dentro da sessão. A variação entre sessões entra pelo modelo com interação sessão × célula (**[DECIDIDO] D3:** [emenda da DEC-073](../../docs/09-emenda-blocos-atomicos.md), aprovada em 25/11/2026).
- **Inferência entre nós:** um nó por família (tupi e grace), então diferenças entre GPUs são estudo de caso, sem replicação de nós.
- **Desenho:** CSV gerado por `design/generate.R` (semente 20261201, sementes pareadas por bloco), reproduzido pelo `nix flake check`.
- **Réplicas:** a Etapa 1 declara 20 execuções independentes por configuração; a DEC-037 reduziu para 15; o rascunho tem 15 blocos. **[DECIDIDO o procedimento; números pendentes do piloto R5] D4.** O piloto estima σ²(sessão × célula) e σ²(resíduo) com ao menos três sessões, e a tabela `regra_sessoes` da análise dá o par (sessões J, blocos por sessão K) que leva a meia-largura do IC de 95% a 0,5%. `reprohpc experiment plan --estimate --from-run PILOTO` converte esse par em horas de GPU. O pré-registro fixa J e K, a semente e a justificativa da diferença em relação às 20 execuções da Etapa 1.

## 5. Fatores e cargas (P1.8)

| Classe | Itens | Fonte |
|---|---|---|
| Fatores primários | `precision`: fp64, fp32, fp16 (só HotSpot3D), bf16, fp8e4m3s; `workload_id`, duas cargas por aplicação | `experiment.json` (níveis provisórios) |
| Bloqueio | bloco (réplica), sessão, nó | desenho |
| Constantes | `--protocol=full`, região medida de 2 s, até 3 tentativas nativas, 4 CPUs, uma GPU exclusiva, imagem e intérprete fixados (`sites/targets/`), trava de clock calibrada uma vez por experimento | `experiment.json`, DEC-072 |
| Covariáveis observadas | temperatura inicial, trava da sessão (`gpu_lock_mhz`), amostras a ≥98% do limite de potência, eventos de clock | tabelas do ReproHPC e `runs_all` |
| Resultados declarados | `domain_unsupported`, `resource_unavailable` (desfechos tipados, não falhas) | `experiment.json`, DEC-041 |

Cargas (**[DECIDIDO] D5:** confirmadas):

| Carga | Catálogo | Malha | Passos | Entrada | Papel previsto |
|---|---|---|---|---|---|
| `hs3d-512x512x8-s5000` | `applications/hotspot3d/workloads/workloads_chip.csv` | 512 × 512 × 8 (2,1 M células) | 5000 | sintética, semente 1 | formato Rodinia (DEC-041) |
| `hs3d-1024x1024x8-s5000` | idem | 1024 × 1024 × 8 (8,4 M células) | 5000 | sintética, semente 1 | carga maior do mesmo formato |
| `fl-tti-c184-a16-t0.5` | `applications/fletcher/workloads/workloads_cubic.csv` | 184³ mais bordas | 500 | modelo TTI | malha cúbica (DEC-028) |
| `fl-tti-c376-a16-t0.5` | idem | 376³ mais bordas | 500 | modelo TTI | malha cúbica maior |

**Volume de dados ativo por carga e precisão** (calculado a partir das alocações do código e dos tipos do catálogo canônico; a medição de bytes por Nsight, E6 do `docs/11`, confirma depois). A L2 tem 72 MiB na RTX 4090 e 96 MiB na L40S.

| Carga | FP64 | FP32 | FP16 / BF16 | FP8 (E4M3) | Regime |
|---|---|---|---|---|---|
| `hs3d-512x512x8` (3 vetores × 2,1 M células) | 48 MiB | 24 MiB | 12 MiB | 6 MiB | tudo na L2 nas duas GPUs |
| `hs3d-1024x1024x8` (3 × 8,4 M) | 192 MiB | 96 MiB | 48 MiB | 24 MiB | FP64 e FP32 na DRAM; FP16, BF16 e FP8 na L2 |
| `fl-tti-c184` (224³ com bordas; 10 coeficientes + p e q em 2 campos) | 1200 MiB | 600 MiB | 300 MiB | 472 MiB | DRAM em todas |
| `fl-tti-c376` (416³) | 7690 MiB | 3845 MiB | 1922 MiB | 3021 MiB | DRAM em todas |

No HotSpot3D, o armazenamento compacto tira a carga grande da DRAM, e o par de cargas dá o contraste da P9-H3. No Fletcher, as duas cargas ficam na DRAM em todas as precisões, então o par mede escala dentro do regime de memória. Uma malha do Fletcher que coubesse na L2, até cerca de 86³ com bordas em FP64, seria dominada pelas bordas absorventes; por isso a P9-H3 fica restrita ao HotSpot3D. No FP8 do Fletcher, os coeficientes continuam em FP32 (`e4m3-state`). Os catálogos guardam a definição das cargas, e o ReproHPC grava o SHA-256 de cada catálogo consultado.

## 6. Validade, tentativas e atípicos

- **Validade:** regra única do executor (`docs/09` §3; motivos `status`, `contaminated`, `concurrency_unknown`, `no_samples`, `sm_clock`, `mem_clock`, `power_limit`, `region_short`), com o motivo de cada valor ausente nas tabelas (`reason`).
- **Tentativas:** primeira tentativa válida na análise primária; todas as válidas como sensibilidade (`docs/09` §4). As tentativas nativas de cada linha aparecem em `selecao_linhas_desenho`.
- **[DECIDIDO] D6. Atípicos:** a regra da análise é a do `plan.json`: |log T − mediana da célula| > 3,5 MAD e desvio relativo ≥ 1%. Ela marca e não exclui (`flag_outliers`). Os limites de Tukey (`Q1 − 1,5·IQR`/`Q3 + 1,5·IQR`, Etapa 1 e `docs/05`) são reportados como descritivos. A sensibilidade sem os atípicos marcados é a `primaria_sem_atipicos` de `sensibilidade_razoes`.
- **Exclusões:** nenhuma exclusão de linha além da regra de validade; toda linha do plano aparece em `reconciliation.csv`.

## 7. Controles (P1.5)

| Controle | Exigido ou observado | Observação |
|---|---|---|
| Trava de clock da GPU (graphics e memória) | exigido, uma por experimento (`calibration_scope: experiment`) | Sem trava verificável, a sessão não mede |
| Exclusividade da GPU, temperatura máxima | exigidos | Violação invalida a linha |
| Afinidade e NUMA da CPU, boost | exigidos (perfil `pcad`) | Lidos sob carga |
| Frequência efetiva da CPU | observada | **[DECIDIDO] D7:** observada e registrada, sem invalidar linhas, e declarada como limitação. A métrica primária é tempo de kernel na GPU, e uma tolerância invalidaria linhas por variação do host sem ganho na resposta. Reavaliar com os dados da validação de campo |
| Grace (aarch64) | só `numa_balancing` é mutável (`pcad-grace`) | Cobertura a confirmar na validação de campo |

## 8. Ameaças à validade

- Trava de clock residual de outro usuário, que o `nvidia-smi` não expõe (DEC-072); limitação declarada.
- O isolamento do controlador separa só tempo de CPU: LLC e banda de memória do soquete continuam compartilhadas.
- Dois amostradores de GPU simultâneos (o do framework a 0,5 s e o NVML nativo); o efeito do primeiro é equivalente dentro de ±1% (DEC-063), e o do segundo não foi medido (P1.4).
- Pausas de checkpoint esfriam a GPU antes do ensaio seguinte; a análise usa `report.checkpoints`.
- **[DECIDIDO] D8 = (b), que já é o comportamento do código.** O despacho define `accuracy = (bloco 1) ou SR` ao materializar o desenho nativo (`dispatch.materialize_design`, coberto por `test_materialization_preserves_cli_order_and_seeds`). Só as 18 linhas do bloco 1 medem acurácia, porque nenhuma das estratégias é SR. A afirmação anterior deste rascunho, de que todas as 270 linhas calculavam a referência, estava errada (DEC-075). Como cada linha tem diretório de saída próprio, cada linha do bloco 1 executa a referência FP64 da sua carga, sem medi-la, antes da região medida. Isso pré-aquece só o bloco 1, igualmente entre os tratamentos da mesma carga. **Sensibilidade:** as razões de Q1 sem o bloco 1.
- Um nó por família: diferenças entre GPUs são estudo de caso.
- Cargas sintéticas do HotSpot3D e modelo TTI do Fletcher limitam a generalização a outras entradas.

## 9. Análise e critérios de conclusão

[Plano de análise](../../docs/09-plano-de-analise.md) com a [emenda de blocos atômicos](../../docs/09-emenda-blocos-atomicos.md), aprovada (DEC-073). Os critérios de conclusão do `docs/09` §10 valem. Tabelas e figuras saem por código, a partir dos brutos com recibo.

## 10. Da Etapa 1 ao desenho atual

| Item | Etapa 1 (vigente) | Agora | Motivo |
|---|---|---|---|
| GPUs | L40S, RTX 4090, H200 (condicional) | L40S (grace), RTX 4090 (tupi) | H200 só no Grid'5000, não validado |
| Estratégias | FP64, FP32, BF16, FP16, FP8, FP4 condicional | fp64, fp32, fp16, bf16, fp8e4m3s | FP4 só como armazenamento em software (DEC-005, DEC-028) |
| Repetições | 20 execuções independentes | 15 blocos (DEC-037), a dimensionar pelo piloto | D4 |
| Outliers | Tukey (IQR) | 3,5 MAD para marcar; Tukey descritivo | D6 |
| IC | 95% com t de Student | 95% do modelo misto; 90% para equivalência | `docs/09` §5 |

## 11. Antes de registrar

1. ~~Decidir D1 a D8~~ (feito em 25/11/2026, DEC-075).
2. Rodar o [piloto R5](../../experiments/precision-replication-pilot/README.md) depois da validação de campo (P0.2), com autorização específica, e fixar J, K e a semente.
3. Commit; `reprohpc experiment design experiments/precision-tradeoff` com status 0; `protocol.status: "registered"` e `protocol.preregistration` apontando para este arquivo; tag na revisão.
