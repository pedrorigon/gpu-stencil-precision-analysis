# Cobertura dos IC de 95% da razão contra FP64 (modelo misto e bootstrap de blocos) em conjuntos sintéticos
# independentes, sem anomalias, com sementes fixadas antes de rodar (1001..1000+n). Cada conjunto contribui com um único
# intervalo (fp16s contra fp64 na menor carga do HotSpot3D), então as n coberturas são independentes.
# Uso: Rscript tests/analysis/factorial_coverage.R <raiz do repositório> [n=40] [blocos=10]
args <- commandArgs(trailingOnly = TRUE)
root <- normalizePath(args[1])
n_sim <- if (length(args) >= 2) as.integer(args[2]) else 40L
blocks <- if (length(args) >= 3) as.integer(args[3]) else 10L
source(file.path(root, "analysis", "factorial", "modules.R"))
load_factorial_modules(root)
source(file.path(root, "tests", "analysis", "fixtures", "simulate_runs.R"))
fix_locale()
plan <- load_plan(file.path(root, "experiments", "precision-tradeoff", "analysis-plan.json"))
contract_path <- file.path(root, "analysis", "factorial", "columns.csv")
contract <- read_contract(contract_path)
strategies <- SIM_STRATEGIES %>% filter(application == "hotspot3d", precision %in% c("fp64", "fp32", "fp16s"))
workloads <- SIM_WORKLOADS %>% filter(application == "hotspot3d") %>% arrange(cells) %>% slice(1:2)
target <- workloads$workload_id[1]
tmp <- tempfile("cobertura_")
rows <- list()
for (s in seq_len(n_sim)) {
  sim <- simulate_factorial(seed = 1000 + s, blocks = blocks, nodes = "n1", blocks_per_session = 1, clean = TRUE,
                            strategies = strategies, workloads = workloads)
  dir <- file.path(tmp, s)
  write_simulation(sim, dir, contract_path)
  runs <- suppressMessages(qc_apply(read_runs(file.path(dir, "runs_all.csv"), contract))$runs)
  primary <- select_attempts(runs)$primary
  mi <- fit_time_model(primary)
  m <- model_ratios(mi, "fp64", plan) %>% filter(precision == "fp16s", workload_id == target)
  b <- bootstrap_ratios(primary, "kernel_time_per_sim_s", "fp64", plan) %>% filter(precision == "fp16s", workload_id == target)
  truth <- sim$truth %>% filter(referencia == "fp64", precision == "fp16s", workload_id == target) %>% pull(razao_verdadeira)
  rows[[s]] <- tibble(semente = 1000 + s, verdade = truth, modelo = mi$kind,
                      cobre_modelo = m$ic95_inf <= truth & truth <= m$ic95_sup,
                      cobre_bootstrap = b$ic95_inf <= truth & truth <= b$ic95_sup,
                      erro_log = log(m$razao / truth))
}
unlink(tmp, recursive = TRUE)
r <- bind_rows(rows)
cat(jsonlite::toJSON(list(n = nrow(r), blocos = blocks, modelo = sum(r$cobre_modelo), bootstrap = sum(r$cobre_bootstrap),
                          modelos_ajustados = as.list(table(r$modelo)), erro_log_medio = mean(r$erro_log)),
                     auto_unbox = TRUE, digits = NA), "\n")
