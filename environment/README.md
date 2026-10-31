# Ambiente experimental, build e reprodução

> O inventário **oficial** de cada campanha é o coletado automaticamente em
> `data/raw/<campanha>/environment/` (`collect_env.sh`). As tabelas abaixo resumem o que foi observado na
> preparação (30–31/10/2026) e servem de orientação, não de evidência de uma execução específica.

## 1. Máquina local (desenvolvimento e validação)
| Item | Observado |
|---|---|
| SO / kernel | Ubuntu 22.04.5 LTS, Linux 6.8.0-138-generic, x86_64 |
| CPU | AMD Ryzen 5 5600X, 6 núcleos/12 threads, até 4,65 GHz, L3 32 MiB, 1 nó NUMA; governor `schedutil` (acpi-cpufreq), boost ligado |
| RAM | 31 GiB (≈24 GiB em uso e swap de 2 GiB cheio na inspeção: **pressão de memória**) |
| GPU | NVIDIA GeForce RTX 3070, 8 GiB, CC 8.6, driver 595.99.02, limite 220 W, clocks máx. SM 2100 / mem 7001 MHz, persistence mode desligado |
| Uso compartilhado | a GPU **também controla dois monitores** (75 Hz e 240 Hz; Xorg, gnome-shell, navegador, VS Code) e é usada por outras sessões do usuário (testes do Fletcher). Interferência gráfica medida: 9–17% do tempo de kernels em picos isolados (docs/06, DEC-012) |
| CUDA | toolkits 12.6.85 (padrão, `/usr/local/cuda`) e 12.1.105; `nvcc` fora do PATH; compute-sanitizer, Nsight Systems/Compute no toolkit |
| Compiladores e build | GCC 11.4.0, Clang 14.0.0, CMake 3.22.1, Make 4.3, Ninja 1.10.1 |
| Python | 3.9.19 (numpy 1.24, pandas 2.2, scipy 1.13, pytest 8.3); os scripts do projeto usam só a biblioteca padrão |
| R | 4.1.2; tidyverse 1.3.1 (dplyr 1.0.8, tidyr 1.2.0, readr 2.1.2, ggplot2 3.4.2), rmarkdown 2.6 (reinstalado do CRAN em 31/10: a cópia anterior tinha links simbólicos quebrados, DIFF-09), knitr 1.52, jsonlite, digest, scales 1.2.1; pandoc 2.9.2.1; fontes TeX Gyre e Latin Modern via fontconfig |
| Nix | 2.35.2 com flakes; ambiente do projeto em `flake.nix` (§4.1; docs/06, DEC-018) |
| Disco | partição raiz de 468 GB, com espaço livre variável (2–8 GB em 30/10, 76 GB em 31/10): estados grandes não são guardados por padrão |
| Locale | formatos numéricos pt_BR no shell (vírgula decimal): runner e testes fixam `LC_ALL=C` |

Controles **não** aplicados localmente (sem privilégios e por ser máquina de uso pessoal): clocks fixos da
GPU (application clocks são reportados como descontinuados pelo driver), governor `performance`, isolamento
de núcleos. Por isso a RTX 3070 é plataforma de **validação do método**, não de conclusões gerais.

## 2. PCAD / GPPD-HPC (descoberta não invasiva, 30/10/2026, nó de login)
| Item | Observado |
|---|---|
| Acesso | `ssh gppd-hpc` (Debian 12, kernel 6.1.0-45-amd64); compilação **bloqueada** no login (`gcc`/`nvcc` são wrappers que pedem `salloc`); sem `cmake`, `R`, `nvidia-smi`, `nix`, `module` no PATH do login |
| Escalonador | Slurm 23.02.6 (`select/cons_tres`, cgroups, prioridade multifatorial, sem preempção) |
| Partição `grace` | grace1–2: 1× **NVIDIA L40S** por nó, CPU **aarch64** (2×72 núcleos Grace), 471 GiB; nó exclusivo (`OverSubscribe=EXCLUSIVE`, `ExclusiveUser=YES`); tempo padrão 10 min, máximo 1 dia; acesso pelo grupo `grace` |
| Partição `tupi` | tupi1–6: 1× **RTX 4090** por nó, x86_64 (8–16 CPUs), 128–257 GiB; exclusivo; padrão 10 min, máximo 1 dia; acesso pelo grupo `all`; kernels diferem entre nós (6.1 e 6.12) |
| Outras GPUs | poti (RTX 4070), beagle/saude (GTX 1080 Ti), blaise (4× P100), draco (K20m), hype (K80), sirius (AMD RX 7900 XT) |
| QoS | normal (1 dia, 5 jobs), short (2 h), medium (12 h), large (2 dias, 2 jobs), long (7 dias, 1 job) |
| Armazenamento | `/home` btrfs compartilhado (73 TB); sem `/scratch` montado; comando `quota` ausente |
| Política | agradecer ao PCAD em publicações e enviar DOIs a gt-cluster-l@inf.ufrgs.br |
| **Não verificado** | toolkit CUDA, driver, `cmake` e `python3` nos nós de computação; acesso à internet dos nós. Verificar com `environment/pcad_discovery.sbatch` (somente leitura, sem carga de GPU) no nó que o usuário alocar |
| **Política de acesso** | nenhum nó alocado ainda; uso só depois de validar localmente o desenho. O PCAD pede que **não se rode Claude/modelos de IA no frontend**: o usuário aloca o nó e o acesso é por túnel SSH direto ao nó (`ssh -J gppd-hpc <nó>`), nunca abrindo sessão no frontend para, de lá, entrar no nó |

Consequências para o projeto: build por plataforma (`build/<arquitetura>-sm<cc>/`, pois `/home` é
compartilhado entre aarch64 e x86_64), compilação e testes **dentro do job** e `-ffp-contract=off` no código
de host (o GCC contrai FMA por padrão em aarch64).

## 3. Grid'5000
Não acessado nesta etapa. A H200 (`chicoree`) segue condicionada a acesso e reserva (docs/02 §4).

## 4. Reprodução (da raiz do repositório)
```bash
third_party/verify_sources.sh                  # confere as cópias intocadas (Rodinia e Fletcher; --fetch-missing baixa os dados 512x*)
BUILD=$(environment/build.sh | tail -n 1)      # detecta nvcc e a CC da GPU; compila também os dois Fletcher (src/ e intocado)
(cd "$BUILD" && ctest --output-on-failure)     # corretude, regressões (Rodinia, Fletcher Fp32), sanitizer, ferramentas
environment/hpc_controls.sh status             # estado de CPU/GPU (governor, boost, clocks, persistence, modo de computação)
python3 experiments/runner/interference_check.py --build-dir "$BUILD"   # picos e regime de clock, sem e com aquecimento
Rscript experiments/design/hotspot3d_pilot_v2.R                       # regenera o desenho (CSV idêntico para a mesma semente)
python3 experiments/runner/run_campaign.py --design experiments/design/hotspot3d_pilot_v2.csv --build-dir "$BUILD"
python3 experiments/runner/accuracy_evolution.py --build-dir "$BUILD" --workload-id hs3d-512x512x8-s20000 --checkpoint-every 500
python3 experiments/runner/accuracy_evolution.py --build-dir "$BUILD" --workload-id hs3d-1024x1024x32-s2000 --checkpoint-every 100
# Fase 2 (tabelas e figuras em results/<campanha>/, HTML fora do Git); accuracy aceita várias campanhas separadas por vírgula.
Rscript -e 'rmarkdown::render("analysis/hotspot3d_pilot.Rmd", output_dir = "results/<campanha>",
  params = list(campaign = "data/raw/<campanha>", accuracy = "data/raw/<acurácia-1>,data/raw/<acurácia-2>",
                interference = "data/raw/<diagnóstico>"))'
# no PCAD, no nó alocado pelo usuário, por túnel SSH direto (nada roda no frontend):
ssh -J gppd-hpc <nó> 'cd <repositório> && bash experiments/runner/slurm/campaign.sbatch experiments/design/hotspot3d_pilot_v2.csv'
```
Se `cmake` faltar num nó, instalar **no espaço do usuário** (ex.: `python3 -m pip install --user cmake`) ou via
Nix, nunca globalmente; registrar a versão usada. O primeiro piloto (`hotspot3d_pilot.R`, workloads de 100
passos, sem aquecimento por tempo) continua reproduzível com os mesmos comandos e o desenho antigo.

Figuras: `analysis/theme_article.R` (sem título, PDF com fontes embutidas e PNG de 300 dpi, nomes descritivos,
larguras de uma e duas colunas). A fonte padrão é TeX Gyre Heros; para casar com o documento LaTeX, use
`STENCIL_FIG_FONT="Latin Modern Roman"` (padrão do LaTeX) ou `"TeX Gyre Termes"` (Times) ao renderizar.

### 4.1 Ambiente fixado com Nix (DEC-018)
```bash
nix develop                      # CUDA 12.9, GCC 14.4, CMake 4.1, Python 3.13, R 4.5 + pacotes, pandoc, fontes
environment/build.sh             # dentro do shell: build em build/<arch>-sm<cc>-nix, separado do build do sistema
nix develop --command bash -c 'cd build/x86_64-sm86-nix && ctest --output-on-failure'   # ou um comando direto
```
As versões vêm de `flake.lock` (atualizar só com `nix flake update`, registrando em docs/06). O driver NVIDIA é o
do hospedeiro, localizado na entrada do shell. O Nix só enxerga arquivos rastreados pelo Git: arquivos novos
precisam de `git add` (ou `git add -N`) antes de `nix develop`.

### 4.2 Controles de hardware (DEC-021)
O runner sempre fixa a afinidade de CPU, carrega os módulos CUDA na criação do contexto, aquece a GPU antes da
região medida e registra o estado de CPU e GPU. Governor, boost, frequência fixa, estados ociosos, persistence
mode, clocks da GPU e modo exclusivo exigem root; na máquina local, aplicar antes da campanha e restaurar depois:
```bash
sudo environment/hpc_controls.sh apply --state /var/tmp/stencil-controls.state --gpu-exclusive --cstates-max 1
#   opcional: --gpu-clock-mhz M (clock sustentável sob o limite de potência; conferir com interference_check.py)
#   na plataforma usada: "controls": {"policy": "require", ...} para a campanha recusar começar sem os controles
sudo environment/hpc_controls.sh restore --state /var/tmp/stencil-controls.state
```
`--dry-run` mostra o que `apply`/`restore` fariam, sem privilégios. No PCAD, nada disso sem autorização da
administração: manter a política `record` e deixar o estado registrado em cada campanha.
