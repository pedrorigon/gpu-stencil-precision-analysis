#!/usr/bin/env python3
"""Refaz, numa campanha unificada parada (DEC-039), uma fase de evidência que falhou, com o código de evidência deste
commit e os binários congelados da campanha.

Só fases sem tempos comparáveis: fixed_steps (passos fixos e evolução do erro no HotSpot3D) e temporal_limits (limites do
passo de tempo). O caminho é o do executor (unified_evidence.Evidence): as cargas com recibo "ok" ficam como estão, e as
novas tentativas (a2, a3...) ficam ao lado das que falharam. A retomada da campanha, que procura um recibo "ok", não as
repete. O commit, o estado da árvore e os hashes do código que as produziu vão para evidence_reruns.json, na campanha.

Pedido do usuário em 09/11/2026: parar, corrigir e refazer só o que falhou. Os resultados dessas fases são determinísticos
(estados idênticos bit a bit entre execuções), e os binários são os da campanha.

Uso, no contêiner da campanha, com ela parada (a cópia de trabalho dela em /work, este commit em /src):
  python3 /src/applications/shared/stencil/rerun_evidence.py --phase fixed_steps --design /work/research-logbook/artifacts/designs/precision_factorial.csv \
      --platform /work/data/raw/<sessão>/platform.json --output-root /work/data/raw --campaign-id <campanha> \
      --build-dir /work/data/raw/<campanha>/binaries
"""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import run_campaign as R  # noqa: E402
import run_experiment as E  # noqa: E402
from unified_evidence import Evidence  # noqa: E402

PHASES = {"fixed_steps": "full_temperature_evolution", "temporal_limits": "temporal_limits"}
CODE = ("applications/shared/stencil/accuracy_evolution.py", "applications/shared/stencil/error_limits.py",
        "applications/shared/stencil/unified_evidence.py", "applications/shared/stencil/common.py", "applications/shared/stencil/rerun_evidence.py")


def code_identity():
    """Commit, árvore limpa ou não e SHA-256 do código de evidência usado."""
    def git(*args):
        return subprocess.run(["git", "-C", C.ROOT, *args], capture_output=True, text=True).stdout.strip()
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain")),
            "sha256": {f: C.sha256(os.path.join(C.ROOT, f)) for f in CODE}}


def receipts(camp, phase):
    base = Path(camp.dir) / "validation" / PHASES[phase]
    return {str(p.relative_to(camp.dir)): C.load_json(str(p))["status"] for p in sorted(base.glob("*/a*/receipt.json"))}


def main():
    ap = R.argument_parser()
    ap.description = __doc__
    ap.add_argument("--phase", choices=sorted(PHASES), required=True)
    # As mesmas opções de evidência de run_experiment.py, com os mesmos padrões.
    ap.add_argument("--ncu", default=os.environ.get("STENCIL_NCU"))
    ap.add_argument("--profile-launch-count", type=int, default=3)
    ap.add_argument("--evidence-frames", type=int, default=21)
    ap.add_argument("--evidence-grid", type=int, default=32)
    ap.add_argument("--stage-timeout-s", type=float, default=12 * 3600)
    args = ap.parse_args()
    if not args.campaign_id:
        ap.error("--campaign-id: a campanha a completar")
    args.resume = True  # binários congelados da campanha (run_experiment.UnifiedCampaign)
    camp = E.UnifiedCampaign(args)
    if not os.path.exists(camp.meta_path):
        raise SystemExit(f"campanha inexistente: {camp.dir}")
    if not os.path.isfile(os.path.join(camp.build, "generated", "git_info.hpp")):
        raise SystemExit(f"a campanha não tem binários congelados em {camp.build}")
    if C.compute_apps(C.device_uuid(camp.device)):
        raise SystemExit("há processos na GPU: a campanha tem de estar parada")
    camp.evidence = Evidence(camp)
    # Refazer é a decisão de quem corrigiu a fase: o limite de tentativas das sessões automáticas não vale aqui.
    camp.evidence.force_setup = True
    before = receipts(camp, args.phase)
    identity = code_identity()
    started = C.utcnow()
    getattr(camp.evidence, args.phase)()
    after = receipts(camp, args.phase)
    new = {k: v for k, v in after.items() if k not in before}
    path = os.path.join(camp.dir, "evidence_reruns.json")
    record = C.load_json(path) if os.path.exists(path) else []
    record.append({"phase": args.phase, "started_utc": started, "ended_utc": C.utcnow(), "code": identity,
                   "binaries": os.path.relpath(camp.build, camp.dir), "new_receipts": new, "argv": sys.argv,
                   "reason": "fase que falhou na campanha refeita com o código de evidência corrigido (DEC-039)"})
    C.write_json(path, record)
    for k, v in new.items():
        print(f"{k}: {v}")
    print(f"{len(new)} tentativas novas; registro em {path}")
    return 0 if new and all(v == "ok" for v in new.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
