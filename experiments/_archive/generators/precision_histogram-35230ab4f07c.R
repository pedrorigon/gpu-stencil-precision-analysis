#!/usr/bin/env Rscript
# Desenho dos histogramas de desempenho por estratégia (docs/06, DEC-029): todas as estratégias das duas aplicações numa
# mesma malha, a dos vídeos de propagação, com replicações suficientes para mostrar a distribuição.
#
# Uso: Rscript experiments/design/precision_histogram.R [--replicates 20] [--hotspot3d hs3d-c248]
#      [--fletcher fl-tti-c248-a16-t0.5] [saida.csv]
#
# Blocos: cada replicação é um bloco completo, em ordem aleatória dentro do bloco, e os blocos rodam em sequência. Quando o
# tempo do nó acaba entre dois blocos, as replicações já feitas estão inteiras e balanceadas.
# Sem acurácia (accuracy = 0): o estado é determinístico, e a acurácia dessas malhas vem das campanhas de varredura.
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
replicas <- as.integer(opt("--replicates", "20"))
hs_workload <- opt("--hotspot3d", "hs3d-c248")
fl_workload <- opt("--fletcher", "fl-tti-c248-a16-t0.5")
named <- c("--replicates", "--hotspot3d", "--fletcher")
values <- unlist(lapply(named, opt))
positional <- args[!args %in% named & !args %in% values]
script <- normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
here <- dirname(script)
out <- if (length(positional) >= 1) positional[1] else file.path(here, "precision_histogram_c248.csv")

# As estratégias vêm dos dois desenhos da varredura, para os três conjuntos não divergirem.
core <- fromJSON(file.path(here, "precision_cubic_24564mib.meta.json"))$strategies
ext <- fromJSON(file.path(here, "precision_cubic_fletcher_ext_24564mib.meta.json"))$strategies
strategies <- bind_rows(
  tibble(application = "hotspot3d", precision = core$hotspot3d, workload_id = hs_workload),
  tibble(application = "fletcher", precision = union(core$fletcher, ext$fletcher), workload_id = fl_workload))

RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
seed <- 20261109L
set.seed(seed)
design <- strategies %>%
  crossing(replicate = seq_len(replicas)) %>%
  mutate(accuracy = 0L, expected_fit = TRUE) %>%
  arrange(application, precision, workload_id, replicate) %>%
  mutate(design_row = row_number()) %>%
  group_by(replicate) %>% slice_sample(prop = 1) %>% ungroup() %>%
  arrange(replicate) %>%
  mutate(run_order = row_number(), seed = seed) %>%
  select(run_order, seed, application, precision, workload_id, replicate, accuracy, expected_fit, design_row)
write_csv(design, out)
meta <- list(
  generator = "experiments/design/precision_histogram.R",
  generator_sha256 = digest(file = script, algo = "sha256"),
  output = basename(out), output_sha256 = digest(file = out, algo = "sha256"),
  status = "pedido do usuário em 08/11/2026 (docs/06, DEC-029)",
  seed = seed, rng_kind = as.list(RNGkind()), r_version = R.version.string, replicates = replicas,
  workloads = list(hotspot3d = hs_workload, fletcher = fl_workload),
  n_strategies = as.list(table(strategies$application)),
  n_runs = nrow(design),
  blocking = "replicação: blocos completos em sequência",
  randomization = "completa dentro de cada replicação (slice_sample por bloco)",
  created_utc = format(Sys.time(), tz = "UTC", usetz = TRUE))
write_json(meta, sub("\\.csv$", ".meta.json", out), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("%d execuções, %d estratégias, %d replicações -> %s\n", nrow(design), nrow(strategies), replicas, out))
