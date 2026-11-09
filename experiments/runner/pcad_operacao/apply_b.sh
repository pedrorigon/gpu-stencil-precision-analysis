#!/bin/bash
# Aplica a opção B (DEC-030). Nada é apagado; aborta antes de mudar a fila se algo estiver fora do esperado.
exec > >(tee -a ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/apply_b.log) 2>&1
OPLOG=${PCAD_SCRATCH:?defina PCAD_SCRATCH}/operator_pauses.log
C1D=${PCAD_SCRATCH:?defina PCAD_SCRATCH}/gpu-stencil-precision-analysis
C2D=${PCAD_SCRATCH:?defina PCAD_SCRATCH}/stencil-c2
C1=$C1D/data/raw/precision_cubic_24564mib_tupi5_20261108T190405Z
C2=$(ls -d $C2D/data/raw/precision_cubic_fletcher_ext_tupi5_*)
IMG=gpu-stencil-env:nixpkgs-6f06d20
echo "início $(date +%T)"
R1=$(pgrep -f '^python3 experiments/runner/run_campaign.py --design experiments/design/precision_cubic_24564mib' | head -1)
R2=$(pgrep -f '^python3 experiments/runner/run_campaign.py --design experiments/design/precision_cubic_fletcher_ext' | head -1)
CH=$(pgrep -f "^bash ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain.sh" | head -1)
echo "C1 antiga $R1 estado $(ps -o stat= -p "$R1"); C2 $R2 estado $(ps -o stat= -p "$R2"); cadeia $CH"
[ -n "$R1" ] && [ "$(ps -o stat= -p "$R1" | cut -c1)" = T ] || { echo "ABORTADO: C1 não está pausada"; exit 1; }
[ -n "$R2" ] && [ -n "$CH" ] || { echo "ABORTADO: C2 ou cadeia não encontradas"; exit 1; }
n1_before=$(wc -l < "$C1/runs.csv"); sha1_before=$(sha256sum "$C1/runs.csv" | cut -c1-16)
# Sem SIGTERM: a cadeia antiga não pode seguir para os histogramas nem retomar a C1.
kill -9 "$CH"; echo "cadeia antiga encerrada"
tmux kill-window -t stencil:chain2 2>/dev/null; tmux kill-window -t stencil:guard 2>/dev/null; echo "cadeia 2 e guarda antigas encerradas"
echo "$(date -u +%FT%TZ) opção B: parando a C2 entre duas linhas" >> "$OPLOG"
n0=$(wc -l < "$C2/runs.csv"); stopped=0
for i in $(seq 1 3000); do
  n=$(wc -l < "$C2/runs.csv")
  if [ "$n" != "$n0" ]; then
    kill -STOP "$R2"
    if ! pgrep -f '/hotspot3d( |$)|/fletcher_CUDA|stencil_compare' >/dev/null; then
      kill -INT "$R2"; kill -CONT "$R2"; stopped=1; break
    fi
    kill -CONT "$R2"; n0=$n
  fi
  sleep 0.1
done
[ "$stopped" = 1 ] || { echo "ABORTADO: a C2 não passou por uma fronteira de linha em 5 min; ela segue rodando"; exit 1; }
for i in $(seq 1 150); do kill -0 "$R2" 2>/dev/null || break; sleep 0.2; done
kill -0 "$R2" 2>/dev/null && { echo "ABORTADO: executor da C2 não saiu"; exit 1; }
for i in $(seq 1 150); do pgrep -f 'stencil-c2:/work' >/dev/null || break; sleep 0.2; done
echo "C2 parada às $(date +%T): $(($(wc -l < "$C2/runs.csv") - 1)) linhas registradas; processos medidos ativos: $(pgrep -fc '/hotspot3d( |$)|/fletcher_CUDA|stencil_compare')"
tmux kill-window -t stencil:chain 2>/dev/null
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
C2ID=precision_cubic_fletcher_ext_cont_tupi5_$STAMP
C1ID=precision_cubic_24564mib_cont_tupi5_$STAMP
HID=precision_histogram_c248_tupi5_$STAMP
mkdir -p "$C2D/data/raw/continuation" "$C1D/data/raw/continuation"
cp ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/continue_campaign.py "$C2D/data/raw/continuation/"; cp ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/continue_campaign.py "$C1D/data/raw/continuation/"
python3 "$C2D/data/raw/continuation/continue_campaign.py" --design "$C2D/experiments/design/precision_cubic_fletcher_ext_24564mib.csv" --runs "$C2/runs.csv" --limit fletcher=536 --output "$C2D/data/raw/continuation/$C2ID" || { echo "ABORTADO no desenho da C2"; exit 1; }
python3 "$C1D/data/raw/continuation/continue_campaign.py" --design "$C1D/experiments/design/precision_cubic_24564mib.csv" --runs "$C1/runs.csv" --limit hotspot3d=984 --limit fletcher=536 --output "$C1D/data/raw/continuation/$C1ID" || { echo "ABORTADO no desenho da C1"; exit 1; }
# Referências FP64 já calculadas: ligações físicas, sem cópia e sem recálculo.
mkdir -p "$C2D/data/raw/$C2ID" "$C1D/data/raw/$C1ID"
cp -al "$C2/references" "$C2D/data/raw/$C2ID/references" && cp -al "$C1/references" "$C1D/data/raw/$C1ID/references" || { echo "ABORTADO nas referências"; exit 1; }
echo "referências reaproveitadas: C2 $(ls "$C2D/data/raw/$C2ID/references" | wc -l), C1 $(ls "$C1D/data/raw/$C1ID/references" | wc -l)"
now=$(date -u +%FT%TZ)
echo "Interrompida de propósito em $now (docs/06, DEC-030): continua em $C2ID, só nas malhas em que o FP64 cabe. Nada foi apagado." > "$C2/INTERRUPTED.txt"
echo "Pausada desde a tarde e não retomada, decisão de $now (docs/06, DEC-030): continua em $C1ID, só nas malhas em que o FP64 cabe. Nada foi apagado." > "$C1/INTERRUPTED.txt"
cat > ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.env <<ENV
C1D=$C1D
C2D=$C2D
C1ID=$C1ID
C2ID=$C2ID
HID=$HID
ENV
# Conferências antes de iniciar: nada repetido, partição completa, C1 intacta.
python3 - "$C2" "$C2D/data/raw/continuation/$C2ID" "$C2D/experiments/design/precision_cubic_fletcher_ext_24564mib.csv" "$C1" "$C1D/data/raw/continuation/$C1ID" "$C1D/experiments/design/precision_cubic_24564mib.csv" <<'PY'
import csv,sys
a=sys.argv[1:]
ok=True
for camp,out,des in ((a[0],a[1],a[2]),(a[3],a[4],a[5])):
    D={r["run_order"] for r in csv.DictReader(open(des))}
    done={r["run_order"] for r in csv.DictReader(open(camp+"/runs.csv"))}
    keep={r["source_run_order"] for r in csv.DictReader(open(out+".csv"))}
    cut={r["run_order"] for r in csv.DictReader(open(out+".cut.csv"))}
    rep=keep&done; part=(keep|done|cut)==D and not keep&cut and not cut&done
    print(camp.split("/")[-1],": registradas",len(done),"a executar",len(keep),"retiradas",len(cut),"total",len(D),"; repetidas",len(rep),"; partição completa",part)
    ok=ok and not rep and part
sys.exit(0 if ok else 1)
PY
[ $? = 0 ] || { echo "ABORTADO: conferência dos desenhos falhou; fila não iniciada"; exit 1; }
[ "$(wc -l < "$C1/runs.csv")" = "$n1_before" ] && [ "$(sha256sum "$C1/runs.csv" | cut -c1-16)" = "$sha1_before" ] && echo "runs.csv da C1 intacto: $sha1_before" || { echo "ABORTADO: runs.csv da C1 mudou"; exit 1; }
echo "C1 antiga segue pausada: estado $(ps -o stat= -p "$R1")"
tmux new-window -d -t stencil -n chain3 "bash ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.sh 2>&1 | tee -a ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.log; sleep 100000"
tmux new-window -d -t stencil -n guard2 "bash ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/guard2.sh 2>&1 | tee -a ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/guard2.log; sleep 100000"
echo "$(date -u +%FT%TZ) opção B aplicada: fila nova em chain3" >> "$OPLOG"
echo "APLICADO $(date +%T)"
