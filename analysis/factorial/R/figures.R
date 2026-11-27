# Figuras F1–F7 do plano (plan.json "figures") e o diagnóstico de resíduos, no estilo de analysis/theme.R:
# sem título nem subtítulo (o texto vai na legenda do documento), nome de arquivo descritivo, PDF vetorial + PNG 300 dpi.
# Cada função devolve a tabela de índice (código do plano, arquivo, descrição) das figuras que gravou.

NODE_COLOURS <- c("#000000", "#E69F00", "#56B4E9", "#009E73", "#CC79A7", "#0072B2", "#D55E00")  # Okabe–Ito
STORAGE_FORMAT_COLOURS <- setNames(c("#0072B2", "#D55E00", "#009E73", "#E69F00", "#CC79A7"), STORAGE_CLASSES)
APP_LABELS <- c(hotspot3d = "HotSpot3D", fletcher = "Fletcher")
app_label <- function(x) ifelse(x %in% names(APP_LABELS), APP_LABELS[x], x)
DIMENSION_LABELS <- c(precision_storage = "armazenamento", precision_compute = "cálculo", precision_accumulation = "acumulação",
                      rounding = "arredondamento", update_form = "forma de atualização", storage_scaled = "escala",
                      precision_tile = "ladrilho")
dimension_label <- function(x) ifelse(x %in% names(DIMENSION_LABELS), DIMENSION_LABELS[x], x)
METRIC_LABELS <- c(max_abs_error = "erro absoluto máximo (K)",
                   max_abs_error_rel_running_plane_max = "erro máximo relativo ao máximo do plano (p e q)",
                   max_abs_error_rel_running_plane_max_interior = "erro máximo relativo ao máximo do plano, domínio físico (p e q)",
                   relative_l2_error = "erro L2 relativo")
metric_label <- function(x) ifelse(x %in% names(METRIC_LABELS), METRIC_LABELS[x], x)

strategy_labels <- function(runs) {
  fields <- c("application", "precision", "strategy_id", "strategy_label", "implementation_id", "kernel_version")
  l <- runs %>% select(all_of(fields)) %>% distinct()
  if (anyDuplicated(l[c("application", "precision")])) stop("Rótulos incompatíveis da mesma implementação")
  l %>% group_by(application, strategy_id) %>%
    mutate(label = case_when(
      n() > 1 ~ paste0(strategy_label, " (", implementation_id, ")"),
      kernel_version != "1" ~ paste0(strategy_label, " (kernel v", kernel_version, ")"),
      TRUE ~ strategy_label)) %>% ungroup()
}

strategy_axis <- function(labels, app) {
  if (is.null(labels)) return(identity)
  index <- labels$application == app
  lookup <- setNames(labels$label[index], labels$precision[index])
  function(keys) {
    keys <- as.character(keys)
    ifelse(keys %in% names(lookup), unname(lookup[keys]), keys)
  }
}

# "hs3d-1024x1024x64-s5000" -> "1024×1024×64"; "fl-tti-c248-a16-t0.5" e "hs3d-c248" -> "248×248×248"; outros: o id.
workload_short <- function(id) {
  id <- as.character(id)
  out <- id
  m <- str_match(id, "(\\d+)x(\\d+)x(\\d+)")
  has <- !is.na(m[, 1])
  out[has] <- paste(m[has, 2], m[has, 3], m[has, 4], sep = "×")
  c3 <- str_match(id, "-c(\\d+)(-|$)")
  hc <- !has & !is.na(c3[, 1])
  out[hc] <- paste(c3[hc, 2], c3[hc, 2], c3[hc, 2], sep = "×")
  out
}
# Rótulo da carga ordenado pelo tamanho (cells) dentro da aplicação.
workload_factor <- function(id, cells) {
  o <- tibble(id = id, cells = cells) %>% distinct() %>% group_by(id) %>% summarise(cells = max(cells, na.rm = TRUE), .groups = "drop") %>%
    arrange(cells, id)
  factor(workload_short(id), levels = unique(workload_short(o$id)))
}
node_scale <- function(nodes) scale_colour_manual(values = setNames(NODE_COLOURS[seq_along(nodes)], nodes), name = NULL)

figure_entry <- function(code, name, description) tibble(figura = code, arquivo = name, descricao = description)

save_fig <- function(plot, name, width, height, dir) {
  save_figure(plot, name, width = width, height = min(height, 22), dir = dir)
  name
}

# F1: razão contra uma referência por estratégia, carga e nó, com o IC de 95% do modelo misto.
fig_ratios <- function(t1, sizes, plan, dir, labels = NULL) {
  sesoi <- plan$sesoi$time_ratio
  out <- list()
  for (app in sort(unique(t1$application))) {
    for (ref in plan$references$time) {
      d <- t1 %>% filter(application == app, referencia == ref, !is.na(razao))
      if (!nrow(d)) next
      ord <- d %>% group_by(precision) %>% summarise(m = mean(log(razao)), .groups = "drop") %>% arrange(m, precision)
      d <- d %>% mutate(precision = factor(precision, levels = rev(ord$precision)),
                        carga = workload_factor(workload_id, sizes$cells[match(workload_id, sizes$workload_id)]))
      nodes <- sort(unique(d$node))
      ns <- nlevels(droplevels(d$precision))
      ncol <- min(4, nlevels(d$carga))
      nrow_f <- ceiling(nlevels(d$carga) / ncol)
      p <- ggplot(d, aes(x = precision, y = razao, colour = node)) +
        geom_hline(yintercept = 1, linewidth = 0.3) +
        geom_hline(yintercept = c(1 - sesoi, 1 + sesoi), linetype = "dashed", linewidth = 0.25, colour = "grey50") +
        geom_errorbar(aes(ymin = ic95_inf, ymax = ic95_sup), width = 0, linewidth = 0.35, position = position_dodge(width = 0.6)) +
        geom_point(size = 0.8, position = position_dodge(width = 0.6)) +
        scale_x_discrete(labels = strategy_axis(labels, app)) +
        scale_y_log10(labels = num_br()) + node_scale(nodes) + coord_flip() +
        facet_wrap(~ carga, ncol = ncol) +
        labs(x = NULL, y = sprintf("Razão do tempo de kernels por simulação contra %s (IC de 95%%)", toupper(ref)))
      name <- sprintf("f1_razao_tempo_contra_%s_%s", ref, app)
      save_fig(p, name, FIG_W2, 0.8 + nrow_f * (0.35 + 0.1 * ns), dir)
      out[[length(out) + 1]] <- figure_entry("F1", name, sprintf("%s: razão contra %s por estratégia, carga e nó (IC 95%% do modelo)", app_label(app), ref))
    }
  }
  bind_rows(out)
}

# F2: distribuições completas (todas as tentativas válidas) num subconjunto de células: referências e as estratégias de
# maior CV (ou marcadas para investigação) na menor e na maior carga de cada aplicação.
fig_distributions <- function(all_valid, cv, investigation, sizes, plan, dir, n_extra = 4, labels = NULL) {
  out <- list()
  for (app in sort(unique(all_valid$application))) {
    a <- all_valid %>% filter(application == app)
    wl <- sizes %>% filter(application == app) %>% arrange(cells, workload_id)
    if (!nrow(wl)) next
    pick_w <- unique(c(wl$workload_id[1], wl$workload_id[nrow(wl)]))
    flagged <- investigation %>% filter(papel == "investigar", application == app, workload_id %in% pick_w) %>% pull(precision)
    by_cv <- cv %>% filter(application == app, workload_id %in% pick_w, !is.na(cv)) %>% arrange(desc(cv), precision) %>% pull(precision)
    extra <- head(unique(c(sort(unique(flagged)), by_cv)), n_extra)
    pick_s <- unique(c(intersect(plan$references$time, unique(a$precision)), extra))
    d <- a %>% filter(workload_id %in% pick_w, precision %in% pick_s) %>%
      group_by(node, precision, workload_id) %>%
      mutate(desvio_pct = 100 * (kernel_time_per_sim_s / median(kernel_time_per_sim_s) - 1)) %>% ungroup() %>%
      mutate(precision = factor(precision, levels = pick_s),
             carga = workload_factor(workload_id, sizes$cells[match(workload_id, sizes$workload_id)]),
             marca = ifelse(atipico %in% TRUE, "atípica", "normal"))
    if (!nrow(d)) next
    p <- ggplot(d, aes(x = precision, y = desvio_pct)) +
      geom_hline(yintercept = 0, linewidth = 0.25, colour = "grey50") +
      geom_boxplot(outlier.shape = NA, width = 0.55, linewidth = 0.3, colour = "grey40") +
      geom_point(aes(shape = marca, colour = marca), size = 0.9, position = position_jitter(width = 0.15, height = 0, seed = 1)) +
      scale_colour_manual(values = c("normal" = "grey20", "atípica" = "#D55E00")) +
      scale_shape_manual(values = c("normal" = 16, "atípica" = 17)) +
      facet_grid(node ~ carga, scales = "free_y") +
      labs(x = NULL, y = "Desvio em relação à mediana da célula (%)") +
      scale_x_discrete(labels = strategy_axis(labels, app)) +
      theme(axis.text.x = element_text(angle = 45, hjust = 1))
    name <- sprintf("f2_distribuicao_tempo_celulas_%s", app)
    save_fig(p, name, FIG_W2, 1.2 + 1.4 * n_distinct(d$node), dir)
    out[[length(out) + 1]] <- figure_entry("F2", name, sprintf("%s: distribuição do tempo em células escolhidas (referências e maior CV)", app_label(app)))
  }
  bind_rows(out)
}

# F3: fronteira de Pareto custo × erro por carga e nó; erro zero (a própria referência) desenhado no piso do eixo.
fig_pareto <- function(pareto, sizes, plan, dir) {
  out <- list()
  for (app in sort(unique(pareto$application))) {
    d <- pareto %>% filter(application == app, situacao_erro == "medido", is.finite(custo))
    if (!nrow(d)) next
    pos <- d$erro[d$erro > 0]
    floor_v <- if (length(pos)) 10^(floor(log10(min(pos))) - 1) else 1e-12
    d <- d %>% mutate(erro_plot = ifelse(erro > 0, erro, floor_v), erro_zero = erro <= 0,
                      carga = workload_factor(workload_id, sizes$cells[match(workload_id, sizes$workload_id)]),
                      aprovacao = ifelse(aprovada %in% TRUE, "aprovada", "reprovada"))
    lim <- plan$acceptance[[app]]$limit
    front <- d %>% filter(na_fronteira) %>% arrange(node, carga, custo)
    p <- ggplot(d, aes(x = custo, y = erro_plot)) +
      geom_hline(yintercept = lim, linetype = "dashed", linewidth = 0.25, colour = "grey40") +
      geom_step(data = front, aes(group = interaction(node, carga)), direction = "hv", linewidth = 0.3, colour = "#0072B2") +
      geom_point(aes(shape = aprovacao), colour = "grey55", size = 0.8) +
      geom_point(data = front, aes(shape = aprovacao), colour = "#0072B2", size = 1.1) +
      scale_shape_manual(values = c("aprovada" = 16, "reprovada" = 4)) +
      scale_x_log10(labels = num_br()) + scale_y_log10(labels = trans_format("log10", math_format(10^.x))) +
      facet_grid(node ~ carga) +
      labs(x = sprintf("Custo: razão do tempo contra %s", toupper(plan$references$time[1])),
           y = sprintf("%s (critério tracejado)", str_to_sentence(metric_label(plan$acceptance[[app]]$metric))))
    name <- sprintf("f3_fronteira_pareto_custo_erro_%s", app)
    save_fig(p, name, FIG_W2, 1 + 1.5 * n_distinct(d$node), dir)
    out[[length(out) + 1]] <- figure_entry("F3", name, sprintf("%s: fronteira de Pareto custo × erro por carga e nó", app_label(app)))
  }
  bind_rows(out)
}

# F4: evolução do erro L2 relativo ao longo dos passos (SR: mediana entre sementes e faixa mínimo–máximo).
fig_evolution <- function(evo, attrs, sizes, dir) {
  if (is.null(evo) || !nrow(evo)) return(tibble())
  out <- list()
  for (app in sort(unique(evo$application))) {
    # O campo principal de cada aplicação (o q do Fletcher fica na tabela de inclinações).
    d <- evo %>% filter(application == app, field == MAIN_FIELD[[app]], is.finite(relative_l2_error), relative_l2_error > 0,
                        step > 0) %>%
      group_by(precision, workload_id, step) %>%
      summarise(mediana = median(relative_l2_error), minimo = min(relative_l2_error), maximo = max(relative_l2_error),
                n = n(), .groups = "drop")
    if (!nrow(d)) next
    st <- attrs %>% filter(application == app) %>% select(precision, precision_storage, rounding)
    d <- d %>% left_join(st, by = "precision") %>%
      mutate(classe = storage_class(format_bits(precision_storage)),
             arredondamento = ifelse(rounding %in% "stochastic", "estocástico", "ao mais próximo"),
             carga = workload_factor(workload_id, sizes$cells[match(workload_id, sizes$workload_id)]))
    p <- ggplot(d, aes(x = step, y = mediana, group = precision, colour = classe)) +
      geom_ribbon(data = d %>% filter(n > 1), aes(ymin = minimo, ymax = maximo, fill = classe), colour = NA, alpha = 0.15) +
      geom_line(aes(linetype = arredondamento), linewidth = 0.3) +
      scale_colour_manual(values = STORAGE_FORMAT_COLOURS, drop = TRUE) +
      scale_fill_manual(values = STORAGE_FORMAT_COLOURS, drop = TRUE, guide = "none") +
      scale_x_log10(labels = num_br()) + scale_y_log10(labels = trans_format("log10", math_format(10^.x))) +
      facet_wrap(~ carga) +
      labs(x = "Passo", y = "Erro L2 relativo contra FP64")
    name <- sprintf("f4_evolucao_erro_l2_%s", app)
    save_fig(p, name, FIG_W2, 1 + 1.6 * ceiling(nlevels(droplevels(d$carga)) / 3), dir)
    out[[length(out) + 1]] <- figure_entry("F4", name, sprintf("%s: evolução do erro E(t_k) por estratégia", app_label(app)))
  }
  bind_rows(out)
}

# F5: interação — razão contra FP64 em função do tamanho da carga, por largura de armazenamento.
fig_interaction <- function(t1, attrs, sizes, plan, dir) {
  ref <- plan$references$time[1]
  d <- t1 %>% filter(referencia == ref, !is.na(razao)) %>%
    left_join(sizes %>% select(application, workload_id, cells), by = c("application", "workload_id")) %>%
    left_join(attrs %>% select(application, precision, precision_storage), by = c("application", "precision")) %>%
    mutate(classe = storage_class(format_bits(precision_storage)), aplicacao = app_label(application))
  if (!nrow(d)) return(tibble())
  p <- ggplot(d, aes(x = cells, y = razao, group = precision, colour = classe)) +
    geom_hline(yintercept = 1, linewidth = 0.3) +
    geom_line(linewidth = 0.3, alpha = 0.8) + geom_point(size = 0.6) +
    scale_colour_manual(values = STORAGE_FORMAT_COLOURS, drop = TRUE) +
    scale_x_log10(labels = trans_format("log10", math_format(10^.x))) + scale_y_log10(labels = num_br()) +
    facet_grid(node ~ aplicacao, scales = "free_x") +
    labs(x = "Células da malha", y = sprintf("Razão do tempo contra %s", toupper(ref)))
  name <- "f5_interacao_razao_tamanho_armazenamento"
  save_fig(p, name, FIG_W2, 1 + 1.7 * n_distinct(d$node), dir)
  figure_entry("F5", name, "razão contra FP64 em função do tamanho da carga, por largura de armazenamento")
}

# F6: concordância da ordem por custo entre dois nós (τ de Kendall no rótulo de cada painel).
fig_rank_agreement <- function(ranks, kendall, sizes, plan, dir) {
  if (!nrow(ranks)) return(tibble())
  out <- list()
  lim <- plan$investigation$triggers$rank_shift_between_nodes_above
  for (pr in split(ranks, list(ranks$no_a, ranks$no_b, ranks$application), drop = TRUE, sep = "\r")) {
    k <- kendall %>% filter(no_a == pr$no_a[1], no_b == pr$no_b[1], application == pr$application[1])
    lab <- setNames(sprintf("%s (τ = %s)", workload_short(k$workload_id), fmt_br(k$tau_b, 2)), k$workload_id)
    d <- pr %>% mutate(painel = factor(lab[workload_id], levels = lab[k$workload_id[order(sizes$cells[match(k$workload_id, sizes$workload_id)], k$workload_id)]]),
                       grande = ifelse(mudanca > lim, sprintf("mudança > %d posições", lim), "demais"))
    p <- ggplot(d, aes(x = ordem_a, y = ordem_b)) +
      geom_abline(slope = 1, intercept = 0, linewidth = 0.25, colour = "grey50") +
      geom_point(aes(colour = grande), size = 0.8) +
      scale_colour_manual(values = setNames(c("grey25", "#D55E00"), c("demais", sprintf("mudança > %d posições", lim)))) +
      facet_wrap(~ painel) + coord_equal() +
      labs(x = sprintf("Posição na ordem de custo em %s", pr$no_a[1]), y = sprintf("Posição em %s", pr$no_b[1]))
    name <- sprintf("f6_concordancia_ordem_%s_%s_%s", pr$no_a[1], pr$no_b[1], pr$application[1])
    save_fig(p, name, FIG_W2, 1 + 2.1 * ceiling(n_distinct(d$workload_id) / 3), dir)
    out[[length(out) + 1]] <- figure_entry("F6", name, sprintf("%s: ordem por custo em %s contra %s", app_label(pr$application[1]), pr$no_a[1], pr$no_b[1]))
  }
  bind_rows(out)
}

# F7: contrastes de uma dimensão (média geométrica das razões entre as cargas), por dimensão e nó. Com muitos pares
# (mais de max_pairs na aplicação), uma figura por dimensão, para os rótulos continuarem legíveis.
fig_dimension_contrasts <- function(dimc, plan, dir, max_pairs = 60, labels = NULL) {
  d <- dimc %>% filter(workload_id == "todas", !is.na(razao))
  if (!nrow(d)) return(tibble())
  sesoi <- plan$sesoi$time_ratio
  out <- list()
  draw <- function(a, name, description) {
    nodes <- sort(unique(a$node))
    p <- ggplot(a, aes(x = par, y = razao, colour = node)) +
      geom_hline(yintercept = 1, linewidth = 0.3) +
      geom_hline(yintercept = c(1 - sesoi, 1 + sesoi), linetype = "dashed", linewidth = 0.25, colour = "grey50") +
      geom_errorbar(aes(ymin = ic95_inf, ymax = ic95_sup), width = 0, linewidth = 0.35, position = position_dodge(width = 0.5)) +
      geom_point(size = 0.8, position = position_dodge(width = 0.5)) +
      scale_y_log10(labels = num_br()) + node_scale(nodes) + coord_flip() +
      facet_grid(rotulo ~ ., scales = "free_y", space = "free_y") +
      labs(x = NULL, y = "Razão do tempo (b contra a, média geométrica entre cargas; IC de 95%)") +
      theme(strip.text.y = element_text(angle = 0, hjust = 0))
    save_fig(p, name, FIG_W2, 0.9 + 0.16 * n_distinct(a$par) + 0.15 * n_distinct(a$rotulo), dir)
    figure_entry("F7", name, description)
  }
  for (app in sort(unique(d$application))) {
    label <- strategy_axis(labels, app)
    a <- d %>% filter(application == app) %>% mutate(par = sprintf("%s → %s", label(a), label(b)),
                                                    rotulo = dimension_label(dimensao))
    desc <- sprintf("%s: efeito de cada dimensão em pares que diferem só nela", app_label(app))
    if (n_distinct(a$par) <= max_pairs) {
      out[[length(out) + 1]] <- draw(a, sprintf("f7_contrastes_uma_dimensao_%s", app), desc)
    } else {
      for (dm in sort(unique(a$dimensao))) {
        out[[length(out) + 1]] <- draw(a %>% filter(dimensao == dm), sprintf("f7_contrastes_uma_dimensao_%s_%s", app, dm),
                                       sprintf("%s (%s)", desc, dimension_label(dm)))
      }
    }
  }
  bind_rows(out)
}

fig_pilot_width <- function(sizing, dir) {
  targets <- distinct(sizing, node, application, meta)
  p <- ggplot(sizing, aes(sessoes, meia_largura, colour = factor(blocos_por_sessao),
                          shape = factor(blocos_por_sessao), group = factor(blocos_por_sessao))) +
    geom_hline(data = targets, aes(yintercept = meta), linetype = 2, linewidth = 0.35, colour = "grey35") +
    geom_line(linewidth = 0.35) +
    geom_point(size = 1.25) +
    facet_grid(vars(node), vars(application), labeller = labeller(application = app_label)) +
    scale_x_continuous(breaks = scales::breaks_width(2)) +
    scale_y_continuous(labels = scales::label_percent(decimal.mark = ","), limits = c(0, NA)) +
    scale_colour_manual(values = c("#000000", "#0072B2", "#D55E00", "#009E73", "#CC79A7", "#8B6914")) +
    labs(x = "Alocações", y = "Meia-largura relativa projetada", colour = "Blocos por alocação",
         shape = "Blocos por alocação") +
    theme_article() + theme(panel.grid.major.x = element_blank(), legend.title = element_text())
  name <- "piloto-meia-largura"
  save_figure(p, name, FIG_W2, 1 + 1.8 * n_distinct(sizing$node), dir = dir)
  figure_entry("dimensionamento", name, "meia-largura projetada em função das alocações e dos blocos")
}

# Diagnóstico de resíduos do modelo misto: quantis normais, resíduo × ordem de execução, resíduo × temperatura inicial.
fig_residuals <- function(res, dir) {
  if (!nrow(res)) return(tibble())
  panels <- c("Quantil normal teórico", "Ordem de execução", "Temperatura inicial (°C)")
  d <- res %>% group_by(node, application) %>%
    mutate(q = qnorm(ppoints(n()))[rank(residuo, ties.method = "first")]) %>% ungroup()
  long <- bind_rows(
    d %>% transmute(node, application, painel = panels[1], x = q, residuo),
    d %>% transmute(node, application, painel = panels[2], x = run_order, residuo),
    d %>% transmute(node, application, painel = panels[3], x = start_temp_c, residuo)) %>%
    filter(is.finite(x)) %>%
    mutate(painel = factor(painel, levels = panels), grupo = paste(node, app_label(application), sep = " · "))
  p <- ggplot(long, aes(x = x, y = residuo)) +
    geom_hline(yintercept = 0, linewidth = 0.25, colour = "grey50") +
    geom_point(size = 0.35, alpha = 0.5) +
    geom_abline(data = tibble(painel = factor(panels[1], levels = panels)), aes(slope = 1, intercept = 0),
                linewidth = 0.3, colour = "#D55E00") +
    facet_grid(grupo ~ painel, scales = "free_x") +
    labs(x = NULL, y = "Resíduo normalizado")
  name <- "diagnostico_residuos_modelo_misto"
  save_fig(p, name, FIG_W2, 0.8 + 1.4 * n_distinct(long$grupo), dir)
  figure_entry("diagnóstico", name, "resíduos do modelo misto por nó e aplicação")
}
