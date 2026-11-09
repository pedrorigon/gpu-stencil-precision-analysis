# Pausa entre linhas da campanha: o executor fica parado e nenhum programa medido está rodando (processos e GPU).
LOG=${PCAD_SCRATCH:?defina PCAD_SCRATCH}/operator_pauses.log
gpu_busy() {
  pgrep -f '/hotspot3d( |$)|/fletcher_CUDA|stencil_compare|kernel_profile' >/dev/null && return 0
  [ -n "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null)" ]
}
pause_campaign() {
  R=$(pgrep -f 'experiments/runner/run_campaign.py --design experiments/design/precision_cubic_24564mib' | head -1)
  [ -z "$R" ] && { echo "sem executor"; return 0; }
  for i in $(seq 1 600); do
    kill -STOP "$R"
    sleep 0.02
    if ! gpu_busy; then
      echo "$(date -u +%FT%TZ) STOP $R ($1)" >> $LOG; return 0
    fi
    kill -CONT "$R"; sleep 0.1
  done
  echo "não consegui pausar"; return 1
}
resume_campaign() { [ -n "$R" ] && kill -CONT "$R" && echo "$(date -u +%FT%TZ) CONT $R" >> $LOG; }
