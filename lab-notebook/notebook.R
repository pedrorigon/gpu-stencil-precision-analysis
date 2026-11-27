# Os cadernos leem uma edição imutável da análise.
sha256_file <- function(path) digest::digest(file = path, algo = "sha256")

open_snapshot <- function(params, experiment) {
  if (!identical(params$experiment, experiment) || !nzchar(params$snapshot)) return(NULL)
  path <- normalizePath(params$snapshot, mustWork = TRUE)
  if (!identical(sha256_file(path), params$snapshot_sha256)) stop("O manifesto da análise mudou")
  value <- jsonlite::fromJSON(path, simplifyVector = FALSE)
  if (!identical(value$schema, "stencil-analysis-snapshot/1") || !identical(value$experiment, experiment))
    stop("Manifesto fora do escopo deste caderno")
  prereg <- file.path("..", value$preregistration$path)
  if (!identical(sha256_file(prereg), value$preregistration$sha256)) stop("O pré-registro difere da edição da análise")
  value$directory <- dirname(path)
  value$id <- basename(value$directory)
  value$sha256 <- params$snapshot_sha256
  value
}

artifact <- function(snapshot, filename) {
  if (is.null(snapshot) || is.null(snapshot$outputs[[filename]])) return(NULL)
  path <- file.path(snapshot$directory, filename)
  if (!identical(sha256_file(path), snapshot$outputs[[filename]])) stop("Artefato de análise alterado: ", filename)
  path
}

report_table <- function(snapshot, name, n = Inf, product = "factorial") {
  path <- artifact(snapshot, file.path(product, "tables", paste0(name, ".csv")))
  if (is.null(path) || file.size(path) <= 1) return(NULL)
  data <- readr::read_csv(path, show_col_types = FALSE)
  if (nrow(data) > n) data <- head(data, n)
  data
}

show_table <- function(snapshot, name, n = Inf, columns = NULL, product = "factorial") {
  data <- report_table(snapshot, name, n, product)
  if (is.null(data) || !nrow(data)) {
    cat("Sem linhas disponíveis para esta tabela.\n")
  } else {
    if (!is.null(columns)) data <- data[columns]
    print(knitr::kable(data, format = "pipe", digits = 5))
    cat("\n")
  }
  invisible(NULL)
}

show_evidence_figure <- function(snapshot, filename, alt, product = "evidence") {
  path <- artifact(snapshot, file.path(product, "figures", filename))
  if (is.null(path)) return(invisible(NULL))
  uri <- base64enc::dataURI(file = path, mime = "image/png")
  cat(sprintf('<figure><img src="%s" alt="%s"></figure>\n\n', uri, htmltools::htmlEscape(alt, attribute = TRUE)))
  invisible(NULL)
}

show_evidence <- function(snapshot) {
  if (is.null(snapshot)) {
    cat("Nenhuma edição de análise foi selecionada. Perguntas, plano e critérios estão disponíveis para revisão.\n")
    return(invisible(NULL))
  }
  cat(sprintf("Análise `%s` · SHA-256 `%s`\n\n", snapshot$id, snapshot$sha256))
  cat(sprintf("Pré-registro SHA-256 `%s`\n\n", snapshot$preregistration$sha256))
  cat(sprintf("Coleta %s · Alvos previstos %s\n\n",
              if (isTRUE(snapshot$scope_complete)) "encerrada para o escopo" else "parcial",
              paste(unlist(snapshot$expected_targets), collapse = ", ")))
  if (isTRUE(snapshot$analysis_dirty)) cat("Esta edição usa alterações de análise ainda fora da revisão Git.\n\n")
  for (source in snapshot$sources) {
    cat(sprintf("- `%s` · %d registros de publicação\n", source$execution, length(source$inventory)))
    for (item in source$derived) cat(sprintf("  - `%s` · SHA-256 `%s`\n", item$path, item$sha256))
  }
  invisible(NULL)
}

show_coverage <- function(snapshot) {
  data <- report_table(snapshot, "selecao_linhas_desenho")
  if (is.null(data)) {
    cat("Nenhum ensaio reconciliado.\n")
    return(invisible(NULL))
  }
  grouped <- dplyr::count(data, node, situacao, name = "ensaios")
  print(knitr::kable(grouped, format = "pipe"))
  cat("\n")
  invisible(NULL)
}
