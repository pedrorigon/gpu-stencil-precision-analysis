#!/usr/bin/env Rscript
# Consolida os experimentos feitos no nó tupi5 (RTX 4090) num único conjunto de dados derivado, data/tupi5/ (Fase 2).
#
# Os dados brutos de cada campanha (data/raw/<campanha>/) ficam intactos: são a fonte auditável, com seus hashes. Este script
# só lê esses arquivos e grava um conjunto organizado, com uma linha por execução e a origem de cada linha:
#   execucoes.csv      execuções válidas selecionadas (uma por linha do desenho), com a coluna `experiment`
#   tentativas.csv     todas as tentativas registradas, inclusive repetições e malhas recusadas por falta de memória
#   desenho.csv        o desenho planejado de cada experimento e o estado de cada linha
#   limites_erro.csv, erro_evolucao_hotspot3d.csv, propagacao_erro.csv, erro_por_ponto_quantis.csv
#   clock_memoria_observado.csv, ambiente/, campanhas/, PROVENIENCIA.md, MANIFEST.sha256
#
# Regra de seleção: em cada campanha, a primeira tentativa válida (status ok, sem outro processo na GPU) de cada linha do
# desenho. As campanhas de continuação executam só linhas que a campanha de origem não registrou (verificado abaixo), então
# a união não tem conflito. Ficam de fora o piloto de validação da sessão (sem trava de clock) e as execuções da RTX 3070.
#
# Uso: Rscript analysis/consolidate_tupi5.R [raiz do repositório]
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(purrr)
  library(stringr)
  library(tibble)
  library(jsonlite)
})
args <- commandArgs(trailingOnly = TRUE)
ROOT <- normalizePath(if (length(args)) args[1] else ".")
RAW <- file.path(ROOT, "data", "raw")
OUTD <- file.path(ROOT, "data", "tupi5")

SOURCES <- tribble(
  ~experiment, ~campaign, ~design_id, ~role,
  "reference", "precision_study_tupi5_20261108T151205Z", "reference", "desenho completo",
  "scaling", "precision_cubic_24564mib_tupi5_20261108T190405Z", "scaling_core", "desenho de origem, interrompido",
  "scaling", "precision_cubic_24564mib_cont_tupi5_20261108T221831Z", "scaling_core", "linhas pendentes nas malhas comuns",
  "scaling", "precision_cubic_fletcher_ext_tupi5_20261108T194246Z", "scaling_fletcher_ext", "desenho de origem, interrompido",
  "scaling", "precision_cubic_fletcher_ext_cont_tupi5_20261108T221831Z", "scaling_fletcher_ext", "linhas pendentes nas malhas comuns",
  "variability", "precision_histogram_c248_tupi5_20261108T221831Z", "variability", "desenho completo")
EXCLUDED <- tribble(~campaign, ~reason,
  "precision_study_tupi5_20261108T144250Z", "piloto de validação da sessão no nó, sem trava de clock",
  "precision_study_pedrorigon_20261108T032842Z", "outra GPU (RTX 3070), fora do escopo desta versão")
LIMITS_CAMPAIGN <- "error_limits_tupi5_20261108T185634Z"      # a mais recente; cobre os workloads de referência e 120³, 184³, 248³
EVOLUTION_GLOB <- "accuracy_hs3d-512x512x8-s20000_tupi5_*"
PROPAGATION <- "propagation_tupi5_20261108T194246Z"
SESSION <- "session_tupi5_20261108T184711Z"
GRID_LIMIT <- c(hotspot3d = 984, fletcher = 536)              # maior malha em que todas as estratégias cabem (FP64 incluído)

read_raw <- function(campaign) {
  path <- file.path(RAW, campaign, "runs.csv")
  if (!file.exists(path)) return(tibble())
  read_csv(path, col_types = cols(.default = "c"), progress = FALSE) %>% mutate(source_campaign = campaign)
}
design_of <- function(campaign) {
  meta <- fromJSON(file.path(RAW, campaign, "campaign.json"), simplifyVector = FALSE)
  read_csv(file.path(RAW, campaign, "inputs", basename(meta$design_file)), col_types = cols(.default = "c"), progress = FALSE)
}

dir.create(OUTD, showWarnings = FALSE, recursive = TRUE)
for (d in c("ambiente", "campanhas")) dir.create(file.path(OUTD, d), showWarnings = FALSE)

# Tentativas e execuções selecionadas.
attempts <- pmap_dfr(SOURCES, function(experiment, campaign, design_id, role) read_raw(campaign) %>% mutate(experiment = experiment, design_id = design_id))
# Continuações não repetem linhas da campanha de origem.
overlap <- attempts %>% filter(status %in% c("ok", "resource_unavailable")) %>% distinct(design_id, design_row, source_campaign) %>%
  count(design_id, design_row) %>% filter(n > 1)
if (nrow(overlap)) stop("linhas do desenho registradas em mais de uma campanha: ", nrow(overlap))
selected <- attempts %>% filter(status == "ok", !(contaminated %in% c("True", "true", "TRUE"))) %>%
  mutate(attempt_n = as.integer(attempt), run_order_n = as.integer(run_order)) %>%
  group_by(source_campaign, run_order_n) %>% slice_min(attempt_n, n = 1, with_ties = FALSE) %>% ungroup() %>%
  select(-attempt_n, -run_order_n) %>%
  mutate(grid_n = as.integer(str_match(workload_id, "(?:fl-tti|hs3d)-c(\\d+)")[, 2]),
         common_grid = !is.na(grid_n) & grid_n <= GRID_LIMIT[application]) %>%
  arrange(experiment, application, precision, workload_id, as.integer(replicate))
write_csv(attempts, file.path(OUTD, "tentativas.csv"))
write_csv(selected, file.path(OUTD, "execucoes.csv"))

# Desenho planejado e estado de cada linha.
designs <- SOURCES %>% group_by(experiment, design_id) %>% summarise(origin = first(campaign), cont = list(campaign[-1]), .groups = "drop")
design_all <- pmap_dfr(designs, function(experiment, design_id, origin, cont) {
  d <- design_of(origin) %>% mutate(experiment = experiment, design_id = design_id)
  pending <- if (length(cont)) unlist(map(cont, ~ design_of(.x)$design_row)) else character()
  done <- selected %>% filter(design_id == !!design_id) %>% pull(design_row)
  nofit <- attempts %>% filter(design_id == !!design_id, status == "resource_unavailable") %>% pull(design_row)
  d %>% mutate(state = case_when(design_row %in% done ~ "executada",
                                 design_row %in% nofit ~ "recusada por memória",
                                 design_row %in% pending ~ "pendente",
                                 TRUE ~ "fora das malhas comuns"))
})
write_csv(design_all, file.path(OUTD, "desenho.csv"))

# Tabelas de acurácia.
file.copy(file.path(RAW, LIMITS_CAMPAIGN, "error_limits.csv"), file.path(OUTD, "limites_erro.csv"), overwrite = TRUE)
evol <- sort(Sys.glob(file.path(RAW, EVOLUTION_GLOB)), decreasing = TRUE)[1]
file.copy(file.path(evol, "accuracy_evolution.csv"), file.path(OUTD, "erro_evolucao_hotspot3d.csv"), overwrite = TRUE)
prop_tab <- file.path(ROOT, "results", PROPAGATION, "tables")
file.copy(file.path(prop_tab, "propagation_error_by_step.csv"), file.path(OUTD, "propagacao_erro.csv"), overwrite = TRUE)
file.copy(file.path(prop_tab, "pointwise_error_quantiles.csv"), file.path(OUTD, "erro_por_ponto_quantis.csv"), overwrite = TRUE)

# Clock de memória observado nas amostras NVML (as amostras por execução não vão para o conjunto consolidado).
clk_path <- file.path(OUTD, "clock_memoria_observado.csv")
samples <- selected %>% filter(experiment %in% c("reference", "variability")) %>% group_by(experiment) %>% slice_head(n = 40) %>% ungroup() %>%
  mutate(path = file.path(RAW, source_campaign, run_dir, "nvml_samples.csv")) %>% filter(file.exists(path))
if (nrow(samples)) {
  s <- map_dfr(samples$path, ~ read_csv(.x, show_col_types = FALSE, comment = "#", col_select = c("util_gpu_pct", "mem_clock_mhz"))) %>% filter(util_gpu_pct >= 99)
  write_csv(tibble(runs_read = nrow(samples), samples = nrow(s), mem_clock_median_mhz = median(s$mem_clock_mhz),
                   share_at_median = mean(s$mem_clock_mhz == median(s$mem_clock_mhz)), mem_clock_min_mhz = min(s$mem_clock_mhz),
                   mem_clock_max_mhz = max(s$mem_clock_mhz)), clk_path)
}

# Ambiente e metadados de cada campanha de origem.
env_src <- file.path(RAW, SOURCES$campaign[1], "environment", "start_1")
for (f in list.files(env_src, full.names = TRUE)) file.copy(f, file.path(OUTD, "ambiente", basename(f)), overwrite = TRUE)
file.copy(file.path(RAW, SESSION, "platform.json"), file.path(OUTD, "ambiente", "platform.json"), overwrite = TRUE)
for (c in SOURCES$campaign) {
  file.copy(file.path(RAW, c, "campaign.json"), file.path(OUTD, "campanhas", paste0(c, ".json")), overwrite = TRUE)
  m <- Sys.glob(file.path(RAW, c, "inputs", "*.meta.json"))
  if (length(m)) file.copy(m[1], file.path(OUTD, "campanhas", paste0(c, ".design.meta.json")), overwrite = TRUE)
}

# Proveniência legível.
summ <- selected %>% count(experiment, source_campaign, name = "selected") %>%
  left_join(attempts %>% count(source_campaign, name = "attempts"), by = "source_campaign") %>%
  left_join(SOURCES %>% select(campaign, role), by = c("source_campaign" = "campaign")) %>%
  left_join(selected %>% group_by(source_campaign) %>% summarise(commit = first(substr(build_git_commit, 1, 7)), .groups = "drop"), by = "source_campaign")
lines <- c("# Proveniência de data/tupi5/", "",
           sprintf("Gerado por `analysis/consolidate_tupi5.R` em %s, a partir de `data/raw/` (intacto).", format(Sys.time(), "%Y-%m-%d %H:%M %Z")), "",
           "## Experimentos e campanhas de origem", "",
           "| Experimento | Campanha de origem | Papel | Commit | Tentativas | Execuções selecionadas |", "|---|---|---|---|---|---|",
           sprintf("| %s | `%s` | %s | `%s` | %d | %d |", summ$experiment, summ$source_campaign, summ$role, summ$commit, summ$attempts, summ$selected), "",
           "## Campanhas fora deste conjunto", "", sprintf("- `%s`: %s.", EXCLUDED$campaign, EXCLUDED$reason), "",
           "## Regra de seleção", "",
           "Em cada campanha, a primeira tentativa válida (status `ok`, sem outro processo na GPU) de cada linha do desenho. As continuações",
           "executam só linhas não registradas pela campanha de origem; o script recusa consolidar se uma linha aparecer em duas campanhas.",
           sprintf("Malhas comuns (`common_grid`): N <= %d no HotSpot3D e N <= %d no Fletcher, onde todas as estratégias cabem.", GRID_LIMIT[["hotspot3d"]], GRID_LIMIT[["fletcher"]]),
           sprintf("Limites de erro: `%s`. Evolução temporal: `%s`. Propagação: `%s`.", LIMITS_CAMPAIGN, basename(evol), PROPAGATION))
writeLines(lines, file.path(OUTD, "PROVENIENCIA.md"))

digest_sha256 <- function(f) strsplit(system2("sha256sum", shQuote(f), stdout = TRUE), " ")[[1]][1]
files <- setdiff(list.files(OUTD, recursive = TRUE), "MANIFEST.sha256")
sums <- vapply(file.path(OUTD, files), function(f) digest_sha256(f), "")
writeLines(sprintf("%s  %s", sums, files), file.path(OUTD, "MANIFEST.sha256"))
cat(sprintf("data/tupi5: %d execuções selecionadas, %d tentativas, %d linhas de desenho\n", nrow(selected), nrow(attempts), nrow(design_all)))
