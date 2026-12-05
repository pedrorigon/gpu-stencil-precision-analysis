# Prontidão do X6 (critérios G1–G7)

Pela DEC-080, um experimento científico só começa quando atende aos critérios G1–G7 do [plano](../../docs/11-plano-execucao-pesquisa.md). Este registro reúne a evidência de cada critério para o X6 e a sua análise secundária com trava fixa, antes do registro do protocolo. Checagem de 05/12/2026, na definição emendada (`65301a9`).

| Critério | Estado | Evidência |
|---|---|---|
| G1. Implementação | atendido | Contrato numérico e domínio de validade na DEC-046 e no V07. O preparo de toda execução `--protocol=full` compila os binários e roda os 31 testes CUDA na GPU alocada antes de medir, e uma falha impede a medição (`applications/integration/dispatch.py`). No R5, os 31 testes passaram nas duas GPUs-alvo: RTX 4090 (`843293`, 685 s) e L40S (`842994`, 392 s). O código de `applications/` não mudou entre as revisões do R5 (`9d8438f` no `tupi2`, `b733915` no `grace2`) e a revisão emendada. O ReproHPC mudou só na janela da DEC-087 (`dfdc23a`), já usada pelo R5 do `tupi2`. O X6 repete os testes na revisão registrada, no preparo da primeira alocação de cada nó. As formas ajustadas produziram estado final idêntico bit a bit às originais no V11b. |
| G2. Competitividade | em avaliação | Baselines ajustados por GPU com orçamento fixo (V11b, DEC-083). A fração do teto medido ainda não foi avaliada; plano abaixo. |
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
