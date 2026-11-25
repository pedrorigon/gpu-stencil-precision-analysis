# Modelo misto por nó e aplicação (docs/09 §5; plan.json "model"):
#   log(T) ~ estratégia × carga + (1 | bloco) + (1 | bloco:sessão)
# ajustado com nlme::lme (REML) na parametrização de médias de célula (y ~ 0 + célula, uma célula por estratégia × carga),
# que gera o mesmo espaço de efeitos fixos de precision * workload_id e torna os contrastes diretos. Razões e IC vêm de
# L·β e L·V·L' com t nos graus de liberdade do nlme. Se o ajuste aninhado falha (ou a sessão coincide com o bloco), cai
# para (1 | bloco) e, por fim, para mínimos quadrados generalizados sem efeito aleatório; o modelo usado fica registrado.
#
# Blocos atômicos (vários blocos inteiros por sessão) invertem o aninhamento: o bloco fica dentro da sessão, e a fórmula
# do plano degenera em (1 | bloco). Interceptos de sessão se cancelam nos contrastes dentro do bloco, mas uma interação
# estratégia × sessão (estado da alocação que afeta estratégias de modo diferente) é comum aos blocos da sessão; tratá-los
# como independentes estreita os IC (cobertura de 0,73 a 0,84 em simulação). Nessa estrutura o modelo é
#   log(T) ~ célula + (1 | sessão) + (1 | sessão:célula) + (1 | sessão:bloco)
# (pdBlocked: intercepto e interação com variância única por sessão; bloco aninhado), e os contrastes usam os graus de
# liberdade da interação sessão × célula (combinações observadas − sessões − células + 1), o termo de erro dos contrastes
# entre células quando as sessões são as unidades. Simulação em tests/analysis/factorial_session_coverage.R; emenda
# ao plano em docs/09-emenda-blocos-atomicos.md (DEC-073, aprovada em 25/11/2026).

# Estrutura de blocos e sessões de um grupo: "blocos_na_sessao" (cada bloco numa só sessão e alguma sessão com vários
# blocos: blocos atômicos), "uma_sessao_por_bloco" (sessão = bloco) ou "sessoes_no_bloco" (algum bloco atravessa sessões;
# inclui sessões que cortam blocos pela ordem de execução).
session_structure <- function(block, session) {
  pairs <- unique(data.frame(block = as.character(block), session = as.character(session)))
  if (!nrow(pairs) || any(duplicated(pairs$block))) return("sessoes_no_bloco")
  if (any(duplicated(pairs$session))) "blocos_na_sessao" else "uma_sessao_por_bloco"
}

# Graus de liberdade da interação sessão × célula numa tabela possivelmente incompleta (conectada).
interaction_df <- function(d) max(1L, n_distinct(d$sessao, d$cell) - nlevels(droplevels(d$sessao)) - nlevels(droplevels(d$cell)) + 1L)

fit_time_model <- function(d, metric = "kernel_time_per_sim_s") {
  d <- d %>% filter(is.finite(.data[[metric]]), .data[[metric]] > 0) %>% arrange(row_id) %>%
    mutate(y = log(.data[[metric]]),
           cell = factor(paste(precision, workload_id, sep = "|")),
           bloco = factor(replicate),
           sessao = factor(session_label))
  n_blocks <- nlevels(d$bloco)
  n_block_sessions <- n_distinct(paste(d$bloco, d$sessao))
  structure <- session_structure(d$bloco, d$sessao)
  # Iterações EM no padrão do nlme (25): com 512 células e 7.680 linhas, 100 iterações custavam 116 s contra 31 s, com
  # a mesma solução (efeitos fixos iguais até 1e-11, mesma log-verossimilhança).
  ctrl <- nlme::lmeControl(maxIter = 500, msMaxIter = 500, returnObject = TRUE)
  forms <- list()
  if (structure == "blocos_na_sessao" && nlevels(d$sessao) >= 2 && nlevels(d$cell) >= 2) {
    inter <- list(sessao = nlme::pdBlocked(list(nlme::pdIdent(~ 1), nlme::pdIdent(~ 0 + cell))), bloco = ~ 1)
    # Sem a matriz aproximada das variâncias (apVar) quando ela é singular: os efeitos fixos não dependem dela, só os IC
    # das componentes de variância, que ficam ausentes.
    forms$sessao_interacao <- list(random = inter, control = ctrl)
    forms$sessao_interacao_sem_apvar <- list(random = inter, control = modifyList(ctrl, list(apVar = FALSE)))
  }
  if (n_blocks >= 2 && n_block_sessions > n_blocks) forms$aninhado <- list(random = ~ 1 | bloco/sessao, control = ctrl)
  if (n_blocks >= 2) forms$bloco <- list(random = ~ 1 | bloco, control = ctrl)
  notes <- character()
  fit <- NULL
  kind <- NA_character_
  for (nm in names(forms)) {
    res <- tryCatch(
      withCallingHandlers(
        nlme::lme(y ~ 0 + cell, random = forms[[nm]]$random, data = d, method = "REML", control = forms[[nm]]$control),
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
      kind <- sub("_sem_apvar$", "", nm)
      break
    }
  }
  if (is.null(fit)) {
    fit <- nlme::gls(y ~ 0 + cell, data = d, method = "REML")
    kind <- "sem_efeito_aleatorio"
  }
  if (structure == "uma_sessao_por_bloco" && n_blocks >= 2) notes <- c(notes, "uma sessão por bloco: a sessão não se separa do bloco")
  beta <- coef_fixed(fit)
  cells <- tibble(coef = names(beta), cell = sub("^cell", "", names(beta))) %>%
    mutate(precision = sub("\\|.*$", "", cell), workload_id = sub("^[^|]*\\|", "", cell))
  df <- if (inherits(fit, "lme")) fit$fixDF$X[names(beta)] else rep(fit$dims$N - fit$dims$p, length(beta))
  if (kind == "sessao_interacao") {
    df <- rep(interaction_df(d), length(beta))
    notes <- c(notes, sprintf("blocos aninhados em %d sessões: contrastes com %d gl da interação sessão × célula",
                              nlevels(d$sessao), df[1]))
  } else if (structure == "blocos_na_sessao") {
    notes <- c(notes, "blocos aninhados em sessões sem o modelo de interação: IC dos contrastes podem ser estreitos demais")
  }
  list(fit = fit, kind = kind, notes = notes, data = d, beta = beta, V = as.matrix(vcov(fit))[names(beta), names(beta)],
       df = setNames(as.numeric(df), names(beta)), cells = cells, n_blocks = n_blocks, n_block_sessions = n_block_sessions,
       structure = structure)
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
  mats <- as.matrix(fit$modelStruct$reStruct)
  sds <- map_dbl(mats, ~ sqrt(.x[1, 1]) * fit$sigma)
  iv <- tryCatch(nlme::intervals(fit, which = "var-cov"), error = function(e) NULL)
  ci <- function(level, row = 1) {
    if (is.null(iv) || is.null(iv$reStruct[[level]]) || nrow(iv$reStruct[[level]]) < row) return(c(NA_real_, NA_real_))
    as.numeric(iv$reStruct[[level]][row, c("lower", "upper")])
  }
  # Sem o nível da sessão no modelo (sessão igual ao bloco, ou ajuste aninhado sem convergência), a componente fica NA:
  # a variação entre sessões está dentro da do bloco e sai dos contrastes dentro do bloco.
  comps <- tibble(componente = c("bloco", "sessao"), nivel = c("bloco", "sessao")) %>%
    mutate(dp = unname(sds[nivel]),
           ic95_inf = map_dbl(nivel, ~ ci(.x)[1]), ic95_sup = map_dbl(nivel, ~ ci(.x)[2])) %>%
    select(-nivel)
  if (identical(mi$kind, "sessao_interacao")) {
    # pdBlocked da sessão: [1, 1] é o intercepto, [2, 2] a variância única da interação sessão × célula.
    comps <- bind_rows(comps, tibble(componente = "sessao_celula", dp = sqrt(mats$sessao[2, 2]) * fit$sigma,
                                     ic95_inf = ci("sessao", 2)[1], ic95_sup = ci("sessao", 2)[2]))
  }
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

# Regra de sessões para blocos atômicos (docs/09-emenda-blocos-atomicos.md; DEC-073). Com J sessões de K blocos cada, um contraste
# dentro do bloco perde os interceptos de sessão e de bloco e fica com Var = 2(σ²_sessão×célula / J + σ²_res / (J·K)),
# com (J − 1)(C − 1) gl (C células). Meia-largura relativa exp(t·ep) − 1 contra a meta do plano. Mais blocos por sessão
# só reduzem o termo residual: a interação exige mais sessões (alocações).
session_rule <- function(vc, n_cells, plan, sessions = 2:12, per_session = 1:6) {
  s2 <- function(name) {
    v <- vc$dp[vc$componente == name]
    if (!length(v) || is.na(v)) 0 else v^2
  }
  lv <- plan$replicates$ci
  tidyr::crossing(sessoes = sessions, blocos_por_sessao = per_session) %>%
    mutate(blocos = sessoes * blocos_por_sessao, gl = (sessoes - 1) * (n_cells - 1),
           ep = sqrt(2 * (s2("sessao_celula") / sessoes + s2("residuo") / blocos)),
           meia_largura = exp(qt(1 - (1 - lv) / 2, gl) * ep) - 1,
           meta = plan$replicates$target_halfwidth, meta_atingida = meia_largura <= meta)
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
