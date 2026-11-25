# Critérios de conclusão da campanha. A cobertura parte do plano, inclusive ensaios sem tentativa.
completion_report <- function(coverage, validity, hypotheses, t1, plan, input_dir, scope_complete) {
  row <- function(criterio, status, detalhe) tibble(criterio = criterio, status = status, detalhe = detalhe)
  pend <- sum(coverage$situacao == "pendente")
  fidelity <- hypotheses %>% filter(hipotese == "P9-H2b")
  n_unknown <- sum(fidelity$indicador == "indeterminado")
  precision <- t1$ic95_sup / t1$razao - 1
  above <- validity$per_treatment %>% filter(acima_do_limite)
  consolidation <- jsonlite::fromJSON(file.path(input_dir, "consolidation.json"), simplifyVector = FALSE)
  bind_rows(
    row("cobertura", if (scope_complete && pend == 0) "atendido" else "não atendido",
        sprintf("%d ensaios previstos, %d com medida válida, %d sem desfecho aceito; alvos completos: %s",
                nrow(coverage), sum(coverage$usada), pend, scope_complete)),
    row("validade", if (!nrow(validity$per_treatment)) "não avaliado" else if (nrow(above)) "não atendido" else "atendido",
        sprintf("%d tratamentos acima do limite de %.0f%% de tentativas inválidas", nrow(above), 100 * plan$completion$max_invalid_rate_per_treatment)),
    row("estabilidade", "não avaliado",
        "Revisar os controles de temperatura e potência nos recibos. O desenho atual não declara sentinelas."),
    row("precisão", if (!scope_complete || pend || !length(precision) || any(!is.finite(precision))) "não avaliado" else
      if (all(precision <= plan$replicates$target_halfwidth)) "atendido" else "não atendido",
      sprintf("Meia-largura superior relativa dos ICs de 95%% de Q1 contra a meta de %.2g%%", 100 * plan$replicates$target_halfwidth)),
    row("integridade", if (length(consolidation$problems)) "não atendido" else "atendido",
        sprintf("%d publicações sem recibo em consolidation.json", length(consolidation$problems))),
    row("fidelidade", if (n_unknown || !nrow(fidelity)) "não atendido" else "atendido",
        sprintf("%d de %d combinações por nó sem decisão de adequação", n_unknown, nrow(fidelity))),
    row("reprodutibilidade", "não avaliado",
        "Comparar tabelas e hashes de entrada em outro checkout usando o ambiente fixado."))
}
