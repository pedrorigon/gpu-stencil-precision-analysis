#!/usr/bin/env Rscript
# Desenho do piloto v2 do HotSpot3D: mesmo fatorial do piloto (precisão x workload, 3 replicações, ordem
# completamente aleatorizada), agora com os workloads longos da DEC-020 (b); o aquecimento por tempo (a) e os
# controles de ambiente (DEC-021) vêm da configuração de plataforma. Gerado por código; nunca editar o CSV.
#
# Uso: Rscript experiments/design/hotspot3d_pilot_v2.R [saida.csv]
# Saída: CSV do desenho + <saida>.meta.json (semente, RNG, versões, hashes) para reconstrução exata.
#
# Unidade experimental: uma execução independente do programa (processo novo). As 3 replicações
# servem para validar o método e estimar a variabilidade inicial; não substituem as 20 previstas na
# Etapa 1 para as campanhas principais (docs/02 §8, docs/06 DEC-009).
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(jsonlite)
  library(digest)
})

args <- commandArgs(trailingOnly = TRUE)
script <- normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
out <- if (length(args) >= 1) args[1] else file.path(dirname(script), "hotspot3d_pilot_v2.csv")

# Gerador e semente explícitos: o algoritmo de sample() mudou no R 3.6.0 ("Rejection"); fixar o
# RNGkind garante que o mesmo desenho seja reconstruído em outras versões do R.
RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
seed <- 20261031L
set.seed(seed)

fatores <- list(
  application = "hotspot3d",
  precision   = c("fp64", "fp32"),
  workload_id = c("hs3d-512x512x8-s20000", "hs3d-1024x1024x32-s2000")  # experiments/workloads/hotspot3d/workloads.csv
)
replicas <- 3L

design <- expand_grid(!!!fatores, replicate = seq_len(replicas)) %>%
  mutate(design_row = row_number()) %>%
  slice_sample(prop = 1) %>%
  mutate(run_order = row_number(), seed = seed, .before = 1)

write_csv(design, out)

meta <- list(
  generator = "experiments/design/hotspot3d_pilot_v2.R",
  generator_sha256 = digest(file = script, algo = "sha256"),
  output = basename(out),
  output_sha256 = digest(file = out, algo = "sha256"),
  seed = seed,
  rng_kind = as.list(RNGkind()),
  r_version = R.version.string,
  packages = lapply(c(dplyr = "dplyr", tidyr = "tidyr", readr = "readr"), function(p) as.character(packageVersion(p))),
  factors = fatores,
  replicates = replicas,
  n_runs = nrow(design),
  randomization = "completa: permutação uniforme de todas as execuções (slice_sample(prop = 1))",
  created_utc = format(Sys.time(), tz = "UTC", usetz = TRUE)
)
write_json(meta, sub("\\.csv$", ".meta.json", out), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("%d execuções -> %s (sha256 %s)\n", nrow(design), out, meta$output_sha256))
