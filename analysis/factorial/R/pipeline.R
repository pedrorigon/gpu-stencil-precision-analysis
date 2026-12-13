# Produz tabelas e figuras auditáveis a partir da consolidação por ensaio.

inputs_record <- function(input_dir, plan_path, contract, root, id, plan, options) {
  files <- sort(list.files(input_dir))
  git <- git_identity(root)
  # O plano metodológico saiu do repositório com docs/ e segue no histórico do Git; sem ele, o campo fica nulo.
  methodology <- file.path(root, "docs", "09-plano-de-analise.md")
  plan_hashes <- list(analysis_plan = sha256_file(plan_path),
                      methodology = if (file.exists(methodology)) sha256_file(methodology))
  contract_hash <- list(columns = sha256_file(contract))
  list(
    schema = "factorial_analysis_inputs/2", id = id,
    files = lapply(files, function(f) {
      p <- file.path(input_dir, f)
      list(name = f, sha256 = sha256_file(p), bytes = file.size(p))
    }),
    plan = plan_hashes,
    contract = contract_hash,
    analysis = list(commit = git$commit, dirty = git$dirty, r_version = R.version.string,
                    packages = lapply(setNames(nm = c("dplyr", "tidyr", "readr", "ggplot2", "nlme", "jsonlite", "digest")),
                                      function(p) as.character(utils::packageVersion(p)))),
    seeds = list(bootstrap = plan$bootstrap$seed, bootstrap_resamples = plan$bootstrap$resamples,
                 investigation_controls = plan$investigation$controls_seed),
    options = options)
}

run_factorial_analysis <- function(input_dir, output_dir, id, root, plan_path,
                                   figures = TRUE, replicate_rule_only = FALSE, scope_complete = FALSE) {
  fix_locale()
  reset_warnings()
  plan <- load_plan(plan_path)
  contract_path <- file.path(factorial_directory(root), "columns.csv")
  contract <- read_contract(contract_path)
  if (!grepl("^[A-Za-z0-9][A-Za-z0-9._-]*$", id)) stop("Identificador de análise inválido")
  out <- file.path(output_dir, id)
  if (file.exists(out) || dir.exists(out)) stop(out, " já existe")
  tables <- file.path(out, "tables")
  figdir <- file.path(out, "figures")
  dir.create(tables, recursive = TRUE, showWarnings = FALSE)
  wt <- function(df, name) write_table(df, tables, name)
  refs <- plan$references$time
  dims <- plan$dimensions
  sesoi <- plan$sesoi$time_ratio

  # ---- Entradas e proveniência ----
  planned <- read_csv(file.path(input_dir, "planned.csv"), col_types = cols(
    .default = col_character(), run_order = col_integer(), replicate = col_integer(),
    accuracy = col_double(), attempts = col_integer()), progress = FALSE) %>%
    mutate(accuracy = accuracy == 1)
  if (!nrow(planned) || anyDuplicated(planned[DESIGN_KEY])) stop("Plano consolidado vazio ou com ensaios duplicados")
  runs_path <- file.path(input_dir, "runs_all.csv")
  runs <- if (file.exists(runs_path)) read_runs(runs_path, contract) else NULL
  evo <- read_optional(file.path(input_dir, "evolution_all.csv"), "evolution_all", contract)
  rec <- inputs_record(input_dir, plan_path, contract_path, root, id, plan,
                       list(figures = figures, replicate_rule_only = replicate_rule_only, scope_complete = scope_complete))
  write_json_file(rec, file.path(out, "inputs.json"))
  finish <- function(fig_index = list()) finish_outputs(out, tables, fig_index)
  if (is.null(runs) || !nrow(runs)) {
    coverage <- design_coverage(planned, planned[0, ], plan)
    wt(coverage, "selecao_linhas_desenho")
    if (!replicate_rule_only) wt(hypothesis_indicators(planned, NULL, NULL, plan, FALSE), "hipoteses")
    return(finish())
  }
  if (nrow(anti_join(runs, planned, by = DESIGN_KEY))) stop("Tentativas de ensaios fora do plano")

  # ---- Controle de qualidade (§3, §4, §8) ----
  qc <- qc_apply(runs)
  runs <- qc$runs
  val <- validity_accounting(runs, plan)
  wt(qc$summary, "qc_resumo_invariantes")
  wt(qc$violations, "qc_violacoes")
  wt(qc_group_checks(runs, dims), "qc_invariantes_grupo")
  wt(qc_taxonomy(runs, plan), "qc_taxonomia")
  wt(val$by_status, "qc_validade_status")
  wt(val$reasons, "qc_validade_motivos")
  wt(val$per_treatment, "qc_invalidas_por_tratamento")

  # ---- Seleção das tentativas e atípicos ----
  sel <- select_attempts(runs)
  all_valid <- flag_outliers(sel$all_valid, plan)
  primary <- sel$primary %>% left_join(all_valid %>% select(row_id, atipico, desvio_relativo, desvio_mad), by = "row_id")
  coverage <- design_coverage(planned, primary, plan)
  acc_sel <- select_accuracy(runs)
  acc <- acceptance_rows(acc_sel, plan)
  t2 <- acceptance_table(acc)
  wt(coverage %>% arrange(!!!syms(DESIGN_KEY)), "selecao_linhas_desenho")
  wt(bind_rows(primary %>% transmute(row_id, uso = "tempo_primaria"),
               all_valid %>% transmute(row_id, uso = "tempo_sensibilidade"),
               acc_sel %>% transmute(row_id, uso = "acuracia")) %>% arrange(uso, row_id), "linhas_usadas")
  wt(all_valid %>% filter(atipico %in% TRUE) %>%
       select(all_of(ROW_ID_COLS), session, kernel_time_per_sim_s, desvio_relativo, desvio_mad, n_celula) %>%
       arrange(row_id), "atipicos")
  tukey <- all_valid %>% group_by(!!!syms(CELL_KEY)) %>%
    summarise(q1 = quantile(kernel_time_per_sim_s, .25), q3 = quantile(kernel_time_per_sim_s, .75),
              limite_inferior = q1 - 1.5 * (q3 - q1), limite_superior = q3 + 1.5 * (q3 - q1),
              marcados = sum(kernel_time_per_sim_s < limite_inferior | kernel_time_per_sim_s > limite_superior),
              .groups = "drop")
  wt(tukey, "limites_tukey")
  sizes <- runs %>% filter(!is.na(cells)) %>% group_by(application, workload_id) %>%
    summarise(cells = max(cells), .groups = "drop") %>% arrange(application, cells, workload_id)
  missing_size <- setdiff(unique(primary$workload_id), sizes$workload_id)
  if (length(missing_size)) {
    note("cargas", "sem cells para ", paste(missing_size, collapse = ", "), ": ordem alfabética nas figuras e em H3")
    sizes <- bind_rows(sizes, primary %>% filter(workload_id %in% missing_size) %>% distinct(application, workload_id) %>%
                         mutate(cells = NA_real_))
  }

  # ---- Energia elegível (DEC-084, DEC-085) ----
  energy <- energy_rows(primary, plan)
  if (!is.null(plan$energy$min_region_s)) wt(energy_eligibility_table(energy), "energia_elegibilidade")
  wt(allocation_clock_power(energy), "clock_potencia_alocacao")

  # ---- Modelo misto por nó e aplicação (§5), resíduos, componentes de variância e regra de réplicas (§7) ----
  groups <- primary %>% group_by(node, application) %>%
    summarise(estimavel = n() > n_distinct(precision, workload_id), .groups = "drop") %>%
    filter(estimavel) %>% select(-estimavel) %>% arrange(node, application)
  if (!nrow(groups)) {
    if (!replicate_rule_only) {
      hypotheses <- hypothesis_indicators(planned, acc, NULL, plan, scope_complete)
      wt(hypotheses, "hipoteses")
      wt(t2, "t2_aprovacao")
      wt(completion_report(coverage, val, hypotheses, tibble(), plan, input_dir, scope_complete),
         "criterios_conclusao")
    }
    return(finish())
  }
  models <- list()
  fits <- list()
  vcs <- list()
  resid <- list()
  rsum <- list()
  session_rules <- list()
  pilot_diagnostics <- list()
  # No piloto (DEC-085), a energia elegível passa pelo mesmo modelo e pela mesma regra de sessões que o tempo.
  energy_fits <- list()
  energy_vcs <- list()
  energy_rules <- list()
  energy_diagnostics <- list()
  for (i in seq_len(nrow(groups))) {
    g <- groups[i, ]
    d <- primary %>% filter(node == g$node, application == g$application)
    mi <- fit_time_model(d)
    key <- paste(g$node, g$application, sep = "\r")
    models[[key]] <- mi
    fits[[i]] <- tibble(node = g$node, application = g$application, modelo = mi$kind, n_obs = nrow(mi$data),
                        n_celulas = length(mi$beta), n_blocos = mi$n_blocks, n_blocos_sessoes = mi$n_block_sessions,
                        notas = paste(unique(mi$notes), collapse = " | "), estrutura = mi$structure)
    if (length(mi$notes)) note("modelo", sprintf("%s/%s (%s): %s", g$node, g$application, mi$kind, paste(unique(mi$notes), collapse = " | ")))
    vc <- variance_components(mi)
    vcs[[i]] <- vc %>% mutate(node = g$node, application = g$application, modelo = mi$kind, .before = 1)
    r <- model_residuals(mi) %>% mutate(node = g$node, application = g$application, .before = 1)
    resid[[i]] <- r
    rsum[[i]] <- residual_summary(r) %>% mutate(node = g$node, application = g$application, .before = 1)
    expected <- planned %>% filter(node == g$node, application == g$application)
    if (identical(mi$kind, "sessao_interacao") && pilot_sizing_ready(expected, d, plan)) {
      session_rules[[i]] <- session_rule(vc, length(mi$beta), plan) %>%
        mutate(node = g$node, application = g$application, sessoes_observadas = nlevels(mi$data$sessao), .before = 1)
      if (replicate_rule_only) {
        pilot_diagnostics[[i]] <- pilot_stability(d, plan) %>%
          mutate(node = g$node, application = g$application, .before = 1)
      }
    }
    de <- energy %>% filter(node == g$node, application == g$application, energia_elegivel)
    if (replicate_rule_only && nrow(de) > n_distinct(de$precision, de$workload_id)) {
      me <- fit_time_model(de, metric = "energia_por_simulacao_mj")
      energy_fits[[i]] <- tibble(node = g$node, application = g$application, metrica = "energia_por_simulacao_mj",
                                 modelo = me$kind, n_obs = nrow(me$data), n_celulas = length(me$beta),
                                 n_blocos = me$n_blocks, n_blocos_sessoes = me$n_block_sessions,
                                 notas = paste(unique(me$notes), collapse = " | "), estrutura = me$structure)
      vce <- variance_components(me)
      energy_vcs[[i]] <- vce %>% mutate(node = g$node, application = g$application, modelo = me$kind, .before = 1)
      # DEC-088: a cobertura exigida é a do tempo. Um bloco que perdeu linhas de energia pela regra da DEC-084
      # continua no ajuste com as linhas elegíveis, e a tabela energia_elegibilidade conta as exclusões.
      if (identical(me$kind, "sessao_interacao") && pilot_sizing_ready(expected, d, plan)) {
        energy_rules[[i]] <- session_rule(vce, length(me$beta), plan) %>%
          mutate(node = g$node, application = g$application, sessoes_observadas = nlevels(me$data$sessao), .before = 1)
        energy_diagnostics[[i]] <- pilot_stability(de, plan, metric = "energia_por_simulacao_mj") %>%
          mutate(node = g$node, application = g$application, .before = 1)
      }
    }
  }
  if (length(session_rules)) wt(bind_rows(session_rules), "regra_sessoes")
  if (length(pilot_diagnostics)) wt(bind_rows(pilot_diagnostics), "sensibilidade_sessoes_piloto")
  if (length(energy_fits)) wt(bind_rows(energy_fits), "modelo_ajustes_energia")
  if (length(energy_vcs)) wt(bind_rows(energy_vcs), "modelo_componentes_variancia_energia")
  if (length(energy_rules)) wt(bind_rows(energy_rules), "regra_sessoes_energia")
  if (length(energy_diagnostics)) wt(bind_rows(energy_diagnostics), "sensibilidade_sessoes_piloto_energia")
  wt(bind_rows(fits), "modelo_ajustes")
  wt(bind_rows(vcs), "modelo_componentes_variancia")
  wt(bind_rows(rsum), "modelo_residuos_resumo")
  residuals_all <- bind_rows(resid)
  fig_index <- list()
  if (figures) {
    ggplot2::theme_set(theme_article())
    fig_index$res <- fig_residuals(residuals_all, figdir)
    if (replicate_rule_only && length(session_rules)) {
      fig_index$pilot <- fig_pilot_width(bind_rows(session_rules), figdir)
    }
  }
  if (replicate_rule_only) {
    note("execucao", "--replicate-rule-only: só controle de qualidade, ajuste e regra de réplicas (nenhuma estimativa de efeito gravada)")
    return(finish(fig_index))
  }

  # ---- Q1: razões contra FP64 e FP32 (modelo misto; robustez por bootstrap de blocos) ----
  t1_model <- map_dfr(seq_len(nrow(groups)), function(i) {
    mi <- models[[paste(groups$node[i], groups$application[i], sep = "\r")]]
    model_ratios(mi, refs, plan) %>% mutate(node = groups$node[i], application = groups$application[i], modelo = mi$kind, .before = 1)
  })
  boot_primary <- bootstrap_ratios(primary, "kernel_time_per_sim_s", refs, plan)
  if (!nrow(t1_model)) {
    hypotheses <- hypothesis_indicators(planned, acc, NULL, plan, scope_complete)
    wt(hypotheses, "hipoteses")
    wt(t2, "t2_aprovacao")
    wt(completion_report(coverage, val, hypotheses, tibble(), plan, input_dir, scope_complete),
       "criterios_conclusao")
    return(finish(fig_index))
  }
  t1 <- t1_model %>%
    mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, sesoi,
                                          c("mais_rapida", "mais_lenta", "equivalente", "indeterminada"))) %>%
    left_join(boot_primary %>% select(node, application, workload_id, precision, referencia,
                                      razao_mg = razao, ic95_inf_boot = ic95_inf, ic95_sup_boot = ic95_sup,
                                      ic90_inf_boot = ic90_inf, ic90_sup_boot = ic90_sup, n_blocos, n_blocos_ref),
              by = c("node", "application", "workload_id", "precision", "referencia")) %>%
    mutate(classificacao_boot = classify_ratio(ic95_inf_boot, ic95_sup_boot, ic90_inf_boot, ic90_sup_boot, sesoi,
                                               c("mais_rapida", "mais_lenta", "equivalente", "indeterminada")),
           classificacoes_concordam = classificacao == classificacao_boot) %>%
    select(node, application, workload_id, precision, referencia, razao, ic95_inf, ic95_sup, ic90_inf, ic90_sup,
           log_razao, ep_log, gl, p_valor, classificacao, razao_mg, ic95_inf_boot, ic95_sup_boot, ic90_inf_boot, ic90_sup_boot,
           classificacao_boot, classificacoes_concordam, n_blocos, n_blocos_ref, modelo) %>%
    arrange(node, application, workload_id, referencia, precision)
  wt(t1, "t1_razoes_tempo")
  # Sensibilidade (§4 e §8): todas as tentativas válidas; primárias sem as atípicas.
  sens <- bind_rows(
    boot_primary %>% mutate(variante = "primaria"),
    bootstrap_ratios(all_valid, "kernel_time_per_sim_s", refs, plan) %>% mutate(variante = "todas_validas"),
    bootstrap_ratios(primary %>% filter(replicate != 1), "kernel_time_per_sim_s", refs, plan) %>%
      mutate(variante = "primaria_sem_bloco_1"),
    bootstrap_ratios(primary %>% filter(!(atipico %in% TRUE)), "kernel_time_per_sim_s", refs, plan) %>%
      mutate(variante = "primaria_sem_atipicos")) %>%
    mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, sesoi,
                                          c("mais_rapida", "mais_lenta", "equivalente", "indeterminada"))) %>%
    select(variante, everything()) %>%
    arrange(variante, node, application, workload_id, referencia, precision)
  wt(sens, "sensibilidade_razoes")

  # ---- Exploratórios (§5): tempo total e, depois da validação M1, energia; BH com q do plano ----
  expl <- bootstrap_ratios(primary %>% filter(is.finite(time_total_s), time_total_s > 0), "time_total_s", refs, plan, tests = TRUE)
  emin <- plan$energy$min_region_s
  e_ok <- energy %>% filter(energia_elegivel)
  if (!is.null(emin) && nrow(e_ok)) {
    expl <- bind_rows(expl, bootstrap_ratios(e_ok, "energia_por_simulacao_mj", refs, plan, tests = TRUE,
                                             sesoi = plan$sesoi$energy_ratio))
  }
  if (nrow(expl)) {
    expl <- expl %>% mutate(familia = "exploratoria", q_diferenca = bh_adjust(p_diferenca),
                            q_equivalencia = bh_adjust(p_equivalencia),
                            descoberta_diferenca = q_diferenca <= plan$multiplicity$q,
                            descoberta_equivalencia = q_equivalencia <= plan$multiplicity$q) %>%
      arrange(metrica, node, application, workload_id, referencia, precision)
  }
  wt(expl, "exploratorios_bh")
  e_desc <- energy %>% filter(is.finite(energia_por_simulacao_mj), energia_por_simulacao_mj > 0)
  energy_tbl <- if (nrow(e_desc)) {
    cell_geomeans(e_desc, "energia_por_simulacao_mj") %>% rename(energia_mg_mj = media_geometrica) %>%
      left_join(e_desc %>% group_by(!!!syms(CELL_KEY)) %>%
                  summarise(potencia_media_w = median(potencia_media_w, na.rm = TRUE),
                            elegiveis = sum(energia_elegivel),
                            regiao_mediana_s = median(energy_region_s, na.rm = TRUE),
                            temperatura_inicial_mediana_c = median(start_temp_c, na.rm = TRUE), .groups = "drop"),
                by = CELL_KEY) %>%
      mutate(situacao = if (is.null(emin)) "descritiva (duração mínima da M1 ainda não fixada)" else
               ifelse(elegiveis > 0, "medida", "descritiva (nenhuma região elegível pela DEC-084)")) %>%
      arrange(!!!syms(CELL_KEY))
  } else tibble()
  wt(energy_tbl, "energia_descritiva")

  # ---- Fidelidade (Q2, T2), evolução (F4) e Pareto (Q4) ----
  wt(t2, "t2_aprovacao")
  wt(accuracy_summary(acc, plan), "acuracia_resumo")
  mism <- acc %>% filter(confere_registro %in% FALSE)
  if (nrow(mism)) note("acuracia", sprintf("%d linhas com aprovação registrada diferente da recalculada pelo plano", nrow(mism)))
  evo_keys <- c(DESIGN_KEY, "session", "framework_attempt", "attempt")
  evo_p <- if (!is.null(evo) && nrow(evo)) evolution_prepare(semi_join(evo, acc_sel, by = evo_keys)) else NULL
  if (!is.null(evo_p)) {
    if (any(evo_p$n_distintos > 1)) note("evolucao", "amostras repetidas com valores diferentes: usada a mediana")
    wt(evolution_slopes(evo_p), "evolucao_erro_inclinacoes")
  }
  gm <- cell_geomeans(primary)
  cv <- cell_cv(primary)
  # Vazão derivada (§2): atualizações de célula por segundo na média geométrica do tempo.
  updates <- runs %>% filter(!is.na(cell_updates)) %>% group_by(application, workload_id) %>%
    summarise(cell_updates = max(cell_updates), .groups = "drop")
  wt(gm %>% left_join(cv %>% select(!!!syms(CELL_KEY), cv), by = CELL_KEY) %>%
       left_join(updates, by = c("application", "workload_id")) %>%
       mutate(vazao_atualizacoes_por_s = cell_updates / media_geometrica) %>%
       arrange(!!!syms(CELL_KEY)), "celulas_resumo")
  pareto <- pareto_front(gm, t2, refs)
  wt(pareto, "pareto_custo_erro")

  # ---- H3 (interação com a carga), H4 (concordância entre nós) e Q6 (contrastes de uma dimensão) ----
  h3 <- map_dfr(seq_len(nrow(groups)), function(i) {
    mi <- models[[paste(groups$node[i], groups$application[i], sep = "\r")]]
    halves <- workload_halves(sizes %>% filter(application == groups$application[i], workload_id %in% mi$cells$workload_id))
    compatible <- mi$kind == "sessao_interacao" || (mi$kind == "bloco" && mi$structure == "uma_sessao_por_bloco")
    model_interaction(mi, refs, halves, plan) %>%
      mutate(node = groups$node[i], application = groups$application[i], modelo = mi$kind,
             confirmatorio = compatible, .before = 1)
  })
  if (nrow(h3)) {
    # Sem a H3 do X6 no plano (E3), a interação com a carga fica descritiva, nas duas aplicações.
    if (!is.null(plan$hypotheses$h3)) h3 <- h3 %>% filter(application == plan$hypotheses$h3$application)
    h3 <- h3 %>% arrange(node, application, referencia, precision)
  }
  wt(h3, "h3_interacao_carga")
  agree <- node_rank_agreement(primary, plan)
  wt(agree$kendall, "h4_concordancia_nos")
  wt(agree$ranks, "ordem_por_no")
  attrs <- strategy_attributes(runs, dims)
  pairs <- dimension_pairs(attrs, dims)
  wt(indistinguishable_pairs(attrs, dims), "pares_indistinguiveis")
  dimc <- map_dfr(seq_len(nrow(groups)), function(i) {
    mi <- models[[paste(groups$node[i], groups$application[i], sep = "\r")]]
    pp <- pairs %>% filter(application == groups$application[i])
    if (!nrow(pp)) return(tibble())
    model_dimension_contrasts(mi, pp, plan) %>% mutate(node = groups$node[i], application = groups$application[i], .before = 1)
  })
  if (nrow(dimc)) {
    dimc <- dimc %>% mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, sesoi,
                                                           c("reduz_tempo", "aumenta_tempo", "equivalente", "indeterminada"))) %>%
      arrange(node, application, dimensao, a, b, workload_id)
  }
  wt(dimc, "contrastes_uma_dimensao")

  # ---- T3: falhas finais, censuras, resultados que não são falhas, não finitos e linhas pendentes ----
  t3_status <- coverage %>% filter(situacao != "medida_valida") %>%
    mutate(resultado = case_when(situacao == "pendente" ~ "pendente",
                                 reprohpc_status == "invalid_terminal" & status_final == "ok" ~ "invalid_terminal",
                                 TRUE ~ status_final)) %>%
    group_by(node, application, precision, workload_id, resultado) %>%
    summarise(n_linhas_desenho = n(), blocos = paste(sort(unique(replicate)), collapse = ";"), .groups = "drop")
  t3_nf <- acc %>% filter(nao_finito) %>% group_by(node, application, precision, workload_id) %>%
    summarise(n_linhas_desenho = n(), blocos = paste(sort(unique(replicate)), collapse = ";"), .groups = "drop") %>%
    mutate(resultado = "nao_finito")
  t3 <- bind_rows(t3_status, t3_nf) %>%
    mutate(tempo_informado = ifelse(resultado %in% plan$censored_status, "> limite", NA_character_),
           falha = !(resultado %in% c(plan$outcomes_not_failures, "nao_finito"))) %>%
    select(node, application, precision, workload_id, resultado, falha, n_linhas_desenho, blocos, tempo_informado) %>%
    arrange(node, application, precision, workload_id, resultado)
  wt(t3, "t3_falhas_resultados")

  # ---- Lista de investigação (§9) e critérios de conclusão (§10) ----
  inv <- investigation_list(all_valid, cv, acc, agree$ranks, gm, plan)
  wt(inv, "lista_investigacao")
  hypotheses <- hypothesis_indicators(planned, acc, h3, plan, scope_complete && !any(coverage$situacao == "pendente"))
  wt(hypotheses, "hipoteses")
  wt(completion_report(coverage, val, hypotheses, t1, plan, input_dir, scope_complete), "criterios_conclusao")

  # ---- Figuras F1–F7 ----
  labels <- strategy_labels(runs)
  if (!is.null(labels) && nrow(labels)) wt(labels, "identidade_estrategias")
  if (figures) {
    fig_index$f1 <- fig_ratios(t1, sizes, plan, figdir, labels = labels)
    fig_index$f2 <- fig_distributions(all_valid, cv, inv, sizes, plan, figdir, labels = labels)
    fig_index$f3 <- fig_pareto(pareto, sizes, plan, figdir)
    fig_index$f4 <- fig_evolution(evo_p, attrs, sizes, figdir)
    fig_index$f5 <- fig_interaction(t1, attrs, sizes, plan, figdir)
    fig_index$f6 <- fig_rank_agreement(agree$ranks, agree$kendall, sizes, plan, figdir)
    fig_index$f7 <- fig_dimension_contrasts(dimc, plan, figdir, labels = labels)
  }
  finish(fig_index)
}

finish_outputs <- function(out, tables, fig_index) {
  figs <- bind_rows(fig_index)
  if (!nrow(figs)) figs <- tibble(figura = character(), arquivo = character(), descricao = character())
  write_table(figs %>% arrange(figura, arquivo), tables, "figuras")
  write_table(warnings_table(), tables, "avisos")
  paths <- sort(list.files(tables, pattern = "[.]csv$"))
  writeLines(sprintf("%s  tables/%s", vapply(file.path(tables, paths), sha256_file, ""), paths),
             file.path(out, "outputs.sha256"))
  invisible(list(out = out, tables = tables, figures = figs))
}
