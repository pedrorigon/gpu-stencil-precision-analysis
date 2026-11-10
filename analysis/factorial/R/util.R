# Utilidades da análise do fatorial v2 (docs/09-plano-de-analise.md): plano, avisos, sementes, gravação
# determinística e hashes. Fase 2 da metodologia (docs/03): nenhuma etapa manual, nenhum valor removido sem registro.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(purrr)
  library(stringr)
  library(tibble)
  library(jsonlite)
})

`%||%` <- function(a, b) if (is.null(a) || length(a) == 0) b else a

# Ordenação e texto independentes do locale da máquina: as tabelas saem idênticas em duas execuções.
fix_locale <- function() {
  invisible(Sys.setlocale("LC_COLLATE", "C"))
  invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))  # o shell do Nix roda em locale C
  options(stringsAsFactors = FALSE, dplyr.summarise.inform = FALSE, warn = 1)
}

# Semente com o gerador fixado explicitamente (o padrão do R pode mudar entre versões).
set_seed <- function(seed) set.seed(seed, kind = "Mersenne-Twister", normal.kind = "Inversion", sample.kind = "Rejection")

# ---- Avisos ------------------------------------------------------------------------------------------------------------
# Cada etapa registra o que não pôde conferir, o que preencheu e o que excluiu; tudo vai para tables/avisos.csv.
.avisos <- new.env(parent = emptyenv())
reset_warnings <- function() assign("lista", tibble(etapa = character(), aviso = character()), envir = .avisos)
note <- function(etapa, ...) {
  msg <- paste0(...)
  .avisos$lista <- bind_rows(.avisos$lista, tibble(etapa = etapa, aviso = msg))
  message("[aviso] ", etapa, ": ", msg)
  invisible(msg)
}
warnings_table <- function() .avisos$lista %||% tibble(etapa = character(), aviso = character())
reset_warnings()

# ---- Plano --------------------------------------------------------------------------------------------------------------
# Lê analysis/factorial/plan.json e confere que ele ainda descreve o que este código implementa: uma mudança no plano
# (docs/06) exige mudar a análise junto, nunca o contrário em silêncio.
PLAN_FORMULA <- "log(kernel_time_per_sim_s) ~ precision * workload_id + (1 | replicate) + (1 | replicate:session)"
load_plan <- function(path) {
  plan <- jsonlite::fromJSON(path, simplifyVector = TRUE)
  expect <- list(
    schema = "factorial_analysis_plan/1", formula = PLAN_FORMULA, primary = "first_valid", sensitivity = "all_valid",
    boot_unit = "replicate", multiplicity = "BH", time_primary = "kernel_time_per_sim_s", validity = "valid")
  got <- list(
    schema = plan$schema, formula = plan$model$formula, primary = plan$attempts$primary,
    sensitivity = plan$attempts$sensitivity, boot_unit = plan$bootstrap$unit, multiplicity = plan$multiplicity$method,
    time_primary = plan$metrics$time_primary, validity = plan$validity$column)
  bad <- names(expect)[!map2_lgl(expect, got[names(expect)], identical)]
  if (length(bad)) {
    stop("plan.json difere do que esta análise implementa (", paste(bad, collapse = ", "),
         "): atualize analysis/factorial/R junto com a decisão registrada no docs/06")
  }
  if (!all(c("node", "application") %in% plan$model$by)) stop("plan.json: o modelo deve ser ajustado por nó e aplicação")
  plan
}

# ---- Leitura de valores --------------------------------------------------------------------------------------------------
parse_lgl <- function(x) {
  v <- tolower(trimws(as.character(x)))
  out <- rep(NA, length(v))
  out[v %in% c("true", "t", "1", "1.0", "yes", "sim")] <- TRUE
  out[v %in% c("false", "f", "0", "0.0", "no", "nao", "não")] <- FALSE
  out
}
# "nan", "inf" e "-inf" viram NaN/Inf (não NA): um erro não finito precisa reprovar, e não sumir.
parse_num <- function(x) suppressWarnings(as.numeric(trimws(as.character(x))))
# Instantes ISO 8601 em UTC ("2026-11-11T02:03:04Z", com ou sem fração de segundo).
parse_utc <- function(x) {
  x <- sub("Z$", "", sub("T", " ", as.character(x)))
  x <- sub("[+-]00:?00$", "", x)
  as.POSIXct(x, tz = "UTC", format = "%Y-%m-%d %H:%M:%OS")
}
nz <- function(x) !is.na(x) & nzchar(trimws(x))

# ---- Gravação determinística ----------------------------------------------------------------------------------------------
# CSV com 10 algarismos significativos (insensível ao ruído de último bit; "Inf" e "NaN" preservados), NA como vazio e a
# ordem de linhas dada pelo chamador, que sempre ordena por chaves explícitas.
format_double <- function(x) ifelse(is.na(x) & !is.nan(x), NA_character_, sprintf("%.10g", x))
write_table <- function(df, dir, name) {
  dir.create(dir, recursive = TRUE, showWarnings = FALSE)
  df <- as_tibble(df) %>%
    mutate(across(where(is.factor), as.character), across(where(is.double), format_double))
  path <- file.path(dir, paste0(name, ".csv"))
  readr::write_csv(df, path, na = "")
  invisible(path)
}
sha256_file <- function(path) digest::digest(file = path, algo = "sha256")
write_json_file <- function(x, path) {
  jsonlite::write_json(x, path, auto_unbox = TRUE, pretty = TRUE, digits = NA, null = "null", na = "null")
  invisible(path)
}

# Commit da análise (git rev-parse HEAD) e se o código da análise ou o plano tinham mudanças fora do commit (inclusive
# arquivos novos ainda não versionados); NA fora de um clone.
git_identity <- function(root) {
  run <- function(...) tryCatch(suppressWarnings(system2("git", c("-C", shQuote(root), ...), stdout = TRUE, stderr = FALSE)),
                                error = function(e) character())
  head <- run("rev-parse", "HEAD")
  if (!length(head) || !grepl("^[0-9a-f]{40}$", head[1])) return(list(commit = NA_character_, dirty = NA))
  changed <- run("status", "--porcelain", "--", "analysis", "docs/09-plano-de-analise.md")
  list(commit = head[1], dirty = length(changed) > 0)
}

# ---- Estratégias -------------------------------------------------------------------------------------------------------
# SR: arredondamento estocástico registrado pelo programa; sem a coluna, o sufixo "sr" do id (convenção do docs/07).
is_stochastic <- function(rounding, precision) {
  ifelse(!is.na(rounding) & nzchar(rounding), rounding == "stochastic", grepl("sr$", precision))
}
# Bits por valor de um formato ("fp8-e4m3" -> 8, "q12" -> 12, "e5m2" -> 8, "dw32" -> 64 = dois FP32); NA se desconhecido.
format_bits <- function(x) {
  x <- tolower(as.character(x))
  em <- str_match(x, "^e(\\d+)m(\\d+)$")
  first <- suppressWarnings(as.numeric(str_extract(x, "\\d+")))
  out <- ifelse(!is.na(em[, 1]), 1 + as.numeric(em[, 2]) + as.numeric(em[, 3]), first)
  out[!is.na(x) & x == "dw32"] <- 64
  out
}
STORAGE_CLASSES <- c("64 bits", "32 bits", "16 bits", "8 bits", "menos de 8 bits")
storage_class <- function(bits) {
  factor(case_when(bits >= 64 ~ STORAGE_CLASSES[1], bits >= 32 ~ STORAGE_CLASSES[2], bits >= 16 ~ STORAGE_CLASSES[3],
                   bits >= 8 ~ STORAGE_CLASSES[4], bits > 0 ~ STORAGE_CLASSES[5], TRUE ~ NA_character_),
         levels = STORAGE_CLASSES)
}

# Classificação de uma razão pelo SESOI (docs/09 §5): "menor"/"maior" só com o IC de 95% inteiro além de 1 ∓ SESOI;
# "equivalente" só com o IC de 90% inteiro dentro de ±SESOI (dois testes unilaterais, Lakens 2017).
classify_ratio <- function(lo95, hi95, lo90, hi90, sesoi,
                           labels = c("menor", "maior", "equivalente", "indeterminada")) {
  case_when(
    is.na(lo95) | is.na(hi95) ~ NA_character_,
    hi95 < 1 - sesoi ~ labels[1],
    lo95 > 1 + sesoi ~ labels[2],
    !is.na(lo90) & !is.na(hi90) & lo90 >= 1 - sesoi & hi90 <= 1 + sesoi ~ labels[3],
    TRUE ~ labels[4])
}
