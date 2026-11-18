# Carrega os módulos da análise do fatorial v2 (analysis/factorial/R/) e o estilo das figuras (analysis/theme_article.R).
# Usado por run_analysis.R, pelo relatório analise_fatorial.Rmd, pelo gerador sintético e pelos testes.
FACTORIAL_MODULES <- c("util.R", "io.R", "qc.R", "selection.R", "bootstrap.R", "model.R", "contrasts.R", "accuracy.R",
                       "investigation.R", "completion.R", "figures.R", "pipeline.R")

factorial_directory <- function(root) file.path(root, "experiments", "stencil-precision", "analysis", "factorial")

load_factorial_modules <- function(root, envir = globalenv()) {
  for (f in FACTORIAL_MODULES) sys.source(file.path(factorial_directory(root), "R", f), envir = envir)
  sys.source(file.path(root, "analysis", "theme_article.R"), envir = envir)
  invisible(envir)
}
