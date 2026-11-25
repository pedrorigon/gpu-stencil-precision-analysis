#!/usr/bin/env Rscript
# Levels and seed come from experiment.json so the CSV cannot drift from the registered factors.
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

randomized_block <- function(block, cells) {
  shuffled <- cells[sample.int(nrow(cells)), , drop = FALSE]
  cbind(replicate = block, shuffled)
}

cells <- do.call(rbind, Map(application_cells, names(experiment$applications), experiment$applications))
plan <- do.call(rbind, lapply(seq_len(design$replicates), randomized_block, cells = cells))
plan <- cbind(run_order = seq_len(nrow(plan)), plan)
write.csv(plan, file.path(arguments[[1L]], "design.csv"), row.names = FALSE, quote = FALSE)
