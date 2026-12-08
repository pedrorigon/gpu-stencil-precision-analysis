# Os indicadores seguem a D1. A conclusão científica é registrada no diário após revisão.
hypothesis_indicators <- function(planned, accuracy, h3, plan, scope_complete) {
  fields <- planned %>% filter(accuracy %in% TRUE) %>%
    select(all_of(DESIGN_KEY), application, strategy_id, workload_id)
  decisions <- if (is.null(accuracy)) fields %>% select(all_of(DESIGN_KEY)) %>% slice(0) %>%
    mutate(aprovada = logical()) else accuracy %>% select(all_of(DESIGN_KEY), aprovada)
  h2b <- fields %>% left_join(decisions, by = DESIGN_KEY) %>%
    group_by(node, application, strategy_id, workload_id) %>%
    summarise(n_previstos = n(), n_avaliados = sum(!is.na(aprovada)),
              n_aprovados = sum(aprovada %in% TRUE), .groups = "drop") %>%
    mutate(hipotese = "P9-H2b", referencia = NA_character_,
           criterio = "DEC-046, campos e sementes previstos",
           indicador = case_when(!scope_complete | n_avaliados != n_previstos ~ "indeterminado",
                                  n_aprovados == n_previstos ~ "critério atendido",
                                  TRUE ~ "critério não atendido"))

  rule <- plan$hypotheses$h3
  # Um plano sem a H3 do X6 (o do E3, DEC-102, com hipóteses próprias em analysis/e3) fica só com a P9-H2b.
  if (is.null(rule)) return(h2b %>% relocate(hipotese, indicador, criterio))
  treatment <- planned %>% filter(application == rule$application, strategy_id %in% rule$strategies) %>%
    distinct(node, application, strategy_id, precision) %>% tidyr::crossing(referencia = rule$references)
  timing <- if (is.null(h3) || !nrow(h3)) treatment %>%
    select(node, application, precision, referencia) %>% slice(0) %>% mutate(ic95_sup = double(), confirmatorio = logical()) else
      h3 %>% select(node, application, precision, referencia, ic95_sup, confirmatorio)
  h3 <- treatment %>% left_join(timing, by = c("node", "application", "precision", "referencia")) %>%
    mutate(hipotese = "P9-H3", criterio = sprintf("IC 95%% superior < %g", rule$upper_ratio),
           indicador = case_when(!scope_complete | !is.finite(ic95_sup) | !(confirmatorio %in% TRUE) ~ "indeterminado",
                                  ic95_sup < rule$upper_ratio ~ "critério atendido",
                                  TRUE ~ "critério não atendido")) %>% select(-precision)
  bind_rows(h2b, h3) %>% relocate(hipotese, indicador, criterio)
}

pilot_sizing_ready <- function(expected, observed, plan) {
  if (!nrow(expected) || !nrow(observed)) return(FALSE)
  clocks <- c("gpu_lock_mhz", "gpu_memory_lock_mhz")
  if (!all(clocks %in% names(observed)) ||
      !all(vapply(observed[clocks], function(x) all(is.finite(x) & x > 0) && n_distinct(x) == 1L,
                  logical(1)))) return(FALSE)
  if (!"job" %in% names(observed)) return(FALSE)
  allocations <- observed %>% distinct(session_label, job)
  if (anyNA(allocations$job) || any(!nzchar(allocations$job)) ||
      anyDuplicated(allocations$session_label) || anyDuplicated(allocations$job)) return(FALSE)
  counts <- expected %>% count(replicate, name = "esperado")
  per_session <- observed %>% count(session_label, replicate, name = "observado") %>%
    left_join(counts, by = "replicate") %>% filter(observado == esperado) %>% count(session_label)
  sum(per_session$n >= plan$replicates$pilot_blocks_per_session) >= plan$replicates$pilot_sessions
}
