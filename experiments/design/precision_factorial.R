#!/usr/bin/env Rscript
# Experimento fatorial único (docs/06, DEC-031): aplicação × estratégia × carga, com o mesmo número de réplicas em toda
# combinação e as mesmas condições de medição (a mesma trava de clock e o mesmo aquecimento, na plataforma).
# DEC-037: 15 réplicas no conjunto full, por solicitação do usuário; smoke continua com duas.
#
# Uso: Rscript experiments/design/precision_factorial.R [--set full|smoke] [--replicates R] [saida.csv]
#   full: todas as estratégias. HotSpot3D nos domínios cúbicos de COMMON_N e HOTSPOT_EXTRA_N e nas duas cargas do Rodinia;
#         Fletcher nos domínios de COMMON_N. Os maiores valores são os maiores domínios em que o FP64 cabe na GPU medida.
#   smoke: poucas linhas, para testar a automação de ponta a ponta em minutos, inclusive os maiores domínios do experimento
#          (uma vez, com as estratégias de maior memória). Os dados de um teste não entram na análise.
#
# Blocos: cada réplica é um bloco completo, com ordem sorteada dentro do bloco, e os blocos rodam em sequência. Se a campanha
# for interrompida, as réplicas já feitas estão inteiras e comparáveis. O erro numérico é determinístico: ele é medido só na
# réplica 1 (coluna accuracy), depois da região medida e fora dela.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(jsonlite)
  library(digest)
})

args <- commandArgs(trailingOnly = TRUE)
opt <- function(name, default = NULL) {
  i <- match(name, args)
  if (is.na(i)) default else args[i + 1]
}
set_name <- opt("--set", "full")
stopifnot(set_name %in% c("full", "smoke"))
replicas <- as.integer(opt("--replicates", if (set_name == "smoke") "2" else "15"))
positional <- args[!args %in% c("--set", "--replicates") & !args %in% c(opt("--set"), opt("--replicates"))]
script <- normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
out <- if (length(positional) >= 1) positional[1] else
  file.path(dirname(script), if (set_name == "smoke") "precision_factorial_smoke.csv" else "precision_factorial.csv")

RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
seed <- 20261110L
set.seed(seed)

HOTSPOT <- c("fp64", "oz64", "fp32", "fp32d", "fp32dsr", "q32d", "fp16", "fp16a32", "fp16s", "fp16d", "fp16dsr", "bf16", "bf16a32", "bf16s", "bf16d", "bf16dsr",
             "q16d", "q16dsr", "q12dsr", "fp8e4m3s", "fp8e4m3d", "fp8e4m3dsr", "fp8e5m2s", "fp8e5m2d", "fp8e5m2dsr", "q8d", "q8dsr",
             "fp7e3m3d", "fp7e3m3dsr", "fp6e3m2d", "fp6e3m2dsr", "fp6e2m3d", "fp6e2m3dsr", "fp5e3m1d", "fp5e3m1dsr", "fp5e2m2d", "fp5e2m2dsr", "fp4e2m1d", "fp4e2m1dsr",
             "q6dsr", "q5dsr", "q4dsr")
FLETCHER <- c("fp64", "dw32", "fp32", "fp32mbf16", "q32", "bf16", "bf16s", "bf16smbf16", "bf16ssr", "fp16s", "fp16smbf16", "fp16ssr", "q16", "q16sr", "q12sr",
              "fp8e4m3s", "fp8e4m3z", "fp8e4m3zsr", "fp8e5m2s", "fp8e5m2z", "fp8e5m2zsr", "q8", "q8sr",
              "fp7e3m3z", "fp7e3m3zsr", "fp6e3m2z", "fp6e3m2zsr", "fp6e2m3z", "fp6e2m3zsr", "fp5e3m1z", "fp5e3m1zsr", "fp5e2m2z", "fp5e2m2zsr", "fp4e2m1z", "fp4e2m1zsr",
              "q6sr", "q5sr", "q4sr")
stopifnot(length(HOTSPOT) == 42, length(FLETCHER) == 38, !anyDuplicated(HOTSPOT), !anyDuplicated(FLETCHER))
COMMON_N <- c(120, 184, 248, 312, 376, 440, 504, 536)
HOTSPOT_EXTRA_N <- c(632, 760, 888, 984)
RODINIA <- c("hs3d-512x512x8-s20000", "hs3d-1024x1024x32-s2000")

if (set_name == "smoke") {
  HOTSPOT <- c("fp64", "oz64", "fp32", "q32d", "fp16dsr", "fp8e4m3s")
  FLETCHER <- c("fp64", "dw32", "fp32", "fp16s", "q8sr")
  COMMON_N <- c(120, 152)
  HOTSPOT_EXTRA_N <- numeric(0)
  RODINIA <- "hs3d-512x512x8-s20000"
}
hot_workloads <- c(sprintf("hs3d-c%d", c(COMMON_N, HOTSPOT_EXTRA_N)), RODINIA)
fl_workloads <- sprintf("fl-tti-c%d-a16-t0.5", COMMON_N)

cells <- bind_rows(crossing(application = "hotspot3d", precision = HOTSPOT, workload_id = hot_workloads),
                   crossing(application = "fletcher", precision = FLETCHER, workload_id = fl_workloads))
grid <- crossing(cells, replicate = seq_len(replicas))
if (set_name == "smoke") {
  grid <- bind_rows(grid, tibble(application = c("hotspot3d", "hotspot3d", "fletcher", "fletcher"), precision = c("fp64", "oz64", "fp64", "dw32"),
                                 workload_id = c("hs3d-c984", "hs3d-c984", "fl-tti-c536-a16-t0.5", "fl-tti-c536-a16-t0.5"), replicate = 1L))
}
design <- grid %>%
  mutate(accuracy = as.integer(replicate == 1L), expected_fit = TRUE) %>%
  arrange(application, precision, workload_id, replicate) %>%
  mutate(design_row = row_number()) %>%
  group_by(replicate) %>% slice_sample(prop = 1) %>% ungroup() %>%
  arrange(replicate) %>%
  mutate(run_order = row_number(), seed = seed) %>%
  select(run_order, seed, application, precision, workload_id, replicate, accuracy, expected_fit, design_row)

write_csv(design, out)
meta <- list(
  generator = "experiments/design/precision_factorial.R",
  generator_sha256 = digest(file = script, algo = "sha256"),
  output = basename(out), output_sha256 = digest(file = out, algo = "sha256"),
  status = "pedido do usuário em 09/11/2026 (docs/06, DEC-031; réplicas atualizadas na DEC-037)",
  set = set_name, seed = seed, rng_kind = as.list(RNGkind()), r_version = R.version.string, replicates = replicas,
  factors = list(application = c("hotspot3d", "fletcher"),
                 strategy = list(hotspot3d = HOTSPOT, fletcher = FLETCHER),
                 workload = list(hotspot3d = hot_workloads, fletcher = fl_workloads)),
  n_runs = nrow(design), n_accuracy_runs = sum(design$accuracy),
  blocking = "réplica: blocos completos em sequência",
  randomization = "completa dentro de cada réplica (slice_sample por bloco)",
  created_utc = format(Sys.time(), tz = "UTC", usetz = TRUE))
write_json(meta, sub("\\.csv$", ".meta.json", out), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("%d execuções em %d réplicas (%d linhas por réplica; %d com acurácia) -> %s\n", nrow(design), replicas, nrow(cells), sum(design$accuracy), out))
