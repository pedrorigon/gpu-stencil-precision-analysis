#!/bin/bash
# Guarda do fim do job: cópias dos dados em texto para a home a cada 20 min. Em PCAD_STOP_AT para a fila entre duas linhas e
# encerra a C1 antiga, que está pausada desde a tarde; ao terminar, a sessão dela restaura os controles. Não libera o nó.
BK=${PCAD_BACKUP:?defina PCAD_BACKUP}
STOP_AT=$(date -d "${PCAD_STOP_AT:?defina PCAD_STOP_AT, a hora de parar a fila}" +%s)
OPLOG=${PCAD_SCRATCH:?defina PCAD_SCRATCH}/operator_pauses.log
mkdir -p "$BK"
sync_all() {
  for src in gpu-stencil-precision-analysis stencil-c2; do
    ${PCAD_LOW_PRIORITY:-nice -n 15} rsync -a --exclude '*.bin' --exclude '*.mp4' ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/$src/data/raw/ "$BK/$src/" 2>&1 | tail -1
  done
  cp -f "$OPLOG" ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain.log ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.log ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/apply_b.log ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/continue_campaign.py "$BK/" 2>/dev/null
  echo "$(date +%T) cópia feita: $(du -sh "$BK" | cut -f1)"
}
stop_at_boundary() {  # pid runs.csv
  local n0 n i; n0=$(wc -l < "$2" 2>/dev/null || echo 0)
  for i in $(seq 1 3000); do
    kill -0 "$1" 2>/dev/null || return 0
    n=$(wc -l < "$2" 2>/dev/null || echo 0)
    if [ "$n" != "$n0" ]; then
      kill -STOP "$1"
      if ! pgrep -f '/hotspot3d( |$)|/fletcher_CUDA|stencil_compare' >/dev/null; then kill -INT "$1"; kill -CONT "$1"; return 0; fi
      kill -CONT "$1"; n0=$n
    fi
    sleep 0.1
  done
  return 1
}
while :; do
  sync_all
  now=$(date +%s); left=$((STOP_AT - now))
  [ "$left" -le 0 ] && break
  if [ "$left" -gt 1200 ]; then sleep 1200; else sleep "$left"; fi
done
echo "$(date +%T) fim de turno: parando a fila"
CH=$(pgrep -f "^bash ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.sh" | head -1)
[ -n "$CH" ] && kill -9 "$CH"
R=$(pgrep -f '^python3 experiments/runner/run_campaign.py' | while read -r p; do [ "$(ps -o stat= -p "$p" | cut -c1)" != T ] && echo "$p"; done | head -1)
[ -n "$R" ] && { echo "$(date -u +%FT%TZ) INT $R (fim do job, fila)" >> "$OPLOG"; stop_at_boundary "$R" "$(cat ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.current)"; }
sleep 15
R1=$(pgrep -f '^python3 experiments/runner/run_campaign.py --design experiments/design/precision_cubic_24564mib' | head -1)
[ -n "$R1" ] && { echo "$(date -u +%FT%TZ) INT $R1 (fim do job, C1 antiga pausada; restaura os controles)" >> "$OPLOG"; kill -INT "$R1"; kill -CONT "$R1"; }
sleep 120
sync_all
echo GUARDA_FIM
