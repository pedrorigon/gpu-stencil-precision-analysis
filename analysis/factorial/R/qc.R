# Controle de qualidade (docs/09 §3, §4 e §8). A análise não recalcula a regra de validade: usa `valid` como gravado e
# confere que nenhuma linha com valid = true viola as invariantes. Uma linha válida que viola uma invariante de tempo é
# excluída das análises de tempo e listada em qc_violacoes.csv (nunca em silêncio); as de grupo (checksums, atributos)
# só marcam.

STATUS_KNOWN <- c("ok", "failed", "timeout", "failed_final", "censored", "resource_unavailable", "domain_unsupported")
ROW_ID_COLS <- c("row_id", "node", "campaign", "application", "precision", "workload_id", "replicate", "attempt")

# Verificações por linha válida: fonte (§8 do plano ou coerência do registro) e efeito de uma violação.
ROW_CHECKS <- tribble(
  ~verificacao,               ~fonte,       ~efeito,
  "status_ok",                "coerência",  "exclui do tempo",
  "tempo_kernel_positivo",    "§8",         "exclui do tempo",
  "tempo_total_positivo",     "§8",         "exclui do tempo",
  "tempos_min_max_positivos", "§8",         "exclui do tempo",
  "regiao_positiva",          "§8",         "exclui do tempo",
  "kernel_ate_total",         "§8",         "exclui do tempo",
  "repeticoes_minimas",       "§8",         "exclui do tempo",
  "min_mediana_max",          "coerência",  "exclui do tempo",
  "n_comparado_positivo",     "§8",         "exclui da acurácia",
  "sem_motivos_invalidade",   "coerência",  "só marca")
TIME_CHECKS <- ROW_CHECKS$verificacao[ROW_CHECKS$efeito == "exclui do tempo"]

split_reasons <- function(x) {
  lapply(as.character(x), function(s) {
    if (is.na(s) || !nzchar(trimws(s))) return(character())
    v <- trimws(unlist(strsplit(s, "[;,|[:space:]]+")))
    v[nzchar(v)]
  })
}

qc_row_checks <- function(runs) {
  miss <- missing_columns(runs)
  absent <- function(...) any(c(...) %in% miss)
  is_nan <- function(x) is.nan(x)
  pos_req <- function(x) !is.na(x) & is.finite(x) & x > 0
  pos_opt <- function(x, col) {
    if (absent(col)) return(rep(NA, length(x)))
    ifelse(is.na(x) & !is_nan(x), NA, is.finite(x) & x > 0)
  }
  eps <- 1e-12
  k <- runs$kernel_time_per_sim_s
  mn <- runs$kernel_time_per_sim_min_s
  mx <- runs$kernel_time_per_sim_max_s
  acc_check <- function(n, col) {
    if (absent(col)) return(rep(NA, length(n)))
    !is.na(n) & n > 0
  }
  fletcher <- runs$application == "fletcher"
  n_main <- acc_check(runs$acc_n_compared, "acc_n_compared")
  n_q <- ifelse(fletcher, acc_check(runs$acc_q_n_compared, "acc_q_n_compared"), TRUE)
  checks <- tibble(
    row_id = runs$row_id,
    status_ok = runs$status %in% "ok",
    tempo_kernel_positivo = pos_req(k),
    tempo_total_positivo = pos_opt(runs$time_total_s, "time_total_s"),
    tempos_min_max_positivos = {
      a <- pos_opt(mn, "kernel_time_per_sim_min_s")
      b <- pos_opt(mx, "kernel_time_per_sim_max_s")
      ifelse(is.na(a) & is.na(b), NA, !(a %in% FALSE) & !(b %in% FALSE))
    },
    regiao_positiva = pos_opt(runs$kernel_region_s, "kernel_region_s"),
    # DEC-086: a região de kernels e o tempo total vêm da mesma simulação, a primeira repetição. A mediana das
    # repetições pode passar do total sob o orçamento de potência, quando a primeira roda antes de o limite atuar.
    kernel_ate_total = ifelse(is.na(runs$kernel_region_s) | is.na(runs$time_total_s), NA,
                              runs$kernel_region_s <= runs$time_total_s * (1 + eps)),
    repeticoes_minimas = if (absent("repetitions")) NA else !is.na(runs$repetitions) & runs$repetitions >= 1,
    min_mediana_max = ifelse(is.na(mn) | is.na(mx) | is.na(k), NA, mn <= k * (1 + eps) & k <= mx * (1 + eps)),
    n_comparado_positivo = ifelse(runs$accuracy_row, n_main & n_q, NA),
    sem_motivos_invalidade = !nz(runs$invalid_reasons))
  # Só as linhas válidas são conferidas: as demais não entram em nenhuma estimativa.
  checks[!(runs$valid %in% TRUE), setdiff(names(checks), "row_id")] <- NA
  checks
}

# Aplica as verificações: qc_tempo_ok e qc_acc_ok por linha, e a lista longa das violações.
qc_apply <- function(runs) {
  checks <- qc_row_checks(runs)
  time_bad <- apply(as.matrix(checks[, TIME_CHECKS]), 1, function(r) any(r %in% FALSE))
  runs$qc_tempo_ok <- (runs$valid %in% TRUE) & !time_bad
  runs$qc_acc_ok <- (runs$valid %in% TRUE) & runs$accuracy_row & !(checks$n_comparado_positivo %in% FALSE)
  long <- checks %>%
    pivot_longer(-row_id, names_to = "verificacao", values_to = "ok") %>%
    filter(ok %in% FALSE) %>%
    select(-ok) %>%
    left_join(ROW_CHECKS, by = "verificacao") %>%
    left_join(runs %>% select(all_of(ROW_ID_COLS), kernel_time_per_sim_s, kernel_region_s, time_total_s, repetitions,
                              kernel_time_per_sim_min_s, kernel_time_per_sim_max_s, status, invalid_reasons),
              by = "row_id") %>%
    arrange(row_id, verificacao)
  summary <- ROW_CHECKS %>%
    mutate(avaliadas = map_int(verificacao, ~ sum(!is.na(checks[[.x]]))),
           violacoes = map_int(verificacao, ~ sum(checks[[.x]] %in% FALSE)),
           nao_avaliadas = sum(runs$valid %in% TRUE) - avaliadas)
  n_time <- sum((runs$valid %in% TRUE) & time_bad)
  if (n_time) note("qc", sprintf("%d linhas válidas violam invariantes de tempo e ficaram fora das análises de tempo (qc_violacoes.csv)", n_time))
  list(runs = runs, violations = long, summary = summary)
}

# Invariantes de grupo (§8): checksum igual entre repetições e entre nós na mesma combinação determinística; nas
# estratégias SR, igual para a mesma semente. Atributos da estratégia e constantes da carga únicos.
qc_group_checks <- function(runs, dims) {
  v <- runs %>% filter(valid %in% TRUE, nz(final_checksum))
  det <- v %>% filter(!stochastic)
  per_node <- det %>%
    group_by(node, application, precision, workload_id) %>%
    summarise(n_linhas = n(), n_checksums = n_distinct(final_checksum), .groups = "drop")
  within <- per_node %>% filter(n_checksums > 1) %>%
    transmute(verificacao = "checksum_entre_repeticoes", node, application, precision, workload_id, rounding_seed = NA_character_,
              detalhe = sprintf("%d checksums distintos em %d linhas válidas", n_checksums, n_linhas))
  across <- det %>%
    group_by(application, precision, workload_id) %>%
    summarise(n_nos = n_distinct(node), n_checksums = n_distinct(final_checksum),
              nos = paste(sort(unique(node)), collapse = ";"), .groups = "drop") %>%
    filter(n_nos > 1, n_checksums > 1) %>%
    transmute(verificacao = "checksum_entre_nos", node = nos, application, precision, workload_id, rounding_seed = NA_character_,
              detalhe = sprintf("%d checksums distintos entre %d nós", n_checksums, n_nos))
  sr <- v %>% filter(stochastic, nz(rounding_seed)) %>%
    group_by(application, precision, workload_id, rounding_seed) %>%
    summarise(n_checksums = n_distinct(final_checksum), nos = paste(sort(unique(node)), collapse = ";"), .groups = "drop") %>%
    filter(n_checksums > 1) %>%
    transmute(verificacao = "checksum_sr_mesma_semente", node = nos, application, precision, workload_id, rounding_seed,
              detalhe = sprintf("%d checksums distintos para a mesma semente", n_checksums))
  # Atributos das estratégias: das linhas que rodaram (status ok); uma estratégia com mais de um vetor fica marcada.
  attrs <- runs %>% filter(status %in% "ok") %>%
    select(application, precision, all_of(dims)) %>%
    mutate(across(all_of(dims), ~ ifelse(is.na(.x), "NA", as.character(.x)))) %>%
    distinct()
  multi <- attrs %>% count(application, precision, name = "n_vetores") %>% filter(n_vetores > 1) %>%
    transmute(verificacao = "atributos_estrategia_unicos", node = NA_character_, application, precision,
              workload_id = NA_character_, rounding_seed = NA_character_,
              detalhe = sprintf("%d vetores de atributos distintos", n_vetores))
  consts <- runs %>% filter(status %in% "ok") %>%
    group_by(application, workload_id) %>%
    summarise(n_cells = n_distinct(cells, na.rm = TRUE), n_steps = n_distinct(steps, na.rm = TRUE), .groups = "drop") %>%
    filter(n_cells > 1 | n_steps > 1) %>%
    transmute(verificacao = "constantes_da_carga", node = NA_character_, application, precision = NA_character_, workload_id,
              rounding_seed = NA_character_, detalhe = sprintf("%d valores de cells, %d de steps", n_cells, n_steps))
  dup <- runs %>% filter(!is.na(run_order)) %>%
    count(node, campaign, run_order, attempt, name = "n") %>% filter(n > 1) %>%
    transmute(verificacao = "tentativa_duplicada", node, application = NA_character_, precision = NA_character_,
              workload_id = NA_character_, rounding_seed = NA_character_,
              detalhe = sprintf("%s: run_order %s, tentativa %s em %d linhas", campaign, run_order, attempt, n))
  key_map <- runs %>% filter(!is.na(run_order)) %>%
    group_by(node, campaign, run_order) %>%
    summarise(n_chaves = n_distinct(paste(application, precision, workload_id, replicate)), .groups = "drop") %>%
    filter(n_chaves > 1) %>%
    transmute(verificacao = "run_order_com_varias_linhas_do_desenho", node, application = NA_character_,
              precision = NA_character_, workload_id = NA_character_, rounding_seed = NA_character_,
              detalhe = sprintf("%s: run_order %s ligado a %d linhas do desenho", campaign, run_order, n_chaves))
  bind_rows(within, across, sr, multi, consts, dup, key_map) %>%
    arrange(verificacao, application, precision, workload_id, node)
}

# Status e motivos fora da taxonomia do plano.
qc_taxonomy <- function(runs, plan) {
  st <- runs %>% filter(!(status %in% STATUS_KNOWN)) %>% count(status, name = "n_tentativas") %>%
    transmute(tipo = "status_desconhecido", valor = as.character(ifelse(is.na(status), "(vazio)", status)), n_tentativas)
  reasons <- tibble(motivo = as.character(unlist(split_reasons(runs$invalid_reasons))))
  rs <- reasons %>% filter(!(motivo %in% plan$validity$reasons)) %>% count(motivo, name = "n_tentativas") %>%
    transmute(tipo = "motivo_desconhecido", valor = as.character(motivo), n_tentativas)
  out <- bind_rows(st, rs) %>% arrange(tipo, valor)
  if (nrow(out)) note("qc", sprintf("%d valores de status ou motivo fora da taxonomia do plano (qc_taxonomia.csv)", nrow(out)))
  out
}

# Contabilidade da validade (§3): situação por nó, aplicação e status; motivos explodidos; taxa de inválidas por
# tratamento (os resultados resource_unavailable e domain_unsupported não são falhas e ficam fora da taxa, §4).
validity_accounting <- function(runs, plan) {
  r <- runs %>% mutate(situacao = case_when(valid %in% TRUE ~ "valida", valid %in% FALSE ~ "invalida",
                                            TRUE ~ "desconhecida (conta como inválida)"))
  by_status <- r %>% count(node, application, status, situacao, name = "n_tentativas") %>%
    arrange(node, application, status, situacao)
  reasons <- r %>% filter(situacao != "valida") %>%
    mutate(motivo = split_reasons(invalid_reasons),
           motivo = map(motivo, ~ if (length(.x)) .x else "sem_motivo_registrado")) %>%
    select(node, application, situacao, motivo) %>%
    unnest(motivo) %>%
    count(node, application, situacao, motivo, name = "n_tentativas") %>%
    arrange(node, application, situacao, motivo)
  incoherent <- r %>% filter((situacao == "valida" & nz(invalid_reasons)) | (situacao == "invalida" & !nz(invalid_reasons)))
  if (nrow(incoherent)) {
    note("qc", sprintf("%d tentativas com valid e invalid_reasons incoerentes (válida com motivo ou inválida sem motivo)", nrow(incoherent)))
  }
  outcomes <- plan$outcomes_not_failures
  per_treatment <- r %>% filter(!(status %in% outcomes)) %>%
    group_by(node, application, precision, workload_id) %>%
    summarise(n_tentativas = n(), n_invalidas = sum(situacao != "valida"), .groups = "drop") %>%
    mutate(taxa_invalidas = n_invalidas / n_tentativas,
           acima_do_limite = taxa_invalidas > plan$completion$max_invalid_rate_per_treatment) %>%
    arrange(node, application, precision, workload_id)
  list(by_status = by_status, reasons = reasons, per_treatment = per_treatment, incoherent = nrow(incoherent))
}

# ---- Energia elegível (DEC-084, DEC-085) --------------------------------------------------------------------------------
# A energia por simulação só entra em inferência e no dimensionamento quando a região durou pelo menos min_region_s e o
# contador NVML concordou com a integral da potência amostrada dentro de max_counter_integral_gap (fração da integral).
# Sem duração mínima no plano, toda energia fica descritiva. O motivo de cada exclusão fica na linha.
# DEC-090: com energy.integral = power_instant, a conferência usa a integral da potência instantânea recontada na
# consolidação; a média de 1 s da NVML atrasa no início da região e subestima a energia. Sem a instantânea, a linha é
# conferida com a integral do executor, e integral_fonte registra qual foi usada.
energy_rows <- function(primary, plan) {
  emin <- plan$energy$min_region_s
  gap_max <- plan$energy$max_counter_integral_gap
  source <- plan$energy$integral %||% "power_average"
  if (!is.null(emin) && is.null(gap_max)) {
    stop("analysis-plan.json: a duração mínima da energia exige max_counter_integral_gap (DEC-084)")
  }
  if (!identical(source, "power_average") && !identical(source, "power_instant")) {
    stop("analysis-plan.json: energy.integral deve ser power_average ou power_instant (DEC-090)")
  }
  instant <- if (identical(source, "power_instant")) primary$nvml_energy_integrated_instant_region_mj else NA_real_
  d <- primary %>% mutate(
    energia_por_simulacao_mj = energy_region_mj / repetitions,
    potencia_media_w = energy_region_mj / energy_region_s / 1000,
    integral_instantanea = is.finite(instant) & instant > 0,
    integral_fonte = case_when(integral_instantanea ~ "instantanea",
                               is.finite(nvml_energy_integrated_region_mj) ~ "media_1s",
                               TRUE ~ NA_character_),
    integral_conferida = ifelse(integral_instantanea, instant, nvml_energy_integrated_region_mj),
    discordancia_integral = (energy_region_mj - integral_conferida) / integral_conferida)
  if (is.null(emin)) return(d %>% mutate(energia_motivo = "sem_duracao_minima", energia_elegivel = FALSE))
  d %>% mutate(
    energia_motivo = case_when(
      !is.finite(energia_por_simulacao_mj) | energia_por_simulacao_mj <= 0 ~ "nao_finita",
      !is.finite(energy_region_s) | energy_region_s < emin ~ "regiao_curta",
      !is.finite(discordancia_integral) ~ "sem_integral",
      abs(discordancia_integral) > gap_max ~ "discordancia_integral",
      TRUE ~ ""),
    energia_elegivel = energia_motivo == "")
}

# Descritivo registrado no protocolo do R5: por célula e alocação, a mediana do clock SM alcançado de cada ensaio (média
# das amostras NVML da região medida) e da potência média pelo contador (energy_region_mj / energy_region_s). Não entra
# na regra de dimensionamento.
allocation_clock_power <- function(energy) {
  energy %>% group_by(!!!syms(CELL_KEY), session) %>%
    summarise(ensaios = n(),
              clock_sm_alcancado_mediana_mhz = median(nvml_sm_clock_mean_mhz[is.finite(nvml_sm_clock_mean_mhz)]),
              potencia_media_mediana_w = median(potencia_media_w[is.finite(potencia_media_w)]),
              .groups = "drop") %>%
    arrange(!!!syms(CELL_KEY), session)
}

energy_eligibility_table <- function(energy) {
  energy %>% group_by(!!!syms(CELL_KEY)) %>%
    summarise(linhas = n(), elegiveis = sum(energia_elegivel),
              regiao_curta = sum(energia_motivo == "regiao_curta"),
              sem_integral = sum(energia_motivo == "sem_integral"),
              discordancia_integral = sum(energia_motivo == "discordancia_integral"),
              nao_finita = sum(energia_motivo == "nao_finita"),
              conferidas_instantanea = sum(integral_fonte %in% "instantanea"),
              discordancia_max_abs = if (any(is.finite(discordancia_integral)))
                max(abs(discordancia_integral[is.finite(discordancia_integral)])) else NA_real_,
              .groups = "drop") %>%
    arrange(!!!syms(CELL_KEY))
}
