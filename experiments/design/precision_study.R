#!/usr/bin/env Rscript
# Desenho PROPOSTO do estudo principal (docs/06, DEC-009; aprovação humana pendente): por GPU, todas as
# estratégias de precisão implementadas em cada aplicação (DEC-004) × dois workloads por aplicação × 20
# replicações (Etapa 1, slide 12), em ordem completamente aleatorizada. A GPU é um fator de bloco entre
# campanhas: o mesmo desenho roda inteiro em cada plataforma. Gerado por código; nunca editar o CSV.
#
# Uso: Rscript experiments/design/precision_study.R [saida.csv]
# Saída: CSV do desenho + <saida>.meta.json (semente, RNG, versões, hashes) para reconstrução exata.
#
# Unidade experimental: uma execução independente do programa (processo novo). Os resultados numéricos são
# determinísticos (estado final idêntico entre replicações): as replicações servem aos tempos; a acurácia é
# verificada em todas.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(jsonlite)
  library(digest)
})

args <- commandArgs(trailingOnly = TRUE)
script <- normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
out <- if (length(args) >= 1) args[1] else file.path(dirname(script), "precision_study.csv")

# Gerador e semente explícitos (o algoritmo de sample() mudou no R 3.6.0).
RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
seed <- 20261101L
set.seed(seed)

# Estratégias: experiments/runner/common.py (PRECISIONS); workloads: experiments/workloads/<aplicação>/workloads.csv.
fatores <- list(
  hotspot3d = list(
    precision = c("fp64", "fp32", "fp16s", "bf16s", "fp16", "fp16a32", "bf16", "bf16a32", "fp8e4m3s", "fp8e5m2s"),
    workload_id = c("hs3d-512x512x8-s20000", "hs3d-1024x1024x32-s2000")),
  fletcher = list(
    precision = c("fp64", "fp32", "fp16s", "bf16s", "bf16"),
    workload_id = c("fl-tti-244-a16-t0.5", "fl-tti-344-a16-t0.3"))
)
replicas <- 20L

design <- bind_rows(lapply(names(fatores), function(app) {
  expand_grid(application = app, precision = fatores[[app]]$precision, workload_id = fatores[[app]]$workload_id,
              replicate = seq_len(replicas))
})) %>%
  mutate(design_row = row_number()) %>%
  slice_sample(prop = 1) %>%
  mutate(run_order = row_number(), seed = seed, .before = 1)

write_csv(design, out)

meta <- list(
  generator = "experiments/design/precision_study.R",
  generator_sha256 = digest(file = script, algo = "sha256"),
  output = basename(out),
  output_sha256 = digest(file = out, algo = "sha256"),
  status = "PROPOSTO (docs/06, DEC-009): aprovação humana pendente",
  seed = seed,
  rng_kind = as.list(RNGkind()),
  r_version = R.version.string,
  packages = lapply(c(dplyr = "dplyr", tidyr = "tidyr", readr = "readr"), function(p) as.character(packageVersion(p))),
  factors = fatores,
  replicates = replicas,
  n_runs = nrow(design),
  blocking = "GPU (plataforma): uma campanha por plataforma com o desenho inteiro",
  randomization = "completa: permutação uniforme de todas as execuções da campanha (slice_sample(prop = 1))",
  created_utc = format(Sys.time(), tz = "UTC", usetz = TRUE)
)
write_json(meta, sub("\\.csv$", ".meta.json", out), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("%d execuções -> %s (sha256 %s)\n", nrow(design), out, meta$output_sha256))
