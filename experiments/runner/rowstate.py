"""Validade de cada execução e estado de cada linha do desenho (DEC-041).

Uma única regra, usada pelo executor (run_experiment.py), pela cadeia de jobs (slurm/shards.py) e gravada em runs.csv
para a análise (docs/09, seção 3): ninguém recalcula a validade por conta própria. Só biblioteca padrão, porque
shards.py roda no nó sem o contêiner.

Taxonomia das tentativas (docs/09, seção 4):
- falha do instrumento (status ok, mas clock fora da trava, contaminação, sem amostras...): repete na mesma sessão, até
  max_attempts, e em no máximo MAX_INSTRUMENT_SESSIONS sessões;
- falha do tratamento (tempo-limite, erro do programa): uma tentativa por sessão; na segunda, vira final:
  `censored` (tempo-limite) ou `failed_final` (erro);
- resultados da combinação, não falhas: `resource_unavailable` (não cabe na memória) e `domain_unsupported`.
"""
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
    """Status da tentativa na taxonomia do desenho v2 e o detalhe da falha: o status original do programa ou, quando o
    executor nem conseguiu lançar o programa, o erro do lançamento (DEC-046: na conferência na tupi4, o log da sentinela
    só dizia "código None")."""
    if timed_out:
        return "timeout", ""
    if launch_error:
        return "failed", f"launch_error: {launch_error}"
    if exit_code == 5:
        return "resource_unavailable", ""
    if exit_code == 6:
        return "domain_unsupported", ""
    if status in ("ok",) + OUTCOMES:
        return status, ""
    return "failed", status or "no_result"


def finalize_status(status, previous):
    """Na segunda falha do tratamento (contando as tentativas anteriores da linha), o status vira final."""
    if status not in TREATMENT_FAILURES:
        return status
    earlier = sum(1 for a in previous if a.get("status") in TREATMENT_FAILURES)
    if earlier + 1 < MAX_TREATMENT_ATTEMPTS:
        return status
    return "censored" if status == "timeout" else "failed_final"


def validity(status, contaminated=False, concurrency_unknown=False, nvml=None, expect_sm_clock=None,
             region_s=None, min_region_s=None, expect_power_limit_mw=None, nvml_expected=True):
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
            sm_min, sm_max = number(nvml.get("sm_clock_min_mhz")), number(nvml.get("sm_clock_max_mhz"))
            if expect_sm_clock is not None and not (sm_min == sm_max == number(expect_sm_clock)):
                reasons.append("sm_clock")
            mem_min, mem_max = number(nvml.get("mem_clock_min_mhz")), number(nvml.get("mem_clock_max_mhz"))
            if mem_min is not None and mem_max is not None and mem_max - mem_min > MEM_CLOCK_TOLERANCE * mem_max:
                reasons.append("mem_clock")
            limit = number(nvml.get("enforced_power_limit_mw"))
            if expect_power_limit_mw is not None and limit is not None and limit != number(expect_power_limit_mw):
                reasons.append("power_limit")
    if status == "ok" and min_region_s is not None:
        region = number(region_s)
        if region is not None and region < 0.95 * float(min_region_s):
            reasons.append("region_short")
    if not reasons:
        return True, []
    definite = [r for r in reasons if r not in UNKNOWN_REASONS]
    return (False if definite else None), reasons


def attempt_valid(attempt):
    """Validade de uma linha de runs.csv: a coluna `valid` (desenho v2) ou, em campanhas anteriores, a regra antiga
    (status ok, sem contaminação e clock SM como esperado)."""
    if "valid" in attempt and attempt.get("valid") not in (None, ""):
        return truth(attempt["valid"])
    if "valid" in attempt:
        return False  # desconhecido
    return (attempt.get("status") == "ok" and not truth(attempt.get("contaminated"))
            and str(attempt.get("sm_clock_as_expected")).lower() != "false")


def row_done(attempts, retry_failed=True, max_attempts=3):
    """Se a linha do desenho já tem destino final, dadas as suas tentativas registradas (na ordem do arquivo)."""
    if not attempts:
        return False
    if not retry_failed:
        return True  # sem --retry-failed, qualquer tentativa registrada encerra a linha (comportamento anterior)
    for a in attempts:
        if a.get("status") in OUTCOMES + FINAL_FAILURES:
            return True
        if a.get("status") == "ok" and attempt_valid(a):
            return True
    if sum(1 for a in attempts if a.get("status") in TREATMENT_FAILURES) >= MAX_TREATMENT_ATTEMPTS:
        return True  # campanhas anteriores ao status final: duas falhas do tratamento encerram a linha
    invalid = [a for a in attempts if a.get("status") == "ok" and not attempt_valid(a)]
    sessions = {a.get("session", "") for a in invalid}
    return len(sessions) >= MAX_INSTRUMENT_SESSIONS or len(invalid) >= MAX_INSTRUMENT_SESSIONS * max(1, int(max_attempts))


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
    if number(metrics.get("n_compared")) == 0:
        return False  # nada comparado não é erro zero
    key, limit = ACCEPTANCE[application]
    value = number(metrics.get(key))
    return value is not None and math.isfinite(value) and value <= limit


def new_failure(status, valid):
    """Se a tentativa final de uma linha nesta sessão conta para a parada por falhas seguidas: só falhas novas
    (a primeira falha do tratamento) e medições inválidas. Falhas já conhecidas (finais) e resultados não contam."""
    if status in OUTCOMES + FINAL_FAILURES:
        return False
    if status == "ok":
        return valid is not True
    return True
