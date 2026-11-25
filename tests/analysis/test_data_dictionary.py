"""The analysis reads types, units and provenance from one column dictionary."""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_column_contract_is_unique_and_covers_canonical_identity():
    with (ROOT / "analysis/factorial/columns.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    identities = {(row["arquivo"], row["coluna"]) for row in rows}
    assert len(identities) == len(rows)
    assert {("runs_all", c) for c in ("trial_id", "strategy_id", "implementation_id", "kernel_version",
                                     "reprohpc_accepted", "valid", "kernel_time_per_sim_s")} <= identities
    for row in rows:
        assert row["tipo"] in {"chr", "int", "lgl", "num"} and row["obrigatoria"] in {"sim", "nao"}
        assert row["descricao"] and row["papel"] and row["origem"]
        if row["papel"] == "resposta":
            assert row["unidade"], row["coluna"]
