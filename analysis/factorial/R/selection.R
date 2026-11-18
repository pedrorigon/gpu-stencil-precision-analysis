# Seleção das tentativas (docs/09 §4) e valores atípicos (§8).
# Linha do desenho = (nó, aplicação, estratégia, carga, bloco): no desenho v2 há uma linha por combinação e bloco, e a
# semente SR é a do bloco. Padrão: a primeira tentativa válida (ordem de início; sem instante, o número da tentativa).
# Sensibilidade: todas as tentativas válidas. Só entram linhas com valid = true e sem violação de invariante de tempo.

DESIGN_KEY <- c("node", "campaign", "application", "precision", "workload_id", "replicate")
CELL_KEY <- c("node", "application", "precision", "workload_id")

order_attempts <- function(d) {
  d %>% mutate(.t = parse_utc(start_utc)) %>%
    arrange(!!!syms(DESIGN_KEY), is.na(.t), .t, attempt, row_id) %>%
    select(-.t)
}

select_attempts <- function(runs) {
  cand <- runs %>% filter(valid %in% TRUE, qc_tempo_ok) %>% order_attempts()
  primary <- cand %>% group_by(!!!syms(DESIGN_KEY)) %>% slice(1) %>% ungroup()
  list(primary = primary, all_valid = cand)
}

# Acurácia: primeira tentativa válida de cada linha de acurácia do desenho, com n_compared > 0.
select_accuracy <- function(runs) {
  runs %>% filter(valid %in% TRUE, qc_acc_ok) %>% order_attempts() %>%
    group_by(!!!syms(DESIGN_KEY)) %>% slice(1) %>% ungroup()
}

# Linhas do desenho sem tentativa válida e o resultado final declarado de cada uma (§4 e §10).
design_coverage <- function(runs, primary, plan) {
  final <- runs %>% order_attempts() %>% group_by(!!!syms(DESIGN_KEY)) %>%
    summarise(n_tentativas = n(), status_final = last(status), .groups = "drop")
  declared <- c("failed_final", plan$censored_status, plan$outcomes_not_failures)
  final %>% left_join(primary %>% transmute(!!!syms(DESIGN_KEY), usada = TRUE), by = DESIGN_KEY) %>%
    mutate(usada = usada %in% TRUE,
           situacao = case_when(usada ~ "medida_valida", status_final %in% declared ~ "resultado_declarado",
                                TRUE ~ "pendente"))
}

# Atípico (§8): |log T − mediana da célula| > k·MAD (MAD robusto, constante 1,4826) e desvio relativo à mediana da
# célula acima do mínimo. Calculado sobre todas as tentativas válidas da célula; marca, nunca remove.
flag_outliers <- function(d, plan, metric = "kernel_time_per_sim_s") {
  k <- plan$outliers$robust_mad
  rmin <- plan$outliers$min_relative_deviation
  d %>% group_by(!!!syms(CELL_KEY)) %>%
    mutate(.y = log(.data[[metric]]),
           .med = median(.y), .mad = mad(.y), .med_t = median(.data[[metric]]),
           desvio_mad = ifelse(.mad > 0, (.y - .med) / .mad, NA_real_),
           desvio_relativo = .data[[metric]] / .med_t - 1,
           atipico = abs(.y - .med) > k * .mad & abs(desvio_relativo) > rmin,
           n_celula = n()) %>%
    ungroup() %>% select(-.y, -.med, -.mad, -.med_t)
}

# Média geométrica por célula (nó, aplicação, estratégia, carga): média dos logaritmos por bloco e depois entre blocos
# (cada bloco pesa igual, como no bootstrap de blocos). Com a seleção primária, é a média geométrica simples.
cell_geomeans <- function(d, metric = "kernel_time_per_sim_s") {
  d %>% filter(is.finite(.data[[metric]]), .data[[metric]] > 0) %>%
    group_by(!!!syms(CELL_KEY), replicate) %>%
    summarise(y = mean(log(.data[[metric]])), n = n(), .groups = "drop") %>%
    group_by(!!!syms(CELL_KEY)) %>%
    summarise(media_geometrica = exp(mean(y)), n_blocos = n(), n_execucoes = sum(n), .groups = "drop")
}

# Coeficiente de variação dentro da célula (gatilho b da seção 9), sobre as tentativas primárias.
cell_cv <- function(primary, metric = "kernel_time_per_sim_s") {
  primary %>% group_by(!!!syms(CELL_KEY)) %>%
    summarise(n = n(), media = mean(.data[[metric]]), dp = if (n() > 1) sd(.data[[metric]]) else NA_real_,
              .groups = "drop") %>%
    mutate(cv = dp / media)
}
