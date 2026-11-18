#!/usr/bin/env Rscript
# Experimento fatorial único (docs/06, DEC-031): aplicação × estratégia × carga, com o mesmo número de réplicas em toda
# combinação e as mesmas condições de medição (a mesma trava de clock e o mesmo aquecimento, na plataforma).
# DEC-038: catálogo antigo + novo, 15 réplicas e CUDA Graphs fixo em OFF.
# DEC-041 (desenho v2): oito cargas do HotSpot3D no formato de chip do Rodinia, todas com 5.000 passos
# (experiments/workloads/hotspot3d/workloads_chip.csv); a campanha roda as referências FP64 e as medições aleatorizadas;
# validação de campos, perfil, limites temporais e passos fixos viram experimentos à parte.
#
# Run this generator with --set full|smoke|validation|acceptance and optional --replicates and output CSV.
# DEC-049: --catalog-v2 seleciona o catálogo canônico. --implementations CSV fixa alternativas com as colunas
# application,strategy_id,implementation_id. Cada desenho usa uma implementação por estratégia.
#   full: todas as estratégias ativas. HotSpot3D nas oito cargas de chip; Fletcher nos domínios cúbicos de COMMON_N.
#   smoke: todas as estratégias ativas em domínios pequenos, para testar a automação.
#          Os dados de um teste não entram na análise científica.
#   validation: validação das estratégias (DEC-045): todas as estratégias ativas numa carga por aplicação (o chip
#          512×512×8 do Rodinia e o cubo de 248³ dos vídeos do Fletcher), 10 réplicas; as linhas de acurácia amostram o
#          campo 25 vezes, e as amostras da réplica 1 ficam guardadas para os vídeos. Não entra na análise científica.
#   acceptance: conferência das regras da DEC-046 na GPU: só o Fletcher, na carga da validação, com a referência FP64, o
#          critério do domínio físico em fp32, fp16nd e q32 e a recusa (código 6) do emufp4 e do emufp6; uma réplica,
#          com as regras de medição e de amostragem da validação. Não entra na análise científica.
#
# Blocos: cada réplica é um bloco completo, com ordem sorteada dentro do bloco, e os blocos rodam em sequência; na coleta
# fragmentada (DEC-040) um bloco pode atravessar jobs, e a sessão de cada medição fica registrada. Acurácia: primeira réplica
# nas estratégias determinísticas; toda semente independente nas estratégias SR.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(jsonlite)
  library(digest)
})

args <- commandArgs(trailingOnly = TRUE)
known_options <- c("--set", "--replicates", "--catalog-v2", "--implementations")
unknown_options <- args[startsWith(args, "--") & !args %in% known_options]
if (length(unknown_options)) stop("Opções desconhecidas: ", paste(unknown_options, collapse = ", "))
opt <- function(name, default = NULL) {
  i <- match(name, args)
  if (is.na(i)) return(default)
  if (i == length(args) || startsWith(args[i + 1], "--")) stop("Falta valor para ", name)
  args[i + 1]
}
set_name <- opt("--set", "full")
stopifnot(set_name %in% c("full", "smoke", "validation", "acceptance"))
replicas <- as.integer(opt("--replicates", c(full = "15", smoke = "2", validation = "10", acceptance = "1")[[set_name]]))
stopifnot(!is.na(replicas), replicas >= 1L)
graph_levels <- 0L  # DEC-038: fixed OFF; launch mode is a constant, not an experimental factor.
canonical <- "--catalog-v2" %in% args
implementations <- opt("--implementations")
stopifnot(canonical || is.null(implementations))
positional <- args[!args %in% known_options & !args %in% c(opt("--set"), opt("--replicates"), implementations)]
stopifnot(length(positional) <= 1L)
script <- normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
stem <- if (set_name == "full") "precision_factorial" else sprintf("precision_factorial_%s", set_name)
out <- if (length(positional) >= 1) positional[1] else
  file.path(dirname(script), paste0(stem, if (canonical) "_catalog_v2" else "", ".csv"))

RNGkind(kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")
seed <- 20261110L
set.seed(seed)

registry_path <- file.path(dirname(dirname(dirname(script))), "strategies.json")
registry <- fromJSON(registry_path)$applications
if (canonical) {
  catalog_path <- file.path(dirname(registry_path), "strategy-catalog.json")
  catalog <- fromJSON(catalog_path, simplifyVector = FALSE)
  stopifnot(catalog$schema == "stencil_strategy_registry/2",
            catalog$legacy_catalog$sha256 == digest(file = registry_path, algo = "sha256"))
  overrides <- if (is.null(implementations)) tibble(application = character(), strategy_id = character(),
                                                     implementation_id = character()) else
    read_csv(implementations, col_types = cols(.default = col_character()), show_col_types = FALSE)
  keys <- c("application", "strategy_id", "implementation_id")
  stopifnot(all(keys %in% names(overrides)), !anyNA(overrides[keys]),
            !anyDuplicated(overrides[c("application", "strategy_id")]))
  registry <- setNames(lapply(names(catalog$applications), function(app) {
    bind_rows(lapply(catalog$applications[[app]], function(strategy) {
      override <- overrides$implementation_id[overrides$application == app & overrides$strategy_id == strategy$id]
      selected <- if (length(override)) override else strategy$default_implementation
      matches <- Filter(function(x) x$id == selected, strategy$implementations)
      if (length(matches) != 1) stop("Implementação incompatível: ", app, "/", strategy$id, "/", selected)
      tibble(id = selected, active = strategy$active, stochastic = strategy$numerical$rounding == "SR",
             strategy_id = strategy$id, implementation_id = selected, kernel_version = matches[[1]]$kernel_version,
             strategy_label = strategy$label)
    }))
  }), names(catalog$applications))
  allowed <- bind_rows(registry, .id = "application") %>% filter(active)
  stopifnot(nrow(anti_join(overrides, allowed, by = keys)) == 0)
}
HOTSPOT <- registry$hotspot3d$id[registry$hotspot3d$active]
FLETCHER <- registry$fletcher$id[registry$fletcher$active]
stopifnot(!anyDuplicated(HOTSPOT), !anyDuplicated(FLETCHER))
COMMON_N <- c(120, 184, 248, 312, 376, 440, 504, 536)
CHIP <- c("512x512x8", sprintf("1024x1024x%d", c(4, 8, 16, 32, 64, 128, 256)))  # DEC-041

hot_workloads <- sprintf("hs3d-%s-s5000", CHIP)
fl_workloads <- sprintf("fl-tti-c%d-a16-t0.5", COMMON_N)
if (set_name == "smoke") {
  hot_workloads <- "hs3d-unified-smoke"
  fl_workloads <- "fl-tti-unified-smoke"
}
# A conferência da DEC-046 (acceptance) segue as regras de medição e de amostragem da validação das estratégias.
validation <- set_name %in% c("validation", "acceptance")
if (validation) {  # DEC-045: no Fletcher, a onda inteira cabe no quadro dos vídeos
  hot_workloads <- "hs3d-512x512x8-s5000"
  fl_workloads <- "fl-tti-c248-a16-t0.5"
}
applications <- c("hotspot3d", "fletcher")
if (set_name == "acceptance") {  # DEC-046: critério do domínio físico (fp32, fp16nd, q32) e política degenerada (emufp4, emufp6)
  applications <- "fletcher"
  HOTSPOT <- character(0)
  FLETCHER <- c("fp64", "fp32", "fp16nd", "q32", "emufp4", "emufp6")
  stopifnot(all(FLETCHER %in% registry$fletcher$id[registry$fletcher$active]))
}
cells <- bind_rows(crossing(application = "hotspot3d", precision = HOTSPOT, workload_id = hot_workloads),
                   crossing(application = "fletcher", precision = FLETCHER, workload_id = fl_workloads)) %>%
  crossing(cuda_graph = graph_levels) %>%
  left_join(bind_rows(lapply(names(registry), function(app) {
    registry[[app]] %>% transmute(application = app, precision = id, stochastic)
  })), by = c("application", "precision"))
grid <- crossing(cells, replicate = seq_len(replicas))
design <- grid %>%
  mutate(accuracy = as.integer(replicate == 1L | stochastic), expected_fit = TRUE,
         rounding_seed = vapply(replicate, function(r) as.character(strtoi(substr(digest(paste0(seed, ":", r),
           algo = "sha256", serialize = FALSE), 1, 7), base = 16L)), character(1))) %>%
  arrange(application, precision, workload_id, cuda_graph, replicate) %>%
  mutate(design_row = row_number()) %>%
  group_by(replicate) %>% slice_sample(prop = 1) %>% ungroup() %>%
  arrange(replicate) %>%
  mutate(run_order = row_number(), seed = seed) %>%
  select(run_order, seed, application, precision, workload_id, cuda_graph, replicate, rounding_seed, stochastic, accuracy, expected_fit, design_row)

if (canonical) {
  identity <- allowed %>% transmute(application, precision = id, strategy_id, implementation_id, kernel_version, strategy_label)
  design <- design %>% left_join(identity, by = c("application", "precision"))
  stopifnot(!anyNA(design$strategy_id))
}
write_csv(design, out)
meta <- list(
  generator = "experiments/stencil-precision/design/precision_factorial.R",
  generator_sha256 = digest(file = script, algo = "sha256"),
  output = basename(out), output_sha256 = digest(file = out, algo = "sha256"),
  schema = "unified_stencil_experiment/2",
  decision = c(full = "DEC-041", smoke = "DEC-041", validation = "DEC-045", acceptance = "DEC-046")[[set_name]],
  status = c(full = "v2 design: chip-shaped HotSpot3D workloads with 5000 steps; references and randomized performance only",
             smoke = "v2 design: chip-shaped HotSpot3D workloads with 5000 steps; references and randomized performance only",
             validation = "strategy validation: one workload per application, every active strategy, complete blocks; field samples of replicate 1 kept",
             acceptance = "acceptance check: Fletcher only, the FP64 reference and five strategies on the validation workload; criterion of the physical domain (fp32, fp16nd, q32) and refusal of degenerate policies with code 6 (emufp4, emufp6)")[[set_name]],
  experiment = paste0("factorial-", set_name),
  registry = "experiments/strategies.json", registry_sha256 = digest(file = registry_path, algo = "sha256"),
  measurement_use = c(full = "scientific_measurement", smoke = "automation_validation_only",
                      validation = "strategy_validation", acceptance = "strategy_validation")[[set_name]],
  smoke_warmup_ms = if (set_name == "smoke") 20 else NULL,
  set = set_name, seed = seed, rng_kind = as.list(RNGkind()), r_version = R.version.string, replicates = replicas,
  constants = list(cuda_graph = FALSE),
  factors = list(application = I(applications),
                 strategy = list(hotspot3d = HOTSPOT, fletcher = FLETCHER)[applications],
                 workload = list(hotspot3d = hot_workloads, fletcher = fl_workloads)[applications]),
  n_runs = nrow(design), n_accuracy_runs = sum(design$accuracy),
  n_treatments_per_block = nrow(cells),
  accuracy_policy = "first replicate for deterministic methods; every independent rounding seed for stochastic methods",
  phases = list("references", "randomized_performance"),
  min_region_s = if (set_name == "smoke") 0.05 else 2,
  # Sentinela (DEC-041): uma configuração fixa de uma aplicação do desenho, medida no início e no fim de cada sessão. A
  # conferência da DEC-046 só tem Fletcher, então a sentinela dela é o fp32 na carga do Fletcher da validação.
  sentinel = list(workload_id = c(full = "hs3d-1024x1024x32-s5000", smoke = "hs3d-unified-smoke",
                                  validation = "hs3d-512x512x8-s5000", acceptance = "fl-tti-c248-a16-t0.5")[[set_name]],
                  precision = "fp32"),
  accuracy_evolution = if (validation) {
    list(fraction = 0.04, note = "accuracy rows sample the fields every 1/25 of the steps (25 frames), after the timed region")
  } else list(fraction = 0.1, note = "accuracy rows sample the fields every 1/10 of the steps, after the timed region"),
  field_samples = if (validation) {
    list(retain = "first_replicate",
         note = "the field samples of replicate 1 stay in fields/ (copied with the campaign) for the videos; other rows keep only their hashes")
  } else NULL,
  layout = list(raw = "results/raw/<commit>-<experiment>-<node>-<UTC>", processed = "results/processed/<id>"),
  blocking = "réplica: blocos completos em sequência",
  randomization = "completa dentro de cada réplica (slice_sample por bloco)",
  created_utc = format(Sys.time(), tz = "UTC", usetz = TRUE))
if (canonical) {
  meta$strategy_catalog <- "experiments/strategy-catalog.json"
  meta$strategy_catalog_sha256 <- digest(file = catalog_path, algo = "sha256")
  meta$factors$strategy <- lapply(applications, function(app) I(unique(design$strategy_id[design$application == app])))
  names(meta$factors$strategy) <- applications
  meta$factors$implementation <- lapply(applications, function(app) I(unique(design$implementation_id[design$application == app])))
  names(meta$factors$implementation) <- applications
}
write_json(meta, sub("\\.csv$", ".meta.json", out), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("%d execuções em %d réplicas (%d linhas por réplica; %d com acurácia) -> %s\n", nrow(design), replicas, nrow(cells), sum(design$accuracy), out))
