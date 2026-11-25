# Orquestração da análise do fatorial v2 (docs/09). Uma chamada lê as entradas, confere a qualidade, ajusta os modelos,
# grava tabelas, figuras e proveniência em <saída>/<id>/ e devolve os caminhos. Sem passo manual; sementes do plano.

PLANNED_BLOCKS <- 15L  # docs/09 §7: o desenho v2 tem 15 blocos (plan.json não traz o total)

analysis_paths <- function(root) {
  directory <- factorial_directory(root)
  list(root = root, plan = file.path(directory, "plan.json"),
       doc = file.path(root, "docs", "09-plano-de-analise.md"),
       contract = file.path(directory, "contrato_colunas.csv"),
       theme = file.path(root, "analysis", "theme_article.R"),
       rmd = file.path(directory, "analise_fatorial.Rmd"))
}

# Proveniência: arquivos de entrada com SHA-256, hashes do plano (docs/09 e plan.json) e do contrato, commit da análise.
# Sem instante de execução (que vai para execucao.json): o arquivo é igual em duas execuções sobre os mesmos dados.
inputs_record <- function(input_dir, paths, root, id, plan, options) {
  known <- c("runs_all.csv", "evolution_all.csv", "sentinels_all.csv", "validation_all.csv", "consolidation.json")
  # MANIFEST de cada campanha restaurada pela consolidação: <entrada>/<nó>/<campanha>/MANIFEST.sha256 (até dois níveis).
  manifests <- Sys.glob(file.path(input_dir, c("MANIFEST*", "*/MANIFEST*", "*/*/MANIFEST*")))
  manifests <- substring(manifests, nchar(file.path(input_dir, "")) + 1)
  files <- c(sort(known[file.exists(file.path(input_dir, known))]), sort(unique(manifests)))
  git <- git_identity(root)
  # Preserve the provenance keys used by the schema even when the files move.
  plan_hashes <- list("docs/09-plano-de-analise.md" = sha256_file(paths$doc),
                      "analysis/factorial/plan.json" = sha256_file(paths$plan))
  contract_hash <- list("analysis/factorial/contrato_colunas.csv" = sha256_file(paths$contract))
  list(
    schema = "factorial_analysis_inputs/1", id = id,
    input_dir = normalizePath(input_dir),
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

run_factorial_analysis <- function(input_dir, output_dir, id, root, figures = TRUE, render = FALSE,
                                   replicate_rule_only = FALSE, force = FALSE) {
  fix_locale()
  reset_warnings()
  paths <- analysis_paths(root)
  plan <- load_plan(paths$plan)
  contract <- read_contract(paths$contract)
  if (!grepl("^[A-Za-z0-9._-]+$", id)) stop("--id: use só letras, números, ponto, hífen e sublinhado")
  out <- file.path(output_dir, id)
  if (dir.exists(out) && length(list.files(out)) && !force) stop(out, " já existe e não está vazio: use outro --id (ou --force)")
  clear_previous_outputs(out)
  tables <- file.path(out, "tables")
  figdir <- file.path(out, "figures")
  dir.create(tables, recursive = TRUE, showWarnings = FALSE)
  wt <- function(df, name) write_table(df, tables, name)
  refs <- plan$references$time
  dims <- plan$dimensions
  sesoi <- plan$sesoi$time_ratio

  # ---- Entradas e proveniência ----
  runs_path <- file.path(input_dir, "runs_all.csv")
  if (!file.exists(runs_path)) stop("runs_all.csv ausente em ", input_dir)
  runs <- read_runs(runs_path, contract)
  if (!nrow(runs)) stop("runs_all.csv sem linhas")
  if (anyDuplicated(distinct(runs, node, campaign)$node)) {
    stop("Select one campaign per node for the current factorial analysis")
  }
  evo <- read_optional(file.path(input_dir, "evolution_all.csv"), "evolution_all", contract)
  sent <- read_optional(file.path(input_dir, "sentinels_all.csv"), "sentinels_all", contract)
  rec <- inputs_record(input_dir, paths, root, id, plan,
                       list(figures = figures, render = render, replicate_rule_only = replicate_rule_only))
  write_json_file(rec, file.path(out, "inputs.json"))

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
  if (!nrow(primary)) stop("nenhuma tentativa válida utilizável em runs_all.csv")
  coverage <- design_coverage(runs, primary, plan)
  acc_sel <- select_accuracy(runs)
  wt(coverage %>% arrange(!!!syms(DESIGN_KEY)), "selecao_linhas_desenho")
  wt(bind_rows(primary %>% transmute(row_id, uso = "tempo_primaria"),
               all_valid %>% transmute(row_id, uso = "tempo_sensibilidade"),
               acc_sel %>% transmute(row_id, uso = "acuracia")) %>% arrange(uso, row_id), "linhas_usadas")
  wt(all_valid %>% filter(atipico %in% TRUE) %>%
       select(all_of(ROW_ID_COLS), session, kernel_time_per_sim_s, desvio_relativo, desvio_mad, n_celula) %>%
       arrange(row_id), "atipicos")
  sizes <- runs %>% filter(!is.na(cells)) %>% group_by(application, workload_id) %>%
    summarise(cells = max(cells), .groups = "drop") %>% arrange(application, cells, workload_id)
  missing_size <- setdiff(unique(primary$workload_id), sizes$workload_id)
  if (length(missing_size)) {
    note("cargas", "sem cells para ", paste(missing_size, collapse = ", "), ": ordem alfabética nas figuras e em H3")
    sizes <- bind_rows(sizes, primary %>% filter(workload_id %in% missing_size) %>% distinct(application, workload_id) %>%
                         mutate(cells = NA_real_))
  }

  # ---- Modelo misto por nó e aplicação (§5), resíduos, componentes de variância e regra de réplicas (§7) ----
  groups <- primary %>% distinct(node, application) %>% arrange(node, application)
  models <- list()
  fits <- list()
  vcs <- list()
  resid <- list()
  rsum <- list()
  rules <- list()
  session_rules <- list()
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
    pilot <- d %>% filter(replicate %in% sort(unique(d$replicate))[seq_len(min(plan$replicates$pilot_blocks, n_distinct(d$replicate)))])
    rules[[i]] <- replicate_rule(vc, paired_sd(d, refs), plan, max(PLANNED_BLOCKS, n_distinct(d$replicate))) %>%
      mutate(node = g$node, application = g$application, blocos_observados = n_distinct(d$replicate),
             sessoes_no_piloto = n_distinct(pilot$session_label), .before = 1)
    if (identical(mi$kind, "sessao_interacao")) {
      session_rules[[i]] <- session_rule(vc, length(mi$beta), plan) %>%
        mutate(node = g$node, application = g$application, sessoes_observadas = nlevels(mi$data$sessao), .before = 1)
    }
  }
  if (length(session_rules)) wt(bind_rows(session_rules), "regra_sessoes")
  wt(bind_rows(fits), "modelo_ajustes")
  wt(bind_rows(vcs), "modelo_componentes_variancia")
  wt(bind_rows(rsum), "modelo_residuos_resumo")
  replicate_tbl <- bind_rows(rules)
  wt(replicate_tbl, "regra_replicas")
  residuals_all <- bind_rows(resid)
  fig_index <- list()
  if (figures) {
    ggplot2::theme_set(theme_article())
    fig_index$res <- fig_residuals(residuals_all, figdir)
  }
  if (replicate_rule_only) {
    note("execucao", "--replicate-rule-only: só controle de qualidade, ajuste e regra de réplicas (nenhuma estimativa de efeito gravada)")
    return(finish_outputs(out, tables, fig_index, list(plan = plan, out = out), paths, render = render))
  }

  # ---- Q1: razões contra FP64 e FP32 (modelo misto; robustez por bootstrap de blocos) ----
  t1_model <- map_dfr(seq_len(nrow(groups)), function(i) {
    mi <- models[[paste(groups$node[i], groups$application[i], sep = "\r")]]
    model_ratios(mi, refs, plan) %>% mutate(node = groups$node[i], application = groups$application[i], modelo = mi$kind, .before = 1)
  })
  boot_primary <- bootstrap_ratios(primary, "kernel_time_per_sim_s", refs, plan)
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
    bootstrap_ratios(primary %>% filter(!(atipico %in% TRUE)), "kernel_time_per_sim_s", refs, plan) %>%
      mutate(variante = "primaria_sem_atipicos")) %>%
    mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, sesoi,
                                          c("mais_rapida", "mais_lenta", "equivalente", "indeterminada"))) %>%
    select(variante, everything()) %>%
    arrange(variante, node, application, workload_id, referencia, precision)
  wt(sens, "sensibilidade_razoes")

  # ---- Exploratórios (§5): tempo total e, depois da validação M1, energia; BH com q do plano ----
  expl <- bootstrap_ratios(primary %>% filter(is.finite(time_total_s), time_total_s > 0), "time_total_s", refs, plan, tests = TRUE)
  energy <- primary %>% mutate(energia_por_simulacao_mj = energy_region_mj / repetitions,
                               potencia_media_w = energy_region_mj / energy_region_s / 1000)
  emin <- plan$energy$min_region_s
  if (!is.null(emin)) {
    e_ok <- energy %>% filter(is.finite(energia_por_simulacao_mj), energia_por_simulacao_mj > 0, energy_region_s >= emin)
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
                            regiao_mediana_s = median(energy_region_s, na.rm = TRUE),
                            temperatura_inicial_mediana_c = median(start_temp_c, na.rm = TRUE), .groups = "drop"),
                by = CELL_KEY) %>%
      mutate(situacao = if (is.null(emin)) "descritiva (duração mínima da M1 ainda não fixada)" else "medida") %>%
      arrange(!!!syms(CELL_KEY))
  } else tibble()
  wt(energy_tbl, "energia_descritiva")

  # ---- Fidelidade (Q2, T2), evolução (F4) e Pareto (Q4) ----
  acc <- acceptance_rows(acc_sel, plan)
  t2 <- acceptance_table(acc)
  wt(t2, "t2_aprovacao")
  wt(accuracy_summary(acc, plan), "acuracia_resumo")
  mism <- acc %>% filter(confere_registro %in% FALSE)
  if (nrow(mism)) note("acuracia", sprintf("%d linhas com aprovação registrada diferente da recalculada pelo plano", nrow(mism)))
  evo_p <- if (!is.null(evo) && nrow(evo)) evolution_prepare(evo) else NULL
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
    model_interaction(mi, refs, halves, plan) %>% mutate(node = groups$node[i], application = groups$application[i], .before = 1)
  })
  if (nrow(h3)) {
    h3 <- h3 %>% mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, sesoi,
                                                       c("ganho_maior_nas_grandes", "ganho_menor_nas_grandes", "equivalente", "indeterminada"))) %>%
      arrange(node, application, referencia, precision)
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
    mutate(resultado = if_else(situacao == "pendente", "pendente (sem tentativa válida nem resultado final)", status_final)) %>%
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
  drift <- sentinel_drift(sent, plan)
  wt(drift, "deriva_sentinelas")
  ctx <- list(coverage = coverage, primary = primary, validity = val, investigation = inv, sentinel_drift = drift,
              replicate_rule = replicate_tbl, consolidation = consolidation_status(input_dir), t2 = t2,
              planned_blocks = PLANNED_BLOCKS)
  wt(completion_report(ctx, plan), "criterios_conclusao")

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
  finish_outputs(out, tables, fig_index, list(plan = plan, out = out), paths, render = render)
}

# Com --force numa pasta já usada, só as saídas da própria análise saem antes de gravar (nada de tabelas ou figuras de
# uma execução anterior misturadas às novas); outros arquivos da pasta ficam.
OUTPUT_FILES <- c("inputs.json", "outputs.sha256", "execucao.json", "relatorio_qc.md", "analise_fatorial.html",
                  "analise_fatorial.md")
clear_previous_outputs <- function(out) {
  unlink(file.path(out, c("tables", "figures")), recursive = TRUE)
  unlink(file.path(out, OUTPUT_FILES))
}

# Índice de figuras, relatório de QC, avisos, hashes das tabelas e, se pedido, o relatório renderizado.
finish_outputs <- function(out, tables, fig_index, res, paths, render) {
  figs <- bind_rows(fig_index)
  if (!nrow(figs)) figs <- tibble(figura = character(), arquivo = character(), descricao = character())
  write_table(figs %>% arrange(figura, arquivo), tables, "figuras")
  write_qc_report(out, tables)
  write_table(warnings_table(), tables, "avisos")
  csvs <- sort(list.files(tables, pattern = "\\.csv$"))
  writeLines(sprintf("%s  tables/%s", vapply(file.path(tables, csvs), sha256_file, ""), csvs), file.path(out, "outputs.sha256"))
  write_json_file(list(created_utc = format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"), r_version = R.version.string,
                       tables = length(csvs), figures = nrow(figs)), file.path(out, "execucao.json"))
  if (render) render_report(out, paths)
  invisible(c(res, list(tables = tables, figures = figs)))
}

# Relatório de controle de qualidade em Markdown (não precisa de pandoc), a partir das tabelas gravadas.
write_qc_report <- function(out, tables) {
  rd <- function(name) {
    p <- file.path(tables, paste0(name, ".csv"))
    if (!file.exists(p)) return(NULL)
    read_csv(p, col_types = cols(.default = col_character()), progress = FALSE, na = "")
  }
  kt <- function(df, n = 40) {
    if (is.null(df)) return("*(não gerada nesta execução)*")
    if (!nrow(df)) return("*(nenhuma linha)*")
    body <- knitr::kable(utils::head(df, n), format = "pipe")
    c(body, if (nrow(df) > n) sprintf("\n*Primeiras %d de %d linhas; tabela completa em `tables/`.*", n, nrow(df)))
  }
  inp <- jsonlite::fromJSON(file.path(out, "inputs.json"), simplifyVector = FALSE)
  lines <- c(
    "# Relatório de controle de qualidade — fatorial v2", "",
    sprintf("Análise `%s`, commit `%s`; plano: %s.", inp$id, inp$analysis$commit %||% "desconhecido",
            paste(sprintf("`%s` %s", names(inp$plan), substr(unlist(inp$plan), 1, 12)), collapse = ", ")), "",
    "Gerado por `analysis/factorial/run_analysis.R` (docs/09 §3, §4, §8 e §10). Nenhuma linha é removida sem registro.", "",
    "## Invariantes por linha válida (§8)", "", kt(rd("qc_resumo_invariantes")), "",
    "## Violações", "", kt(rd("qc_violacoes")), "",
    "## Invariantes de grupo (checksums, atributos, constantes)", "", kt(rd("qc_invariantes_grupo")), "",
    "## Status e motivos fora da taxonomia", "", kt(rd("qc_taxonomia")), "",
    "## Validade por nó, aplicação e status (§3)", "", kt(rd("qc_validade_status")), "",
    "## Motivos de invalidade", "", kt(rd("qc_validade_motivos")), "",
    "## Ajustes do modelo misto (§5)", "", kt(rd("modelo_ajustes")), "",
    "## Componentes de variância", "", kt(rd("modelo_componentes_variancia")), "",
    "## Resumo dos resíduos", "", kt(rd("modelo_residuos_resumo")), "",
    "## Critérios de conclusão (§10)", "", kt(rd("criterios_conclusao")), "",
    "## Avisos", "", kt(warnings_table(), 200), "")
  writeLines(lines, file.path(out, "relatorio_qc.md"))
}

# Renderiza analysis/factorial/analise_fatorial.Rmd para HTML (com pandoc) ou Markdown (knitr, sem pandoc).
render_report <- function(out, paths) {
  params <- list(saida = normalizePath(out), raiz = normalizePath(paths$root))
  work <- tempfile("analise_fatorial_")
  dir.create(work)
  if (rmarkdown::pandoc_available()) {
    rmarkdown::render(paths$rmd, output_dir = out, output_file = "analise_fatorial.html", params = params,
                      intermediates_dir = work, knit_root_dir = work, envir = new.env(parent = globalenv()), quiet = TRUE)
  } else {
    note("relatorio", "pandoc ausente: relatório gravado em Markdown (knitr), sem HTML")
    env <- new.env(parent = globalenv())
    env$params <- params
    owd <- setwd(work)
    on.exit(setwd(owd), add = TRUE)
    knitr::knit(paths$rmd, output = file.path(out, "analise_fatorial.md"), envir = env, quiet = TRUE)
  }
  unlink(work, recursive = TRUE)
}
