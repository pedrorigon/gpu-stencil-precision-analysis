# Etapa 3 (DEC-102): análise agregada do fatorial de tempo, com a seção `e3` do analysis-plan.json.
#
# O pré-registro (§6) ajusta, por aplicação, o modelo do X6 com o nó como sessão e o bloco dentro do nó:
#   log(T) ~ célula + (1 | nó) + (1 | nó:célula) + (1 | nó:bloco).
# A passagem por nó (QC, razões por nó, concordância entre nós e T3) é a de analysis/factorial, que a finalização roda
# antes desta. Aqui ficam o modelo agregado, as razões contra FP32 e FP64 com a regra de decisão (§1), o BH dos
# contrastes exploratórios, o bootstrap de robustez e as hipóteses confirmatórias H1 a H3 com Holm.

e3_section <- function(plan_path) {
  section <- jsonlite::fromJSON(plan_path, simplifyVector = FALSE)$e3
  if (is.null(section)) stop("analysis-plan.json sem a seção e3")
  section
}

# As linhas primárias do agregado: a sessão do modelo é o nó, e o bloco ganha o nó no nome (o bloco 1 de cada nó é
# outro bloco).
pooled_rows <- function(primary, nodes) {
  outside <- setdiff(unique(primary$node), nodes)
  if (length(outside)) note("e3", "linhas de nós fora do plano, ignoradas: ", paste(sort(outside), collapse = ", "))
  primary %>% filter(node %in% nodes) %>%
    mutate(no_origem = node, bloco_origem = replicate,
           session_label = node, replicate = paste(node, replicate, sep = "/"))
}

# Pesos dos subtestes de cada hipótese, a partir das células presentes no plano (e não nas medidas): um subteste sem
# todas as suas células medidas fica sem estimativa e deixa a hipótese indeterminada.
e3_subtests <- function(hypothesis, planned_cells) {
  specs <- list()
  for (app in unlist(hypothesis$applications)) {
    cells <- planned_cells %>% filter(application == app)
    workloads <- if (identical(hypothesis$workloads, "all")) sort(unique(cells$workload_id)) else unlist(hypothesis$workloads)
    if (identical(hypothesis$kind, "ratio_of_ratios")) {
      ref <- hypothesis$reference
      base <- hypothesis$baseline_workload
      for (s in unlist(hypothesis$strategies)) for (w in workloads) {
        specs[[length(specs) + 1]] <- list(
          application = app, numerador = s, denominador = ref, carga = w, carga_base = base,
          w = setNames(c(1, -1, -1, 1), c(paste(s, w, sep = "|"), paste(ref, w, sep = "|"),
                                          paste(s, base, sep = "|"), paste(ref, base, sep = "|"))))
      }
    } else if (identical(hypothesis$kind, "pair_ratio")) {
      for (pair in hypothesis$pairs) for (w in workloads) {
        b <- pair[[1]]
        a <- pair[[2]]
        specs[[length(specs) + 1]] <- list(application = app, numerador = b, denominador = a, carga = w,
                                           carga_base = NA_character_,
                                           w = setNames(c(1, -1), c(paste(b, w, sep = "|"), paste(a, w, sep = "|"))))
      }
    } else stop("Tipo de hipótese desconhecido: ", hypothesis$kind)
  }
  specs
}

e3_confirmatory <- function(models, confirmatory, planned_cells, plan, scope_complete) {
  alpha <- confirmatory$alpha_one_sided
  rows <- list()
  for (h in confirmatory$hypotheses) {
    for (spec in e3_subtests(h, planned_cells)) {
      mi <- models[[spec$application]]
      present <- !is.null(mi) && all(paste0("cell", names(spec$w)) %in% names(mi$beta))
      est <- if (present) estimate_contrasts(mi, weights_to_L(mi, list(spec$w)), plan) else
        tibble(log_razao = NA_real_, ep_log = NA_real_, gl = NA_real_, razao = NA_real_, ic95_inf = NA_real_,
               ic95_sup = NA_real_, ic90_inf = NA_real_, ic90_sup = NA_real_, p_valor = NA_real_)
      rows[[length(rows) + 1]] <- tibble(
        hipotese = h$id, application = spec$application, tipo = h$kind, numerador = spec$numerador,
        denominador = spec$denominador, carga = spec$carga, carga_base = spec$carga_base, limite = h$bound,
        modelo = if (is.null(mi)) NA_character_ else mi$kind) %>%
        bind_cols(est %>% select(-p_valor))
    }
  }
  sub <- bind_rows(rows) %>%
    mutate(p_unilateral = pt((log_razao - log(limite)) / ep_log, gl),
           atende = ic95_sup < limite,
           subteste = ifelse(is.na(razao), "sem_estimativa", ifelse(atende, "atende", "nao_atende")))
  # Interseção-união: a hipótese exige todos os subtestes; o p dela é o maior p. Holm sobre as hipóteses com p.
  hyp <- sub %>% group_by(hipotese) %>%
    summarise(subtestes = n(), com_estimativa = sum(!is.na(razao)), atendem = sum(atende %in% TRUE),
              p_hipotese = if (all(is.finite(p_unilateral))) max(p_unilateral) else NA_real_,
              razao_max_ic95_sup = suppressWarnings(max(ic95_sup, na.rm = TRUE)), .groups = "drop") %>%
    mutate(razao_max_ic95_sup = ifelse(is.finite(razao_max_ic95_sup), razao_max_ic95_sup, NA_real_))
  ok <- !is.na(hyp$p_hipotese)
  hyp$p_holm <- NA_real_
  if (any(ok)) hyp$p_holm[ok] <- p.adjust(hyp$p_hipotese[ok], method = "holm", n = nrow(hyp))
  statements <- vapply(confirmatory$hypotheses, function(h) h$statement %||% "", "")
  names(statements) <- vapply(confirmatory$hypotheses, function(h) h$id, "")
  hyp <- hyp %>%
    mutate(enunciado = unname(statements[hipotese]),
           alfa_unilateral = alpha,
           decisao = case_when(!scope_complete ~ "indeterminada (escopo incompleto)",
                               com_estimativa < subtestes ~ "indeterminada (subteste sem estimativa)",
                               p_holm < alpha ~ "confirmada",
                               TRUE ~ "nao_confirmada")) %>%
    relocate(hipotese, decisao, enunciado)
  list(subtests = sub %>% arrange(hipotese, application, numerador, denominador, carga), hypotheses = hyp)
}

run_e3_analysis <- function(input_dir, output_dir, root, plan_path, scope_complete = FALSE) {
  fix_locale()
  reset_warnings()
  plan <- load_plan(plan_path)
  e3 <- e3_section(plan_path)
  refs <- plan$references$time
  rule <- e3$decision_rule
  out <- file.path(output_dir, "e3")
  if (file.exists(out) || dir.exists(out)) stop(out, " já existe")
  tables <- file.path(out, "tables")
  dir.create(tables, recursive = TRUE, showWarnings = FALSE)
  wt <- function(df, name) write_table(df, tables, name)
  contract_path <- file.path(factorial_directory(root), "columns.csv")
  contract <- read_contract(contract_path)
  write_json_file(list(schema = "e3_analysis_inputs/1", plan = sha256_file(plan_path),
                       runs = sha256_file(file.path(input_dir, "runs_all.csv")),
                       planned = sha256_file(file.path(input_dir, "planned.csv")),
                       nodes = unlist(e3$nodes), scope_complete = scope_complete,
                       analysis = git_identity(root)), file.path(out, "inputs.json"))

  planned <- read_csv(file.path(input_dir, "planned.csv"), col_types = cols(.default = col_character()), progress = FALSE)
  planned_cells <- planned %>% filter(node %in% unlist(e3$nodes)) %>%
    distinct(application, precision, workload_id) %>% arrange(application, precision, workload_id)
  runs <- read_runs(file.path(input_dir, "runs_all.csv"), contract)
  qc <- qc_apply(runs)
  primary <- select_attempts(qc$runs)$primary
  pooled <- pooled_rows(primary, unlist(e3$nodes))
  wt(pooled %>% count(application, no_origem, name = "linhas_primarias") %>% arrange(application, no_origem),
     "e3_linhas_por_no")

  models <- list()
  fits <- list()
  vcs <- list()
  for (app in sort(unique(pooled$application))) {
    d <- pooled %>% filter(application == app)
    if (nrow(d) <= n_distinct(d$precision, d$workload_id)) {
      note("e3", app, ": sem repetição suficiente para o modelo agregado")
      next
    }
    mi <- fit_time_model(d)
    models[[app]] <- mi
    fits[[app]] <- tibble(application = app, modelo = mi$kind, n_obs = nrow(mi$data), n_celulas = length(mi$beta),
                          nos = nlevels(mi$data$sessao), blocos = mi$n_blocks, estrutura = mi$structure,
                          gl = unique(mi$df)[1], notas = paste(unique(mi$notes), collapse = " | "))
    vcs[[app]] <- variance_components(mi) %>%
      mutate(componente = recode(componente, sessao = "no", sessao_celula = "no_celula")) %>%
      mutate(application = app, modelo = mi$kind, .before = 1)
  }
  wt(bind_rows(fits), "e3_modelo_ajustes")
  wt(bind_rows(vcs), "e3_componentes_variancia")

  # Razões do agregado contra FP32 e FP64, com a regra de decisão do pré-registro e o BH exploratório.
  t1 <- map_dfr(names(models), function(app) {
    model_ratios(models[[app]], refs, plan) %>% mutate(application = app, modelo = models[[app]]$kind, .before = 1)
  })
  boot <- bootstrap_ratios(pooled %>% mutate(node = "agregado", session_label = replicate), "kernel_time_per_sim_s",
                           refs, modifyList(plan, list(bootstrap = list(resamples = e3$bootstrap$resamples,
                                                                        seed = e3$bootstrap$seed, ci = e3$bootstrap$ci))))
  if (nrow(t1)) {
    t1 <- t1 %>%
      mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, rule$sesoi, unlist(rule$labels))) %>%
      group_by(referencia) %>% mutate(q_bh = bh_adjust(p_valor)) %>% ungroup() %>%
      mutate(descoberta_bh = q_bh <= e3$exploratory$q) %>%
      left_join(boot %>% select(application, workload_id, precision, referencia, razao_mg = razao,
                                ic95_inf_boot = ic95_inf, ic95_sup_boot = ic95_sup, ic90_inf_boot = ic90_inf,
                                ic90_sup_boot = ic90_sup, n_blocos, n_blocos_ref),
                by = c("application", "workload_id", "precision", "referencia")) %>%
      mutate(classificacao_boot = classify_ratio(ic95_inf_boot, ic95_sup_boot, ic90_inf_boot, ic90_sup_boot,
                                                 rule$sesoi, unlist(rule$labels)),
             classificacoes_concordam = classificacao == classificacao_boot) %>%
      arrange(application, workload_id, referencia, precision)
  }
  wt(t1, "e3_razoes_agregadas")
  if (nrow(t1)) {
    wt(t1 %>% count(application, referencia, classificacao, name = "n") %>% arrange(application, referencia, classificacao),
       "e3_classes_resumo")
  }

  conf <- e3_confirmatory(models, e3$confirmatory, planned_cells, plan, scope_complete)
  wt(conf$subtests, "e3_confirmatorias_subtestes")
  wt(conf$hypotheses, "e3_confirmatorias")
  write_table(warnings_table(), tables, "avisos")
  paths <- sort(list.files(tables, pattern = "[.]csv$"))
  writeLines(sprintf("%s  tables/%s", vapply(file.path(tables, paths), sha256_file, ""), paths),
             file.path(out, "outputs.sha256"))
  invisible(list(out = out, confirmatory = conf, ratios = t1))
}
