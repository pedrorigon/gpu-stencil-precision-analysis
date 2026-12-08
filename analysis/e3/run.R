#!/usr/bin/env Rscript
# Rscript analysis/e3/run.R --input INPUT --output PARENT --plan PLAN [--scope-complete]
# Análise agregada da Etapa 3 (analysis/e3/e3.R); grava em PARENT/e3. A finalização roda antes analysis/factorial/run.R.

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  complete <- "--scope-complete" %in% args
  args <- args[args != "--scope-complete"]
  required <- c("--input", "--output", "--plan")
  if (length(args) != 2L * length(required)) stop("Informe --input --output e --plan")
  values <- setNames(args[seq(2L, length(args), 2L)], args[seq(1L, length(args), 2L)])
  if (!setequal(names(values), required)) stop("Informe --input --output e --plan")
  script <- sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])
  directory <- dirname(normalizePath(script))
  root <- normalizePath(file.path(directory, "..", ".."))
  source(file.path(root, "analysis", "factorial", "modules.R"))
  load_factorial_modules(root)
  sys.source(file.path(directory, "e3.R"), envir = globalenv())
  result <- run_e3_analysis(values[["--input"]], values[["--output"]], root, values[["--plan"]], scope_complete = complete)
  cat(sprintf("Análise agregada em %s\n", result$out))
}

if (sys.nframe() == 0L) main()
