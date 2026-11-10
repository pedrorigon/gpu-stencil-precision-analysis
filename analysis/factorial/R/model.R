# Modelo misto por nó e aplicação (docs/09 §5; plan.json "model"):
#   log(T) ~ estratégia × carga + (1 | bloco) + (1 | bloco:sessão)
# ajustado com nlme::lme (REML) na parametrização de médias de célula (y ~ 0 + célula, uma célula por estratégia × carga),
# que gera o mesmo espaço de efeitos fixos de precision * workload_id e torna os contrastes diretos. Razões e IC vêm de
# L·β e L·V·L' com t nos graus de liberdade do nlme. Se o ajuste aninhado falha (ou a sessão coincide com o bloco), cai
# para (1 | bloco) e, por fim, para mínimos quadrados generalizados sem efeito aleatório; o modelo usado fica registrado.

fit_time_model <- function(d, metric = "kernel_time_per_sim_s") {
  d <- d %>% filter(is.finite(.data[[metric]]), .data[[metric]] > 0) %>% arrange(row_id) %>%
    mutate(y = log(.data[[metric]]),
           cell = factor(paste(precision, workload_id, sep = "|")),
           bloco = factor(replicate),
           sessao = factor(session_label))
  n_blocks <- nlevels(d$bloco)
  n_block_sessions <- n_distinct(paste(d$bloco, d$sessao))
  forms <- list()
  if (n_blocks >= 2 && n_block_sessions > n_blocks) forms$aninhado <- ~ 1 | bloco/sessao
  if (n_blocks >= 2) forms$bloco <- ~ 1 | bloco
  # Iterações EM no padrão do nlme (25): com 512 células e 7.680 linhas, 100 iterações custavam 116 s contra 31 s, com
  # a mesma solução (efeitos fixos iguais até 1e-11, mesma log-verossimilhança).
  ctrl <- nlme::lmeControl(maxIter = 500, msMaxIter = 500, returnObject = TRUE)
  notes <- character()
  fit <- NULL
  kind <- NA_character_
  for (nm in names(forms)) {
    res <- tryCatch(
      withCallingHandlers(
        nlme::lme(y ~ 0 + cell, random = forms[[nm]], data = d, method = "REML", control = ctrl),
        warning = function(w) {
          notes <<- c(notes, paste0(nm, ": ", conditionMessage(w)))
          invokeRestart("muffleWarning")
        }),
      error = function(e) {
        notes <<- c(notes, paste0(nm, ": ", conditionMessage(e)))
        NULL
      })
    if (!is.null(res)) {
      fit <- res
      kind <- nm
      break
    }
  }
  if (is.null(fit)) {
    fit <- nlme::gls(y ~ 0 + cell, data = d, method = "REML")
    kind <- "sem_efeito_aleatorio"
  }
  if (n_blocks >= 2 && n_block_sessions == n_blocks) notes <- c(notes, "uma sessão por bloco: a sessão não se separa do bloco")
  beta <- coef_fixed(fit)
  cells <- tibble(coef = names(beta), cell = sub("^cell", "", names(beta))) %>%
    mutate(precision = sub("\\|.*$", "", cell), workload_id = sub("^[^|]*\\|", "", cell))
  df <- if (inherits(fit, "lme")) fit$fixDF$X[names(beta)] else rep(fit$dims$N - fit$dims$p, length(beta))
  list(fit = fit, kind = kind, notes = notes, data = d, beta = beta, V = as.matrix(vcov(fit))[names(beta), names(beta)],
       df = setNames(as.numeric(df), names(beta)), cells = cells, n_blocks = n_blocks, n_block_sessions = n_block_sessions)
}

coef_fixed <- function(fit) if (inherits(fit, "lme")) nlme::fixef(fit) else coef(fit)

# Contrastes L·β. L: matriz (contrastes × coeficientes) com nomes de colunas iguais aos de beta.
estimate_contrasts <- function(mi, L, plan) {
  if (!nrow(L)) return(tibble())
  lv <- plan$bootstrap$ci
  eq <- plan$equivalence$ci
  est <- drop(L %*% mi$beta)
  se <- sqrt(pmax(rowSums((L %*% mi$V) * L), 0))
  df <- apply(L != 0, 1, function(r) min(mi$df[r]))
  t95 <- qt(1 - (1 - lv) / 2, df)
  t90 <- qt(1 - (1 - eq) / 2, df)
  tibble(log_razao = est, ep_log = se, gl = df,
         razao = exp(est), ic95_inf = exp(est - t95 * se), ic95_sup = exp(est + t95 * se),
         ic90_inf = exp(est - t90 * se), ic90_sup = exp(est + t90 * se),
         p_valor = 2 * pt(-abs(est / se), df))
}

# Matriz L a partir de listas de pesos por célula ("precision|workload_id" -> peso).
weights_to_L <- function(mi, weights) {
  L <- matrix(0, length(weights), length(mi$beta), dimnames = list(NULL, names(mi$beta)))
  for (i in seq_along(weights)) {
    w <- weights[[i]]
    L[i, paste0("cell", names(w))] <- w
  }
  L
}

# Q1: razão de cada estratégia contra cada referência, na mesma carga (efeitos de bloco e sessão saem no contraste).
model_ratios <- function(mi, refs, plan) {
  cells <- mi$cells
  specs <- list()
  for (w in sort(unique(cells$workload_id))) {
    present <- sort(cells$precision[cells$workload_id == w])
    for (ref in intersect(refs, present)) {
      for (s in setdiff(present, ref)) {
        specs[[length(specs) + 1]] <- list(workload_id = w, precision = s, referencia = ref,
                                           w = setNames(c(1, -1), c(paste(s, w, sep = "|"), paste(ref, w, sep = "|"))))
      }
    }
  }
  if (!length(specs)) return(tibble())
  L <- weights_to_L(mi, map(specs, "w"))
  bind_cols(tibble(workload_id = map_chr(specs, "workload_id"), precision = map_chr(specs, "precision"),
                   referencia = map_chr(specs, "referencia")),
            estimate_contrasts(mi, L, plan))
}

# H3: interação estratégia × carga. Cargas divididas pela mediana de `cells` da aplicação (metade de baixo = pequenas,
# metade de cima = grandes; com número ímpar, a do meio fica de fora). Contraste: média de log R nas grandes menos média
# nas pequenas, só nas cargas em que a estratégia e a referência foram medidas. Razão < 1: o ganho relativo cresce
# nas cargas grandes.
workload_halves <- function(sizes) {
  sizes <- sizes %>% distinct(workload_id, cells) %>% arrange(cells, workload_id)
  n <- nrow(sizes)
  h <- n %/% 2
  sizes %>% mutate(metade = case_when(row_number() <= h ~ "pequena", row_number() > n - h ~ "grande", TRUE ~ "meio"))
}

model_interaction <- function(mi, refs, halves, plan) {
  cells <- mi$cells
  small <- halves$workload_id[halves$metade == "pequena"]
  large <- halves$workload_id[halves$metade == "grande"]
  specs <- list()
  for (ref in refs) {
    for (s in setdiff(sort(unique(cells$precision)), ref)) {
      both <- function(ws) ws[paste(s, ws, sep = "|") %in% cells$cell & paste(ref, ws, sep = "|") %in% cells$cell]
      ws <- both(small)
      wl <- both(large)
      if (!length(ws) || !length(wl)) next
      w <- c(setNames(rep(1 / length(wl), length(wl)), paste(s, wl, sep = "|")),
             setNames(rep(-1 / length(wl), length(wl)), paste(ref, wl, sep = "|")),
             setNames(rep(-1 / length(ws), length(ws)), paste(s, ws, sep = "|")),
             setNames(rep(1 / length(ws), length(ws)), paste(ref, ws, sep = "|")))
      specs[[length(specs) + 1]] <- list(precision = s, referencia = ref, w = w,
                                         cargas_pequenas = paste(ws, collapse = ";"), cargas_grandes = paste(wl, collapse = ";"))
    }
  }
  if (!length(specs)) return(tibble())
  L <- weights_to_L(mi, map(specs, "w"))
  bind_cols(tibble(precision = map_chr(specs, "precision"), referencia = map_chr(specs, "referencia"),
                   cargas_pequenas = map_chr(specs, "cargas_pequenas"), cargas_grandes = map_chr(specs, "cargas_grandes")),
            estimate_contrasts(mi, L, plan))
}

# Resíduos normalizados do nível mais interno, com ordem de execução e temperatura inicial (docs/09 §5).
model_residuals <- function(mi) {
  r <- as.numeric(residuals(mi$fit, type = "normalized"))
  mi$data %>% transmute(row_id, run_order, start_temp_c, residuo = r, ajustado = as.numeric(fitted(mi$fit)))
}

residual_summary <- function(res) {
  r <- res$residuo
  n <- length(r)
  m <- mean(r)
  s <- sd(r)
  spear <- function(x) {
    ok <- is.finite(x) & is.finite(r)
    if (sum(ok) < 3 || sd(x[ok]) == 0) NA_real_ else cor(x[ok], r[ok], method = "spearman")
  }
  tibble(n = n, media = m, dp = s,
         assimetria = mean((r - m)^3) / s^3, curtose_excesso = mean((r - m)^4) / s^4 - 3,
         fracao_acima_de_3 = mean(abs(r) > 3),
         spearman_ordem = spear(res$run_order), spearman_temperatura = spear(res$start_temp_c))
}

# Componentes de variância (bloco, sessão dentro do bloco, resíduo) com os IC aproximados do nlme (docs/09 §5 e §7).
variance_components <- function(mi) {
  fit <- mi$fit
  if (!inherits(fit, "lme")) {
    return(tibble(componente = c("bloco", "sessao", "residuo"), dp = c(NA, NA, fit$sigma),
                  ic95_inf = NA_real_, ic95_sup = NA_real_))
  }
  sds <- map_dbl(as.matrix(fit$modelStruct$reStruct), ~ sqrt(.x[1, 1]) * fit$sigma)
  iv <- tryCatch(nlme::intervals(fit, which = "var-cov"), error = function(e) NULL)
  ci <- function(level) {
    if (is.null(iv) || is.null(iv$reStruct[[level]])) return(c(NA_real_, NA_real_))
    as.numeric(iv$reStruct[[level]][1, c("lower", "upper")])
  }
  # Sem o nível da sessão no modelo (sessão igual ao bloco, ou ajuste aninhado sem convergência), a componente fica NA:
  # a variação entre sessões está dentro da do bloco e sai dos contrastes dentro do bloco.
  comps <- tibble(componente = c("bloco", "sessao"), nivel = c("bloco", "sessao")) %>%
    mutate(dp = unname(sds[nivel]),
           ic95_inf = map_dbl(nivel, ~ ci(.x)[1]), ic95_sup = map_dbl(nivel, ~ ci(.x)[2])) %>%
    select(-nivel)
  sig <- if (is.null(iv)) c(NA_real_, NA_real_) else as.numeric(iv$sigma[c("lower", "upper")])
  bind_rows(comps, tibble(componente = "residuo", dp = fit$sigma, ic95_inf = sig[1], ic95_sup = sig[2]))
}

# Regra de réplicas (docs/09 §7): meia-largura esperada do IC de 95% de um contraste dentro do bloco (Q1) com k blocos.
# Pelo modelo: o contraste perde o efeito do bloco; o da sessão sai só quando as duas execuções caem na mesma sessão, e
# a regra supõe o pior caso (sessões diferentes): Var(d) = 2(σ²_res + σ²_sessão); meia-largura = t(k−1)·sqrt(Var(d)/k).
# Empírica: desvio-padrão das diferenças pareadas de cada contraste nos blocos observados (quantil 95% e máximo entre
# contrastes). A regra olha só larguras, nunca estimativas de efeito; a meta é a meia-largura relativa exp(h) − 1.
replicate_rule <- function(vc, contrasts_sd, plan, max_blocks = 15L) {
  target <- plan$replicates$target_halfwidth
  lv <- plan$replicates$ci
  k <- seq(2L, max_blocks)
  s2 <- function(name) {
    v <- vc$dp[vc$componente == name]
    if (!length(v) || is.na(v)) 0 else v^2
  }
  var_d <- 2 * (s2("residuo") + s2("sessao"))
  tq <- qt(1 - (1 - lv) / 2, k - 1)
  model_hw <- exp(tq * sqrt(var_d / k)) - 1
  sds <- contrasts_sd[is.finite(contrasts_sd)]
  emp <- if (length(sds)) {
    vapply(k, function(kk) {
      h <- exp(qt(1 - (1 - lv) / 2, kk - 1) * sds / sqrt(kk)) - 1
      c(quantile(h, 0.95, names = FALSE), max(h))
    }, numeric(2))
  } else matrix(NA_real_, 2, length(k))
  tibble(blocos = k, meia_largura_modelo = model_hw, meia_largura_p95_contrastes = emp[1, ],
         meia_largura_max_contrastes = emp[2, ], n_contrastes = length(sds), meta = target,
         meta_atingida = model_hw <= target & !is.na(emp[1, ]) & emp[1, ] <= target)
}

# Desvio-padrão das diferenças pareadas por bloco (s − referência, mesma carga) nos dados primários de um grupo.
paired_sd <- function(d, refs, metric = "kernel_time_per_sim_s") {
  bm <- d %>% filter(is.finite(.data[[metric]]), .data[[metric]] > 0) %>%
    group_by(precision, workload_id, replicate) %>% summarise(y = mean(log(.data[[metric]])), .groups = "drop")
  out <- c()
  done <- character()
  for (ref in intersect(refs, unique(bm$precision))) {
    r <- bm %>% filter(precision == ref) %>% select(workload_id, replicate, y_ref = y)
    # O contraste entre as duas referências entra uma vez só (fp32 contra fp64 tem a mesma dispersão que o inverso).
    x <- bm %>% filter(precision != ref, !(precision %in% done)) %>% inner_join(r, by = c("workload_id", "replicate")) %>%
      group_by(precision, workload_id) %>%
      summarise(n = n(), s = if (n() > 1) sd(y - y_ref) else NA_real_, .groups = "drop")
    out <- c(out, x$s)
    done <- c(done, ref)
  }
  out
}
