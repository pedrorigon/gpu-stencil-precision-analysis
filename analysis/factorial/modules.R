# Carrega os módulos da análise do fatorial (analysis/factorial/R/) e o estilo das figuras (analysis/theme.R).
FACTORIAL_MODULES <- c("util.R", "io.R", "qc.R", "selection.R", "bootstrap.R", "model.R", "contrasts.R", "accuracy.R",
                       "investigation.R", "hypotheses.R", "completion.R", "figures.R", "pipeline.R")

factorial_directory <- function(root) file.path(root, "analysis", "factorial")

load_factorial_modules <- function(root, envir = globalenv()) {
  for (f in FACTORIAL_MODULES) sys.source(file.path(factorial_directory(root), "R", f), envir = envir)
  sys.source(file.path(root, "analysis", "theme.R"), envir = envir)
  invisible(envir)
}
