#!/usr/bin/env Rscript
# Rscript analysis/factorial/run.R --input INPUT --output PARENT --id ID --plan PLAN
# Opções: --no-figures, --replicate-rule-only, --scope-complete (verificado por analysis/finalize.py).

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  flags <- c("--no-figures", "--replicate-rule-only", "--scope-complete")
  enabled <- intersect(args, flags)
  args <- args[!args %in% flags]
  required <- c("--input", "--output", "--id", "--plan")
  if (length(args) != 2L * length(required)) stop("Informe --input --output --id e --plan")
  values <- setNames(args[seq(2L, length(args), 2L)], args[seq(1L, length(args), 2L)])
  if (!setequal(names(values), required)) stop("Informe --input --output --id e --plan")
  script <- sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])
  directory <- dirname(normalizePath(script))
  root <- normalizePath(file.path(directory, "..", ".."))
  source(file.path(directory, "modules.R"))
  load_factorial_modules(root)
  result <- run_factorial_analysis(values[["--input"]], values[["--output"]], values[["--id"]], root,
                                   plan_path = values[["--plan"]], figures = !"--no-figures" %in% enabled,
                                   replicate_rule_only = "--replicate-rule-only" %in% enabled,
                                   scope_complete = "--scope-complete" %in% enabled)
  cat(sprintf("Análise em %s\n", result$out))
}

if (sys.nframe() == 0L) main()
