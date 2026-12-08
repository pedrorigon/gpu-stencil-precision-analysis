#!/usr/bin/env Rscript
# Etapa 3, fatorial de tempo (docs/14). Níveis e semente vêm do experiment.json, para que o CSV não se afaste dos
# fatores registrados. Cada bloco tem todas as configurações das duas aplicações (estratégia × carga; a estratégia do
# FP64 por INT8 entra com as três implementações, INT8 nos Tensor Cores, CRT nos Tensor Cores e DP4A), numa
# permutação sorteada. Cada nó executa os 5 blocos desta definição: os 15 blocos dos três nós são as réplicas.
suppressPackageStartupMessages(library(jsonlite))

arguments <- commandArgs(trailingOnly = TRUE)
if (length(arguments) != 1L) stop("usage: generate.R OUTPUT_DIRECTORY")
experiment <- fromJSON("experiment.json", simplifyVector = FALSE)
design <- experiment$design
RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
set.seed(design$seed)

# Cada estratégia entra com as suas implementações que estão nos níveis declarados: a padrão do catálogo para quase
# todas e as três do FP64 por INT8 (INT8 e CRT nos Tensor Cores, DP4A). A implementação fica explícita em toda linha.
catalog <- fromJSON("../../applications/integration/strategy-catalog.json", simplifyVector = FALSE)
implementations_of <- function(name, strategy, declared) {
  entry <- Filter(function(item) identical(item$id, strategy), catalog$applications[[name]])
  stopifnot(length(entry) == 1L, isTRUE(entry[[1L]]$active))
  used <- intersect(vapply(entry[[1L]]$implementations, function(item) item$id, ""), declared)
  stopifnot(length(used) >= 1L)
  used
}
application_cells <- function(name, application) {
  levels <- application$levels
  declared <- unlist(levels$implementation_id)
  entries <- do.call(rbind, lapply(unlist(levels$strategy_id), function(strategy) {
    data.frame(strategy_id = strategy, implementation_id = implementations_of(name, strategy, declared),
               stringsAsFactors = FALSE)
  }))
  stopifnot(setequal(entries$implementation_id, declared))
  workloads <- unlist(levels$workload_id)
  index <- expand.grid(entry = seq_len(nrow(entries)), workload = seq_along(workloads))
  data.frame(application = name, strategy_id = entries$strategy_id[index$entry],
             implementation_id = entries$implementation_id[index$entry], workload_id = workloads[index$workload],
             stringsAsFactors = FALSE)
}

cells <- do.call(rbind, Map(application_cells, names(experiment$applications), experiment$applications))
stopifnot(nrow(cells) == 520L, !anyDuplicated(cells))

randomized_block <- function(block, cells) {
  cbind(replicate = block, cells[sample.int(nrow(cells)), , drop = FALSE])
}

plan <- do.call(rbind, lapply(seq_len(design$replicates), randomized_block, cells = cells))
plan <- cbind(run_order = seq_len(nrow(plan)), plan)
write.csv(plan, file.path(arguments[[1L]], "design.csv"), row.names = FALSE, quote = FALSE)
