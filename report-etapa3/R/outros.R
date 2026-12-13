# Os experimentos que prepararam o E3 (X6, X1 e X2) e a comparação do erro de arredondamento com o erro de discretização
# do próprio método (V06b). Cada tabela é conferida contra o hash registrado no snapshot da sua edição antes de ser lida.

X6 <- file.path(ROOT, "experiments-results", "precision-tradeoff", "analyses",
                "b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816")
X1 <- file.path(ROOT, "experiments-results", "precision-boundaries", "analyses",
                "83c9ae2a39a225fc20e991b0dcd6659d0ba3193f2bbdc08db2cdae7e735e9b25")
X2 <- file.path(ROOT, "experiments-results", "precision-placement", "analyses",
                "91caf0902dae4013d816b1a8e713c64c14267c464803000d2ee2f2d5e10c770b")
DISCRETIZACAO <- file.path(ROOT, "validations", "results", "precision-e2-temporal-dt8", "two-term", "discretization.csv")
GPU_NO <- c(tupi2 = "RTX 4090", grace2 = "L40S")
CORES_GPU <- c("RTX 4090" = "#0072B2", "L40S" = "#CC79A7")

le_edicao <- function(edicao, rel) {
  snap <- jsonlite::fromJSON(file.path(edicao, "snapshot.json"), simplifyVector = FALSE)
  esperado <- snap$outputs[[rel]]
  if (is.null(esperado) || !identical(esperado, sha256_file(file.path(edicao, rel))))
    stop("tabela sem hash conferido no snapshot: ", file.path(edicao, rel))
  le_csv(file.path(edicao, rel))
}

# ---- X6: tempo e energia contra o FP32 nas duas GPUs do PCAD --------------------------------------------------------------
X6_NOMES <- tibble::tribble(
  ~application, ~precision, ~nome,
  "fletcher", "bf16", "BF16 em diferenças",
  "fletcher", "fp8e4m3s", "E4M3 no estado",
  "fletcher", "fp64", "FP64",
  "hotspot3d", "fp16", "FP16 no estado",
  "hotspot3d", "bf16", "BF16 no estado",
  "hotspot3d", "fp8e4m3s", "E4M3 no estado",
  "hotspot3d", "fp64", "FP64")

dados_x6 <- function() {
  t <- le_edicao(X6, "factorial/tables/t1_razoes_tempo.csv") %>% filter(referencia == "fp32") %>%
    transmute(node, application, workload_id, precision, Tempo = as.numeric(razao))
  e <- le_edicao(X6, "factorial/tables/energia_descritiva.csv") %>%
    mutate(energia = as.numeric(energia_mg_mj), potencia = as.numeric(potencia_media_w))
  ref <- e %>% filter(precision == "fp32") %>% select(node, application, workload_id, e32 = energia, p32 = potencia)
  e <- e %>% filter(precision != "fp32") %>% inner_join(ref, by = c("node", "application", "workload_id")) %>%
    transmute(node, application, workload_id, precision, Energia = energia / e32, potencia, p32)
  t %>% inner_join(e, by = c("node", "application", "workload_id", "precision")) %>%
    inner_join(X6_NOMES, by = c("application", "precision")) %>%
    mutate(gpu = factor(GPU_NO[node], levels = names(CORES_GPU)), carga = rotulo_carga(workload_id),
           app = factor(APLICACOES[application], levels = APLICACOES))
}

# Valores medidos em cada execução: tempo e energia por simulação, com o FP32 entre as linhas para servir de referência.
execucoes_x6 <- function() {
  inelegiveis <- le_edicao(X6, "factorial/tables/energia_descritiva.csv") %>% filter(elegiveis != n_execucoes)
  stopifnot(nrow(inelegiveis) == 0)
  d <- le_edicao(X6, "native/runs_all.csv") %>% transmute(node, application, precision, workload_id, t = as.numeric(kernel_time_per_sim_s),
    e = as.numeric(energy_region_mj) / as.numeric(repetitions) / 1e3)
  stopifnot(all(count(d, node, application, precision, workload_id)$n == 14))
  # a média geométrica por célula tem de bater com a tabela registrada
  m <- d %>% group_by(node, application, precision, workload_id) %>% summarise(g = exp(mean(log(e))), .groups = "drop") %>%
    inner_join(le_edicao(X6, "factorial/tables/energia_descritiva.csv") %>% transmute(node, application, precision, workload_id, r = as.numeric(energia_mg_mj) / 1e3),
               by = c("node", "application", "precision", "workload_id"))
  if (nrow(m) != 36 || max(abs(m$g / m$r - 1)) > 1e-6) stop("energia por execução não bate com a tabela registrada")
  d %>% left_join(bind_rows(X6_NOMES, tibble(application = c("fletcher", "hotspot3d"), precision = "fp32", nome = "FP32")), by = c("application", "precision")) %>%
    mutate(gpu = factor(GPU_NO[node], levels = names(CORES_GPU)), carga = paste(APLICACOES[application], rotulo_carga(workload_id), sep = "\n"))
}
figura_x6 <- function() {
  ordem <- c("FP64", "FP32", "E4M3 no estado", "BF16 no estado", "BF16 em diferenças", "FP16 no estado")
  l <- execucoes_x6() %>% mutate(carga = factor(carga, levels = c("Fletcher\n184³", "Fletcher\n376³", "HotSpot3D\n512²×8", "HotSpot3D\n1024²×8")), nome = factor(nome, levels = rev(ordem)))
  painel <- function(v, rot, faixa) ggplot(l, aes(.data[[v]], nome, colour = gpu, fill = gpu)) +
    geom_vline(data = l %>% filter(precision == "fp32") %>% group_by(carga, gpu) %>% summarise(m = median(.data[[v]]), .groups = "drop"),
               aes(xintercept = m, colour = gpu), linetype = "22", linewidth = 0.3, show.legend = FALSE) +
    geom_boxplot(aes(group = interaction(nome, gpu)), width = 0.62, linewidth = 0.4, position = "identity", outlier.size = 0.3, key_glyph = "rect") +
    facet_grid(carga ~ ., scales = "free_y", space = "free_y") + scale_x_log10(labels = num_br(accuracy = 0.01, drop0trailing = TRUE), breaks = 10^(-2:5)) +
    scale_colour_manual(values = CORES_GPU, name = NULL) + scale_fill_manual(values = CORES_GPU, name = NULL) + labs(x = rot, y = NULL) +
    tema(base = 8, panel.grid.major.y = element_blank(), strip.text.y = if (faixa) element_text(angle = 270, size = rel(0.82)) else element_blank(),
         axis.text.y = if (faixa) element_blank() else element_text(size = rel(0.9)), panel.spacing = unit(3, "pt"), legend.key.size = unit(7, "pt"))
  (painel("t", "Tempo por simulação (s, log)", FALSE) | painel("e", "Energia por simulação (J, log)", TRUE)) + plot_layout(guides = "collect") & theme(legend.position = "top", legend.box.spacing = unit(1, "pt"))
}

r2_txt <- function(r) ifelse(r > 0.999, "> 0,999", paste("=", br(r, 3)))
menos <- function(x, d = 2) sub("^-", "−", br(x, d))
numero_plano <- function(b) vapply(b, function(v) if (is.na(v)) NA_character_ else formatC(signif(v, 1), format = "fg", digits = 1, decimal.mark = ",", big.mark = "."), "")
# Regressão de log2 do erro contra os bits, por série e carga: inclinação, IC de 95%, R² e número de pontos. As inclinações têm
# de bater com as registradas na edição.
ajustes_bits <- function() {
  a <- le_edicao(X1, "boundaries/tables/h4_pontos.csv") %>% filter(included %in% c("TRUE", "True")) %>% mutate(m = as.numeric(m), y = as.numeric(log2_error)) %>%
    group_by(series_label, role) %>% group_modify(~ { f <- lm(y ~ m, data = .x); ci <- suppressMessages(confint(f))
      tibble(n = nrow(.x), inclinacao = unname(coef(f)[2]), lo = ci[2, 1], hi = ci[2, 2], r2 = summary(f)$r.squared) }) %>% ungroup() %>% mutate(confirmatoria = role == "confirmatória")
  reg <- le_edicao(X1, "boundaries/tables/h4_inclinacoes.csv") %>% transmute(series_label, role, b = as.numeric(slope))
  chk <- a %>% inner_join(reg, by = c("series_label", "role")); stopifnot(nrow(chk) == 8, max(abs(chk$inclinacao - chk$b)) < 1e-6)
  a
}

# ---- X1: erro contra os bits de mantissa ---------------------------------------------------------------------------------
figura_x1 <- function() {
  p <- le_edicao(X1, "boundaries/tables/h4_pontos.csv") %>%
    mutate(m = as.numeric(m), erro = as.numeric(error), incluido = included %in% c("TRUE", "True"),
           papel = ifelse(role == "confirmatória", "carga maior (confirmatória)", "carga menor (descritiva)"))
  s <- le_edicao(X1, "boundaries/tables/h4_inclinacoes.csv") %>%
    mutate(across(c(slope, intercept), as.numeric), papel = ifelse(role == "confirmatória", "carga maior (confirmatória)", "carga menor (descritiva)"))
  serie <- function(x) vapply(strsplit(x, " · ", fixed = TRUE), function(v)
    sprintf("%s (%s)\n%s, %s", v[1], if (v[1] == "HotSpot3D") "K" else "erro relativo", v[2], v[4]), "")
  p <- p %>% mutate(series_label = serie(series_label))
  s <- s %>% mutate(series_label = serie(series_label))
  faixas <- p %>% group_by(series_label, papel) %>% summarise(m0 = min(m), m1 = max(m), .groups = "drop")
  retas <- s %>% inner_join(faixas, by = c("series_label", "papel")) %>% group_by(series_label, papel) %>%
    reframe(m = seq(m0, m1, length.out = 20), erro = 2^(intercept + slope * m))
  cores <- c("carga menor (descritiva)" = "grey55", "carga maior (confirmatória)" = "#0072B2")
  aj <- ajustes_bits() %>% filter(confirmatoria) %>% mutate(series_label = serie(series_label),
    txt = paste0("b = ", menos(inclinacao), " [", menos(lo), "; ", menos(hi), "]\nR² ", r2_txt(r2), ", n = ", n))
  ggplot(p %>% filter(incluido), aes(m, erro, colour = papel)) +
    geom_line(data = retas, linewidth = 0.5) +
    geom_point(size = 1.2, alpha = 0.8) +
    geom_label(data = aj, aes(x = Inf, y = Inf, label = txt), inherit.aes = FALSE, hjust = 1, vjust = 1, fill = NA, border.colour = NA, label.padding = unit(2, "pt"),
               size = 5.2 / ggplot2::.pt, lineheight = 0.95, family = FIG_FONT, colour = "#0072B2") +
    facet_wrap(~ series_label, nrow = 1, scales = "free") +
    scale_y_log10(breaks = 10^(-8:5), labels = numero_plano, expand = expansion(mult = c(0.05, 0.22))) +
    scale_x_continuous(breaks = function(l) seq(ceiling(l[1]), floor(l[2]), by = 2)) +
    scale_colour_manual(values = cores, name = NULL) +
    labs(x = "Bits de mantissa", y = "Erro final (log)") +
    tema(base = 7.8, strip.text = element_text(size = rel(0.88)), legend.position = "top", legend.box.spacing = unit(1, "pt"))
}

# ---- X2: arredondamento estocástico contra o mais próximo ----------------------------------------------------------------
# RN contra SR: as medidas, a regressão de log2 do erro contra os bits por posição e arredondamento e as guardas do texto.
dados_x2 <- function() {
  m <- le_edicao(X2, "placement/tables/medidas.csv") %>% mutate(across(c(m, rms), as.numeric)) %>% filter(field %in% c("p", "temperature"))
  nomes <- c("Fletcher · escrita (leapfrog original)" = "Fletcher, escrita\n(milionésimos)", "Fletcher · incremento u (C1)" = "Fletcher, incremento\n(milionésimos)",
             "HotSpot3D · escrita da temperatura" = "HotSpot3D, escrita\n(K)", "HotSpot3D · incremento δ" = "HotSpot3D, incremento\n(K)")
  d <- m %>% filter(position_label %in% names(nomes), rms > 0) %>% mutate(painel = factor(nomes[position_label], levels = nomes))
  stopifnot(n_distinct(d$painel) == 4, all(count(d %>% filter(rounding == "SR"), painel, m)$n == 10))
  d <- d %>% mutate(rms = ifelse(application == "fletcher", 1e6 * rms, rms)) %>% filter(m < 23)   # sem o controle em FP32
  # A mesma regressão do experimento de bits, log2 do erro contra os bits, por painel e arredondamento: a reta é a ajustada,
  # com a inclinação, o seu IC de 95% e o R² ao lado. O RN tem um ponto por formato; o SR, um por semente.
  aj <- d %>% group_by(painel, rounding) %>% group_modify(~ {
    f <- lm(log2(rms) ~ m, data = .x); ci <- suppressMessages(confint(f)); m0 <- min(.x$m); m1 <- max(.x$m)
    tibble(b = unname(coef(f)[2]), lo = ci[2, 1], hi = ci[2, 2], r2 = summary(f)$r.squared, n = nrow(.x),
           m0 = m0, m1 = m1, y0 = 2^unname(predict(f, tibble(m = m0))), y1 = 2^unname(predict(f, tibble(m = m1))))
  }) %>% ungroup() %>%
    mutate(txt = paste0(rounding, ", n = ", n, "\nb = ", menos(b), " [", menos(lo), "; ", menos(hi), "]\nR² ", r2_txt(r2)))
  stopifnot(all(aj$n[aj$rounding == "RN"] == 4), all(aj$n[aj$rounding == "SR"] == 40))
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  sr <- aj %>% filter(rounding == "SR"); rnh <- aj %>% filter(rounding == "RN", grepl("HotSpot3D", painel))
  garante(c(between(sr$b, -1.05, -0.95), sr$r2 > 0.99), "com SR, as quatro séries seguem a regra de um bit por metade do erro")
  garante(c(nrow(rnh) == 2, rnh$r2 < 0.95), "com RN, as séries do HotSpot3D se afastam da reta")
  list(d = d, aj = aj)
}
figura_x2 <- function() {
  x <- dados_x2(); d <- x$d; aj <- x$aj
  rn <- d %>% filter(rounding == "RN") %>% distinct(painel, m, rms)
  ggplot(d, aes(m, rms)) +
    geom_segment(data = aj, aes(x = m0, xend = m1, y = y0, yend = y1, colour = rounding), linewidth = 0.45) +
    geom_boxplot(data = d %>% filter(rounding == "SR"), aes(group = m, colour = "SR"), fill = "white", width = 0.9, linewidth = 0.35, outlier.size = 0.4, show.legend = FALSE) +
    geom_point(data = rn, aes(colour = "RN"), size = 1.3) +
    geom_label(data = aj %>% filter(rounding == "RN"), aes(x = Inf, y = Inf, label = txt, colour = rounding), hjust = 1, vjust = 1, fill = NA, border.colour = NA,
               label.padding = unit(2, "pt"), size = 5.2 / ggplot2::.pt, lineheight = 0.95, family = FIG_FONT, show.legend = FALSE) +
    geom_label(data = aj %>% filter(rounding == "SR"), aes(x = -Inf, y = 0, label = txt, colour = rounding), hjust = 0, vjust = 0, fill = NA, border.colour = NA,
               label.padding = unit(2, "pt"), size = 5.2 / ggplot2::.pt, lineheight = 0.95, family = FIG_FONT, show.legend = FALSE) +
    facet_wrap(~ painel, nrow = 1, scales = "free") +
    scale_y_log10(labels = numero_plano, breaks = 10^(-8:5), expand = expansion(mult = c(0.42, 0.42))) + scale_x_continuous(breaks = function(l) seq(ceiling(l[1] / 2) * 2, floor(l[2]), by = if (diff(l) > 8) 3 else 2)) +
    scale_colour_manual(values = c(RN = "#0072B2", SR = "#D55E00"), name = NULL, labels = c(RN = "round-to-nearest (RN)", SR = "stochastic rounding (SR), dez sementes")) +
    labs(x = "Bits de mantissa", y = "Erro RMS final (log)") + tema(base = 7.8, strip.text = element_text(size = rel(0.8)), legend.position = "top", legend.box.spacing = unit(1, "pt"))
}

# ---- Erro de arredondamento contra o erro do passo de tempo (Fletcher 184³) ----------------------------------------------
dados_discretizacao <- function() {
  disc <- le_csv(DISCRETIZACAO) %>% filter(application == "fletcher", field == "p") %>% pull(time_rmse) %>% as.numeric()
  fid <- map_dfr(FIDELIDADE, function(d) le_csv(file.path(d, "fidelity", "summary.csv"))) %>%
    filter(application == "fletcher", load == "c184", exit_code == "0", p_rmse != "") %>%
    group_by(precision = strategy) %>% summarise(rmse = median(as.numeric(p_rmse)), .groups = "drop") %>%
    mutate(application = "fletcher") %>% semi_join(CATALOGO, by = c("application", "precision"))
  list(disc = disc, fid = fid)
}

# ---- Números e guardas do texto sobre esses experimentos -----------------------------------------------------------------
numeros_outros <- function(x6, dd) {
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  rel <- function(s) dd$fid$rmse[dd$fid$precision %in% s] / dd$disc
  garante(rel(c("fp32", "fp32diff", "fp32nd")) < 1e-3, "FP32 milhares de vezes abaixo do erro de discretização")
  garante(between(rel(c("fp16nd", "fp16ndsr", "fp16t32", "fp16ndk", "tc16", "tc16h", "tcs16", "bfp16tc16")), 0.05, 0.15),
          "formatos FP16 em cerca de um décimo do erro de discretização")
  garante(between(rel(c("bf16", "bf16nd", "tcbf16", "tcsbf16")), 0.3, 1), "BF16 da mesma ordem do erro de discretização")
  # X6
  fl <- x6 %>% filter(application == "fletcher", precision != "fp64")
  garante(abs(fl$Energia / fl$Tempo - 1) < 0.02, "no Fletcher, a energia acompanha o tempo")
  f64 <- x6 %>% filter(precision == "fp64")
  garante(f64$Energia < f64$Tempo, "o FP64 perde menos em energia que em tempo")
  h <- x6 %>% filter(application == "hotspot3d", node == "tupi2", workload_id == "hs3d-1024x1024x8-s5000", precision != "fp64")
  garante(h$Energia > h$Tempo, "16 bits na RTX 4090 economizam menos energia que tempo na 1024²")
  garante(between(x6$Tempo[x6$application == "fletcher" & x6$precision == "bf16"], 0.7, 0.78), "BF16 em cerca de três quartos do FP32")
  garante(between(x6$Tempo[x6$application == "fletcher" & x6$precision == "fp8e4m3s"], 0.8, 0.97), "E4M3 no estado um pouco abaixo do FP32")
  garante(sign(x6$Tempo - 1) == sign(x6$Energia - 1), "o que é mais rápido que o FP32 também gasta menos energia que ele")
  h16 <- x6 %>% filter(application == "hotspot3d", workload_id == "hs3d-1024x1024x8-s5000", precision != "fp64")
  garante(all(between(h16$Tempo[h16$node == "tupi2"], 0.18, 0.24)) && all(between(h16$Tempo[h16$node == "grace2"], 0.5, 0.6)),
          "16 bits em um quinto do FP32 na RTX 4090 e pouco mais da metade na L40S")
  t2 <- le_edicao(X6, "factorial/tables/t2_aprovacao.csv") %>% mutate(aprovada = aprovada == "TRUE")
  garante(setequal(unique(t2$precision[t2$aprovada & t2$application == "fletcher"]), c("fp32", "fp64")) &&
            setequal(unique(t2$precision[t2$aprovada & t2$application == "hotspot3d"]), "fp64"), "aprovadas no X6")
  # X1
  s <- le_edicao(X1, "boundaries/tables/h4_inclinacoes.csv") %>% mutate(slope = as.numeric(slope))
  conf <- s %>% filter(role == "confirmatória")
  garante(sum(conf$verdict == "confirma") == 3 && sum(conf$verdict != "confirma") == 1, "três séries confirmam e uma é inconclusiva no X1")
  garante(between(conf$slope[conf$verdict == "confirma"], -1.05, -0.95), "o erro cai à metade por bit no X1")
  aj <- ajustes_bits() %>% filter(confirmatoria); rnh <- aj %>% filter(lo < 0, hi > 0)
  garante(nrow(rnh) == 1 && grepl("HotSpot3D", rnh$series_label) && grepl("RN", rnh$series_label) && between(rnh$r2, 0.45, 0.6), "no incremento do HotSpot3D com RN, o IC da inclinação inclui o zero e a reta explica metade da variação")
  garante(all(aj$r2[aj$hi < 0] > 0.99), "nas outras três séries, R² acima de 0,99")
  h3 <- le_edicao(X1, "boundaries/tables/h3_resumo.csv")
  garante(all(h3$verdict[h3$role == "confirmatória"] == "confirma"), "estado e coeficientes somam em quadratura no X1")
  # X2
  h2 <- le_edicao(X2, "placement/tables/h2_celulas.csv") %>% mutate(across(c(log2_ratio, ratio_low, ratio_high), as.numeric))
  garante(all(h2$verdict == "confirma") && all(h2$ratio_low >= 0.25 & h2$ratio_high <= 0.75) && !any(h2$sr_improves == "TRUE"),
          "SR soma ruído de cerca de √2 no Fletcher e nunca melhora")
  h1 <- le_edicao(X2, "placement/tables/h1_celulas.csv") %>% mutate(across(c(bias_fraction_rn, bias_sr, rms_rn), as.numeric))
  garante(all(abs(h1$bias_sr / h1$rms_rn) < 0.1) && median(abs(h1$bias_fraction_rn)) > 0.9, "RN enviesado e SR sem viés no HotSpot3D")
  md <- le_edicao(X2, "placement/tables/medidas.csv") %>% filter(application == "hotspot3d") %>% mutate(rms = as.numeric(rms)) %>%
    group_by(position_label, e, m, rounding) %>% summarise(rms = median(rms), .groups = "drop") %>% pivot_wider(names_from = rounding, values_from = rms) %>% filter(!is.na(SR), !is.na(RN))
  garante(c(nrow(md) == 8, md$RN / md$SR > 9.5), "no HotSpot3D, o SR erra de dez a centenas de vezes menos que o RN com os mesmos bits")
  l40 <- execucoes_x6() %>% filter(application == "hotspot3d", precision == "fp32", workload_id == "hs3d-1024x1024x8-s5000") %>% group_by(gpu) %>% summarise(t = median(t))
  garante(l40$t[l40$gpu == "L40S"] < l40$t[l40$gpu == "RTX 4090"] / 2, "na malha de 1024², o FP32 da L40S leva menos da metade do tempo")
  list(OtDiscFPtrinta = tex_sig(max(rel(c("fp32", "fp32diff", "fp32nd"))), 1))
}

roda_outros <- function(res) sem_aviso_log({
  ord <- ordem_estrategias(res)
  x6 <- dados_x6()
  dd <- dados_discretizacao()
  save_figure(figura_x6(), "energia", LARGURA, 3.3)
  save_figure(figura_x1(), "bits", LARGURA, 2.1)
  save_figure(figura_x2(), "arredondamento", LARGURA, 2.1)
  numeros_outros(x6, dd)
})
