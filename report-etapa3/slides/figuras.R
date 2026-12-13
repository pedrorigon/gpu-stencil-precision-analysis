# Figuras dos slides da Etapa 3: recortes das figuras do relatório, com as mesmas entradas e funções, que mostram só o ponto
# principal de cada resultado, com letra de projeção. O slides.tex lê daqui (figuras/), de ../figuras/ e de ../diagramas/.
# Os números citados nos slides vêm de ../tabelas/numeros.tex e de numeros.tex, gerado aqui com uma guarda para cada um.
# Uso, da raiz do repositório: nix develop .#report --command make -C report-etapa3 slides
Sys.setenv(REPORT_DIR = Sys.getenv("REPORT_DIR", "report-etapa3"))
for (f in c("comum.R", "analises.R", "figuras.R", "curvas.R", "campos.R", "outros.R", "evolucao.R", "tabelas.R")) source(file.path(Sys.getenv("REPORT_DIR"), "R", f))
SL <- file.path(Sys.getenv("REPORT_DIR"), "slides"); options(stencil.fig_dir = file.path(SL, "figuras"))
garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o slide deixou de valer: ", frase)
cache <- Sys.getenv("SLIDES_CACHE")   # só para desenvolvimento: reaproveita as análises já feitas
res <- if (nzchar(cache) && file.exists(cache)) readRDS(cache) else { confere_entradas(); roda_analises() }
rod <- carrega_rodadas(); ex <- execucoes_fp32(rod); confere_execucoes(res, ex); ord <- ordem_estrategias(res)
L <- 9.4   # largura útil do slide, em polegadas
n <- list()

# Rótulos de eixo log em potência de 10 (10⁻⁶, 10⁻⁵, ...), uma marca por década.
pot10 <- function(b) parse(text = ifelse(is.na(b), "''", paste0("10^", round(log10(b)))))
DECADAS <- 10^(-14:4)

# ---- Tempo por célula ao longo das cargas (recorte das Figuras 8 e 11) --------------------------------------------------------
# Todas as estratégias em cinza, para mostrar onde fica a maioria, e sete em destaque. Eixo log, como na Figura 11. Cada ponto
# em destaque é o boxplot das suas execuções, na escala do próprio eixo, sem ampliar: num eixo de duas décadas, a variação das
# execuções (de décimos de por cento a poucos por cento) quase não tem altura, e é isso que a figura mostra.
DESTAQUE <- tribble(~application, ~precision, ~rotulo,
  "fletcher", "fp64", "FP64", "fletcher", "dw32", "Double-word", "fletcher", "fp32", "FP32", "fletcher", "fp16nd", "FP16",
  "fletcher", "bf16", "BF16", "fletcher", "tc16", "TC FP16", "fletcher", "tctf32", "TC TF32",
  "hotspot3d", "fp64", "FP64", "hotspot3d", "dw32", "Double-word", "hotspot3d", "fp32", "FP32", "hotspot3d", "fp16c", "FP16",
  "hotspot3d", "tc16", "TC FP16", "hotspot3d", "tctf32", "TC TF32")
CORES_DESTAQUE <- c(FP64 = "#0072B2", "Double-word" = "#56B4E9", FP32 = "#D55E00", FP16 = "#009E73", BF16 = "#E69F00",
                    "TC FP16" = "#CC79A7", "TC TF32" = "#000000", "demais estratégias" = "grey80")
ZONAS_L2 <- c("FP32 cabe na L2" = "#E6F2EA", "só 16 bits cabem na L2" = "#C9E5D4")
VARIACAO_MAX <- 4   # em %: as execuções de cada ponto ficam a menos disso da mediana do ponto, como no slide da escolha
# As execuções de cada estratégia e carga, com o FP32 tirado dos mesmos blocos, e o desvio de cada uma contra a mediana do seu
# ponto (estratégia, carga e GPU), em %.
execucoes <- function(ex, rod) {
  fp32 <- ex %>% distinct(gpu, application, workload_id, bloco, placa, t_ref) %>% mutate(precision = "fp32", t = t_ref)
  bind_rows(ex %>% select(gpu, application, precision, workload_id, bloco, placa, t), fp32 %>% select(gpu, application, precision, workload_id, bloco, placa, t)) %>%
    group_by(gpu, application, precision, workload_id) %>% mutate(desvio = 100 * (t / median(t) - 1)) %>% ungroup() %>%
    inner_join(rod %>% distinct(application, workload_id, cells, steps), by = c("application", "workload_id")) %>% mutate(t_ms = t / (cells * steps) * 1e12)
}
tempo_slide <- function(d, runs, base = 12) {
  l2 <- attr(d, "l2")
  cond <- tribble(~application, ~gpu, "fletcher", GPU_E3, "fletcher", "GH200", "hotspot3d", GPU_E3)
  # a mesma faixa do eixo nas duas GPUs do Fletcher
  lims <- d %>% group_by(application) %>% summarise(a = log10(min(t_ms)) - 0.04, b = log10(max(t_ms)) + 0.04)
  painel <- function(j) {
    k <- cond[j, ]
    x <- d %>% filter(application == k$application, gpu == k$gpu) %>% ordem_cargas()
    n_ <- nlevels(x$carga); cargas <- x %>% distinct(carga, workload_id) %>% arrange(carga) %>% pull(workload_id)
    dest <- x %>% inner_join(DESTAQUE, by = c("application", "precision"))
    stopifnot(n_distinct(dest$precision) == sum(DESTAQUE$application == k$application))
    fundo <- x %>% anti_join(DESTAQUE, by = c("application", "precision")) %>% mutate(rotulo = "demais estratégias")
    lim <- c(lims$a[lims$application == k$application], lims$b[lims$application == k$application])
    z <- if (k$application == "hotspot3d") {
      c32 <- which(cargas %in% l2$workload_id[l2$precision == "fp32" & l2$na_l2])
      c16 <- which(cargas %in% l2$workload_id[l2$precision == "fp16c" & l2$na_l2] & !cargas %in% l2$workload_id[l2$precision == "fp32" & l2$na_l2])
      tibble(zona = factor(names(ZONAS_L2), levels = names(ZONAS_L2)), x0 = c(min(c32), min(c16)) - 0.5, x1 = c(max(c32), max(c16)) + 0.5)
    }
    zonas <- function(y0, y1, legenda) if (!is.null(z))
      list(geom_rect(data = z, aes(xmin = x0, xmax = x1, ymin = y0, ymax = y1, fill = zona), inherit.aes = FALSE, show.legend = if (legenda) NA else FALSE),
           scale_fill_manual(values = ZONAS_L2, name = NULL))
    rot_x <- if (k$application == "fletcher") sub("³", "", rotulo_carga(cargas)) else sub("512²×8", "8*", sub("^1024²×", "", rotulo_carga(cargas)))
    rot_x[if (k$application == "fletcher") c(2, 4, 6, 7) else c(5, 7)] <- ""
    # as execuções de cada ponto em destaque, contra a mediana do ponto, lado a lado em cada carga
    cx <- runs %>% filter(gpu == k$gpu, application == k$application) %>% inner_join(DESTAQUE, by = c("application", "precision")) %>%
      mutate(x = match(workload_id, cargas), rotulo = factor(rotulo, levels = names(CORES_DESTAQUE)))
    stopifnot(!anyNA(cx$x), all(count(cx, precision, workload_id)$n == if (k$gpu == "GH200") 16 else 10))
    garante(max(abs(cx$desvio)) < VARIACAO_MAX, "as execuções de cada ponto do slide de tempo ficam a menos de 4% da mediana do ponto")
    stopifnot(all(between(cx$t_ms, 10^lim[1], 10^lim[2])))
    cor <- scale_colour_manual(values = CORES_DESTAQUE, breaks = names(CORES_DESTAQUE), limits = names(CORES_DESTAQUE), drop = FALSE, name = NULL)
    # as linhas em destaque ligam as estimativas da Figura 11; em cada carga, por cima, o boxplot das execuções, em escala
    ggplot(x, aes(as.integer(carga), t_ms)) + zonas(10^lim[1], 10^lim[2], TRUE) +
      geom_line(data = fundo, aes(group = precision, colour = rotulo), linewidth = 0.3, show.legend = c(colour = TRUE, fill = FALSE)) +
      geom_line(data = dest, aes(group = rotulo, colour = rotulo), linewidth = 0.6, show.legend = c(colour = TRUE, fill = FALSE)) +
      geom_boxplot(data = cx, aes(x, t_ms, group = interaction(x, rotulo), colour = rotulo), inherit.aes = FALSE, width = 0.4,
                   position = "identity", linewidth = 0.35, fill = "white", outlier.size = 0.4, show.legend = FALSE) +
      cor + scale_x_continuous(breaks = seq_len(n_), labels = rot_x) + coord_cartesian(xlim = c(0.55, n_ + 0.45), expand = FALSE) +
      scale_y_log10(limits = 10^lim, breaks = c(2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000), labels = num_br(accuracy = 1)) +
      labs(x = if (k$application == "fletcher") "Lado do cubo (células)" else "Planos de 1024² (* 512²)", y = if (j == 1) "ms por bilhão de células (log)" else NULL,
           subtitle = paste0(APLICACOES[[k$application]], ", ", k$gpu)) +
      tema(base = base, panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(), axis.title.x = element_text(size = rel(0.9)),
           plot.subtitle = element_text(size = rel(1), hjust = 0, margin = margin(b = 2)))
  }
  (painel(1) | painel(2) | painel(3)) + plot_layout(guides = "collect") &
    guides(colour = guide_legend(nrow = 2, order = 1), fill = guide_legend(ncol = 1, order = 2)) &
    theme(legend.position = "bottom", legend.box = "horizontal", legend.key.width = unit(16, "pt"), legend.box.spacing = unit(2, "pt"))
}

# ---- Estado final de todas as estratégias, um slide por aplicação (recorte das Figuras 14 e 15: só o estado) ------------------
estados_slide <- function(amostras, app, ord, base = 8.5, colunas = 11) {
  nomes <- nomes_campo(app, ord)
  d <- campos_app(app, amostras %>% filter(precision %in% names(nomes)), fator = if (app == "fletcher") 1 else 2) %>% pinta(app)
  stopifnot(setequal(unique(d$precision), names(nomes)))
  # um pixel a cada dois, como no relatório
  x <- d %>% filter(x %% 2 == 1, y %% 2 == 1) %>% mutate(x = (x + 1) / 2, y = (y + 1) / 2, nome = factor(nomes[precision], levels = unname(nomes)))
  p <- ggplot(x, aes(x, y, fill = cor_estado)) + geom_raster() + scale_fill_identity() +
    facet_wrap(~ nome, ncol = colunas, labeller = label_wrap_gen(width = 12)) +
    scale_y_reverse(expand = c(0, 0)) + scale_x_continuous(expand = c(0, 0)) + coord_equal() + labs(x = NULL, y = NULL) +
    tema(base = base) + theme(axis.text = element_blank(), axis.ticks = element_blank(), panel.grid = element_blank(), panel.border = element_blank(),
                              panel.spacing.x = unit(4, "pt"), panel.spacing.y = unit(2, "pt"), plot.margin = margin(0, 0, 0, 0),
                              strip.text = element_text(size = rel(0.78), lineheight = 0.85, margin = margin(1, 0, 1, 0), vjust = 0), strip.clip = "off")
  # a barra de cores fica fora do alinhamento do patchwork, que senão estreitaria a grade à largura dela
  leg <- legendas_campo(d, app)[[1]] + theme(plot.subtitle = element_text(size = base + 0.5), axis.text.x = element_text(size = base - 0.5), plot.margin = margin(2, 200, 0, 200))
  list(p = (p / wrap_elements(full = leg)) + plot_layout(heights = c(1, 0.1)), n = length(nomes))
}

# ---- Evolução do erro de seis estratégias por aplicação (recorte da Figura 17) ---------------------------------------------------
# Das 21 estratégias com a evolução gravada, seis por aplicação cujas linhas não se sobrepõem: uma emulação do FP64, o FP32 e
# formatos menores; no HotSpot3D, o incremento em FP32 e o em FP16 com RN e com SR. A escolhida do HotSpot3D (FP32 + Inc + SR)
# não teve a evolução gravada: o protocolo gravou um exemplar por família, e o da família dela é o FP32 + Inc.
EVOLUCAO_SLIDE <- list(fletcher = c("dw32", "fp32", "fp16nd", "bf16", "i16q12", "emue4m3"),
                       hotspot3d = c("oz64", "fp32d", "fp16dsr", "fp32", "fp16d", "bf16"))
# Okabe–Ito, com as cores do slide de tempo onde a estratégia é a mesma (double-word, FP32, FP16 e BF16); a emulação de Ozaki
# leva a cor da outra emulação do FP64.
CORES_EVOLUCAO_SLIDE <- list(
  fletcher = c(dw32 = "#56B4E9", fp32 = "#D55E00", fp16nd = "#009E73", bf16 = "#E69F00", i16q12 = "#000000", emue4m3 = "#CC79A7"),
  hotspot3d = c(oz64 = "#56B4E9", fp32d = "#0072B2", fp16dsr = "#009E73", fp32 = "#D55E00", fp16d = "#CC79A7", bf16 = "#E69F00"))
evolucao_slide <- function(d, base = 12) {
  meta <- attr(d, "meta")
  # o erro relativo ao FP64: a mediana entre os pontos da malha, em cada instante; o erro absoluto e o ULP ficam na Figura 17
  painel <- function(a) {
    m <- meta %>% filter(application == a, precision %in% EVOLUCAO_SLIDE[[a]])
    stopifnot(nrow(m) == length(EVOLUCAO_SLIDE[[a]]), setequal(names(CORES_EVOLUCAO_SLIDE[[a]]), EVOLUCAO_SLIDE[[a]]))
    x <- d %>% filter(application == a) %>% inner_join(m %>% select(precision, nome), by = "precision")
    stopifnot(all(x$rel > 0))
    ult <- max(x$passo)
    lim <- log10(range(x$rel)) + c(-0.3, 0.3)
    fim <- x %>% filter(passo == ult) %>% mutate(yr = espalha_log(rel, lim, passo = 0.05))
    ggplot(x, aes(passo, rel, colour = precision)) +
      geom_line(linewidth = 0.9) + geom_point(size = 1.6) +
      geom_segment(data = fim, aes(x = ult * 1.01, xend = ult * 1.05, y = rel, yend = yr), linewidth = 0.3) +
      geom_text(data = fim, aes(x = ult * 1.06, y = yr, label = nome), hjust = 0, size = (base - 2) / ggplot2::.pt, family = FIG_FONT) +
      scale_colour_manual(values = CORES_EVOLUCAO_SLIDE[[a]], guide = "none") +
      scale_x_continuous(limits = c(0, ult * 1.72), breaks = pretty(c(0, ult), 4)[pretty(c(0, ult), 4) <= ult], labels = num_br(accuracy = 1), expand = expansion(add = c(ult * 0.02, 0))) +
      scale_y_log10(limits = 10^lim, breaks = 10^seq(-14, 0, 2), labels = pot10, expand = c(0, 0)) +
      labs(x = "Passo", y = if (a == "fletcher") "Erro relativo ao FP64 (log)" else NULL, subtitle = APLICACOES[[a]]) +
      tema(base = base, panel.grid.minor = element_blank(), plot.subtitle = element_text(size = rel(1.05), hjust = 0, margin = margin(b = 2)))
  }
  painel("fletcher") | painel("hotspot3d")
}

# ---- Bits e arredondamento (recorte da Figura 18), num padrão só ---------------------------------------------------------------
# Quatro painéis com o mesmo desenho: RN em pontos azuis, SR em caixas laranja (as sementes), a reta ajustada de log2 do erro
# contra os bits e, ao lado, n, a inclinação b com o IC de 95% e o R². O título diz o experimento, a aplicação e a posição; o
# eixo, a métrica e a unidade.
bits_slide <- function(base = 11) {
  cores <- c(RN = "#0072B2", SR = "#D55E00")
  anota <- function(d) mutate(d, txt = paste0(rounding, ", n = ", n, "\nb = ", menos(b), " [", menos(lo), "; ", menos(hi), "]\nR² ", r2_txt(r2)))
  # experimento de bits: as séries de estado da carga confirmatória, com a reta e o IC registrados
  qual <- c("Fletcher · estado · E8 · RN" = "Fletcher", "HotSpot3D · estado · E5 · SR" = "HotSpot3D")   # (as tabelas têm uma coluna "series")
  p1 <- le_edicao(X1, "boundaries/tables/h4_pontos.csv") %>% filter(series_label %in% names(qual), role == "confirmatória", included %in% c("TRUE", "True")) %>%
    transmute(app = qual[series_label], rounding = sub(".* · ", "", series_label), m = as.numeric(m), y = as.numeric(error))
  r1 <- le_edicao(X1, "boundaries/tables/h4_inclinacoes.csv") %>% filter(series_label %in% names(qual), role == "confirmatória") %>%
    transmute(app = qual[series_label], a0 = as.numeric(intercept), b0 = as.numeric(slope))
  a1 <- ajustes_bits() %>% filter(confirmatoria, series_label %in% names(qual)) %>%
    transmute(app = qual[series_label], rounding = sub(".* · ", "", series_label), b = inclinacao, lo, hi, r2, n) %>% anota() %>%
    inner_join(r1, by = "app") %>% inner_join(p1 %>% group_by(app) %>% summarise(m0 = min(m), m1 = max(m)), by = "app") %>%
    mutate(y0 = 2^(a0 + b0 * m0), y1 = 2^(a0 + b0 * m1))
  stopifnot(nrow(a1) == 2, all(abs(a1$b - a1$b0) < 1e-9))
  # arredondamento: a escrita do Fletcher e o incremento do HotSpot3D, com as mesmas retas da Figura 18
  x2 <- dados_x2()
  posicoes <- c("Fletcher, escrita\n(milionésimos)" = "Fletcher", "HotSpot3D, incremento\n(K)" = "HotSpot3D")
  # o Fletcher volta à unidade do solver: a Figura 18 o mostra em milionésimos
  esc <- function(app) ifelse(app == "Fletcher", 1e-6, 1)
  p2 <- x2$d %>% filter(painel %in% names(posicoes)) %>% transmute(app = posicoes[as.character(painel)], rounding, m, y = rms) %>% mutate(y = y * esc(app))
  a2 <- x2$aj %>% filter(painel %in% names(posicoes)) %>% transmute(app = posicoes[as.character(painel)], rounding, b, lo, hi, r2, n, m0, m1, y0, y1) %>%
    mutate(y0 = y0 * esc(app), y1 = y1 * esc(app)) %>% anota()
  stopifnot(nrow(a2) == 4)
  painel <- function(pt, aj, titulo, eixo) {
    rn <- pt %>% filter(rounding == "RN") %>% distinct(m, y); sr <- pt %>% filter(rounding == "SR")
    ggplot(pt, aes(m, y)) +
      (if (nrow(sr)) geom_boxplot(data = sr, aes(group = m), colour = cores[["SR"]], fill = "white", width = 0.7, linewidth = 0.45, outlier.size = 0.6, show.legend = FALSE)) +
      geom_segment(data = aj, aes(x = m0, xend = m1, y = y0, yend = y1, colour = rounding), linewidth = 0.7, show.legend = TRUE) +
      (if (nrow(rn)) geom_point(data = rn, colour = cores[["RN"]], size = 2.2)) +
      geom_label(data = aj %>% filter(rounding == "RN"), aes(x = Inf, y = Inf, label = txt), colour = cores[["RN"]], hjust = 1, vjust = 1, fill = NA, border.colour = NA,
                 label.padding = unit(3, "pt"), size = (base - 2) / ggplot2::.pt, lineheight = 0.95, family = FIG_FONT) +
      geom_label(data = aj %>% filter(rounding == "SR"), aes(x = -Inf, y = 0, label = txt), colour = cores[["SR"]], hjust = 0, vjust = 0, fill = NA, border.colour = NA,
                 label.padding = unit(3, "pt"), size = (base - 2) / ggplot2::.pt, lineheight = 0.95, family = FIG_FONT) +
      scale_y_log10(labels = pot10, breaks = DECADAS, expand = expansion(mult = c(0.38, 0.38))) +
      scale_x_continuous(breaks = function(l) seq(ceiling(l[1]), floor(l[2]), by = 1)) +
      scale_colour_manual(values = cores, limits = names(cores), name = NULL,
                          labels = c(RN = "round-to-nearest (RN): pontos", SR = "stochastic rounding (SR): caixas com as sementes")) +
      labs(x = "Bits de mantissa", y = eixo, subtitle = titulo) +
      tema(base = base, panel.grid.minor = element_blank(), plot.subtitle = element_text(size = rel(1), hjust = 0, margin = margin(b = 2)))
  }
  so <- function(d, a) d %>% filter(app == a)
  wrap_plots(painel(so(p1, "Fletcher"), so(a1, "Fletcher"), "Bits: Fletcher, estado", "Erro relativo (log)"),
             painel(so(p1, "HotSpot3D"), so(a1, "HotSpot3D"), "Bits: HotSpot3D, estado", "Erro (K, log)"),
             painel(so(p2, "Fletcher"), so(a2, "Fletcher"), "Arredondamento: Fletcher, escrita", "Erro RMS (log)"),
             painel(so(p2, "HotSpot3D"), so(a2, "HotSpot3D"), "Arredondamento: HotSpot3D, incremento", "Erro RMS (K, log)"), ncol = 2) +
    plot_layout(guides = "collect") & theme(legend.position = "bottom", legend.key.width = unit(18, "pt"), legend.box.spacing = unit(2, "pt"))
}

# ---- A escolha, só com as melhores estratégias (recorte da Figura 19) -------------------------------------------------------------
# As estratégias até a escolhida, em ordem de tempo na maior carga da RTX 4090, as que empatam com ela (até 1% mais lentas) e o
# FP64 de referência. A função do relatório confere que a escolhida é a mais rápida das aprovadas em todas as cargas.
melhores <- function(ex, ord) {
  escolhida <- c(fletcher = "fp32", hotspot3d = "fp32dsr")
  maior <- c(fletcher = "fl-tti-c536-a16-t0.5", hotspot3d = "hs3d-1024x1024x256-s5000")
  fp32 <- ex %>% distinct(gpu, application, workload_id, bloco, t_ref) %>% mutate(precision = "fp32", t = t_ref)
  t <- bind_rows(ex, fp32) %>% filter(gpu == GPU_E3, workload_id == maior[application]) %>% group_by(application, precision) %>% summarise(t = median(t), .groups = "drop") %>%
    group_by(application) %>% filter(t <= 1.01 * t[precision == escolhida[application[1]]] | precision == "fp64") %>% ungroup()
  # e algumas de Tensor Cores, para comparar
  tc <- tribble(~application, ~precision, "fletcher", "tc16", "fletcher", "tctf32", "fletcher", "tcbf16x3", "hotspot3d", "tc16", "hotspot3d", "tctf32")
  ord %>% semi_join(bind_rows(t %>% select(application, precision), tc), by = c("application", "precision"))
}

sem_aviso_log({
  dc <- dados_curvas(res, ex, rod); runs <- execucoes(ex, rod); save_figure(tempo_slide(dc, runs), "tempo", L, 4.5)
  amostras <- amostras_campo()
  for (app in names(APLICACOES)) { e <- estados_slide(amostras, app, ord, colunas = c(fletcher = 14, hotspot3d = 11)[[app]]); save_figure(e$p, paste0("estados_", app), 9.6, 4.45); n[[c(fletcher = "SlEstadosFl", hotspot3d = "SlEstadosHs")[[app]]]] <- e$n }
  ev <- dados_evolucao(); save_figure(evolucao_slide(ev), "evolucao", L, 4.4)
  save_figure(bits_slide(), "bits", L, 4.45)
  om <- melhores(ex, ord); n$SlEscolhaFl <- sum(om$application == "fletcher"); n$SlEscolhaHs <- sum(om$application == "hotspot3d")
  save_figure(escolha_figura(res, ex, erro_relativo_metodo(), om, lado_a_lado = TRUE, base = 8.5, larguras = c(1.1, 0.8, 0.95)), "escolha", L, 4.45)
  # Imagens da capa: o estado de referência das duas aplicações.
  for (app in names(APLICACOES)) {
    d <- campos_app(app, amostras %>% filter(precision == "fp64"), fator = 1) %>% pinta(app)
    g <- ggplot(d, aes(x, if (app == "fletcher") -y else y, fill = cor_estado)) + geom_raster() + scale_fill_identity() + coord_equal(expand = FALSE) + theme_void()
    save_figure(g, paste0("capa_", app), 2, 2)
  }
})

# ---- Números e frases dos slides ----------------------------------------------------------------------------------------------
n$SlNumEstrategias <- as.character(nrow(ord))
garante(nrow(ord) == 65 && all(table(rod$application[!duplicated(rod[c("application", "workload_id")])]) == 8), "65 estratégias e oito cargas por aplicação")
lentas <- res$razoes %>% filter(referencia == "fp32") %>% group_by(application) %>% summarise(f = mean(classificacao == "mais_lenta"))
garante(all(lentas$f > 0.6) && mean(razoes_gh200("fp32")$razao > 1.05) > 0.6, "nas duas GPUs, a maioria das estratégias é mais lenta que o FP32")
# Conclusões: tempos medianos na maior carga e razões contra o FP32 do experimento de tempo
tm <- function(g, a, p) { w <- c(fletcher = "fl-tti-c536-a16-t0.5", hotspot3d = "hs3d-1024x1024x256-s5000")[[a]]
  x <- bind_rows(ex, ex %>% distinct(gpu, application, workload_id, bloco, t_ref) %>% mutate(precision = "fp32", t = t_ref)) %>% filter(gpu == g, application == a, precision == p, workload_id == w)
  stopifnot(nrow(x) >= 10); median(x$t) }
n$SlVezesFlRtx <- format(round(tm(GPU_E3, "fletcher", "fp64") / tm(GPU_E3, "fletcher", "fp32")))
n$SlVezesFlGh <- format(round(tm("GH200", "fletcher", "fp64") / tm("GH200", "fletcher", "fp32")))
garante(n$SlVezesFlRtx == "10" && n$SlVezesFlGh == "2", "no Fletcher, o FP32 é 10 vezes mais rápido que o FP64 na RTX 4090 e 2 na GH200")
garante(between(tm(GPU_E3, "hotspot3d", "fp32dsr") / tm(GPU_E3, "hotspot3d", "fp64"), 0.4, 0.6), "no HotSpot3D, a escolhida leva metade do tempo do FP64")
garante(between(tm(GPU_E3, "fletcher", "fp16nd") / tm(GPU_E3, "fletcher", "fp32"), 0.8, 0.9), "no Fletcher, o FP16 ganha pouco do FP32 na maior carga")
garante(tm(GPU_E3, "fletcher", "tc16") > tm(GPU_E3, "fletcher", "fp16nd") && tm(GPU_E3, "hotspot3d", "tc16") > tm(GPU_E3, "hotspot3d", "fp16c"),
        "os Tensor Cores perdem para os CUDA Cores no mesmo formato")
emu <- res$razoes %>% filter(referencia == "fp32", grepl("^emu", precision))
garante(nrow(emu) > 0 && all(emu$razao > 1), "a emulação em software é mais lenta que o FP32 em todas as cargas")
# Roteiro, pergunta sobre o IC: a meia-largura do IC de 95% dos pontos em destaque do slide de tempo, em cada condição
ic <- dc %>% semi_join(DESTAQUE, by = c("application", "precision")) %>% filter(precision != "fp32") %>% mutate(m = pmax(hi_ms / t_ms - 1, 1 - lo_ms / t_ms)) %>%
  group_by(gpu, application) %>% summarise(m = max(m), .groups = "drop")
garante(identical(br_sig(100 * ic$m[ic$gpu == GPU_E3 & ic$application == "fletcher"], 2), "0,78") && identical(br_sig(100 * ic$m[ic$application == "hotspot3d"], 2), "3,3") &&
          identical(br_sig(100 * ic$m[ic$gpu == "GH200"], 2), "0,22"), "o IC de 95% dos pontos do slide de tempo: ±0,78% e ±3,3% na RTX 4090 e até ±0,22% na GH200")
# Roteiro dos slides de tempo e da escolha: as caixas das execuções (altura da caixa: o intervalo interquartil, em % da mediana).
maior_carga <- c(fletcher = "fl-tti-c536-a16-t0.5", hotspot3d = "hs3d-1024x1024x256-s5000")
menores_hs <- c("hs3d-512x512x8-s5000", "hs3d-1024x1024x4-s5000", "hs3d-1024x1024x8-s5000")
caixas_de <- function(r) r %>% group_by(gpu, application, precision, workload_id) %>%
  summarise(iqr = IQR(desvio), entre = 100 * (max(tapply(t, placa, median)) / min(tapply(t, placa, median)) - 1), .groups = "drop")
# Slide de tempo, em escala: quase todas as caixas viram um traço, porque as execuções de um ponto variam menos de 2%; a caixa
# só abre onde as duas RTX 4090 diferem mais, até 7%: no double-word do Fletcher e, no HotSpot3D, no TC FP16 e nas cargas menores.
c4 <- caixas_de(runs %>% semi_join(DESTAQUE, by = c("application", "precision")))
abre <- c4 %>% filter(iqr > 3)
garante(mean(c4$iqr <= 2) >= 0.85, "quase todas as caixas do slide de tempo viram um traço: as execuções de um ponto variam menos de 2%")
garante(nrow(abre) > 0 && all(abre$gpu == GPU_E3 & abre$entre >= 0.9 * abre$iqr) && max(c4$entre) < 7.5 &&
          all((abre$application == "fletcher" & abre$precision == "dw32") | (abre$application == "hotspot3d" & (abre$precision == "tc16" | abre$workload_id %in% menores_hs))),
        "a caixa só abre onde as duas RTX 4090 diferem mais, até 7%: no double-word do Fletcher e, no HotSpot3D, no TC FP16 e nas cargas menores")
# Slide da escolha, no eixo do tempo (log), em escala: quase todas as caixas viram um traço, porque as execuções variam menos de
# 2%; só os Tensor Cores FP16 do HotSpot3D abrem a caixa, porque ali as duas RTX 4090 diferem cerca de 5%.
c9 <- caixas_de(runs %>% filter(workload_id == maior_carga[application]) %>% semi_join(om, by = c("application", "precision")))
tc9 <- c9$application == "hotspot3d" & c9$precision %in% c("tc16", "tc16h")
garante(any(tc9) && all(c9$iqr[!tc9] < 2) && all(c9$iqr[tc9] > 3 & between(c9$entre[tc9], 4.5, 6)),
        "no slide da escolha, só os Tensor Cores FP16 do HotSpot3D abrem a caixa, com as duas placas a cerca de 5%; as outras variam menos de 2%")
# Roteiro do slide da evolução (as outras frases dele têm guarda em R/evolucao.R)
ult <- function(a, s) { x <- ev %>% filter(application == a, precision == s); x$rel[which.max(x$passo)] }
emu64 <- ev %>% filter(paste(application, precision) %in% c("fletcher dw32", "hotspot3d oz64"))
garante(nrow(emu64) == 20 && all(between(emu64$rel, 1e-15, 1e-13)) && all(map_lgl(names(APLICACOES), ~ between(ult(.x, "fp32"), 1e-5, 1e-4))),
        "as emulações do FP64 ficam perto de 10⁻¹⁴, e o FP32 termina perto de 10⁻⁵")
cresce <- ev %>% filter(application == "fletcher", precision %in% EVOLUCAO_SLIDE$fletcher) %>% group_by(precision) %>%
  summarise(ok = rel[which.max(passo)] > rel[which.min(passo)])
garante(nrow(cresce) == 6 && all(cresce$ok), "no Fletcher, o erro das seis estratégias do slide cresce")
q12 <- ev %>% filter(application == "fletcher", precision == "i16q12") %>% arrange(passo)
garante(between(first(q12$rel), 3e-3, 5e-3) && between(last(q12$rel), 0.4, 0.6) && between(last(q12$erro) / first(q12$erro), 2, 10),
        "no Fletcher, o Q12 vai de 0,4% a 50% do valor, com o erro absoluto crescendo só algumas vezes")
f16 <- ev %>% filter(application == "fletcher", precision == "fp16nd")
garante(f16$erro[f16$passo == 500] < f16$erro[f16$passo == 100], "no Fletcher, o erro absoluto do FP16 cai")
garante(between(max(ev$rel[ev$application == "hotspot3d" & ev$precision == "fp16d"]), 5e-3, 1e-2) && ult("hotspot3d", "fp16d") / ult("hotspot3d", "fp16dsr") > 100,
        "com o incremento em FP16, o RN chega a quase 1%, e o SR termina mais de cem vezes abaixo")
garante(ult("hotspot3d", "fp32d") < ult("hotspot3d", "fp32") / 10, "no HotSpot3D, o incremento reduz o erro do FP32")
writeLines(c("% Gerado por slides/figuras.R; não editar.", sprintf("\\newcommand{\\%s}{%s}", names(n), unlist(n))), file.path(SL, "numeros.tex"))
message("slides: figuras e números em ", SL)
