# Concordância entre nós (H4) e lista de investigação dirigida (docs/09 §9).

# τ-b de Kendall vetorizado nas linhas de duas matrizes R × S (mesmas colunas): soma dos produtos dos sinais dos pares
# sobre a raiz do produto das somas dos quadrados, que é o τ-b com empates.
kendall_rows <- function(X, Y) {
  S <- ncol(X)
  num <- numeric(nrow(X))
  dx <- numeric(nrow(X))
  dy <- numeric(nrow(X))
  for (i in seq_len(S - 1)) {
    for (j in (i + 1):S) {
      sx <- sign(X[, i] - X[, j])
      sy <- sign(Y[, i] - Y[, j])
      num <- num + sx * sy
      dx <- dx + sx^2
      dy <- dy + sy^2
    }
  }
  num / sqrt(dx * dy)
}

# Ordenação das estratégias por custo (média geométrica do tempo primário) em cada nó, aplicação e carga; τ de Kendall
# entre cada par de nós nas estratégias medidas nos dois, com IC percentil por bootstrap de blocos (blocos sorteados
# independentemente em cada nó, pois os blocos de nós diferentes não se correspondem).
node_rank_agreement <- function(primary, plan) {
  nodes <- sort(unique(primary$node))
  if (length(nodes) < 2) {
    note("nos", "um só nó nos dados: H4 (concordância entre nós) e o gatilho de mudança de ordem não são avaliados")
    return(list(ranks = tibble(), kendall = tibble()))
  }
  R <- plan$bootstrap$resamples
  lv <- plan$bootstrap$ci
  bm <- primary %>% filter(is.finite(kernel_time_per_sim_s), kernel_time_per_sim_s > 0) %>%
    group_by(node, application, workload_id, precision, replicate) %>%
    summarise(y = mean(log(kernel_time_per_sim_s)), .groups = "drop")
  ranks <- list()
  taus <- list()
  pairs <- combn(nodes, 2, simplify = FALSE)
  for (pr in pairs) {
    for (app in sort(unique(bm$application))) {
      for (w in sort(unique(bm$workload_id[bm$application == app]))) {
        sub <- bm %>% filter(application == app, workload_id == w)
        common <- sort(intersect(sub$precision[sub$node == pr[1]], sub$precision[sub$node == pr[2]]))
        if (length(common) < 3) next
        mats <- lapply(seq_along(pr), function(k) {
          s <- sub %>% filter(node == pr[k], precision %in% common)
          blocks <- sort(unique(s$replicate))
          X <- matrix(NA_real_, length(blocks), length(common))
          X[cbind(match(s$replicate, blocks), match(s$precision, common))] <- s$y
          A <- !is.na(X)
          X0 <- ifelse(A, X, 0)
          W <- block_weights(length(blocks), R, plan$bootstrap$seed + k - 1)
          list(est = colSums(X0) / colSums(A), boot = (W %*% X0) / (W %*% A))
        })
        ra <- rank(mats[[1]]$est, ties.method = "average")
        rb <- rank(mats[[2]]$est, ties.method = "average")
        ranks[[length(ranks) + 1]] <- tibble(no_a = pr[1], no_b = pr[2], application = app, workload_id = w,
                                             precision = common, ordem_a = ra, ordem_b = rb, mudanca = abs(ra - rb))
        tb <- kendall_rows(mats[[1]]$boot, mats[[2]]$boot)
        tb <- tb[is.finite(tb)]
        ci <- if (length(tb) > 1) quantile(tb, c((1 - lv) / 2, 1 - (1 - lv) / 2), names = FALSE) else c(NA, NA)
        tau <- kendall_rows(matrix(mats[[1]]$est, 1), matrix(mats[[2]]$est, 1))
        taus[[length(taus) + 1]] <- tibble(no_a = pr[1], no_b = pr[2], application = app, workload_id = w,
                                           n_estrategias = length(common), tau_b = tau, ic95_inf = ci[1], ic95_sup = ci[2],
                                           maior_mudanca = max(abs(ra - rb)))
      }
    }
  }
  list(ranks = bind_rows(ranks) %>% arrange(no_a, no_b, application, workload_id, precision),
       kendall = bind_rows(taus) %>% arrange(no_a, no_b, application, workload_id))
}

# Lista de investigação (§9): combinação = (nó, aplicação, estratégia, carga). Gatilhos: (a) atípico; (b) CV da célula
# acima do limite; (c) reprovação com valor não finito ou saturação; (d) mudança de mais de N posições entre nós.
# Controles: o mesmo número (× controls_per_flagged) de combinações sem gatilho, sorteadas com a semente do plano numa
# ordem fixa. A lista é um arquivo versionável, gerado antes de qualquer investigação.
investigation_list <- function(all_valid_flagged, cv, acc_rows, ranks, combos, plan) {
  tr <- plan$investigation$triggers
  key <- CELL_KEY
  trig <- list()
  if (isTRUE(tr$outlier)) {
    trig$atipico <- all_valid_flagged %>% filter(atipico %in% TRUE) %>% group_by(!!!syms(key)) %>%
      summarise(detalhe = sprintf("%d tentativa(s) atípica(s), maior desvio relativo %.3g", n(), max(abs(desvio_relativo))),
                .groups = "drop")
  }
  if (!is.null(tr$cell_cv_above)) {
    trig$cv_alto <- cv %>% filter(!is.na(cv), cv > tr$cell_cv_above) %>%
      transmute(!!!syms(key), detalhe = sprintf("CV %.3g com %d execuções", cv, n))
  }
  if (isTRUE(tr$nonfinite_or_saturation) && nrow(acc_rows)) {
    sat <- !is.na(acc_rows$output_saturated_count) & acc_rows$output_saturated_count > 0
    trig$nao_finito_ou_saturacao <- acc_rows %>% mutate(sat = sat) %>%
      filter(aprovada %in% FALSE, nao_finito | sat) %>%
      group_by(!!!syms(key)) %>%
      summarise(detalhe = sprintf("reprovada: %d linha(s) com não finitos, %d com saturação", sum(nao_finito), sum(sat)),
                .groups = "drop")
  }
  if (!is.null(tr$rank_shift_between_nodes_above) && nrow(ranks)) {
    big <- ranks %>% filter(mudanca > tr$rank_shift_between_nodes_above)
    trig$mudanca_de_ordem <- bind_rows(
      big %>% transmute(node = no_a, application, precision, workload_id, outro = no_b, ordem = ordem_a, ordem_outro = ordem_b),
      big %>% transmute(node = no_b, application, precision, workload_id, outro = no_a, ordem = ordem_b, ordem_outro = ordem_a)) %>%
      group_by(!!!syms(key)) %>%
      summarise(detalhe = paste(sprintf("posição %g contra %g em %s", ordem, ordem_outro, outro), collapse = "; "), .groups = "drop")
  }
  flagged <- bind_rows(imap(trig, ~ .x %>% mutate(gatilho = .y)))
  if (!nrow(flagged)) flagged <- tibble(node = character(), application = character(), precision = character(),
                                        workload_id = character(), gatilho = character(), detalhe = character())
  flagged <- flagged %>% group_by(!!!syms(key)) %>%
    summarise(gatilhos = paste(sort(unique(gatilho)), collapse = ";"), detalhe = paste(detalhe, collapse = " | "), .groups = "drop") %>%
    mutate(papel = "investigar")
  pool <- combos %>% distinct(!!!syms(key)) %>% anti_join(flagged, by = key) %>% arrange(!!!syms(key))
  n_ctrl <- min(nrow(pool), nrow(flagged) * (plan$investigation$controls_per_flagged %||% 1))
  set_seed(plan$investigation$controls_seed)
  controls <- if (n_ctrl > 0) pool[sort(sample.int(nrow(pool), n_ctrl)), ] else pool[0, ]
  if (nrow(flagged) && n_ctrl < nrow(flagged)) note("investigacao", sprintf("só %d combinações normais para %d marcadas", n_ctrl, nrow(flagged)))
  bind_rows(flagged, controls %>% mutate(gatilhos = "", detalhe = "controle sorteado", papel = "controle")) %>%
    select(papel, all_of(key), gatilhos, detalhe) %>%
    arrange(papel != "investigar", !!!syms(key))
}
