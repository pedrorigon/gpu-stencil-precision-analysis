"""Entradas do catálogo para os formatos lógicos (E, M) escolhidos na execução (A1 e C2; docs/11, DEC-093).

Cada entrada é uma estratégia ativa com uma implementação: o binário exmy, exmynd ou exmyd e as opções que escolhem o
formato (esquema stencil_strategy_registry/3). As entradas são geradas a partir das grades abaixo, e o catálogo guarda o
resultado; `--check` confere que as entradas lógicas do catálogo são exatamente as geradas, na mesma ordem.

    python3 applications/integration/logical_formats.py --write   # regrava o catálogo com as grades
    python3 applications/integration/logical_formats.py --check   # sai com 1 se o catálogo divergir

Nomes dos formatos (fp_format_text.hpp): "e5m10" reserva o expoente todo em 1 (IEEE), "e4m3-fn" só a magnitude toda
em 1 e "e3m2-finite" usa todos os códigos como finitos. O estado e os coeficientes ficam em FP32 físico; os bits do
formato vão em state_bits_per_value, como nas emulações lógicas anteriores.
"""

import argparse
import json
from pathlib import Path
import re
import sys

import strategy_registry as registry

EMULATION = "logical-format"
FORMAT = re.compile(r"e([2-8])m([1-9]|1[0-9]|2[0-3])(-fn|-finite)?")

# V20 (triagem da grade E/M nas cargas âncora; validations/precision-exmy-triage): Fletcher com estado e coeficientes de
# E8M3 a E8M23, os contrastes de expoente E5M10 e E6M9 no estado e o FP16 adimensional nos coeficientes; HotSpot3D de 4
# a 16 bits, RN e SR, no estado e no incremento, mais o FP32 na forma centrada (E8M23) como controle.
HOTSPOT_BITS = ["e2m1-finite", "e2m2-finite", "e3m2-finite", "e3m3-finite", *(f"e5m{m}" for m in range(1, 11))]
GRID = {
    "fletcher": [*(("state", f"e8m{m}") for m in range(3, 24)), ("state", "e5m10"), ("state", "e6m9"),
                 *(("coefficients", f"e8m{m}") for m in range(3, 24)), ("coefficients-dt2", "e5m10")],
    "hotspot3d": [*(("state", fmt, sr) for fmt in HOTSPOT_BITS for sr in (False, True)), ("state", "e8m23", False),
                  *(("increment", fmt, sr) for fmt in HOTSPOT_BITS for sr in (False, True))],
}
# X1 (DEC-094): cruzamento da H3 no Fletcher, estado de E8M7 a E8M11 × coeficientes de E8M5 a E8M9, em volta das
# transições da V20 (estado em M = 9, coeficientes em M = 7). As demais células do X1 já estão na grade da V20.
CROSS = [(f"e8m{s}", f"e8m{c}") for s in range(7, 12) for c in range(5, 10)]
# V21 (triagem do X2, DEC-095; validations/precision-x2-triage): no Fletcher, a escrita do leapfrog original também com
# SR e, no C1 (exmyi), o estado p ou o incremento de meio passo u num formato E8 de M = 5, 7, 9 e 11, RN e SR, com o C1
# em FP32 (estado E8M23) como controle; no HotSpot3D, o estado em E8 de M = 10 a 22, RN e SR. O E5M10 e os incrementos
# E5 do HotSpot3D já estão na grade da V20.
X2_FLETCHER = [f"e8m{m}" for m in (5, 7, 9, 11)]
X2_HOTSPOT_STATE = [f"e8m{m}" for m in (10, 13, 16, 19, 22)]


def parse(fmt):
    """(E, M, sufixo) de um nome canônico de formato; ValueError fora do domínio de fp_format_valid."""
    match = FORMAT.fullmatch(fmt)
    if not match or (match[1] == "8" and match[3]):
        raise ValueError(f"Invalid logical format: {fmt}")
    return int(match[1]), int(match[2]), match[3] or ""


def bits(fmt):
    e, m, _ = parse(fmt)
    return 1 + e + m


def label(fmt):
    e, m, suffix = parse(fmt)
    return f"E{e}M{m}" + {"": "", "-fn": " FN", "-finite": " finito"}[suffix]


def rounding_flag(sr):
    return "stochastic" if sr else "nearest"


def _entry(strategy_id, text, numerical, implementation):
    """Estratégia com uma implementação, nos campos e na ordem das entradas existentes do catálogo."""
    item = {"id": implementation["id"], "binary": implementation["binary"], "arguments": implementation["arguments"],
            "kernel_version": 1, "unit": "cuda-cores", "algorithm": "logical_format_emulation_on_fp32",
            "fmad": implementation["fmad"], "minimum_compute_capability": 0, "calculation": "fp32",
            "accumulation": "fp32"}
    return {"id": strategy_id, "label": text, "active": True, "default_implementation": item["id"],
            "numerical": {**numerical, "compensation": "none", "emulation": EMULATION}, "implementations": [item]}


def fletcher(component, fmt, sr=False):
    if component == "state":
        tail = "-sr" if sr else ""
        return _entry(f"logical-state-{fmt}{tail}", f"Estado lógico {label(fmt)}" + (" com SR" if sr else ""),
                      {"storage": f"logical-{fmt}", "state_bits_per_value": bits(fmt), "coefficients": "fp32",
                       "calculation": "fp32", "accumulation": "fp32", "rounding": "SR" if sr else "RN",
                       "scaling": "none", "formulation": "leapfrog"},
                      {"id": f"exmy-state-{fmt}{tail}", "binary": "exmy",
                       "arguments": ["--state-format", fmt, "--state-rounding", rounding_flag(sr)], "fmad": True})
    nondimensional = component == "coefficients-dt2"
    suffix = "-dt2" if nondimensional else ""
    binary = "exmynd" if nondimensional else "exmy"
    return _entry(f"logical-coefficients-{fmt}{suffix}",
                  f"Coeficientes lógicos {label(fmt)}" + (" em Δt²" if nondimensional else ""),
                  {"storage": "fp32", "state_bits_per_value": 32, "coefficients": f"logical-{fmt}{suffix}",
                   "calculation": "fp32", "accumulation": "fp32", "rounding": "RN", "scaling": "none",
                   "formulation": "leapfrog-difference" if nondimensional else "leapfrog"},
                  {"id": f"{binary}-coefficients-{fmt}", "binary": binary, "arguments": ["--model-format", fmt],
                   "fmad": not nondimensional})


def cross(state, coefficients):
    """Estado e coeficientes lógicos na mesma execução (H3 do X1)."""
    return _entry(f"logical-state-{state}-coefficients-{coefficients}",
                  f"Estado lógico {label(state)} e coeficientes lógicos {label(coefficients)}",
                  {"storage": f"logical-{state}", "state_bits_per_value": bits(state),
                   "coefficients": f"logical-{coefficients}", "calculation": "fp32", "accumulation": "fp32",
                   "rounding": "RN", "scaling": "none", "formulation": "leapfrog"},
                  {"id": f"exmy-state-{state}-coefficients-{coefficients}", "binary": "exmy",
                   "arguments": ["--state-format", state, "--state-rounding", "nearest", "--model-format", coefficients],
                   "fmad": True})


def incremental(component, fmt, sr):
    """C1 (leapfrog incremental, exmyi): o estado p ou o incremento de meio passo u num formato lógico (V21)."""
    tail = "-sr" if sr else ""
    state = component == "state"
    noun = "estado lógico" if state else "incremento lógico"
    flag = "--state" if state else "--increment"
    return _entry(f"logical-c1-{component}-{fmt}{tail}", f"C1, {noun} {label(fmt)}" + (" com SR" if sr else ""),
                  {"storage": f"logical-{fmt}" if state else "fp32", "state_bits_per_value": bits(fmt) if state else 32,
                   "increment": "fp32" if state else f"logical-{fmt}", "coefficients": "fp32", "calculation": "fp32",
                   "accumulation": "fp32", "rounding": "SR" if sr else "RN", "scaling": "none",
                   "formulation": "leapfrog-incremental"},
                  {"id": f"exmyi-{component}-{fmt}{tail}", "binary": "exmyi",
                   "arguments": [f"{flag}-format", fmt, f"{flag}-rounding", rounding_flag(sr)], "fmad": True})


def hotspot(component, fmt, sr):
    tail = "-sr" if sr else ""
    with_sr = " com SR" if sr else ""
    if component == "state":
        return _entry(f"logical-state-{fmt}{tail}", f"Estado lógico {label(fmt)}{with_sr}",
                      {"storage": f"logical-{fmt}", "state_bits_per_value": bits(fmt), "increment": "fp32",
                       "coefficients": "fp32", "calculation": "fp32", "accumulation": "fp32",
                       "rounding": "SR" if sr else "RN", "scaling": "centered-global", "formulation": "delta"},
                      {"id": f"exmyd-state-{fmt}{tail}", "binary": "exmyd",
                       "arguments": ["--state-format", fmt, "--state-rounding", rounding_flag(sr)], "fmad": True})
    return _entry(f"logical-increment-{fmt}{tail}", f"Incremento lógico {label(fmt)}{with_sr}",
                  {"storage": "logical-e8m23", "state_bits_per_value": 32, "increment": f"logical-{fmt}",
                   "coefficients": "fp32", "calculation": "fp32", "accumulation": "fp32",
                   "rounding": "SR" if sr else "RN", "scaling": "centered-global", "formulation": "delta"},
                  {"id": f"exmyd-increment-{fmt}{tail}", "binary": "exmyd",
                   "arguments": ["--state-format", "e8m23", "--state-rounding", "nearest", "--increment-format", fmt,
                                 "--increment-rounding", rounding_flag(sr)], "fmad": True})


def entries():
    return {"fletcher": [*(fletcher(*item) for item in GRID["fletcher"]), *(cross(*item) for item in CROSS),
                         *(fletcher("state", fmt, True) for fmt in X2_FLETCHER),
                         *(incremental(component, fmt, sr) for component in ("state", "increment")
                           for fmt in X2_FLETCHER for sr in (False, True)),
                         incremental("state", "e8m23", False)],
            "hotspot3d": [*(hotspot(*item) for item in GRID["hotspot3d"]),
                          *(hotspot("state", fmt, sr) for fmt in X2_HOTSPOT_STATE for sr in (False, True))]}


def logical(catalogue, application):
    return [item for item in catalogue["applications"][application]
            if item.get("numerical", {}).get("emulation") == EMULATION]


def write(path=registry.CATALOG):
    catalogue = json.loads(Path(path).read_text(encoding="utf-8"))
    catalogue["schema"] = registry.SCHEMA_ARGUMENTS
    for application, generated in entries().items():
        kept = [item for item in catalogue["applications"][application] if item not in logical(catalogue, application)]
        catalogue["applications"][application] = kept + generated
    Path(path).write_text(json.dumps(catalogue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check(path=registry.CATALOG):
    catalogue = json.loads(Path(path).read_text(encoding="utf-8"))
    return catalogue["schema"] == registry.SCHEMA_ARGUMENTS and all(
        logical(catalogue, application) == generated for application, generated in entries().items())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.write:
        write()
        registry.strategies.cache_clear()
        registry.strategies()  # o catálogo regravado continua válido
    elif not check():
        sys.exit("The catalogue's logical-format entries differ from logical_formats.py")


if __name__ == "__main__":
    main()
