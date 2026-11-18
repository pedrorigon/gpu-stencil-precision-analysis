# Contrastes de uma dimensão (docs/09 Q6; plan.json "dimensions"): pares de estratégias da mesma aplicação que diferem
# em exatamente uma das colunas de atributo listadas no plano, montados a partir dos atributos gravados nos dados.
# Qualquer par que difira em mais de uma (ou em nenhuma) dimensão é recusado com erro: o contraste deixaria de isolar
# um efeito.

# Um vetor de atributos por (aplicação, estratégia), das linhas que rodaram. Estratégias com mais de um vetor (marcadas no
# QC) ficam fora dos pares.
strategy_attributes <- function(runs, dims) {
  a <- runs %>% filter(status %in% "ok") %>%
    select(application, precision, all_of(dims)) %>%
    mutate(across(all_of(dims), ~ ifelse(is.na(.x), "NA", as.character(.x)))) %>%
    distinct()
  multi <- a %>% count(application, precision) %>% filter(n > 1)
  if (nrow(multi)) {
    note("contrastes", sprintf("estratégias com atributos inconsistentes, fora dos pares: %s",
                               paste(paste(multi$application, multi$precision), collapse = ", ")))
  }
  a %>% anti_join(multi, by = c("application", "precision")) %>% arrange(application, precision)
}

# Ordem de referência dentro de uma dimensão: o lado "a" do par é o formato mais largo, o arredondamento ao mais
# próximo, a forma absoluta e o armazenamento sem escala; o contraste mede T(b)/T(a).
dimension_rank <- function(dim, value) {
  v <- as.character(value)
  if (dim %in% c("precision_storage", "precision_compute", "precision_accumulation", "precision_tile")) {
    b <- format_bits(v)
    return(ifelse(is.na(b), 1e6, -b))
  }
  fixed <- switch(dim,
                  rounding = c(nearest = 0, stochastic = 1),
                  update_form = c(absolute = 0, delta = 1),
                  storage_scaled = c("FALSE" = 0, "TRUE" = 1),
                  NULL)
  if (is.null(fixed)) return(rep(0, length(v)))
  r <- unname(fixed[v])
  ifelse(is.na(r), 1e6, r)
}

# Diferenças entre os atributos dos dois lados de cada par: n_dimensoes e a lista das dimensões que diferem.
pair_differences <- function(pairs, attrs, dims) {
  if (!nrow(pairs)) return(pairs %>% mutate(n_dimensoes = integer(), dimensoes = character()))
  key <- paste(attrs$application, attrs$precision, sep = "\r")
  ia <- match(paste(pairs$application, pairs$a, sep = "\r"), key)
  ib <- match(paste(pairs$application, pairs$b, sep = "\r"), key)
  unknown <- is.na(ia) | is.na(ib)
  if (any(unknown)) {
    stop("par com estratégia sem atributos: ",
         paste(sprintf("%s: %s × %s", pairs$application, pairs$a, pairs$b)[unknown], collapse = "; "))
  }
  diff <- vapply(dims, function(d) attrs[[d]][ia] != attrs[[d]][ib], logical(nrow(pairs)))
  diff <- matrix(diff, nrow = nrow(pairs), dimnames = list(NULL, dims))
  pairs %>% mutate(n_dimensoes = as.integer(rowSums(diff)),
                   dimensoes = apply(diff, 1, function(r) paste(dims[r], collapse = ";")))
}

# Recusa (erro) qualquer par que não difira em exatamente uma dimensão.
check_one_dimension <- function(pairs, attrs, dims) {
  pd <- pair_differences(pairs, attrs, dims)
  bad <- pd$n_dimensoes != 1
  if (any(bad)) {
    msg <- sprintf("%s: %s × %s difere em %d dimensões (%s)", pd$application, pd$a, pd$b, pd$n_dimensoes,
                   ifelse(nzchar(pd$dimensoes), pd$dimensoes, "nenhuma"))[bad]
    stop("contraste de uma dimensão recusado: ", paste(msg, collapse = "; "), call. = FALSE)
  }
  invisible(pd)
}

# Gera os pares (todas as combinações da mesma aplicação que diferem numa só dimensão) ou valida pares dados.
# Devolve a tabela orientada (a = referência da dimensão) com os valores nos dois lados.
dimension_pairs <- function(attrs, dims, pairs = NULL) {
  if (is.null(pairs)) {
    pairs <- attrs %>% select(application, a = precision) %>%
      inner_join(attrs %>% select(application, b = precision), by = "application") %>%
      filter(a < b)
    pairs <- pair_differences(pairs, attrs, dims) %>% filter(n_dimensoes == 1) %>% select(application, a, b)
  }
  pairs <- as_tibble(pairs) %>% select(application, a, b)
  pd <- check_one_dimension(pairs, attrs, dims)
  key <- paste(attrs$application, attrs$precision, sep = "\r")
  value <- function(i, side) attrs[[pd$dimensoes[i]]][match(paste(pd$application[i], side[i], sep = "\r"), key)]
  va <- vapply(seq_len(nrow(pd)), function(i) value(i, pd$a), "")
  vb <- vapply(seq_len(nrow(pd)), function(i) value(i, pd$b), "")
  ra <- vapply(seq_len(nrow(pd)), function(i) dimension_rank(pd$dimensoes[i], va[i]), 0)
  rb <- vapply(seq_len(nrow(pd)), function(i) dimension_rank(pd$dimensoes[i], vb[i]), 0)
  swap <- rb < ra | (rb == ra & vb < va)
  tibble(application = pd$application, dimensao = pd$dimensoes,
         a = ifelse(swap, pd$b, pd$a), b = ifelse(swap, pd$a, pd$b),
         valor_a = ifelse(swap, vb, va), valor_b = ifelse(swap, va, vb)) %>%
    arrange(application, dimensao, a, b)
}

# Pares com atributos idênticos em todas as dimensões do plano: não há contraste de uma dimensão que os separe (ex.: só
# o formato dos coeficientes ou a unidade de execução muda). Listados para o leitor, sem estimativa.
indistinguishable_pairs <- function(attrs, dims) {
  pairs <- attrs %>% select(application, a = precision) %>%
    inner_join(attrs %>% select(application, b = precision), by = "application") %>% filter(a < b)
  if (!nrow(pairs)) return(tibble(application = character(), a = character(), b = character()))
  pair_differences(pairs, attrs, dims) %>% filter(n_dimensoes == 0) %>% select(application, a, b) %>%
    arrange(application, a, b)
}

# Estimativas pelo modelo: por carga (b contra a, mesma carga) e a média geométrica das razões nas cargas em que as duas
# estratégias foram medidas.
model_dimension_contrasts <- function(mi, pairs, plan) {
  cells <- mi$cells
  specs <- list()
  for (i in seq_len(nrow(pairs))) {
    p <- pairs[i, ]
    wa <- cells$workload_id[cells$precision == p$a]
    ws <- sort(intersect(wa, cells$workload_id[cells$precision == p$b]))
    if (!length(ws)) next
    base <- list(dimensao = p$dimensao, a = p$a, b = p$b, valor_a = p$valor_a, valor_b = p$valor_b)
    for (w in ws) {
      specs[[length(specs) + 1]] <- c(base, list(workload_id = w, n_cargas = 1L,
                                                 w = setNames(c(1, -1), c(paste(p$b, w, sep = "|"), paste(p$a, w, sep = "|")))))
    }
    n <- length(ws)
    specs[[length(specs) + 1]] <- c(base, list(workload_id = "todas", n_cargas = n,
                                               w = c(setNames(rep(1 / n, n), paste(p$b, ws, sep = "|")),
                                                     setNames(rep(-1 / n, n), paste(p$a, ws, sep = "|")))))
  }
  if (!length(specs)) return(tibble())
  L <- weights_to_L(mi, map(specs, "w"))
  info <- map_dfr(specs, ~ as_tibble(.x[c("dimensao", "a", "b", "valor_a", "valor_b", "workload_id", "n_cargas")]))
  bind_cols(info, estimate_contrasts(mi, L, plan))
}
