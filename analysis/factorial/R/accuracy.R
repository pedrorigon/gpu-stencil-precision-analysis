# Fidelidade (docs/09 Q2 e Q4; §2): aprovação pelo critério de plan.json, resumos por estratégia e carga (determinísticas:
# um valor; SR: distribuição entre sementes), evolução do erro E(t_k) e fronteira de Pareto custo × erro.
# FP64 é a referência computacional, não a verdade física.

# Coluna de uma métrica num campo: o primeiro campo do critério é o principal (acc_*); o campo q do Fletcher, acc_q_*.
acc_column <- function(field, metric, main_field) if (field == main_field) paste0("acc_", metric) else paste0("acc_", field, "_", metric)

# Valor que decide a aprovação em cada linha (o pior entre os campos do critério) e a aprovação recalculada pelo plano:
# reprova com valor não finito, contagem de não finitos > 0 ou valor acima do limite.
acceptance_rows <- function(acc, plan) {
  acc$valor_criterio <- NA_real_
  acc$aprovada <- NA
  acc$metrica_criterio <- NA_character_
  acc$limite <- NA_real_
  for (app in unique(acc$application)) {
    rule <- plan$acceptance[[app]]
    i <- acc$application == app
    if (is.null(rule)) {
      note("acuracia", sprintf("sem critério de aprovação no plano para %s", app))
      next
    }
    cols <- vapply(rule$fields, acc_column, "", metric = rule$metric, main_field = rule$fields[1])
    vals <- as.matrix(as.data.frame(lapply(cols, function(cl) acc[[cl]][i])))
    worst <- apply(vals, 1, function(v) if (any(is.na(v) & !is.nan(v))) NA_real_ else if (any(!is.finite(v))) Inf else max(v))
    field_prefix <- if (app == "fletcher") c("acc_", "acc_q_") else "acc_"
    any_problem <- function(suffix, predicate) Reduce(`|`, lapply(paste0(field_prefix, suffix),
                                                                      function(col) predicate(acc[[col]][i])))
    missing <- any_problem("error", nz) | any_problem("nonfinite_reference", function(x) is.na(x) | x > 0)
    nonfinite <- any_problem("nonfinite_candidate", function(x) !is.na(x) & x > 0)
    missing <- missing | any_problem("nonfinite_candidate", is.na)
    acc$valor_criterio[i] <- ifelse(missing, NA_real_, ifelse(nonfinite, Inf, worst))
    acc$aprovada[i] <- ifelse(is.na(acc$valor_criterio[i]), NA, is.finite(acc$valor_criterio[i]) & acc$valor_criterio[i] <= rule$limit)
    acc$metrica_criterio[i] <- rule$metric
    acc$limite[i] <- rule$limit
  }
  acc %>% mutate(nao_finito = (!is.na(acc_nonfinite_candidate) & acc_nonfinite_candidate > 0) |
                   (!is.na(valor_criterio) & !is.finite(valor_criterio)),
                 confere_registro = ifelse(is.na(acc_criterion_pass) | is.na(aprovada), NA, acc_criterion_pass == aprovada),
                 metrica_registro_confere = ifelse(is.na(acc_criterion_metric), NA, acc_criterion_metric == metrica_criterio))
}

# T2: aprovação por estratégia e carga. Determinística: deve haver um único valor (entre nós e tentativas); o pior é o
# usado. SR: uma decisão por semente (a semente reprova se reprovar em algum nó); aprovada só se todas as sementes passam.
acceptance_table <- function(acc) {
  if (!nrow(acc)) return(tibble(application = character(), precision = character(), workload_id = character(),
                                aprovada = logical(), valor = double(), metrica = character()))
  per_seed <- acc %>%
    mutate(semente = ifelse(stochastic, rounding_seed, "determinística")) %>%
    group_by(application, precision, workload_id, stochastic, semente) %>%
    summarise(valor = if (all(is.na(valor_criterio))) NA_real_ else max(valor_criterio, na.rm = TRUE),
              aprovada = if (any(is.na(aprovada))) NA else all(aprovada),
              n_valores_distintos = n_distinct(valor_criterio), n_linhas = n(), nos = paste(sort(unique(node)), collapse = ";"),
              nao_finito = any(nao_finito), confere = all(confere_registro %in% c(TRUE, NA)),
              metrica = first(metrica_criterio), limite = first(limite), .groups = "drop")
  # O valor resumido vem por último: dentro do summarise, as expressões seguintes enxergariam o resumo, não a coluna.
  per_seed %>% group_by(application, precision, workload_id, stochastic) %>%
    summarise(tipo = ifelse(first(stochastic), "SR", "determinística"),
              metrica = first(metrica), limite = first(limite),
              n_linhas = sum(n_linhas), n_sementes = ifelse(first(stochastic), n(), NA_integer_),
              nos = paste(sort(unique(unlist(strsplit(nos, ";")))), collapse = ";"),
              valor_min = safe_stat(valor, min), valor_max = safe_stat(valor, max),
              taxa_aprovacao = if (all(is.na(aprovada))) NA_real_ else mean(aprovada, na.rm = TRUE),
              valores_inconsistentes = !first(stochastic) & any(n_valores_distintos > 1),
              nao_finitos = sum(nao_finito), aprovacao_registrada_confere = all(confere),
              valor = if (first(stochastic)) safe_stat(valor, median) else safe_stat(valor, max),
              aprovada = if (any(is.na(aprovada))) NA else all(aprovada), .groups = "drop") %>%
    select(application, precision, workload_id, tipo, metrica, limite, valor, valor_min, valor_max, aprovada, taxa_aprovacao,
           n_linhas, n_sementes, nos, nao_finitos, valores_inconsistentes, aprovacao_registrada_confere) %>%
    arrange(application, precision, workload_id)
}

safe_stat <- function(x, f) if (all(is.na(x) & !is.nan(x))) NA_real_ else f(x[!(is.na(x) & !is.nan(x))])

# Resumo das métricas de fidelidade (campo principal e q), em formato longo.
accuracy_summary <- function(acc, plan) {
  metrics <- plan$metrics$accuracy
  cols <- c(setNames(paste0("acc_", metrics), paste0("principal:", metrics)),
            setNames(paste0("acc_q_", metrics), paste0("q:", metrics)))
  cols <- cols[cols %in% names(acc)]
  acc %>% select(application, precision, workload_id, stochastic, rounding_seed, all_of(unname(cols))) %>%
    pivot_longer(all_of(unname(cols)), names_to = "coluna", values_to = "valor") %>%
    filter(!is.na(valor) | is.nan(valor)) %>%
    mutate(campo = ifelse(grepl("^acc_q_", coluna), "q", "principal"),
           metrica = sub("^acc_(q_)?", "", coluna)) %>%
    group_by(application, precision, workload_id, campo, metrica) %>%
    summarise(tipo = ifelse(first(stochastic), "SR", "determinística"), n = n(),
              n_sementes = n_distinct(rounding_seed[stochastic]),
              mediana = median(valor), minimo = min(valor), maximo = max(valor),
              media = mean(valor), dp = if (n() > 1) sd(valor) else NA_real_, n_nao_finitos = sum(!is.finite(valor)),
              .groups = "drop") %>%
    arrange(application, precision, workload_id, campo, metrica)
}

# Evolução do erro (H2a): inclinação de log E(t_k) em log k por estratégia, carga, semente e campo (p e q do Fletcher
# nunca se misturam); zeros e não finitos ficam fora do ajuste (contados). Linhas repetidas da mesma amostra (ex.: dois
# nós) são resumidas pela mediana.
MAIN_FIELD <- c(hotspot3d = "temperature", fletcher = "p")
evolution_prepare <- function(evo) {
  if (!"field" %in% names(evo)) evo$field <- NA_character_
  evo %>% mutate(rounding_seed = ifelse(is.na(rounding_seed), "", rounding_seed),
                 field = ifelse(is.na(field) | field == "", unname(MAIN_FIELD[application]), field)) %>%
    group_by(application, precision, workload_id, rounding_seed, field, step) %>%
    summarise(n_linhas = n(), n_distintos = n_distinct(relative_l2_error),
              relative_l2_error = median(relative_l2_error), max_abs_error = median(max_abs_error), .groups = "drop") %>%
    arrange(application, precision, workload_id, rounding_seed, field, step)
}

evolution_slopes <- function(evo) {
  per_seed <- evo %>% group_by(application, precision, workload_id, field, rounding_seed) %>%
    summarise(n_amostras = n(),
              n_usadas = sum(is.finite(relative_l2_error) & relative_l2_error > 0 & step > 0),
              inclinacao = {
                ok <- is.finite(relative_l2_error) & relative_l2_error > 0 & step > 0
                if (sum(ok) >= 3 && length(unique(step[ok])) >= 3) unname(coef(lm(log(relative_l2_error[ok]) ~ log(step[ok])))[2]) else NA_real_
              }, .groups = "drop")
  per_seed %>% group_by(application, precision, workload_id, field) %>%
    summarise(n_sementes = n(), n_com_inclinacao = sum(!is.na(inclinacao)),
              inclinacao_mediana = if (all(is.na(inclinacao))) NA_real_ else median(inclinacao, na.rm = TRUE),
              inclinacao_min = if (all(is.na(inclinacao))) NA_real_ else min(inclinacao, na.rm = TRUE),
              inclinacao_max = if (all(is.na(inclinacao))) NA_real_ else max(inclinacao, na.rm = TRUE),
              fracao_positiva = if (all(is.na(inclinacao))) NA_real_ else mean(inclinacao > 0, na.rm = TRUE),
              .groups = "drop") %>%
    mutate(erro_cresce = ifelse(is.na(inclinacao_mediana), NA, inclinacao_mediana > 0)) %>%
    arrange(application, precision, workload_id, field)
}

# Fronteira de Pareto por nó, aplicação e carga: custo = razão da média geométrica do tempo contra FP64 (ou o tempo,
# sem FP64 na carga); erro = valor do critério de aprovação (SR: mediana entre sementes). Uma estratégia está na
# fronteira se nenhuma outra tem custo e erro menores ou iguais com pelo menos um estritamente menor. Estratégias com
# erro não finito ou sem erro medido ficam fora da fronteira (marcadas).
pareto_front <- function(gm, t2, refs) {
  base <- gm %>% filter(precision == refs[1]) %>% select(node, application, workload_id, gm_ref = media_geometrica)
  d <- gm %>% left_join(base, by = c("node", "application", "workload_id")) %>%
    mutate(custo = ifelse(is.na(gm_ref), media_geometrica, media_geometrica / gm_ref),
           custo_unidade = ifelse(is.na(gm_ref), "s", paste0("razão a ", refs[1]))) %>%
    left_join(t2 %>% select(application, precision, workload_id, erro = valor, aprovada), by = c("application", "precision", "workload_id"))
  d %>% group_by(node, application, workload_id) %>%
    group_modify(function(g, k) {
      ok <- is.finite(g$custo) & !is.na(g$erro) & is.finite(g$erro)
      front <- rep(FALSE, nrow(g))
      idx <- which(ok)
      if (length(idx)) {
        o <- idx[order(g$custo[idx], g$erro[idx])]
        best <- Inf
        for (j in o) {
          if (g$erro[j] < best) {
            front[j] <- TRUE
            best <- g$erro[j]
          }
        }
      }
      g %>% mutate(na_fronteira = front,
                   situacao_erro = case_when(is.na(erro) & !is.nan(erro) ~ "sem medida de erro", !is.finite(erro) ~ "erro não finito",
                                             TRUE ~ "medido"))
    }) %>% ungroup() %>%
    select(node, application, workload_id, precision, media_geometrica, custo, custo_unidade, erro, aprovada, na_fronteira, situacao_erro) %>%
    arrange(node, application, workload_id, custo, precision)
}
