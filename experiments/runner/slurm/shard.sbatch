#!/usr/bin/env bash
#SBATCH --job-name=stencil-shard
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --qos=short
#SBATCH --time=04:00:00
#SBATCH --signal=B:USR1@1200
#SBATCH --output=stencil-shard-%j.out
#SBATCH --propagate=NONE
# Um fragmento da coleta fragmentada (DEC-040): o experimento fatorial de factorial.sbatch, dividido em jobs de até 4 h
# para a QoS short do PCAD (conferida em 10/11/2026 com sacctmgr show qos e scontrol show assoc_mgr: prioridade 10000,
# MaxWall 04:00:00, 10 jobs rodando e 25 submetidos por usuário; shards.py submit confere de novo a cada submissão).
# A execução completa continua como antes: sbatch -p <partição> -w <nó> experiments/runner/slurm/factorial.sbatch.
#
# Os jobs não são submetidos à mão, e sim por shards.py, da raiz do repositório no PCAD (no frontend, só a submissão):
#   python3 experiments/runner/slurm/shards.py costs <campanha já medida, no disco do nó> --output custos.csv
#   python3 experiments/runner/slurm/shards.py plan --costs custos.csv --output plano.json   (distribuição prévia, DEC-044)
#   python3 experiments/runner/slurm/shards.py submit --plan plano.json --node <nó> [--commit <sha>]
#   python3 experiments/runner/slurm/shards.py status --node <nó>
#   python3 experiments/runner/slurm/shards.py consolidate ~/stencil-factorial-full/<commit>/<nó>... --into results/processed/<id>
# A duração de cada job é o máximo por job da QoS, lido no cluster no plano e a cada submissão; --replicates (só no plan)
# divide os blocos entre nós e nunca é o padrão.
#
# O que muda em relação à execução completa, e só isto: (1) cada sessão executa a sua linha da distribuição prévia, um
# trecho contíguo da sequência alinhado aos blocos (shards.py limit, run_experiment.py --until); se uma linha fica
# incompleta, o job seguinte desta cadeia, neste nó, executa a sobra; (2) a cópia para o /home é incremental (STENCIL_COPY_MODE=part);
# (3) as referências FP64 ficam no disco do nó entre os jobs; (4) numa retomada, a suíte de testes não se repete (os
# binários são os congelados da primeira sessão) e a trava é a registrada pela campanha; (5) ao começar e ao terminar, o
# job repõe a fila da cadeia do nó (shards.py submit --continue) e registra o progresso (shards.py record); a cadeia para
# sozinha quando a campanha termina ou depois de dois jobs sem progresso. O desenho, a ordem sorteada, as sementes, os
# binários, a trava, o aquecimento e os critérios de cada execução são os mesmos; cada medição registra a sessão e o job.
set -uo pipefail
[[ -n "${STENCIL_SHARD:-}" && -n "${STENCIL_SHARD_LEDGER:-}" ]] \
  || { echo "shard.sbatch é submetido por shards.py submit (faltam STENCIL_SHARD e STENCIL_SHARD_LEDGER)" >&2; exit 2; }
export STENCIL_COPY_MODE="${STENCIL_COPY_MODE:-part}" STENCIL_KEEP_REFERENCES="${STENCIL_KEEP_REFERENCES:-1}"
export STENCIL_RESUME_SKIP_TESTS="${STENCIL_RESUME_SKIP_TESTS:-1}" STENCIL_STOP_MARGIN_S="${STENCIL_STOP_MARGIN_S:-1200}"
export STENCIL_FINAL_COPY_MIN_S="${STENCIL_FINAL_COPY_MIN_S:-600}"
# A orquestração é a do commit da cadeia (DEC-041, achado P3), extraída do repositório para o disco do nó: um git pull no
# /home entre dois jobs da cadeia não troca os scripts, o desenho nem a plataforma que ela usa.
src="${SLURM_SUBMIT_DIR:-$PWD}"
commit="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["commit"])' "$STENCIL_SHARD_LEDGER")" \
  || { echo "commit da cadeia ilegível em $STENCIL_SHARD_LEDGER" >&2; exit 2; }
orch="${TMPDIR:-/tmp}/stencil-orch-${SLURM_JOB_ID:-$$}"
rm -rf "$orch" && mkdir -p "$orch" || { echo "pasta $orch indisponível" >&2; exit 2; }
git -C "$src" archive "$commit" experiments environment | tar -x -C "$orch" \
  || { echo "extração da orquestração do commit $commit falhou" >&2; exit 2; }
export STENCIL_ORCH="$orch"
# O mesmo processo do job continua em factorial.sbatch, que recebe os avisos do Slurm (USR1, TERM). Um commit anterior a
# esta extração ignora STENCIL_ORCH e usa o repositório do /home, como antes.
exec bash "$orch/experiments/runner/slurm/factorial.sbatch"
