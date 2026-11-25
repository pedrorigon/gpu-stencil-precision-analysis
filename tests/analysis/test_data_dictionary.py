"""The data dictionary documents every column of the frozen analysis contract (reference standard §10.5)."""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FACTORIAL = ROOT / "analysis" / "factorial"
ROLES = {"identificador", "fator", "desenho", "resposta", "covariavel", "status", "proveniencia"}
ORIGINS = {"medida", "derivada", "registro", "desenho"}


def rows(name: str) -> list[dict]:
    with (FACTORIAL / name).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def test_dictionary_and_contract_name_the_same_columns():
    contract = {(row["arquivo"], row["coluna"]) for row in rows("contrato_colunas.csv")}
    dictionary = [(row["arquivo"], row["coluna"]) for row in rows("dicionario_colunas.csv")]
    assert len(dictionary) == len(set(dictionary)), "repeated dictionary entries"
    assert set(dictionary) == contract


def test_every_entry_has_a_role_and_an_origin_and_responses_have_units():
    for row in rows("dicionario_colunas.csv"):
        assert row["papel"] in ROLES and row["origem"] in ORIGINS, row
        if row["papel"] == "resposta":
            assert row["unidade"], f"response without unit: {row['coluna']}"
