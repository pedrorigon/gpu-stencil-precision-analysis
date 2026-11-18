#!/usr/bin/env Rscript
# Análise do fatorial v2 (docs/09-plano-de-analise.md; versão de máquina analysis/factorial/plan.json).
#
# Uso:
#   Rscript analysis/factorial/run_analysis.R --input <pasta> --output <pasta> --id <identificador> \
#       [--render] [--no-figures] [--replicate-rule-only] [--force]
#
#   --input   pasta com runs_all.csv e, se houver, evolution_all.csv, sentinels_all.csv, validation_all.csv,
#             consolidation.json e MANIFEST* (saída de experiments/runner/slurm/shards.py consolidate)
#   --output  pasta-mãe das saídas (padrão results/processed); a análise grava em <output>/<id>/
#   --id      identificador da análise (padrão <commit7>-factorial-analysis-<UTC>; layout do DEC-041: uma análise junta
#             campanhas de vários nós e tem identificador próprio, sem nó)
#   --render  renderiza analise_fatorial.Rmd (HTML com pandoc; sem pandoc, Markdown pelo knitr)
#   --no-figures           só tabelas (mais rápido)
#   --replicate-rule-only  só QC, ajuste e regra de réplicas (§7), sem nenhuma estimativa de efeito gravada
#   --force                aceita uma pasta de saída que já tem arquivos
#
# Saídas: tables/*.csv (T1–T3 e demais), figures/*.pdf|png (F1–F7), inputs.json (arquivos de entrada com SHA-256,
# SHA-256 do docs/09, do plan.json e do contrato de colunas, commit da análise), relatorio_qc.md, outputs.sha256
# (hash de cada tabela, para conferir a reprodutibilidade) e execucao.json (instante e versão do R).
# As sementes vêm do plano; duas execuções sobre os mesmos dados gravam tabelas idênticas.

script_dir <- function() {
  arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
  if (length(arg)) dirname(normalizePath(sub("^--file=", "", arg[1]))) else
    normalizePath("experiments/stencil-precision/analysis/factorial")
}

parse_args <- function(args) {
  flags <- c("--render", "--no-figures", "--replicate-rule-only", "--force")
  valued <- c("--input", "--output", "--id")
  out <- list(render = FALSE, figures = TRUE, replicate_rule_only = FALSE, force = FALSE)
  i <- 1
  while (i <= length(args)) {
    a <- args[i]
    if (a %in% flags) {
      switch(a, "--render" = out$render <- TRUE, "--no-figures" = out$figures <- FALSE,
             "--replicate-rule-only" = out$replicate_rule_only <- TRUE, "--force" = out$force <- TRUE)
      i <- i + 1
    } else if (a %in% valued && i < length(args)) {
      out[[sub("^--", "", a)]] <- args[i + 1]
      i <- i + 2
    } else {
      stop("argumento desconhecido ou sem valor: ", a, call. = FALSE)
    }
  }
  if (is.null(out$input)) stop("falta --input", call. = FALSE)
  if (is.null(out$output)) out$output <- "results/processed"
  if (is.null(out$id)) {
    commit <- tryCatch(system2("git", c("rev-parse", "--short=7", "HEAD"), stdout = TRUE, stderr = FALSE),
                       error = function(e) character())
    commit <- if (length(commit) == 1 && nzchar(commit)) commit else "nogit"
    out$id <- sprintf("%s-factorial-analysis-%s", commit, format(Sys.time(), "%Y%m%dT%H%M%SZ", tz = "UTC"))
  }
  out
}

main <- function() {
  args <- parse_args(commandArgs(trailingOnly = TRUE))
  root <- normalizePath(file.path(script_dir(), "..", "..", "..", ".."))
  source(file.path(script_dir(), "modules.R"))
  load_factorial_modules(root)
  if (!dir.exists(args$input)) stop("--input não existe: ", args$input, call. = FALSE)
  res <- run_factorial_analysis(input_dir = args$input, output_dir = args$output, id = args$id, root = root,
                                figures = args$figures, render = args$render,
                                replicate_rule_only = args$replicate_rule_only, force = args$force)
  cat(sprintf("análise gravada em %s (%d tabelas, %d figuras)\n", res$out,
              length(list.files(res$tables, pattern = "\\.csv$")), nrow(res$figures)))
}

if (sys.nframe() == 0L) {
  tryCatch(main(), error = function(e) {
    message("erro: ", conditionMessage(e))
    quit(status = 2)
  })
}
