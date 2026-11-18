# Ambiente experimental, build e reprodução

## Current PCAD entry point

On `feat/reprohpc-implement`, use `nix develop .#controller` and
`reprohpc run experiments/stencil-precision` for new campaigns. The controller and worker come from
the same Nix pin. Use `.#node` for the CUDA toolchain and `.#container` for the OCI build.
The procedures below document the original acquisition protocol. Use their pinned revisions to
reproduce or administer those sessions. [ReproHPC setup and commands](../docs/reprohpc-integration.md)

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

### 1.1 Mac (segunda máquina de desenvolvimento, sem GPU; docs/06, DEC-043)
| Item | Observado (11/11/2026) |
|---|---|
| SO / hardware | macOS 26.5.1, Apple Silicon (arm64), sem GPU NVIDIA |
| Ferramentas | Git 2.50, OpenSSH 10.2, openrsync, `sha256sum`, bsdtar, Python 3.9.6 do sistema, CMake 4.3, Nix 2.35.6 (multiusuário, com flakes); sem CUDA e Podman; fora do shell Nix, bash 3.2 e utilitários do BSD |
| Uso | edição, Git, orquestração do PCAD por SSH, cópia de dados e testes de código e de scripts; nenhum experimento (decisão do usuário, DEC-043): compilação, CTest e medições ficam nos nós |
| Testes | dentro de `nix develop`, todos os de `tests/analysis` e `tests/runner` passam; fora do shell, `test_node_portability` e `test_shards` falham pelos utilitários do BSD. Os `--dry-run` dos executores rodam no Mac (DIFF-50) |
| Fase 2 | `nix develop` (§4.1): R 4.5.3 com os pacotes da análise, pandoc e fontes, as mesmas versões do Linux |

Para os comandos deste guia valerem iguais nas duas máquinas, o `~/.ssh/config` de cada uma tem o alias do frontend e o
salto para os nós (acesso aos nós só com um job do usuário neles):
```
Host gppd gppd-hpc gppd-hpc.inf.ufrgs.br
  HostName gppd-hpc.inf.ufrgs.br
  User <usuário do PCAD>
  IdentityFile <chave cadastrada no PCAD>
Host tupi? grace? poti?
  User <usuário do PCAD>
  ProxyJump gppd
  IdentityFile <chave cadastrada no PCAD>
```
Rotina de alternância: `git pull --ff-only` ao começar e commit e `push` ao terminar, em qualquer máquina; o clone do PCAD
só recebe `pull`, feito de um nó.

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
| **Controles para usuários** (página do cluster, "Comandos especiais e administrativos"; não verificados por execução) | CPU: `cpufreq-set`/`cpufreq-info` (governor e frequência) e `/sys/devices/system/cpu/cpufreq/boost`, restabelecidos no início de cada alocação; kernel: `sudo /sbin/sysctl kernel.numa_balancing=0\|1`; GPU NVIDIA, só dentro de um job: `gpu_control <mem> <gráfico> \| <gráfico> \| auto` e `gpu_powerlimit <W> [gpu] \| auto`, que ligam o persistence mode e são desfeitos pelo epilog. Pares de clock não aceitos são descartados em silêncio (`nvidia-smi --query-supported-clocks=memory,graphics --format=csv`) |
| **Contêineres** (página do cluster) | Podman sem root (`docker` é um alias), GPU por CDI (`--device nvidia.com/gpu=all`; `--gpus` não funciona); imagens em `/scratch/<usuário>/.containers/storage` de cada nó, sem limpeza automática (`podman image prune -a`). Apptainer/Singularity não citados na página |

Consequências para o projeto: build por plataforma (`build/<arquitetura>-sm<cc>/`, pois `/home` é
compartilhado entre aarch64 e x86_64), compilação e testes **dentro do job** e `-ffp-contract=off` no código
de host (o GCC contrai FMA por padrão em aarch64).

## 3. Grid'5000
Não acessado nesta etapa. A H200 (`chicoree`) segue condicionada a acesso e reserva (docs/02 §4).

## 4. Reprodução (da raiz do repositório)
```bash
third_party/verify_sources.sh                  # confere as cópias intocadas (Rodinia e Fletcher; --fetch-missing baixa os dados 512x*)
BUILD=$(environment/build.sh | tail -n 1)      # detecta nvcc e a CC da GPU; HotSpot3D, as 5 políticas do Fletcher e o intocado
(cd "$BUILD" && ctest --output-on-failure)     # 11 suítes: corretude, física do Fletcher, regressões, sanitizer, ferramentas
environment/hpc_controls.sh status             # estado de CPU/GPU (governor, boost, clocks, persistence, modo, NUMA)
python3 experiments/runner/interference_check.py --build-dir "$BUILD"   # picos e regime de clock, sem e com aquecimento
Rscript experiments/design/hotspot3d_pilot_v2.R                       # regenera o desenho (CSV idêntico para a mesma semente)
python3 experiments/runner/run_campaign.py --design experiments/design/hotspot3d_pilot_v2.csv --build-dir "$BUILD"
#   o runner aceita linhas de hotspot3d e fletcher e todas as estratégias (experiments/runner/common.py, PRECISIONS);
#   catálogos padrão: experiments/workloads/hotspot3d/ e experiments/workloads/fletcher/; "require_clean_git" recusa árvore suja (DEC-026)
python3 experiments/runner/error_limits.py --build-dir "$BUILD" --workload-id hs3d-512x512x8-s20000 \
        --workload-id fl-tti-244-a16-t0.5                              # FP64 com dt, dt/2 e dt/4 (DEC-024)
python3 experiments/runner/accuracy_evolution.py --build-dir "$BUILD" --workload-id hs3d-512x512x8-s20000 \
        --precisions fp32,fp16s,bf16a32,fp8e4m3s --checkpoint-every 500
python3 experiments/runner/kernel_profile.py --build-dir "$BUILD" --workload-id hs3d-1024x1024x32-s2000 \
        --workload-id fl-tti-244-a16-t0.5      # tráfego de DRAM (Nsight Compute); exige acesso aos contadores (DEC-027)
# Fase 2 (tabelas e figuras em results/<campanha>/, HTML fora do Git):
Rscript -e 'rmarkdown::render("analysis/precision_tradeoff.Rmd", output_dir = "results/<campanha>",
  params = list(campaign = "data/raw/<campanha>", limits = "data/raw/<limites>",
                profile = "data/raw/<perfil>"))'                       # speedup × erro, vazão, limites, memória e tráfego
Rscript -e 'rmarkdown::render("analysis/hotspot3d_pilot.Rmd", output_dir = "results/<campanha>",
  params = list(campaign = "data/raw/<campanha>", accuracy = "data/raw/<acurácia-1>,data/raw/<acurácia-2>",
                interference = "data/raw/<diagnóstico>"))'                              # piloto FP64 × FP32
# no PCAD, no nó alocado pelo usuário, por túnel SSH direto (nada roda no frontend):
ssh -J gppd-hpc <nó> 'cd <repositório> && STENCIL_CONTAINER=podman:gpu-stencil-env:<tag> \
  bash experiments/runner/slurm/campaign.sbatch <desenho.csv> experiments/platforms/pcad-tupi.json'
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
precisam de `git add` (ou `git add -N`) antes de `nix develop`. `nix develop .#node` é o mesmo shell sem R, pandoc
e fontes (nós de cálculo). No Mac (`aarch64-darwin`), `nix develop` abre o shell só de análise (DEC-043): o mesmo R com os
mesmos pacotes, pandoc, fontes, Python, os utilitários do GNU e o bash 5, sem CUDA; para macOS não há `.#node` nem
`.#container`.

**Imagem de contêiner (nós sem Nix, como o PCAD).** Gerada numa máquina com Nix e da mesma arquitetura do nó
(x86_64 para tupi e poti; a de aarch64, para grace, ainda não foi construída nem testada):
```bash
nix build .#container                           # script que gera a imagem OCI do shell .#node (gpu-stencil-env:nixpkgs-<rev>)
./result > gpu-stencil-env.tar                  # arquivo docker-archive (~1,5 GB); copiar para o nó
podman load -i gpu-stencil-env.tar              # no nó (Podman sem root; imagens em /scratch/<usuário>)
podman run --rm --device nvidia.com/gpu=all -v "$PWD:/work" -w /work gpu-stencil-env:<tag> \
  bash -c 'b=$(environment/build.sh | tail -n 1) && cd "$b" && ctest --output-on-failure'
# Apptainer/Singularity (testado localmente): --cleanenv evita que o ambiente do hospedeiro seja reavaliado
apptainer build gpu-stencil-env.sif docker-archive:gpu-stencil-env.tar
apptainer exec --cleanenv --nv gpu-stencil-env.sif stencil-env bash -c '...'
```
O ponto de entrada refaz o ambiente de `nix develop .#node` antes do comando; sem comando, abre um bash. Builds
feitos na imagem vão para `build/<arch>-sm<cc>-nix-oci` (os caminhos no contêiner diferem dos do hospedeiro) e
`STENCIL_IMAGE` identifica a imagem no registro de cada campanha. Com o Podman sem root, o usuário 0 do contêiner é
o próprio usuário: os arquivos gravados no repositório montado ficam com o dono certo.

### 4.2 Controles de hardware (DEC-021)
O runner sempre fixa a afinidade de CPU, carrega os módulos CUDA na criação do contexto, aquece a GPU antes da
região medida e registra o estado de CPU e GPU. Os mecanismos de estabilização **diferem** entre a máquina local e
o PCAD: localmente, com root, valem os do sistema (escrita em `/sys`, `nvidia-smi` como root, `systemctl`, cgroups,
afinidade de interrupções); no PCAD, sem root, só os da seção 6 da página do cluster (§4.4).

**Sessão isolada local (um comando, com sudo).** `environment/isolated_session.sh` aplica tudo, roda a campanha
como o usuário e restaura ao final, também em erro: CPU na frequência base sem boost, estados ociosos > 1 e SMT
desligados; CPUs de medição reservadas (os demais processos e as interrupções vão para as outras CPUs, com o
irqbalance parado); GPU em persistence mode e modo exclusivo, com trava de clock escolhida pela sonda
(`clock_probe.py`) e verificada sob carga; e, com `--stop-display`, o ambiente gráfico parado durante a sessão (a
maior fonte de interferência medida, DEC-012; só o gerenciador de vídeo, `systemctl stop display-manager.service`,
religado no fim). Como `--stop-display` encerra a sessão gráfica, a forma mais isolada
é rodar de um console de texto:
```bash
# Ctrl+Alt+F3, login com o seu usuário, e então:
cd <repositório> && sudo environment/isolated_session.sh --stop-display          # piloto (replicação 1)
cd <repositório> && sudo environment/isolated_session.sh --stop-display --full   # desenho inteiro
# volta ao ambiente gráfico sozinha no fim (Ctrl+Alt+F1 ou F2 para a tela de login)
environment/isolated_session.sh --dry-run          # plano e verificações, sem root e sem alterar nada
```
Sem `--stop-display`, roda de qualquer terminal (o vídeo continua competindo pela GPU). Exige árvore limpa e a GPU
sem outros processos de computação. Registro em `data/raw/session_<host>_<UTC>Z/`. Uma sessão por vez: uma segunda
é recusada (trava em `/run/lock`), assim como o começo com estado não restaurado de uma sessão anterior. Ao parar o
vídeo, a tela pode trocar de console: a sessão volta sozinha ao seu (`chvt`); **não rode o comando de novo**. Não
use o tty1: o gdm o ocupa ao voltar e o systemd encerraria esse login (DIFF-24).

Controles avulsos, se preferir aplicar e restaurar à mão:
```bash
sudo environment/hpc_controls.sh apply --state /var/tmp/stencil-controls.state --gpu-exclusive --cstates-max 1
#   opcional: --gpu-clock-mhz M (clock sustentável sob o limite de potência; conferir com interference_check.py)
#   na plataforma usada: "controls": {"policy": "require", ...} para a campanha recusar começar sem os controles
sudo environment/hpc_controls.sh restore --state /var/tmp/stencil-controls.state
```
`--dry-run` mostra o que `apply`/`restore` fariam, sem privilégios e sem gravar o arquivo de estado.
`isolated_session.sh` recusa rodar onde houver `gpu_control` (nó do PCAD).
`--gpu-power-limit-w W` limita a potência; `--numa-balancing 0` desliga o balanceamento de NUMA do kernel.

### 4.3 Contadores de desempenho da GPU (Nsight Compute; DEC-027)
`kernel_profile.py` mede o tráfego de DRAM dos kernels e precisa dos contadores de desempenho da GPU. Com
`RmProfilingAdminOnly: 1` em `/proc/driver/nvidia/params` (padrão do driver, e o caso da máquina local), só
administradores os leem: o ncu falha com `ERR_NVGPUCTRPERM` e a ferramenta registra a tentativa como
`counter_permission_denied`. Para habilitar numa máquina própria (decisão do administrador; exige recarregar o
módulo ou reiniciar): `options nvidia NVreg_RestrictProfilingToAdminUsers=0` num arquivo de `/etc/modprobe.d/`. No
PCAD, depende da administração. Sem os contadores, a análise usa só a banda efetiva pelo tráfego mínimo.

### 4.4 Controles no PCAD e escolha da trava de clock da GPU (DEC-021)
No PCAD, `hpc_controls.sh` usa o backend `pcad` (automático quando `gpu_control` existe): `cpufreq-set` para
governor e frequência, o arquivo de boost, `sudo /sbin/sysctl` para NUMA e, dentro do job, `gpu_control` e
`gpu_powerlimit`. `campaign.sbatch` aplica `controls.apply` da plataforma (`experiments/platforms/pcad-*.json`) no
nó, fora do contêiner, e restaura ao sair; o epilog do job também desfaz clocks e potência. Modo exclusivo e
estados ociosos exigem root e não existem nesse backend (o nó já é exclusivo do job).

Trava de clock, por GPU (o driver descarta em silêncio pares não aceitos, e a trava não pode ser lida de volta):
1. `environment/hpc_controls.sh clocks` lista os clocks gráficos aceitos para cada clock de memória.
2. Sem trava, `interference_check.py` no workload mais longo e na precisão mais pesada: anotar o clock SM mínimo
   na região medida e os motivos de limitação (`clock_event_reasons`; potência ou temperatura indicam que o boost
   não é sustentável).
3. Escolher o maior clock gráfico aceito que não passe desse mínimo; acrescentar `--gpu-clock-mhz M` a
   `controls.apply` e `"expect_sm_clock_mhz": M` à plataforma.
4. Repetir o diagnóstico com a trava: o clock SM deve ser M em toda a região (mínimo = máximo = M), sem motivos de
   potência ou temperatura, e a razão início/regime ≈ 1 (DEC-020). Só então usar a política `require`.
O runner confere o clock em cada execução (`sm_clock_as_expected` em `runs.csv`) e a análise sinaliza as
execuções que saírem da trava (verificação de integridade).

### 4.5 Roteiro de uma sessão no PCAD (tupi)
Preparação (DEC-039): a cópia do repositório no PCAD é um clone do GitHub, feito no próprio nó alocado, que alcança o GitHub
(nada roda no frontend; ele só repassa a conexão). O PCAD tem uma chave SSH própria, `~/.ssh/github_pcad`, cadastrada na
conta do dono do repositório e usada para `github.com` pelo `~/.ssh/config` do PCAD; o `/home` é o mesmo em todos os nós.
Os dados do Rodinia e a imagem ficam fora do Git:
```bash
ssh -l <usuário> -J gppd-hpc <nó> \
    'git clone git@github.com:pedrorigon/gpu-stencil-precision-analysis.git ~/gpu-stencil-precision-analysis'   # uma vez
rsync -a -e 'ssh -l <usuário> -J gppd-hpc' third_party/rodinia_3.1/data/hotspot3D/*_512x* \
      <nó>:gpu-stencil-precision-analysis/third_party/rodinia_3.1/data/hotspot3D/   # dados fora do Git
ssh -l <usuário> -J gppd-hpc <nó> 'cd ~/gpu-stencil-precision-analysis && third_party/verify_sources.sh'
$(nix build .#container --print-out-paths --no-link) | gzip > gpu-stencil-env-<tag>.tar.gz
sha256sum gpu-stencil-env-<tag>.tar.gz > gpu-stencil-env-<tag>.tar.gz.sha256
rsync -a -e 'ssh -l <usuário> -J gppd-hpc' gpu-stencil-env-<tag>.tar.gz* <nó>:gpu-stencil-images/
```
Até 09/11/2026, o código ia por um repositório bare no home do PCAD (`git push pcad <ramo>`); ele foi removido quando a
cópia passou a vir do GitHub.
Execução, com o nó alocado pelo usuário e acesso direto a ele (nada roda no frontend):
```bash
salloc -p tupi -w tupi3 --time=08:00:00          # no frontend, pelo usuário; manter o terminal aberto
ssh -J gppd-hpc tupi3                            # direto ao nó
cd ~/gpu-stencil-precision-analysis && git status --short && git log -1 --oneline   # árvore limpa
environment/hpc_controls.sh status && environment/hpc_controls.sh clocks
STENCIL_CONTAINER=podman:gpu-stencil-env:<tag> STENCIL_IMAGE_ARCHIVE=~/gpu-stencil-images/gpu-stencil-env-<tag>.tar.gz \
STENCIL_ERROR_LIMITS=1 bash experiments/runner/slurm/campaign.sbatch \
  experiments/design/precision_study.csv experiments/platforms/pcad-tupi.json --select replicate=1
```
A primeira sessão é de validação: imagem com Podman, controles reais, suíte de testes, diagnóstico (aquecimento e
interferência; base para escolher a trava de clock, §4.4), piloto com a replicação 1 (30 execuções) e limites de
erro. Depois, com a trava escolhida e a política `require`, a campanha principal é uma campanha nova, com o
desenho inteiro: a plataforma mudou, e o runner não mistura execuções com e sem trava (`--resume` exige as mesmas
entradas; serve para continuar uma sessão interrompida, com o mesmo `--campaign-id`). Em lote, o mesmo
comando vai por `sbatch -p tupi -w <nó> --time=... --export=ALL,STENCIL_CONTAINER=...,STENCIL_IMAGE_ARCHIVE=...`.
Os dados brutos ficam em `data/raw/` da cópia no PCAD; trazê-los de volta com `rsync` antes da análise.

**Experimento completo com um comando (DEC-031).** Da raiz do repositório no PCAD, com a imagem em `~/gpu-stencil-images/` e os
dados do Rodinia na cópia do repositório:
```bash
sbatch -p tupi -w tupi5 experiments/runner/slurm/factorial.sbatch            # o experimento inteiro
STENCIL_SET=smoke sbatch -p tupi -w tupi5 --time=01:00:00 experiments/runner/slurm/factorial.sbatch   # teste curto da automação
```
O conjunto completo é o desenho v2 (DEC-041): as 128 estratégias ativas de `experiments/strategies.json` (64 por
aplicação), as 8 cargas do HotSpot3D no formato de chip do Rodinia (512×512×8 e 1024×1024×{4, …, 256}, 5.000 passos) e as 8
cúbicas do Fletcher, **15 réplicas** e CUDA Graphs desligado. São 1.024 tratamentos por réplica, **15.360 execuções de
desempenho por nó**. Ele roda em `run_experiment.py`, escolhido pelo próprio desenho (DEC-039). Na mesma campanha, esse
executor faz só as referências FP64 e as medições aleatorizadas: cada medição repete a simulação até 2 s de região, e as
linhas de acurácia gravam o estado final (p e q no Fletcher) e, depois da região, amostras do campo para a evolução do erro.
Validação com diagnósticos, perfis e limites temporais viram investigação dirigida (`investigation.sbatch`); os controles
de passo de tempo e de passos fixos ficam fora (opções `--with-*` do executor). Os dados vão para
`results/raw/<commit7>-factorial-<conjunto>-<nó>-<UTC>/`.

O `smoke` roda as 128 estratégias em domínios de 24³, com duas réplicas (256 execuções), só para validar a automação. A
duração do conjunto completo ainda não foi medida. Os desenhos e dados das campanhas anteriores permanecem históricos.
A situação fica em `~/stencil-factorial-<conjunto>/<commit>/<nó>/STATUS.txt`, e os dados em texto, em
`~/stencil-factorial-<conjunto>/<commit>/<nó>/raw.tar`, um arquivo tar único com `raw.tar.sha256` ao lado (DEC-039), copiado
só no fim da execução (uma pasta por commit e por nó desde o DEC-033). Durante a execução, o andamento fica no nó: no `tmux` e no `runs.csv` do scratch. Se o job parar antes do fim, o mesmo
comando continua de onde parou, no mesmo nó e no mesmo commit. O script fica detalhado no próprio cabeçalho; outros nós, a versão
do código, as cópias e a execução dentro de um `salloc` estão em §4.6.

`environment/pcad_session.sh` faz essa sequência inteira no nó, com a trava de clock escolhida e verificada pela
sonda (como `isolated_session.sh` na máquina local) e os controles restaurados no fim. Rodar num `tmux` do nó, para
sobreviver à queda da conexão:
```bash
export SLURM_JOB_ID=<job> STENCIL_CONTAINER=podman:gpu-stencil-env:<tag>
export STENCIL_IMAGE_ARCHIVE=~/gpu-stencil-images/gpu-stencil-env-<tag>.tar.gz
environment/pcad_session.sh --platform experiments/platforms/pcad-tupi.json          # piloto (replicação 1)
environment/pcad_session.sh --platform experiments/platforms/pcad-tupi.json --full   # desenho inteiro
```

### 4.6 Outros nós (tupi1, grace) e execução dentro de um `salloc` (DEC-033)
O que depende do nó é resolvido para ele, e o que não serve nele para a execução antes de alterar qualquer coisa:
- **Plataforma pela partição:** `pcad-grace-factorial.json` na grace, `pcad-tupi-factorial.json` nas demais (`STENCIL_PLATFORM`
  escolhe outra). As condições de medição são as mesmas nas duas.
- **Valores por nó** (`site.*`, `common.py site`): um escalar vale em qualquer nó; um mapa é resolvido pelo nome do nó, pelo
  modelo da GPU, pela arquitetura e por `default`. A tupi5 continua com a trava de 2535 MHz e as CPUs de fundo 16-31, e
  `"auto"` põe as cópias longe das CPUs de medição.
- **Trava comum para hardware comum** (decisão do usuário):
  - **RTX 4090:** 2535 MHz em todos os nós. Aplicada direto onde já se sustentou (tupi5); verificada sob carga, antes de
    medir, nas outras placas (tupi1, 3, 6), e a sessão para se ela não se sustentar.
  - **Hardware diferente (a L40S da grace):** sem padronização; a sonda escolhe o maior clock aceito e estável sob a carga real
    e o verifica.
  - **Escolha manual:** `STENCIL_CLOCK_MHZ` fixa uma trava; 0 força a sonda.
- **Controles** (seção 6 da página do PCAD, a mesma em todos os nós):
  - `cpufreq-set`: governor `performance` e frequência fixa na base;
  - o arquivo de boost: boost desligado;
  - `sudo /sbin/sysctl`: NUMA balancing desligado na grace;
  - `gpu_control`: a trava.

  No ARM (driver CPPC), a base é a frequência nominal ACPI CPPC, e, sem arquivo de boost, a frequência máxima limitada à
  nominal é o boost desligado. Um controle que o nó não tem, nem equivalente, fica documentado e não é exigido; um que existe e
  não fica no valor pedido para a sessão.
- **Versão do código, sempre a mais recente** (decisão do usuário): cada execução usa o commit atual da cópia do repositório
  no PCAD. Antes de rodar, `git pull --ff-only` nela; só o que tem commit entra, porque a campanha exige árvore limpa.
  - **Pastas por commit e por nó:** cópia de trabalho `<scratch>/stencil-factorial-<conjunto>-<commit>` e cópias em
    `~/stencil-factorial-<conjunto>/<commit>/<nó>/` (`<commit>` = os 7 primeiros caracteres). Uma execução de outro commit
    fica intocada, inclusive o `smoke` de 09/11 na tupi5.
  - **Retomada:** só continua a execução do mesmo commit. Depois de um `git pull`, o comando começa uma execução nova;
    `STENCIL_COMMIT=<commit>` continua a anterior.
  - **Aviso:** a verificação prévia avisa se o remoto tiver uma versão mais nova que a cópia (faltou o `git pull`).
- **O nó é fator da análise:** o mesmo desenho roda inteiro em cada nó, e `hostname` e o commit vão em cada linha de
  `runs.csv`. Compare nós que rodaram o mesmo commit; a verificação prévia lista as execuções já registradas, por commit e nó.
- **Verificação prévia** (`experiments/runner/preflight.py`), só leitura: job, ferramentas, GPU, trava aceita pela placa,
  controles de CPU que a sessão exige, imagem da arquitetura do nó e GPU no contêiner, disco, pasta de cópias, CPUs de fundo,
  dados do desenho, commit, versão em relação ao remoto e tempo restante. `factorial.sbatch` a roda antes de criar a cópia de
  trabalho e para em qualquer bloqueio; o relatório fica em `<pasta de cópias>/preflight_<nó>_<job>.txt`. A sessão também
  confere os controles logo depois de aplicá-los, antes da acurácia, e a arquitetura da imagem antes de qualquer controle.
- **Parada pelo relógio do job** (`stop_at_deadline.sh`): 25 min antes do fim (`STENCIL_STOP_MARGIN_S`), com sbatch, srun ou
  execução à mão. O aviso USR1 só chega a jobs em lote.
- **Cópia para o `/home` só no fim** (`copy_raw.sh`). O `/home` é NFS servido pelo frontend, em HDDs; o scratch é o disco
  local do nó (§2.2 da página do PCAD).
  - **Durante a execução:** nada vai para o `/home`, para nenhuma E/S de rede ou de disco a mais disputar a máquina com as
    medições (decisão do usuário). Só o vigia do prazo roda em paralelo, nas CPUs de fundo.
  - **Um arquivo só (DEC-039):** no `/home`, cada arquivo criado custa uma gravação síncrona no disco do frontend. No smoke
    da tupi5, foram cerca de 33 ms por arquivo: 294 s para 8.165 arquivos. As cerca de 260 mil de uma campanha completa
    levariam horas, então os dados vão num tar único, montado no scratch.
  - **Vazão:** da tupi5 até o `/home`, cerca de 11 MB/s, medidos com 2 GB.
  - **Estados grandes ficam no nó (decisão do usuário):** os arquivos de `fields/` acima de 256 MiB
    (`STENCIL_COPY_MAX_FIELD_MIB`), como os estados finais completos da fase de passos fixos, não vão para o `/home`. Eles
    ficam listados com o SHA-256 em `LEFT_ON_NODE.sha256`, dentro do tar e ao lado dele; `sha256sum -c`, no `data/raw` do
    nó, confere os que ficaram. Traga-os quando nada estiver medindo.
  - **No fim normal:** a cópia só começa com pelo menos 15 min de job pela frente (`STENCIL_FINAL_COPY_MIN_S`). Ela segue
    estes passos:
    - monta o tar no scratch;
    - copia o arquivo para `raw.tar.new`;
    - espera a gravação de verdade (`sync`, que no `/home` vai até o disco do frontend, porque o export é `sync`);
    - confere o SHA-256 relido pelo cliente NFS, que pode vir do cache dele (quem garante o disco do frontend é o `sync`);
    - só então troca `raw.tar`, que fica com `raw.tar.sha256` ao lado.

    A cópia anterior continua intacta se a nova falhar. O resultado vai para `<pasta de cópias>/COPIA_FINAL.txt` ("completa",
    com o número de arquivos, o tamanho e o SHA-256, ou "INCOMPLETA", com o motivo). Falha no `sync` dos dados ou da marca
    retorna erro.
  - **Se o Slurm estiver encerrando o job (TERM):** nenhuma cópia começa. Um job que termina com E/S em andamento deixa
    processos presos; o Slurm do PCAD dá 30 s entre o TERM e o KILL (`KillWait`) e tira de serviço o nó cujo processo não
    morre em 60 s (`UnkillableStepTimeout`, "Kill task failed").
  - **Dados presos no nó:** se o job terminar sem a cópia, eles ficam só no scratch daquele nó. Numa próxima alocação dele,
    `STENCIL_COMMIT=<commit>` continua a campanha e copia no fim, e `STENCIL_COPY_ONLY=1 STENCIL_COMMIT=<commit>` só copia.
    O scratch é apagado após 30 dias sem acesso, ou quando o disco do nó fica com menos de 200 GB livres, então copie logo.

  Antes de usar os dados do `/home`, confira o `COPIA_FINAL.txt`; para extraí-los, `sha256sum -c raw.tar.sha256` e depois
  `tar -xf raw.tar -C data/raw`. Se você mesmo copiar algo grande no fim de um `salloc`, rode `sync` e espere terminar antes
  do `scancel`.

Logo que o nó sair, ainda sem alterar nada (de 1 a 2 min):
```bash
ssh -l <usuário> -J gppd-hpc <nó>                          # direto ao nó; nada roda no frontend
cd ~/gpu-stencil-precision-analysis && git pull --ff-only && git log -1 --oneline
export SLURM_JOB_ID=$(squeue --me -h -w "$(hostname -s)" -t R -o %i | head -1)
python3 experiments/runner/preflight.py --set full        # ou: STENCIL_DRY_RUN=1 bash experiments/runner/slurm/factorial.sbatch
```

**Dentro de um `salloc`.** As partições são exclusivas: um `sbatch` para um nó preso por `salloc` só começa quando o `salloc`
acabar. Rode o mesmo script à mão no nó, num `tmux` (sobrevive à queda da conexão). Nenhum `srun --signal`: ele mandaria o
sinal a todos os processos da sessão.
```bash
tmux new -s stencil
cd ~/gpu-stencil-precision-analysis
export SLURM_JOB_ID=$(squeue --me -h -w "$(hostname -s)" -t R -o %i | head -1)
log=/scratch/$USER/stencil-factorial-$(hostname -s).out   # no disco do nó: nada vai para o /home durante a medição
STENCIL_SET=smoke bash experiments/runner/slurm/factorial.sbatch 2>&1 | tee -a "$log"  # 1º num nó novo
bash experiments/runner/slurm/factorial.sbatch 2>&1 | tee -a "$log"                    # depois, o completo
```
Num nó novo, e a cada versão nova do código, o conjunto `smoke` vem primeiro (testes, fases de evidência, 256 linhas e duas
réplicas completas); só então o completo.

**Imagem aarch64 (grace).** Construída na grace1 em 10/11/2026 pelo caminho (a), em cerca de 4 min (501 MB). Ela só depende
de `flake.nix` e `flake.lock`, então sai com as mesmas versões da x86_64. Dois caminhos:
```bash
# (a) no próprio nó grace, dentro do job, se ele tiver internet (item "internet" da verificação prévia):
environment/build_image.sh              # Nix dentro do Podman (imagem nixos/nix); grava ~/gpu-stencil-images/gpu-stencil-env-<tag>-aarch64.tar.gz
# (b) numa máquina x86_64 com Nix, por emulação (exige root, uma vez):
sudo apt install qemu-user-static binfmt-support
echo 'extra-platforms = aarch64-linux' | sudo tee -a /etc/nix/nix.conf && sudo systemctl restart nix-daemon
$(nix build .#packages.aarch64-linux.container --print-out-paths --no-link) | gzip > gpu-stencil-env-<tag>-aarch64.tar.gz
sha256sum gpu-stencil-env-<tag>-aarch64.tar.gz > gpu-stencil-env-<tag>-aarch64.tar.gz.sha256
rsync -a gpu-stencil-env-<tag>-aarch64.tar.gz* gppd-hpc:gpu-stencil-images/
```
Na primeira sessão na grace, a validação é a mesma de qualquer nó novo: os testes do CTest, o conjunto `smoke` e a
comparação de `final_state_sha256` com as mesmas linhas da tupi5, que mostra se os estados finais coincidem bit a bit entre
as duas placas.

**Disco de trabalho na grace1.** O `/scratch` da grace1 fica no disco do sistema (878 GB), que em 10/11/2026 tinha só 107 GB
livres: menos que o mínimo da campanha (150 GB) e abaixo dos 200 GB em que o PCAD apaga o scratch. O nó tem um segundo NVMe,
`/ssd` (3,5 TB), com uma pasta por usuário criada no início do job, e a plataforma da grace usa `/ssd/$USER` na grace1
(`site.scratch`). O armazenamento do Podman continua no `/scratch`, que comporta a imagem.

### 4.7 Coleta em jobs curtos na QoS `short` (DEC-040, DEC-044)
A QoS `short` do PCAD (conferida em 10/11/2026 com `sacctmgr show qos` e `scontrol show assoc_mgr`) aceita jobs de até 4 h,
com prioridade 10000, até 10 jobs rodando e 25 submetidos por usuário. A execução completa (`factorial.sbatch`, acima)
continua igual. Na coleta fragmentada, o mesmo experimento roda numa cadeia de jobs curtos por nó, com o trabalho de cada
job decidido antes (DEC-044):
- cada job pede o máximo por job da QoS, lido no cluster no plano e a cada submissão; um job que termina antes libera o nó;
- o plano grava a distribuição em CSV: uma linha por job, alinhada aos blocos (um bloco por job ou, se ele não couber, cada
  bloco no mesmo número de partes de tempo igual; o bloco 1 divide o primeiro job com o preparo);
- cada job executa exatamente a sua linha e nada além dela; se não a termina (tempo, queda do nó, erro), o próximo job da
  mesma cadeia, no mesmo nó, executa a sobra, e as linhas seguintes não mudam;
- concluído o bloco 1, as linhas ainda não iniciadas são redistribuídas uma vez, com as durações medidas no nó;
- cada job copia para o `/home` só o que mudou e repõe a fila da cadeia.

Os custos vêm de uma campanha já medida, lidos no nó onde ela está (a pasta da campanha, ou a pasta `results/raw` ou
`data/raw` com as campanhas do nó). Por exemplo, na tupi5, num job dela:
```bash
python3 experiments/runner/slurm/shards.py costs /scratch/$USER/stencil-factorial-full-58f44a5/data/raw/factorial_full_tupi5_58f44a5 --output ~/custos.csv
```
No frontend, só o plano e a submissão, da raiz do clone no `/home`:
```bash
# distribuição prévia: lê o máximo da QoS e grava ~/plano.json, ~/plano-distribuicao.csv e ~/plano-distribuicao-linhas.csv
python3 experiments/runner/slurm/shards.py plan --costs ~/custos.csv --output ~/plano.json
# confere o plano, os arquivos dele e a QoS e mostra os sbatch, sem submeter nem gravar nada
python3 experiments/runner/slurm/shards.py submit --plan ~/plano.json --node tupi2 --commit <sha> --dry-run
# cadeia de um nó: submete 3 jobs encadeados (afterany), fixados no commit; cada job repõe a fila sozinho
python3 experiments/runner/slurm/shards.py submit --plan ~/plano.json --node tupi2 --commit <sha> [--env STENCIL_CLOCK_MHZ=2535]
python3 experiments/runner/slurm/shards.py status --node tupi2          # só leitura: jobs, linhas da distribuição, STATUS.txt
python3 experiments/runner/slurm/shards.py halt --ledger <livro>        # interrompe (a fila é cancelada); resume libera
# no fim, de todos os nós: reconstrói e confere cada campanha e junta as tabelas (nada é sobrescrito)
python3 experiments/runner/slurm/shards.py consolidate ~/stencil-factorial-full/<c7>/tupi2 ~/stencil-factorial-full/<c7>/tupi3 --into data/raw/fatorial_<c7>
```
- **Vários nós:** cada nó roda o desenho inteiro, com a sua campanha e a sua cadeia, e o nó é fator da análise (DEC-033). `plan --replicates A..B` divide os blocos entre nós, mas o nó fica confundido com os blocos: só com essa opção, nunca por padrão, e com aviso no plano, na submissão e no status. Fora de uma cadeia, uma `STENCIL_REPLICATES` no ambiente faz o `factorial.sbatch` parar antes de qualquer alteração.
- **Arquivos:** livro da cadeia em `~/stencil-factorial-<conjunto>/<c7>/<nó>/shards.json`; ao lado dele, as cópias do plano (`costs.csv`, `distribuicao-v1.csv`, `distribuicao-linhas-v1.csv`), a versão revista depois do bloco 1 (`distribuicao-v2.csv`) e `distribuicao.csv`, com o estado de cada linha (pendente, em execução, feita, parcial, substituída) e as sobras; partes da cópia em `parts/`; saída de cada job em `shard-<job>.out` e `job-<job>.out`.
- **Parada da cadeia:** ela para sozinha quando a campanha termina, depois de dois jobs sem progresso (também saídas antecipadas, como uma verificação prévia com bloqueio, registradas com o motivo) ou no máximo de jobs (`resume --more-jobs N`). Se o máximo da QoS cair abaixo do usado no plano, a cadeia é interrompida até um plano novo.
- **Teste dentro de um `salloc`:** `STENCIL_TIME_LIMIT_S` limita o tempo de cada sessão, e `STENCIL_SHARD_LEDGER` aponta para um livro com `--depth 0`, que não submete nada.

### 4.8 Validação das estratégias (DEC-045)
Todas as estratégias ativas, numa carga por aplicação (HotSpot3D `hs3d-512x512x8-s5000`, Fletcher `fl-tti-c248-a16-t0.5`),
em 10 blocos completos, com as regras de medição do desenho v2: 1.280 medições por nó, que não entram na análise científica.
As linhas de acurácia amostram o campo 25 vezes, e as amostras da réplica 1 ficam em `fields/` para os vídeos.
```bash
Rscript experiments/design/precision_factorial.R --set validation   # regenera o desenho (idêntico ao versionado)
```
A coleta é a cadeia da seção 4.7, com o conjunto `validation` (lido dos metadados do desenho: jobs
`stencil-validation-<nó>-<n>`, livro em `~/stencil-factorial-validation/<c7>/<nó>/`). Sem custos medidos destas cargas, o
plano usa uma duração padrão; a revisão depois do bloco 1 redistribui com as durações medidas no nó. Plano e submissão rodam
num job no próprio nó, da raiz do clone:
```bash
printf 'application,precision,workload_id,seconds,evidence_seconds\n' > ~/custos-vazios.csv
python3 experiments/runner/slurm/shards.py plan --design experiments/design/precision_factorial_validation.csv \
  --costs ~/custos-vazios.csv --default-cost 10 --output ~/plano-validacao-<nó>.json
python3 experiments/runner/slurm/shards.py submit --plan ~/plano-validacao-<nó>.json --node <nó> --commit <sha> \
  --env STENCIL_LOCK_CACHE=$HOME/stencil-locks-validation [--dry-run]
```
Análise (Fase 2), com o Python do sistema (numpy, matplotlib e Pillow; o shell Nix não os tem) e o R do sistema ou do Nix:
```bash
python3 experiments/runner/slurm/shards.py consolidate <cópia da grace2> <cópia da tupi6> --into <consolidação>
python3 analysis/strategy_validation.py <consolidação> --output results/processed/<c7>-strategy-validation-<UTC> --workers 8
```
Saídas: `execucoes.csv`, `repeticoes.csv`, `evolucao.csv`, `estrategias.csv`, `achados.csv`, `videos/`, `figuras/` e
`index.html`. `--video-nodes` limita os vídeos a alguns nós, e `--no-videos` e `--no-figures` os pulam.

### 4.9 Conferência das regras da DEC-046 (conjunto `acceptance`)
Só o Fletcher, na carga da validação (`fl-tti-c248-a16-t0.5`), numa réplica: a referência FP64, o critério do domínio
físico em `fp32`, `fp16nd` e `q32` e a recusa com código 6 (`domain_unsupported`) do `emufp4` e do `emufp6`, com as regras
de medição e de amostragem da validação (seção 4.8). Não entra na análise científica.
```bash
Rscript experiments/design/precision_factorial.R --set acceptance   # regenera o desenho (idêntico ao versionado)
```
Basta um job, sem cadeia. Dentro dele, com o clone já no commit da conferência (o `factorial.sbatch` toma o repositório de
`SLURM_SUBMIT_DIR`, que precisa apontar para o clone):
```bash
cd ~/gpu-stencil-precision-analysis && export SLURM_SUBMIT_DIR="$PWD"
STENCIL_SET=acceptance STENCIL_LOCK_CACHE=$HOME/stencil-locks-validation bash experiments/runner/slurm/factorial.sbatch
```
Trabalho em `<scratch>/stencil-factorial-acceptance-<c7>` e cópia final em `~/stencil-factorial-acceptance/<c7>/<nó>/raw.tar`.
Esperado em `runs.csv`: `status` = `domain_unsupported` no `emufp4` e no `emufp6`; nas outras, `acc_criterion_metric` =
`max_abs_error_rel_running_plane_max_interior`, com o critério da malha inteira gravado ao lado. A cadeia da seção 4.7
também serve: o conjunto vem dos metadados do desenho.

### 4.10 Refinamento FP64 (DEC-050)

`experiments/runner/slurm/refinement.sbatch` é um job curto exclusivo de acurácia no PCAD. Ele usa o
commit informado em `STENCIL_COMMIT`, uma cópia no disco do nó e a imagem da plataforma. O build inclui
os alvos de referência e o comparador. O job executa os testes do comparador, as séries temporais
FP64 das duas cargas de validação e o piloto térmico com malhas coincidentes. A cópia prevista em
`~/stencil-refinement/<commit>/<nó>-<job>/` contém o tar conferido, logs e estimativas. Os estados binários
e seus hashes ficam na origem. O experimento usa a configuração de acurácia fora das regiões cronometradas.

Depois de conferir e extrair o tar, a análise cruza os dados só com referências de hashes compatíveis.

```bash
python3 analysis/numerical_adequacy.py --runs <consolidacao>/runs_all.csv \
  --refinement <copia>/collection/refinement.json --output-dir <saidas>/adequacao
```

### 4.11 Verificação de portabilidade (R4)

Os arquivos `experiments/platforms/a100-portability.json` e `experiments/platforms/h200-portability.json`
preparam o smoke. Em um nó já alocado, `compute_preflight.py` registra a GPU e a alocação. O script
usa a verificação de nó do Slurm ou o `OAR_NODEFILE` da sessão OAR. Em uma máquina dedicada, a opção
`--scheduler standalone` registra o modo explicitamente. [Ambiente dos jobs OAR](https://oar.readthedocs.io/en/2.5/user/commands/oarsub.html)

```bash
python3 experiments/runner/compute_preflight.py --platform experiments/platforms/h200-portability.json \
  --build-dir <build-da-imagem-cuda-12.9> --report <saida>/preflight.json
```

Com `--build-dir`, confere a arquitetura do build, a versão do compilador e o commit. A matriz do relatório
usa a capacidade mínima registrada por implementação. O smoke e os checksums nos dispositivos continuam
necessários para validar a execução. Para o build, usar a imagem do flake e o lançador disponível no nó
(Apptainer com `--nv`, seção 4.1, ou a sessão Podman do PCAD). Os perfis de controle e os tetos medidos
de A100 e H200 estão [PENDENTE] até o acesso.
