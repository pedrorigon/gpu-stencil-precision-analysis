#!/usr/bin/env Rscript
# X1 (DEC-094). Levels and seed come from experiment.json so the CSV cannot drift from the registered factors.
# Block 1 holds every cell once: the deterministic rows (RN and the controls) and the first seed of the SR rows.
# Blocks 2 to 5 repeat only the SR rows; ReproHPC gives each block its own paired seed, so each SR format runs with
# five independent seeds. Block 2 also repeats one RN row per application on its retained workload, which must
# reproduce the block 1 result bit for bit. Rows are shuffled within each block.
suppressPackageStartupMessages(library(jsonlite))

arguments <- commandArgs(trailingOnly = TRUE)
if (length(arguments) != 1L) stop("usage: generate.R OUTPUT_DIRECTORY")
experiment <- fromJSON("experiment.json", simplifyVector = FALSE)
design <- experiment$design
RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
set.seed(design$seed)

application_cells <- function(name, application) {
  grid <- expand.grid(strategy_id = unlist(application$levels$strategy_id),
                      workload_id = unlist(application$levels$workload_id), stringsAsFactors = FALSE)
  data.frame(application = name, strategy_id = grid$strategy_id, workload_id = grid$workload_id,
             stringsAsFactors = FALSE)
}

cells <- do.call(rbind, Map(application_cells, names(experiment$applications), experiment$applications))
stochastic <- endsWith(cells$strategy_id, "-sr")
determinism <- data.frame(application = c("fletcher", "hotspot3d"),
                          strategy_id = c("logical-state-e8m9", "logical-increment-e5m9"),
                          workload_id = c("fl-tti-c376-a16-t0.5", "hs3d-1024x1024x8-s5000"), stringsAsFactors = FALSE)
stopifnot(nrow(merge(determinism, cells)) == nrow(determinism))

block_rows <- function(block) {
  rows <- if (block == 1L) cells else cells[stochastic, , drop = FALSE]
  if (block == 2L) rows <- rbind(rows, determinism)
  cbind(replicate = block, rows[sample.int(nrow(rows)), , drop = FALSE])
}

plan <- do.call(rbind, lapply(seq_len(design$replicates), block_rows))
plan <- cbind(run_order = seq_len(nrow(plan)), plan)
write.csv(plan, file.path(arguments[[1L]], "design.csv"), row.names = FALSE, quote = FALSE)
