#!/usr/bin/env Rscript
# Desenho da varredura de estratégias e malhas cúbicas (docs/06, DEC-028), gerado por GPU a partir da memória dela:
# todas as estratégias × N = 120, 152, ... (+32) até não caber, mais a primeira malha que não cabe (uma vez, para
# registrar o limite). Também os quatro workloads do estudo principal, para comparar com a campanha anterior.
#
# Uso: Rscript experiments/design/precision_cubic.R --memory-mib 24564 [--replicates 3] [saida.csv]
#
# Blocos: cada replicação é um bloco completo, em ordem aleatória dentro do bloco, e os blocos rodam em sequência; se a
# campanha for interrompida, as replicações já feitas estão inteiras. A variabilidade medida na campanha anterior (CV
# mediano de 0,04%) sustenta usar menos de 20 replicações nesta varredura (DEC-028).
#
# Acurácia (coluna accuracy): só na replicação 1, porque o estado é determinístico, e onde a referência FP64 cabe. No
# HotSpot3D, até N = 504 e em N = 760 e 984; comparar estados de bilhões de células em todas as malhas não muda a conclusão.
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
memory_mib <- as.numeric(opt("--memory-mib"))
if (is.na(memory_mib) || length(memory_mib) == 0) stop("--memory-mib é obrigatório")
replicas <- as.integer(opt("--replicates", "3"))
positional <- args[!args %in% c("--memory-mib", "--replicates") & !args %in% c(opt("--memory-mib"), opt("--replicates"))]
script <- normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
out <- if (length(positional) >= 1) positional[1] else
  file.path(dirname(script), sprintf("precision_cubic_%dmib.csv", as.integer(memory_mib)))
root <- dirname(dirname(dirname(script)))

RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
seed <- 20261108L
set.seed(seed)
memory <- memory_mib * 2^20

# Bytes de armazenamento por célula (experiments/runner/common.py, PRECISIONS). HotSpot3D: 3 arrays de estado.
hs <- tribble(
  ~precision, ~bytes,
  "fp64", 8, "oz64", 8,
  "fp32", 4, "fp32d", 4, "fp32dsr", 4, "q32d", 4,
  "fp16s", 2, "bf16s", 2, "fp16", 2, "fp16a32", 2, "bf16", 2, "bf16a32", 2, "fp16d", 2, "fp16dsr", 2, "bf16d", 2, "bf16dsr", 2,
  "q16d", 2, "q16dsr", 2, "q12dsr", 2,
  "fp8e4m3s", 1, "fp8e5m2s", 1, "fp8e4m3d", 1, "fp8e4m3dsr", 1, "fp8e5m2d", 1, "fp8e5m2dsr", 1,
  "fp7e3m3d", 1, "fp7e3m3dsr", 1, "fp6e2m3d", 1, "fp6e2m3dsr", 1, "fp6e3m2d", 1, "fp6e3m2dsr", 1,
  "fp5e2m2d", 1, "fp5e2m2dsr", 1, "fp5e3m1d", 1, "fp5e3m1dsr", 1, "fp4e2m1d", 1, "fp4e2m1dsr", 1,
  "q8d", 1, "q8dsr", 1, "q6dsr", 1, "q5dsr", 1, "q4dsr", 1)
# Fletcher: bytes por ponto de um valor do campo e do modelo; 4 valores de campo e 10 do modelo, mais o buffer de saída.
fl <- tribble(
  ~precision, ~field, ~model,
  "fp64", 8, 8, "fp32", 4, 4, "fp16s", 2, 4, "bf16s", 2, 4, "bf16", 2, 2,
  "fp8e4m3s", 1, 4, "fp8e5m2s", 1, 4, "fp32mbf16", 4, 2, "fp16smbf16", 2, 2, "bf16smbf16", 2, 2, "fp16ssr", 2, 4, "bf16ssr", 2, 4)

hs_w <- read_csv(file.path(root, "workloads/hotspot3d/workloads_cubic.csv"), show_col_types = FALSE) %>%
  transmute(workload_id, n = nx, cells = as.numeric(nx)^3)
fl_w <- read_csv(file.path(root, "workloads/fletcher/workloads_cubic.csv"), show_col_types = FALSE) %>%
  transmute(workload_id, n = nx, cells = (as.numeric(nx) + 2 * (4 + absorb))^3)

first_beyond <- function(d) {  # todas as malhas que cabem na memória total e a primeira que não cabe
  d %>% arrange(n) %>% group_by(precision) %>%
    mutate(expected_fit = need <= memory, keep = expected_fit | lag(expected_fit, default = TRUE)) %>%
    ungroup() %>% filter(keep) %>% select(-keep)
}
hs_cells <- crossing(hs, hs_w) %>% mutate(need = 3 * bytes * cells) %>% first_beyond() %>%
  # fp32 e fp64 usam o kernel original, com índices int: a malha de 2^31 células é recusada antes (não é falta de memória)
  filter(!(precision %in% c("fp32", "fp64") & cells >= 2^31)) %>%
  mutate(application = "hotspot3d", accuracy_grid = n <= 504 | n %in% c(760, 984))
fl_cells <- crossing(fl, fl_w) %>% mutate(need = (10 * model + 4 * field + 4) * cells) %>% first_beyond() %>%
  mutate(application = "fletcher", accuracy_grid = TRUE)

# A referência FP64 precisa caber na mesma malha.
fp64_max <- function(d) max(d$n[d$precision == "fp64" & d$expected_fit])
hs_cells <- hs_cells %>% mutate(accuracy_grid = accuracy_grid & n <= fp64_max(hs_cells))
fl_cells <- fl_cells %>% mutate(accuracy_grid = accuracy_grid & n <= fp64_max(fl_cells))

study <- bind_rows(
  crossing(precision = hs$precision, workload_id = c("hs3d-512x512x8-s20000", "hs3d-1024x1024x32-s2000")) %>% mutate(application = "hotspot3d"),
  crossing(precision = fl$precision, workload_id = c("fl-tti-244-a16-t0.5", "fl-tti-344-a16-t0.3")) %>% mutate(application = "fletcher")
) %>% mutate(n = NA_real_, expected_fit = TRUE, accuracy_grid = TRUE)

cells <- bind_rows(select(hs_cells, application, precision, workload_id, n, expected_fit, accuracy_grid),
                   select(fl_cells, application, precision, workload_id, n, expected_fit, accuracy_grid), study)

design <- cells %>%
  crossing(replicate = seq_len(replicas)) %>%
  filter(expected_fit | replicate == 1L) %>%      # a malha que não cabe: uma vez só
  mutate(accuracy = as.integer(accuracy_grid & expected_fit & replicate == 1L)) %>%
  arrange(application, precision, workload_id, replicate) %>%
  mutate(design_row = row_number()) %>%
  group_by(replicate) %>% slice_sample(prop = 1) %>% ungroup() %>%
  arrange(replicate) %>%
  mutate(run_order = row_number(), seed = seed) %>%
  select(run_order, seed, application, precision, workload_id, replicate, accuracy, expected_fit, design_row)

write_csv(design, out)
meta <- list(
  generator = "experiments/design/precision_cubic.R",
  generator_sha256 = digest(file = script, algo = "sha256"),
  output = basename(out), output_sha256 = digest(file = out, algo = "sha256"),
  status = "pedido do usuário em 08/11/2026 (docs/06, DEC-028)",
  seed = seed, rng_kind = as.list(RNGkind()), r_version = R.version.string,
  memory_mib = memory_mib, replicates = replicas,
  strategies = list(hotspot3d = hs$precision, fletcher = fl$precision),
  largest_grid = cells %>% filter(expected_fit, !is.na(n)) %>% group_by(application, precision) %>%
    summarise(n = max(n), .groups = "drop") %>% as.data.frame(),
  n_runs = nrow(design), n_accuracy_runs = sum(design$accuracy),
  blocking = "replicação: blocos completos em sequência; GPU: uma campanha por plataforma",
  randomization = "completa dentro de cada replicação (slice_sample por bloco)",
  created_utc = format(Sys.time(), tz = "UTC", usetz = TRUE))
write_json(meta, sub("\\.csv$", ".meta.json", out), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("%d execuções (%d com acurácia; %d esperadas sem caber) -> %s\n", nrow(design), sum(design$accuracy),
            sum(!design$expected_fit), out))
print(cells %>% filter(expected_fit, !is.na(n)) %>% group_by(application, precision) %>% summarise(sizes = n(), max_n = max(n), .groups = "drop") %>%
        arrange(application, desc(max_n)) %>% as.data.frame())
