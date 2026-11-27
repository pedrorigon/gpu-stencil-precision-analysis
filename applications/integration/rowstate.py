"""Validade e encerramento de uma linha de medição do protocolo (DEC-041)."""
import math

OUTCOMES = ("resource_unavailable", "domain_unsupported")
FINAL_FAILURES = ("failed_final", "censored")
TREATMENT_FAILURES = ("failed", "timeout")
VALIDITY_REASONS = ("status", "contaminated", "concurrency_unknown", "no_samples", "sm_clock", "mem_clock",
                    "power_limit", "region_short")
UNKNOWN_REASONS = ("concurrency_unknown", "no_samples")  # sem informação para decidir: validade desconhecida
# Variação do clock de memória lido pelo NVML tolerada dentro de uma região, relativa ao maior valor: 9.000 e 9.001 MHz
# na mesma região são a leitura, não uma troca de estado, que muda o clock em centenas de MHz (DEC-046).
MEM_CLOCK_TOLERANCE = 0.005
MAX_TREATMENT_ATTEMPTS = 2
MAX_INSTRUMENT_SESSIONS = 2


def truth(value):
    return str(value).strip().lower() in ("1", "true", "yes")


def number(value):
    """Número de um campo de result.json ou de runs.csv, ou None se ausente/vazio/inválido."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def normalize_status(status, exit_code=None, timed_out=False, launch_error=""):
    """Conserva desfechos declarados e o motivo de falhas de processo."""
    if timed_out:
        return "timeout", ""
    if launch_error:
        return "failed", f"launch_error: {launch_error}"
    if exit_code == 5:
        return "resource_unavailable", ""
    if exit_code == 6:
        return "domain_unsupported", ""
    if status in OUTCOMES or status == "ok" and exit_code in (None, 0):
        return status, ""
    return "failed", status or "no_result"


def finalize_status(status, previous):
    """Na segunda falha do tratamento (contando as tentativas anteriores da linha), o status vira final."""
    if status not in TREATMENT_FAILURES:
        return status
    earlier = {a["session"] for a in previous if a.get("status") in TREATMENT_FAILURES}
    if len(earlier) + 1 < MAX_TREATMENT_ATTEMPTS:
        return status
    return "censored" if status == "timeout" else "failed_final"


def clock_matches(nvml, clock, target, tolerance=0):
    target = number(target)
    if target is None or not math.isfinite(target):
        return False
    readings = (number(nvml.get(f"{clock}_clock_{bound}_mhz")) for bound in ("min", "max"))
    return all(value is not None and math.isfinite(value) and abs(value - target) <= tolerance for value in readings)


def validity(status, contaminated=False, concurrency_unknown=False, nvml=None, expect_sm_clock=None,
             region_s=None, min_region_s=None, expect_power_limit_mw=None, nvml_expected=True, *,
             expect_mem_clock=None, sm_clock_tolerance=0, mem_clock_tolerance=0):
    """(valid, reasons): valid é True, False ou None (desconhecido, conta como inválido na análise)."""
    nvml = nvml or {}
    reasons = []
    if status != "ok":
        reasons.append("status")
    if truth(contaminated):
        reasons.append("contaminated")
    if concurrency_unknown:
        reasons.append("concurrency_unknown")
    if status == "ok" and nvml_expected:
        samples = number(nvml.get("n_samples_in_region"))
        if not samples:
            reasons.append("no_samples")
        else:
            if expect_sm_clock is not None and not clock_matches(nvml, "sm", expect_sm_clock, sm_clock_tolerance):
                reasons.append("sm_clock")
            mem_min, mem_max = number(nvml.get("mem_clock_min_mhz")), number(nvml.get("mem_clock_max_mhz"))
            if expect_mem_clock is not None and not clock_matches(nvml, "mem", expect_mem_clock, mem_clock_tolerance):
                reasons.append("mem_clock")
            elif mem_min is not None and mem_max is not None and mem_max - mem_min > MEM_CLOCK_TOLERANCE * mem_max:
                reasons.append("mem_clock")
            limit = number(nvml.get("enforced_power_limit_mw"))
            if expect_power_limit_mw is not None and limit is not None and limit != number(expect_power_limit_mw):
                reasons.append("power_limit")
    if status == "ok" and min_region_s is not None:
        region = number(region_s)
        if region is None or not math.isfinite(region) or region < 0.95 * float(min_region_s):
            reasons.append("region_short")
    if not reasons:
        return True, []
    definite = [r for r in reasons if r not in UNKNOWN_REASONS]
    return (False if definite else None), reasons


def attempt_valid(attempt):
    return attempt.get("status") == "ok" and truth(attempt.get("valid"))


def row_done(attempts):
    """DEC-041 encerra um tratamento inválido por instrumentação em duas sessões."""
    if any(attempt_valid(a) or a["status"] in OUTCOMES + FINAL_FAILURES for a in attempts):
        return True
    invalid_sessions = {a["session"] for a in attempts if a["status"] == "ok" and not attempt_valid(a)}
    return len(invalid_sessions) >= MAX_INSTRUMENT_SESSIONS


# Critério de aceitação de cada aplicação (DEC-041; docs/09, seção 2). Fletcher: o do comparador original
# (scripts/compare_fp.py: erro absoluto relativo ao máximo de |referência| acumulado ao longo dos planos z), nos campos
# p e q, só no domínio físico (DEC-046): na borda (halo e camada absorvente), a referência tem valores ínfimos que
# um formato reduzido zera, e o critério sobre a malha inteira, que segue registrado, dava 1 mesmo com a onda certa.
# HotSpot3D: a tolerância do modelo, 0,001 K.
ACCEPTANCE = {"hotspot3d": ("max_abs_error", 0.001), "fletcher": ("max_abs_error_rel_running_plane_max_interior", 0.1)}


def acceptance(application, metrics):
    """Se as métricas de um campo (saída do stencil_compare) passam no critério da aplicação."""
    if metrics.get("error") or metrics.get("nonfinite_candidate") or metrics.get("nonfinite_reference"):
        return False
    if not number(metrics.get("n_compared")):
        return False  # nada comparado não é erro zero
    key, limit = ACCEPTANCE[application]
    value = number(metrics.get(key))
    return value is not None and math.isfinite(value) and value <= limit
