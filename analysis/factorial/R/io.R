# Leitura das entradas pelo contrato de colunas (analysis/factorial/contrato_colunas.csv; docs/09 §11).
# Coluna obrigatória ausente: erro. Coluna opcional ausente: preenchida com NA e registrada em avisos. Valor que não
# pode ser interpretado: NA e aviso com a contagem. Colunas fora do contrato ficam como texto.

read_contract <- function(path) {
  ct <- read_csv(path, col_types = cols(.default = col_character()), progress = FALSE)
  need <- c("arquivo", "coluna", "tipo", "obrigatoria")
  if (!all(need %in% names(ct))) stop("contrato sem as colunas ", paste(setdiff(need, names(ct)), collapse = ", "))
  bad <- setdiff(unique(ct$tipo), c("chr", "num", "int", "lgl"))
  if (length(bad)) stop("contrato: tipos desconhecidos ", paste(bad, collapse = ", "))
  dup <- ct %>% count(arquivo, coluna) %>% filter(n > 1)
  if (nrow(dup)) stop("contrato: colunas repetidas ", paste(dup$coluna, collapse = ", "))
  ct
}

read_with_contract <- function(path, key, contract) {
  spec <- contract %>% filter(arquivo == key)
  if (!nrow(spec)) stop("contrato sem colunas para ", key)
  raw <- read_csv(path, col_types = cols(.default = col_character()), na = "", trim_ws = TRUE, progress = FALSE)
  file <- basename(path)
  missing_req <- setdiff(spec$coluna[spec$obrigatoria == "sim"], names(raw))
  if (length(missing_req)) stop(sprintf("%s: colunas obrigatórias ausentes: %s", file, paste(missing_req, collapse = ", ")))
  missing_opt <- setdiff(spec$coluna, names(raw))
  if (length(missing_opt)) {
    note("leitura", sprintf("%s: colunas opcionais ausentes, preenchidas com NA: %s", file, paste(missing_opt, collapse = ", ")))
  }
  for (col in missing_opt) raw[[col]] <- NA_character_
  for (i in seq_len(nrow(spec))) {
    col <- spec$coluna[i]
    type <- spec$tipo[i]
    x <- raw[[col]]
    y <- switch(type, chr = x, num = parse_num(x), int = parse_num(x), lgl = parse_lgl(x))
    bad <- !is.na(x) & is.na(y) & !(type %in% c("num", "int") & is.nan(y))
    if (any(bad)) {
      note("leitura", sprintf("%s: %d valores não interpretáveis em %s (ex.: '%s'), tratados como NA",
                              file, sum(bad), col, x[which(bad)[1]]))
    }
    if (type == "int") {
      frac <- !is.na(y) & is.finite(y) & y != round(y)
      if (any(frac)) note("leitura", sprintf("%s: %d valores não inteiros em %s", file, sum(frac), col))
    }
    raw[[col]] <- y
  }
  attr(raw, "missing_columns") <- missing_opt
  raw
}

missing_columns <- function(d) attr(d, "missing_columns") %||% character()

# runs_all.csv: uma linha por tentativa. row_id = posição da linha no arquivo (1 = primeira linha de dados), a chave
# usada em todas as tabelas de auditoria (linhas usadas, violações, atípicos).
read_runs <- function(path, contract) {
  d <- read_with_contract(path, "runs_all", contract)
  miss <- missing_columns(d)
  d$row_id <- seq_len(nrow(d))
  if ("session" %in% miss) note("leitura", "sem a coluna session: o modelo trata cada bloco como uma única sessão")
  if ("campaign" %in% miss) d$campaign <- "campanha"
  d$campaign[is.na(d$campaign)] <- "campanha"
  d$session_label <- paste(d$campaign, ifelse(is.na(d$session), "s?", d$session), sep = "/")
  # Linhas de acurácia: marcadas pelo desenho ou, sem a marca, com alguma métrica de fidelidade gravada.
  has_acc <- !is.na(d$acc_relative_l2_error) | !is.na(d$acc_max_abs_error) | !is.na(d$acc_max_abs_error_rel_running_plane_max) |
    !is.na(d$acc_max_abs_error_rel_running_plane_max_interior)
  d$accuracy_row <- if ("accuracy" %in% miss) has_acc else (d$accuracy %in% TRUE) | (is.na(d$accuracy) & has_acc)
  d$stochastic <- is_stochastic(d$rounding, d$precision)
  attr(d, "missing_columns") <- miss
  d
}

read_optional <- function(path, key, contract) {
  if (!file.exists(path)) {
    note("leitura", sprintf("%s ausente: as saídas que dependem dele ficam marcadas como não avaliadas", basename(path)))
    return(NULL)
  }
  read_with_contract(path, key, contract)
}
