# Fase A — conclusões próprias (antes de ler interpretações dos autores)

Registrado antes de abrir: Interpretação do index.qmd, docs/13, "Estado e pendências" de docs/06, coluna Evidência de docs/11.

## Fidelidade ao pré-registro
- Pré-registro (5036f8a6) e analysis-plan.json (c239ef1e) idênticos entre o registro (d0c9f2c) e a análise (10791bd). R/ e consolidate.py inalterados; só entrou código da secundária (regime_contrast.R, finalize.py). Commit 10791bd às 22:59Z de 05/12, antes da 1ª sessão (07:05Z de 06/12).
- Modelo implementado = o registrado (pdBlocked sessão + interação pdIdent + bloco aninhado, REML, gl da interação 42/54). Razões e EP reproduzidos a 1e-10.
- Regras: SESOI 5%, "mais rápida" com IC95 < 0,95, TOST 90%, BH só exploratórios — implementadas como registradas.
- Desvios: (1) pré-registro §8 diz "a análise usa report.checkpoints": nenhum código usa checkpoints; (2) κ (DEC-050) prometido descritivo na D2: ausente da edição; (3) critérios de conclusão "estabilidade" e "reprodutibilidade" não avaliados; (4) sensibilidade com forma de bloco original (DEC-083) ausente; (5) Fletcher sem FP16, apesar da §10 listar FP16 como estratégia do desenho atual; (6) "níveis provisórios" no §5 de um pré-registro registrado.
- grace2/fletcher: aviso de convergência nlminb (singular convergence) — inócuo: optim dá mesma logLik e EP (dif. 3e-5 relativos).

## Desenho
- 7 alocações consecutivas (~4 h, mesmo dia, mesma GPU) por nó; inferência só para essa janela e esse chip. Mesma ordem aleatória nos dois nós. Bloco 1 = 1º bloco da cadeia + referência FP64 antes de cada região: no tupi2 o bloco 1 começa MAIS FRIO (35-40 °C vs 41) e as células limitadas por potência rodam ~0,3% mais rápido (z −2 a −3). Sensibilidade sem bloco 1: máx 0,19%.
- Transporte entre ensaios: temperatura inicial ~ potência do ensaio anterior (rho 0,38-0,57); resíduo ~ temperatura inicial (rho 0,54-0,62 no Fletcher; até 0,84 por célula; 0,04-0,07%/°C). Aleatorização torna ruído, não viés (exceto viés ínfimo de "não seguir a si mesma").
- Piloto: σ(sessão×célula) estimado na fronteira zero em 3 de 4 grupos com 3 sessões; dimensionamento acertou o agrupado (0,32 previsto vs 0,38% realizado) mas não informou a componente crítica.
- Escolha de estratégias: todos os resultados de fidelidade já eram conhecidos e idênticos bit a bit na V07 (28/11): Fletcher bf16-difference 0,3039, E4M3 10,71; HotSpot3D FP32 0,02625, BF16 94,25, E4M3 96,21. V07 mostrou estratégias reduzidas do Fletcher que ATENDEM a DEC-046 (fp16-state 0,028; fp16-tensor 0,032; fp16-dt2-difference 0,035), não incluídas no X6.

## Estatística
- Heterocedasticidade forte: DP de log T por célula varia 15-66× dentro do mesmo ajuste; varIdent melhora logLik (LR 100-195, p<1e-18). Modelo dá o mesmo EP a todos os contrastes.
- Análise por contraste (média por sessão, t com 6 gl): 21/56 IC mais largos que o modelo; 4 acima da meta 0,5% (grace2 HS 1024 BF16/FP16 vs FP32/FP64; até 0,84% vs 0,38%). Critério "precisão: atendido" depende da variância comum. Classificações Q1 não mudam.
- H3: robusta estatisticamente (todos os sup ≪ 1 em qualquer modelo).
- Bootstrap com 7 conglomerados (subcobertura conhecida); H4 bootstrap por bloco (inconsistente com sessão como unidade).
- Exploratórios: 112/112 descobertas, BH irrelevante.

## Medição
- Orçamento de potência: 348/504 linhas com SW power cap. grace2 HS FP32 1024 a 964-977 MHz (39% do teto 2490); BF16 1632-1673; FP16 1826-1874; FP64 no teto. Razões contra FP64 comparam clock pleno vs limitado. Para células no cap, tempo ≈ eficiência energética (energia ≈ 350 W × tempo).
- Transiente: no grace2, 1ª repetição ~7% mais rápida e faixa intra-região 8-12% nas células limitadas; mediana reflete o regime da janela de 30 s (DEC-085 testou 30 vs 60 s no piloto).
- Bug: energia_elegibilidade.discordancia_max_abs = 0 em todas as células por sombreamento no summarise (qc.R:250-254); valor real 0,13-1,02% (máx 1,02%). Elegibilidade correta.
- time_total_s exclui context_init (~0,17 s) e model_build (Fletcher: BF16 5,36 s vs FP32 3,53 s em c376 no tupi2). Estimativa ponta a ponta de uma simulação: Fletcher BF16/FP32 = 1,13-1,14 no tupi2 (mais LENTO), 0,94-0,95 no grace2; HS 512 ≈ 0,98-1,02 no tupi2.
- HS 512: ~6-8 µs por passo, sobrecarga de lançamento e onda única; eficiência por ciclo dos kernels reduzidos 1,36× (tupi2) e 1,8× (grace2) pior em 512 do que em 1024.

## Fidelidade numérica
- Determinístico, idêntico entre as 2 GPUs e os 14 blocos; FP64 = referência (erro 0 por construção, H2b do FP64 é tautológica).
- Nenhuma estratégia reduzida atende a DEC-046; HS FP32 também falha (0,026-0,096 K vs 0,001 K). Só FP64 (trivial) e Fletcher FP32 passam. HS BF16/FP16 = cálculo e acumulação também em 16 bits (estagnação); erro máx 88-1000 K, L2 rel 13-74%. Fletcher E4M3 sem escala com amplitudes ~0,01 na faixa subnormal (L2 rel 300-530%).
- Conclusões de adequação dependem do critério: HS 0,001 K absoluto com temperaturas até ~1300 K reprova até FP32 (FP32 centrado passa, DEC-094).
- Pareto inclui estratégias com erro de 600-1000 K; pertinência decidida por diferenças de custo de 0,3% (dentro do IC).

## Implementação
- Contratos registrados conferem com o catálogo (armazenamento/cálculo/acumulação).
- HS: FP32/FP64 usam hotspot_opt1_kernel (int32); reduzidos usam hotspot_mixed_kernel (int64) — confundimento kernel×precisão (V09 sugere ≤2% em 512 no 4090, não verificado na L40S nem com cálculo em 16 bits). fp32mixed existia e não foi incluído.
- Fletcher BF16 = formulação de diferenças (kernel_propagate_difference) — confunde precisão com formulação.
- Formas de bloco ajustadas: Fletcher E4M3 −4,9% no tupi2 (FP32 sem mudança). Sem ajuste, E4M3/FP32 c376 ≈ 0,98 (equivalente). Contraste "uma dimensão" (armazenamento FP32→E4M3) muda também a forma de bloco.

## Hipóteses
- Q1: sustentada estatisticamente para todas as razões; dois "mais rápida" (Fletcher E4M3 c376 tupi2 0,935; HS E4M3 512 grace2 0,933) a 1,3-1,6 p.p. do limiar e sensíveis a fatores sistemáticos (forma de bloco, cap).
- H2b: resultado conhecido antes do registro (V07) e determinístico — não é teste; "critério atendido" só FP64 (tautológico) e Fletcher FP32.
- H3: critério atendido 12/12, mas a premissa de regime é falsa no grace2 vs FP32 (FP32 1024 move ≥2550 GB/s mínimos, 4× o teto de DRAM medido: está na L2) e a interação ali vem sobretudo da ineficiência dos reduzidos em 512 e do cap do FP32 (971 MHz). Mecanismo "sai da L2" só plausível no tupi2. Duas cargas confundem L2 com tamanho/sobrecarga.
- H4: descritiva; τ=1 em 3 cargas, 0,6 em HS 512; confunde GPU, host, limite de potência, forma de bloco.
