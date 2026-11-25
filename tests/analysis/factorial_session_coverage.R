# Cobertura dos IC de 95% da razão contra FP64 quando blocos atômicos ficam aninhados em sessões (model.R, bootstrap.R).
# Conjuntos sintéticos independentes (sementes 2001..2000+n, fixadas antes de rodar): S sessões com K blocos inteiros cada,
# 3 estratégias × 2 cargas, efeitos de sessão, bloco, interação estratégia × sessão e resíduo conhecidos. Cada conjunto
# contribui com um intervalo (fp16s contra fp64 na primeira carga). Para comparação, o mesmo conjunto é analisado com uma
# sessão por bloco (o tratamento anterior, que supõe blocos independentes).
# Uso: Rscript tests/analysis/factorial_session_coverage.R <raiz do repositório> [n=40] [sessões=5] [blocos_por_sessão=3]
args <- commandArgs(trailingOnly = TRUE)
root <- normalizePath(args[1])
n_sim <- if (length(args) >= 2) as.integer(args[2]) else 40L
sessions <- if (length(args) >= 3) as.integer(args[3]) else 5L
per_session <- if (length(args) >= 4) as.integer(args[4]) else 3L
source(file.path(root, "analysis", "factorial", "modules.R"))
load_factorial_modules(root)
fix_locale()
plan <- load_plan(file.path(root, "experiments", "precision-tradeoff", "analysis-plan.json"))
plan$bootstrap$resamples <- 2000L

SIGMA <- c(sessao = 0.006, bloco = 0.003, interacao = 0.003, residuo = 0.003)
CELLS <- tidyr::crossing(precision = c("fp64", "fp32", "fp16s"), workload_id = c("w1", "w2")) %>%
  mutate(log_mu = log(1e-3) + case_when(precision == "fp32" ~ log(0.6), precision == "fp16s" ~ log(0.45), TRUE ~ 0) +
           ifelse(workload_id == "w2", log(2), 0))

simulate <- function(seed) {
  set.seed(seed)
  blocks <- tibble(replicate = seq_len(sessions * per_session), sessao = rep(seq_len(sessions), each = per_session))
  a <- rnorm(sessions, 0, SIGMA["sessao"])
  b <- rnorm(nrow(blocks), 0, SIGMA["bloco"])
  g <- matrix(rnorm(sessions * nrow(CELLS), 0, SIGMA["interacao"]), sessions)
  d <- tidyr::crossing(blocks, CELLS %>% mutate(cell = row_number())) %>%
    group_by(replicate) %>% slice_sample(prop = 1) %>% ungroup() %>%
    mutate(row_id = row_number(), run_order = row_id, node = "n1", application = "hotspot3d", start_temp_c = NA_real_,
           session_label = paste0("campanha/", sessao),
           kernel_time_per_sim_s = exp(log_mu + a[sessao] + b[replicate] + g[cbind(sessao, cell)] +
                                         rnorm(n(), 0, SIGMA["residuo"])))
  d
}

covers <- function(t, truth) nrow(t) == 1 && t$ic95_inf <= truth && truth <= t$ic95_sup
component <- function(vc, name) vc$dp[vc$componente == name]
truth <- exp(CELLS$log_mu[CELLS$precision == "fp16s" & CELLS$workload_id == "w1"] -
               CELLS$log_mu[CELLS$precision == "fp64" & CELLS$workload_id == "w1"])
rows <- list()
for (s in seq_len(n_sim)) {
  d <- simulate(2000 + s)
  pick <- function(t) t %>% filter(precision == "fp16s", referencia == "fp64", workload_id == "w1")
  mi <- fit_time_model(d)
  legacy <- d %>% mutate(session_label = paste0("campanha/b", replicate))
  mi_legacy <- fit_time_model(legacy)
  vc <- variance_components(mi)
  rows[[s]] <- tibble(
    semente = 2000 + s, estrutura = mi$structure, modelo = mi$kind, gl = unname(mi$df[1]),
    log_razao = pick(model_ratios(mi, "fp64", plan))$log_razao,
    dp_interacao = component(vc, "sessao_celula"), dp_residuo = component(vc, "residuo"),
    cobre_modelo = covers(pick(model_ratios(mi, "fp64", plan)), truth),
    cobre_bootstrap = covers(pick(bootstrap_ratios(d, "kernel_time_per_sim_s", "fp64", plan)), truth),
    cobre_modelo_blocos_independentes = covers(pick(model_ratios(mi_legacy, "fp64", plan)), truth),
    cobre_bootstrap_blocos_independentes = covers(pick(bootstrap_ratios(legacy, "kernel_time_per_sim_s", "fp64", plan)), truth))
}
r <- bind_rows(rows)
# A regra de sessões com as componentes verdadeiras prevê o erro-padrão do contraste; comparado à dispersão observada das
# estimativas entre conjuntos independentes.
truth_vc <- tibble(componente = c("sessao_celula", "residuo"), dp = SIGMA[c("interacao", "residuo")])
rule <- session_rule(truth_vc, nrow(CELLS), plan, sessions = sessions, per_session = per_session)
cat(jsonlite::toJSON(list(n = nrow(r), sessoes = sessions, blocos_por_sessao = per_session,
                          ep_previsto = rule$ep, dp_estimativas = sd(r$log_razao),
                          dp_interacao_medio = mean(r$dp_interacao), dp_residuo_medio = mean(r$dp_residuo),
                          estruturas = as.list(table(r$estrutura)), modelos = as.list(table(r$modelo)),
                          gl = as.list(table(r$gl)), modelo = sum(r$cobre_modelo), bootstrap = sum(r$cobre_bootstrap),
                          modelo_blocos_independentes = sum(r$cobre_modelo_blocos_independentes),
                          bootstrap_blocos_independentes = sum(r$cobre_bootstrap_blocos_independentes)),
                     auto_unbox = TRUE, digits = NA), "\n")
