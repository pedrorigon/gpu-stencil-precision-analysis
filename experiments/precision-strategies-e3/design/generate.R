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

# Emenda 3 do pré-registro: configurações fora do domínio da implementação saem do desenho de tempo. O oz64 do HotSpot3D
# exige temperaturas positivas < 1024, pesos não negativos e potência escalada < 1024. Nas cargas 1024²×4, ×8 e ×16 a
# potência escalada passa desse limite. O programa sai então com domain_unsupported (código 6) em 0,3 s, sem carregar
# a GPU, nos três nós (passo de validação, fase fidelity). Uma linha sem carga não verifica a trava de clock, e o bloco
# atômico não fecha. O resultado dessas configurações é domain_unsupported e vem do passo de validação (docs/09 §2).
outside_domain <- data.frame(
  application = "hotspot3d", strategy_id = "fp64-ozaki", implementation_id = "oz64",
  workload_id = c("hs3d-1024x1024x4-s5000", "hs3d-1024x1024x8-s5000", "hs3d-1024x1024x16-s5000"),
  stringsAsFactors = FALSE)
cell_key <- function(frame) do.call(paste, c(unname(as.list(frame[names(outside_domain)])), sep = "\r"))
stopifnot(all(cell_key(outside_domain) %in% cell_key(cells)))
cells <- cells[!cell_key(cells) %in% cell_key(outside_domain), , drop = FALSE]
rownames(cells) <- NULL
stopifnot(nrow(cells) == 517L)

randomized_block <- function(block, cells) {
  cbind(replicate = block, cells[sample.int(nrow(cells)), , drop = FALSE])
}

plan <- do.call(rbind, lapply(seq_len(design$replicates), randomized_block, cells = cells))
plan <- cbind(run_order = seq_len(nrow(plan)), plan)
write.csv(plan, file.path(arguments[[1L]], "design.csv"), row.names = FALSE, quote = FALSE)
