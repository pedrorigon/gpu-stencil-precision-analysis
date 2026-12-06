# Prontidão do X6 (critérios G1–G7)

Pela DEC-080, um experimento científico só começa quando atende aos critérios G1–G7 do [plano](../../docs/11-plano-execucao-pesquisa.md). Este registro reúne a evidência de cada critério para o X6 e a sua análise secundária com trava fixa, antes do registro do protocolo. Checagem de 05/12/2026, na definição emendada (`65301a9`); G2 fechado pela DEC-092.

| Critério | Estado | Evidência |
|---|---|---|
| G1. Implementação | atendido | Contrato numérico e domínio de validade na DEC-046 e no V07. O preparo de toda execução `--protocol=full` compila os binários e roda os 31 testes CUDA na GPU alocada antes de medir, e uma falha impede a medição (`applications/integration/dispatch.py`). No R5, os 31 testes passaram nas duas GPUs-alvo: RTX 4090 (`843293`, 685 s) e L40S (`842994`, 392 s). O código de `applications/` não mudou entre as revisões do R5 (`9d8438f` no `tupi2`, `b733915` no `grace2`) e a revisão emendada. O ReproHPC mudou só na janela da DEC-087 (`dfdc23a`), já usada pelo R5 do `tupi2`. O X6 repete os testes na revisão registrada, no preparo da primeira alocação de cada nó. As formas ajustadas produziram estado final idêntico bit a bit às originais no V11b. |
| G2. Competitividade | atendido pelo mecanismo (DEC-092) | Baselines ajustados por GPU com orçamento fixo (V11b, DEC-083). Os baselines FP32 e FP64 atingem o critério; das estratégias reduzidas, só o E4M3 do HotSpot3D em 1024² se aproxima da saturação. Resultado abaixo e em `validations/results/g2-competitiveness/`. |
| G3. Ambiente | atendido | O R5 rodou as 18 células completas nos dois nós sob o orçamento, com o mesmo código de aplicação, e verificou a trava pareada sob carga em cada uma das três alocações (`843293`–`843295` e `842994`–`842996`). Na revisão registrada, cada alocação do X6 calibra ou reverifica o teto sob carga antes de medir e não mede se ele não se mantiver. |
| G4. Referências | atendido | V05 (oráculo analítico), V06 e V06b (κ com modelo de dois termos, DEC-082), referências FP64 por hash e tolerâncias congeladas na DEC-046. |
| G5. Desenho | atendido no X6 | Pré-registro completo com as emendas DEC-081 a DEC-091. Réplicas dimensionadas pelo R5 (DEC-089). Pipeline em R e figuras verificados com dados artificiais (201 testes). O contraste entre regimes da secundária ainda não tem código; a coleta dela espera por ele. |
| G6. Custódia | atendido antes da coleta | Fetch e atestação em duas cópias verificados no R5 (recibos `5df9bf37…`, `1155ef9b…` e `98850060…`). O pacote científico (`experiments/_tools/archive_raw.py`) só aceita execuções registradas; está coberto por `tests/runner/test_raw_archive.py` e é aplicado à primeira execução do X6 que fechar. |
| G7. Aprovação | atendido | Custo e registro aprovados pelo responsável em 05/12/2026 (DEC-089 a DEC-091). |

## Plano do G2

O critério pede pelo menos 70% do teto medido do recurso limitante, ou uma lacuna explicada por mecanismo demonstrado.

**Primeira passada (dados do R5, sem medição nova).** A banda efetiva mínima de cada célula é o tráfego mínimo por atualização (`mem_min_bytes_per_update`) vezes as atualizações, dividido pelo tempo de kernel por simulação. Comparada com o pico teórico de DRAM no clock de memória travado (984 GB/s no `tupi2`, 864 GB/s no `grace2`):

- HotSpot3D: as cargas na DRAM ficam entre 77% e 109% do pico. As residentes em L2 passam de 100% do pico de DRAM e precisam do teto de L2.
- Fletcher FP32: 70% e 78% no `tupi2`, 60% e 66% no `grace2`.
- Fletcher BF16 e E4M3: de 42% a 60%.
- Fletcher FP64: de 12% a 17%, provavelmente limitado pelo FP64, que nessas GPUs roda a 1/64 da taxa de FP32.

**Medição.** Um microbenchmark compilado no nó, dentro da imagem fixada, mede os tetos de cada GPU no regime do X6: banda de DRAM, banda de L2, e vazão de FMA em FP32 e FP64. O regime é o teto de 2.790/10.251 MHz a 450 W no `tupi2` e de 2.490/9.001 MHz a 350 W no `grace2`. Um perfil Nsight do Fletcher no `tupi2` mede o tráfego real e o uso dos pipelines, para explicar as células abaixo de 70%. O L40S tem a mesma arquitetura SM89, e os tetos dele são medidos no próprio nó.

**Decisão.** Uma célula atende ao G2 com pelo menos 70% do teto do recurso limitante ou com o mecanismo demonstrado pelos contadores. Uma célula que não atende volta ao responsável antes do registro.

**Resultado (05/12/2026).** Tetos medidos sob a trava do X6: na RTX 4090 (`tupi4`, a 2.655 MHz), DRAM de 917 GB/s,
L2 de 5.384 GB/s, FMA de 78,7 TFLOP/s em FP32 e 1,13 TFLOP/s em FP64; no L40S (`grace1`), 651 GB/s, 6.345 GB/s,
79,8 TFLOP/s e 1,18 TFLOP/s. Pelo perfil Nsight na RTX 4090:

| Células | Recurso limitante | Situação |
|---|---|---|
| Fletcher FP32 | DRAM a 76–85% do teto medido | atende |
| Fletcher FP64 | pipeline FP64 ocupado em 83–84% (FP64 a 1/64 da taxa de FP32) | atende pelo mecanismo |
| HotSpot3D FP32 e FP64 | DRAM a 98–100% (1024²); L2 a 72% (512² FP32); pipeline FP64 a 83% (512² FP64) | atende |
| HotSpot3D E4M3 1024² | emissão em 73%, L2 em 74% do pico | atende pelo mecanismo |
| Fletcher BF16 | DRAM a 51–56%; LSU e L1 a 66–70% | limítrofe |
| Fletcher E4M3 | DRAM a 61–66%; LSU, L1 e SM a 54–62% | abaixo, sem unidade saturada |
| HotSpot3D BF16 e FP16; E4M3 512² | L2 a 43–45% do teto medido; emissão a 57–66% | abaixo, sem unidade saturada |

Mecanismo das estratégias reduzidas: o armazenamento compacto corta o tráfego, e as conversões de formato aumentam as
instruções por atualização. No HotSpot3D, FP32 executa 45,2 instruções por atualização, BF16 56,6, FP16 57,6 e E4M3
64,5, e o uso dos slots de emissão passa de 9–39% para 57–73%. Os kernels deixam de ser limitados por banda e passam a
ser limitados por emissão e latência, com ocupação de 63% a 85%. No L40S não há perfil, porque não existe imagem de perfil para ARM64.
Pela banda mínima, os padrões repetem os da RTX 4090: Fletcher FP32 em 79–88% do teto de DRAM, BF16 em 56–61%, E4M3 em
67–71% e FP64 em 15–22%.

**Decisão (DEC-092).** O G2 está atendido: os baselines atingem o teto medido ou saturam o pipeline FP64, e a lacuna das estratégias reduzidas tem mecanismo demonstrado pelos contadores. O artigo declara que os ganhos dessas estratégias são os destas implementações nos códigos originais (DEC-003).

**Confirmação no mesmo nó (05/12/2026).** Os tetos do `grace2` (`843410`) ficaram a até 0,5% dos do `grace1` em DRAM, L2 e FP64; a FMA FP32 ficou 5,8% abaixo, numa medida de rajada. Os do `tupi2` (`843409`, 06/12, logo antes do X6 nesse nó) sustentaram os 2.790 MHz pedidos, contra 2.655 MHz no `tupi4`: DRAM a até 0,2% e L2 e FMA na razão dos clocks observados, a até 0,5% por MHz. Com eles, nenhuma célula do R5 no `tupi2` muda de lado no critério de 70% ([detalhes](../../validations/results/g2-competitiveness/README.md)).
