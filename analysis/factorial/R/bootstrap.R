# Razão de médias geométricas com IC por bootstrap de blocos (docs/09 §5, robustez; plan.json "bootstrap").
# Unidade de reamostragem: o bloco (réplica) dentro de cada nó e aplicação; os mesmos blocos sorteados valem para todas
# as células do grupo (a dependência entre estratégias medidas no mesmo bloco é preservada). Intervalo percentil na escala
# log. Com poucos blocos o percentil é estreito demais (fator ≈ sqrt((B−1)/B) no erro-padrão): o IC principal é o do
# modelo misto (model.R); este é a verificação de robustez. Com blocos aninhados em sessões (blocos atômicos), a unidade
# passa a ser a sessão, que entra com todos os seus blocos (bootstrap de conglomerados): os blocos de uma sessão
# compartilham a interação estratégia × sessão e não são independentes (model.R; docs/09-emenda-blocos-atomicos.md).

# Matriz R × B de contagens: quantas vezes cada bloco entra em cada reamostra.
block_weights <- function(B, R, seed) {
  set_seed(seed)
  idx <- matrix(sample.int(B, R * B, replace = TRUE), nrow = R, ncol = B)
  W <- matrix(0, R, B)
  rows <- seq_len(R)
  for (j in seq_len(B)) {
    k <- cbind(rows, idx[, j])
    W[k] <- W[k] + 1
  }
  W
}

# Pesos R × B quando a unidade sorteada contém blocos: cada bloco recebe a contagem da sua unidade. Com uma unidade por
# bloco, é exatamente block_weights(B, R, seed).
unit_weights <- function(units, R, seed) {
  u <- factor(units, levels = unique(units))
  block_weights(nlevels(u), R, seed)[, as.integer(u), drop = FALSE]
}

# Unidade de reamostragem de cada bloco (na ordem de `blocks`): a sessão se os blocos estão aninhados em sessões.
resampling_units <- function(g, blocks) {
  pairs <- distinct(g, replicate, session_label)
  if (session_structure(pairs$replicate, pairs$session_label) != "blocos_na_sessao") return(blocks)
  pairs$session_label[match(blocks, pairs$replicate)]
}

# Testes pareados por bloco (só para os contrastes exploratórios): t de Student na diferença dos logs e dois testes
# unilaterais de equivalência com limites log(1 ∓ SESOI).
paired_tests <- function(dlog, sesoi) {
  dlog <- dlog[is.finite(dlog)]
  n <- length(dlog)
  if (n < 2 || sd(dlog) == 0) return(c(n_pares = n, p_diferenca = NA_real_, p_equivalencia = NA_real_))
  m <- mean(dlog)
  se <- sd(dlog) / sqrt(n)
  p_diff <- 2 * pt(-abs(m / se), n - 1)
  p_low <- pt((m - log(1 - sesoi)) / se, n - 1, lower.tail = FALSE)
  p_up <- pt((m - log(1 + sesoi)) / se, n - 1)
  c(n_pares = n, p_diferenca = p_diff, p_equivalencia = max(p_low, p_up))
}

# d: linhas com node, application, precision, workload_id, replicate e a métrica (> 0). Devolve, para cada estratégia e
# referência presentes na mesma carga, a razão das médias geométricas e os IC percentis (95% e 90%) do bootstrap.
bootstrap_ratios <- function(d, metric, refs, plan, tests = FALSE, sesoi = plan$sesoi$time_ratio) {
  R <- plan$bootstrap$resamples
  seed <- plan$bootstrap$seed
  lv <- plan$bootstrap$ci
  eq <- plan$equivalence$ci
  probs <- c((1 - lv) / 2, 1 - (1 - lv) / 2, (1 - eq) / 2, 1 - (1 - eq) / 2)
  d <- d %>% filter(is.finite(.data[[metric]]), .data[[metric]] > 0) %>% mutate(y = log(.data[[metric]]))
  empty <- tibble(node = character(), application = character(), workload_id = character(), precision = character(),
                  referencia = character(), metrica = character(), razao = double(), ic95_inf = double(), ic95_sup = double(),
                  ic90_inf = double(), ic90_sup = double(), n_blocos = integer(), n_blocos_ref = integer(), reamostras_validas = integer())
  if (!nrow(d)) return(empty)
  out <- list()
  for (g in split(d, list(d$node, d$application), drop = TRUE, sep = "\r")) {
    blocks <- sort(unique(g$replicate))
    B <- length(blocks)
    units <- resampling_units(g, blocks)
    W <- unit_weights(units, R, seed)
    bm <- g %>% group_by(precision, workload_id, replicate) %>% summarise(y = mean(y), .groups = "drop")
    for (w in sort(unique(bm$workload_id))) {
      bw <- bm[bm$workload_id == w, ]
      strategies <- sort(unique(bw$precision))
      X <- matrix(NA_real_, B, length(strategies), dimnames = list(NULL, strategies))
      X[cbind(match(bw$replicate, blocks), match(bw$precision, strategies))] <- bw$y
      A <- !is.na(X)
      X0 <- ifelse(A, X, 0)
      M <- (W %*% X0) / (W %*% A)  # R × S: média dos logs nas reamostras (NaN se nenhum bloco com dado)
      est <- colSums(X0) / colSums(A)
      for (ref in intersect(refs, strategies)) {
        others <- setdiff(strategies, ref)
        if (!length(others)) next
        LR <- M[, others, drop = FALSE] - M[, ref]
        q <- vapply(seq_along(others), function(j) {
          v <- LR[, j]
          v <- v[is.finite(v)]
          if (length(v) < 2 || n_distinct(units[A[, others[j]]]) < 2 || n_distinct(units[A[, ref]]) < 2) rep(NA_real_, 5)
          else c(quantile(v, probs, names = FALSE, type = 7), length(v))
        }, numeric(5))
        row <- tibble(node = g$node[1], application = g$application[1], workload_id = w, precision = others,
                      referencia = ref, metrica = metric,
                      razao = exp(est[others] - est[ref]),
                      ic95_inf = exp(q[1, ]), ic95_sup = exp(q[2, ]), ic90_inf = exp(q[3, ]), ic90_sup = exp(q[4, ]),
                      n_blocos = colSums(A)[others], n_blocos_ref = sum(A[, ref]), reamostras_validas = q[5, ])
        if (tests) {
          pt_ <- t(vapply(others, function(s) {
            paired <- tapply(X[, s] - X[, ref], units, mean, na.rm = TRUE)
            paired_tests(paired, sesoi)
          }, numeric(3)))
          row <- bind_cols(row, as_tibble(pt_))
        }
        out[[length(out) + 1]] <- row
      }
    }
  }
  bind_rows(empty, out) %>% arrange(node, application, workload_id, referencia, precision)
}

# Benjamini–Hochberg (q do plano) sobre os testes exploratórios; o número de testes é o de p-valores não ausentes.
bh_adjust <- function(p) {
  out <- rep(NA_real_, length(p))
  ok <- !is.na(p)
  if (any(ok)) out[ok] <- p.adjust(p[ok], method = "BH", n = sum(ok))
  out
}
