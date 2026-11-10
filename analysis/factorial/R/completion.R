# Critérios de conclusão (docs/09 §10) e deriva das sentinelas. Cada critério sai como "atendido", "não atendido" ou
# "não avaliado", com o detalhe que permite conferir; nenhum é declarado atendido sem evidência nos dados.

# Deriva das sentinelas por nó e combinação: mediana do tempo por sessão; deriva = maior / menor mediana − 1.
sentinel_drift <- function(sent, plan) {
  if (is.null(sent) || !nrow(sent)) return(tibble())
  s <- sent %>% filter(!(valid %in% FALSE), is.finite(kernel_time_per_sim_s), kernel_time_per_sim_s > 0) %>%
    mutate(across(c(campaign, application, precision, workload_id), ~ ifelse(is.na(.x), "", .x)))
  if (any(is.na(sent$valid))) note("sentinelas", "sentinelas com valid vazio entram na deriva (sem regra própria no plano)")
  s %>% group_by(node, application, precision, workload_id, campaign, session) %>%
    summarise(mediana = median(kernel_time_per_sim_s), n = n(), .groups = "drop") %>%
    group_by(node, application, precision, workload_id) %>%
    summarise(n_sessoes = n(), n_medidas = sum(n), menor_mediana = min(mediana), maior_mediana = max(mediana),
              deriva = max(mediana) / min(mediana) - 1, .groups = "drop") %>%
    mutate(acima_do_limite = deriva > plan$completion$max_sentinel_drift) %>%
    arrange(node, application, precision, workload_id)
}

completion_report <- function(ctx, plan) {
  row <- function(criterio, status, detalhe) tibble(criterio = criterio, status = status, detalhe = detalhe)
  cov <- ctx$coverage
  pend <- sum(cov$situacao == "pendente")
  blocks <- ctx$primary %>% group_by(node, application) %>% summarise(b = n_distinct(replicate), .groups = "drop")
  r <- list()
  r[[1]] <- row("cobertura", if (pend == 0) "atendido" else "não atendido",
                sprintf("%d linhas do desenho com medida válida, %d com resultado final declarado, %d pendentes; blocos por nó e aplicação: %s (desenho: %d). Só entram as linhas que aparecem nos dados.",
                        sum(cov$situacao == "medida_valida"), sum(cov$situacao == "resultado_declarado"), pend,
                        paste(sprintf("%s/%s %d", blocks$node, blocks$application, blocks$b), collapse = ", "), ctx$planned_blocks))
  # Validade: a alternativa "ou investigada" do plano é uma investigação da causa registrada no docs/06, que os dados
  # não mostram; aqui o critério só sai atendido sem nenhum tratamento acima do limite.
  inv <- ctx$validity$per_treatment
  above <- inv %>% filter(acima_do_limite)
  r[[2]] <- row("validade", if (!nrow(above)) "atendido" else "não atendido",
                sprintf("%d de %d tratamentos com taxa de inválidas acima de %.0f%% (maior %.3g; qc_invalidas_por_tratamento.csv)%s",
                        nrow(above), nrow(inv), 100 * plan$completion$max_invalid_rate_per_treatment,
                        if (nrow(inv)) max(inv$taxa_invalidas) else NA_real_,
                        if (nrow(above)) ": investigar a causa e registrar no docs/06" else ""))
  power_used <- ctx$primary %>% filter(grepl("power_limit", invalid_reasons %||% ""))
  drift <- ctx$sentinel_drift
  stab_status <- if (nrow(power_used)) "não atendido" else if (!nrow(drift)) "não avaliado" else if (any(drift$acima_do_limite)) "não atendido" else "atendido"
  r[[3]] <- row("estabilidade", stab_status,
                sprintf("%d execuções usadas com motivo power_limit (a limitação térmica não está no contrato de dados); sentinelas: %s",
                        nrow(power_used),
                        if (!nrow(drift)) "sentinels_all.csv ausente ou vazio" else
                          sprintf("maior deriva entre sessões %.3g%% (limite %.2g%%) em %d combinações",
                                  100 * max(drift$deriva), 100 * plan$completion$max_sentinel_drift, nrow(drift))))
  rr <- ctx$replicate_rule
  at <- if (is.null(rr) || !nrow(rr)) tibble() else rr %>% inner_join(blocks %>% rename(blocos = b), by = c("node", "application", "blocos"))
  prec_status <- if (!nrow(at)) "não avaliado" else if (all(at$meta_atingida)) "atendido" else "não atendido"
  r[[4]] <- row("precisao", prec_status,
                sprintf("meia-largura esperada do IC de 95%% dos contrastes Q1 com os blocos observados contra a meta de %.2g%%: %s (regra_replicas.csv)",
                        100 * plan$replicates$target_halfwidth,
                        if (!nrow(at)) "sem estimativa" else paste(sprintf("%s/%s %.3g%% (p95 %.3g%%)", at$node, at$application,
                                                                          100 * at$meia_largura_modelo, 100 * at$meia_largura_p95_contrastes), collapse = ", ")))
  integ <- ctx$consolidation
  r[[5]] <- row("integridade", integ$status, integ$detalhe)
  # Fidelidade: toda combinação estratégia × carga medida precisa de uma decisão de aprovação (T2).
  t2 <- ctx$t2
  combos <- ctx$primary %>% distinct(application, precision, workload_id)
  decided <- if (is.null(t2) || !nrow(t2)) combos[0, ] else t2 %>% filter(!is.na(aprovada)) %>% distinct(application, precision, workload_id)
  no_dec <- combos %>% anti_join(decided, by = c("application", "precision", "workload_id")) %>% arrange(application, precision, workload_id)
  r[[6]] <- row("fidelidade", if (!nrow(no_dec)) "atendido" else "não atendido",
                sprintf("%d de %d combinações estratégia × carga sem decisão final de aprovação%s", nrow(no_dec), nrow(combos),
                        if (nrow(no_dec)) paste0(": ", paste(head(paste(no_dec$application, no_dec$precision, no_dec$workload_id), 10),
                                                       collapse = ", ")) else ""))
  r[[7]] <- row("reprodutibilidade", "não avaliado",
                "conferir com outro clone limpo: outputs.sha256 deve sair igual (as tabelas são determinísticas, sementes do plano)")
  bind_rows(r)
}

# consolidation.json (shards.py consolidate), quando presente na pasta de entrada: problemas de MANIFEST e de identidade.
consolidation_status <- function(input_dir) {
  f <- file.path(input_dir, "consolidation.json")
  if (!file.exists(f)) return(list(status = "não avaliado", detalhe = "consolidation.json ausente na entrada"))
  cj <- tryCatch(jsonlite::fromJSON(f, simplifyVector = FALSE), error = function(e) NULL)
  if (is.null(cj)) return(list(status = "não avaliado", detalhe = "consolidation.json ilegível"))
  probs <- unlist(cj$problems %||% list())
  if (length(probs)) list(status = "não atendido", detalhe = paste(probs, collapse = "; "))
  else list(status = "atendido", detalhe = "consolidation.json sem problemas (MANIFEST, desenho e commit iguais entre campanhas)")
}
