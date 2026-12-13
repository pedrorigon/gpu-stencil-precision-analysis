# Curvas de tempo por grupo de estratégias, com o FP32 tracejado em todos os painéis. O tempo é o medido, dividido pelo
# trabalho da carga, para que cargas de tamanhos diferentes caibam no mesmo eixo. O eixo é log: a distância até o
# tracejado é a razão contra o FP32, e uma estratégia lenta não achata as outras do painel. Os grupos seguem a classe do
# estado e a unidade do catálogo, com quatro a sete curvas por painel; no HotSpot3D, os Tensor Cores e as expansões ficam
# num painel só, da altura de duas linhas.
GRUPOS <- tribble(
  ~grupo, ~application, ~precision, ~rotulo,
  "Estado em 32 bits", "fletcher", "fp32diff", "em diferenças", "Estado em 32 bits", "fletcher", "fp32nd", "adimensional",
  "Estado em 32 bits", "fletcher", "fp16t32", "Tend. FP16", "Estado em 32 bits", "fletcher", "bf16t32", "Tend. BF16",
  "Estado em 32 bits", "fletcher", "fp16ndk", "FP16 + Kahan", "Estado em 32 bits", "fletcher", "i32q24", "Q24",
  "Estado em 32 bits", "hotspot3d", "fp32d", "Inc", "Estado em 32 bits", "hotspot3d", "fp32dc", "Inc centrado",
  "Estado em 32 bits", "hotspot3d", "fp32dsr", "Inc + SR", "Estado em 32 bits", "hotspot3d", "fp16t32", "Tend. FP16",
  "Estado em 32 bits", "hotspot3d", "bf16t32", "Tend. BF16", "Estado em 32 bits", "hotspot3d", "fp16res", "FP16 + resíduo",
  "Estado em 32 bits", "hotspot3d", "i32q24", "Q24",
  "Estado em 16 bits", "fletcher", "bf16", "BF16 em dif.", "Estado em 16 bits", "fletcher", "fp16nd", "FP16 adim.",
  "Estado em 16 bits", "fletcher", "bf16nd", "BF16 adim.", "Estado em 16 bits", "fletcher", "fp16ndsr", "FP16 + SR",
  "Estado em 16 bits", "hotspot3d", "fp16c", "FP16 + comp.", "Estado em 16 bits", "hotspot3d", "fp16wsr", "FP16 + SR",
  "Estado em 16 bits", "hotspot3d", "bf16wsr", "BF16 + SR", "Estado em 16 bits", "hotspot3d", "i16q12", "Q12",
  "Estado em 16 bits", "hotspot3d", "i16q12sr", "Q12 + SR",
  "Tensor Cores", "fletcher", "tc16", "FP16", "Tensor Cores", "fletcher", "tc16h", "acum. FP16", "Tensor Cores", "fletcher", "tcbf16", "BF16",
  "Tensor Cores", "fletcher", "bfp16tc16", "FP16 + escala", "Tensor Cores", "fletcher", "tctf32", "TF32", "Tensor Cores", "fletcher", "tc32control", "FP32 (CUDA)",
  "Tensor Cores", "hotspot3d", "tc16", "FP16", "Tensor Cores", "hotspot3d", "tc16h", "acum. FP16", "Tensor Cores", "hotspot3d", "tctf32", "TF32",
  "Tensor Cores", "hotspot3d", "tcbf16x9", "BF16×9", "Tensor Cores", "hotspot3d", "tctf32x3", "3×TF32",
  "Expansões e controles", "fletcher", "tcbf16x3", "BF16×3", "Expansões e controles", "fletcher", "tcbf16x6", "BF16×6", "Expansões e controles", "fletcher", "tcbf16x9", "BF16×9",
  "Expansões e controles", "fletcher", "tctf32x3", "3×TF32", "Expansões e controles", "fletcher", "tcs16", "FP16 (CUDA)", "Expansões e controles", "fletcher", "tcsbf16", "BF16 (CUDA)",
  "Emulação em software", "fletcher", "emue6m9", "E6M9", "Emulação em software", "fletcher", "emue8m10", "E8M10", "Emulação em software", "fletcher", "emue8m13", "E8M13",
  "Emulação em software", "fletcher", "emue8m16", "E8M16", "Emulação em software", "fletcher", "emue8m19", "E8M19", "Emulação em software", "fletcher", "emup16", "Posit(16,1)",
  "Emulação em software", "hotspot3d", "emue8m10", "E8M10", "Emulação em software", "hotspot3d", "emue8m13", "E8M13", "Emulação em software", "hotspot3d", "emue8m16", "E8M16",
  "Emulação em software", "hotspot3d", "emue8m19", "E8M19", "Emulação em software", "hotspot3d", "emufp16sr", "FP16 + SR", "Emulação em software", "hotspot3d", "emubf16sr", "BF16 + SR",
  "Emulação em software", "hotspot3d", "emup16", "Posit(16,1)",
  "FP64 e emulações", "fletcher", "fp64", "FP64", "FP64 e emulações", "fletcher", "dw32", "Double-word", "FP64 e emulações", "fletcher", "tci8fp64", "INT8 (TC)",
  "FP64 e emulações", "fletcher", "dp4afp64", "INT8 (DP4A)", "FP64 e emulações", "fletcher", "tci8crt", "INT8 + CRT",
  "FP64 e emulações", "hotspot3d", "fp64", "FP64", "FP64 e emulações", "hotspot3d", "oz64", "Ozaki", "FP64 e emulações", "hotspot3d", "dw32", "Double-word",
  "FP64 e emulações", "hotspot3d", "tci8fp64", "INT8 (TC)", "FP64 e emulações", "hotspot3d", "dp4afp64", "INT8 (DP4A)", "FP64 e emulações", "hotspot3d", "tci8crt", "INT8 + CRT") %>%
  mutate(grupo = factor(grupo, levels = unique(grupo))) %>% group_by(grupo, application) %>% mutate(k = row_number()) %>% ungroup()
# Sete cores seguras para daltonismo (Okabe–Ito) e cinco formas: a cor nunca é o único sinal.
CORES_CURVA <- c("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000")
FORMAS_CURVA <- c(21, 24, 22, 23, 25, 21, 24)

dados_curvas <- function(res, ex, rod) {
  trabalho <- rod %>% distinct(application, workload_id, cells, steps)
  ref <- ex %>% distinct(gpu, application, workload_id, bloco, t_ref) %>% group_by(gpu, application, workload_id) %>% summarise(t_ref = exp(mean(log(t_ref))), .groups = "drop")
  # O intervalo é o IC de 95% do modelo para a razão contra o FP32, levado ao tempo: ele conta a placa como efeito aleatório,
  # e não as dez execuções como se fossem independentes.
  d <- razoes_gpus(res, "fp32") %>% inner_join(ref, by = c("gpu", "application", "workload_id")) %>%
    transmute(gpu, application, precision, workload_id, t = razao * t_ref, lo = ic95_inf * t_ref, hi = ic95_sup * t_ref)
  out <- bind_rows(d, ref %>% transmute(gpu, application, precision = "fp32", workload_id, t = t_ref, lo = t_ref, hi = t_ref)) %>%
    inner_join(trabalho, by = c("application", "workload_id")) %>% mutate(across(c(t, lo, hi), ~ .x / (cells * steps) * 1e12, .names = "{.col}_ms"))
  # cargas do HotSpot3D em que o estado FP32 e o de 16 bits cabem na L2 (conjunto de trabalho mínimo contra a L2 medida)
  attr(out, "l2") <- res$medias %>% filter(application == "hotspot3d", precision %in% c("fp32", "fp16c")) %>% select(precision, workload_id, na_l2)
  out
}

# Marcas do eixo log do tempo: 1, 2 e 5 vezes uma potência de 10; com menos de três na faixa, também 1,5, 3 e 7; com mais
# de cinco, só 1 e 3.
quebras_tempo <- function(l) {
  e <- 10^seq(floor(log10(l[1])), ceiling(log10(l[2])))
  dentro <- function(m) { b <- sort(as.vector(outer(m, e))); b[b >= l[1] & b <= l[2]] }
  b <- dentro(c(1, 2, 5))
  if (length(b) < 3) b <- dentro(c(1, 1.5, 2, 3, 5, 7))
  if (length(b) > 5) b <- dentro(c(1, 3))
  b
}

curvas_figura <- function(d, base = 8.2, rotulo_pt = 6.1) {
  stopifnot(setequal(paste(GRUPOS$application, GRUPOS$precision), with(d %>% filter(precision != "fp32"), paste(application, precision))), max(GRUPOS$k) <= 7)
  cond <- tribble(~application, ~gpu, "fletcher", GPU_E3, "fletcher", "GH200", "hotspot3d", GPU_E3)
  grupos <- levels(GRUPOS$grupo)
  # o painel de Tensor Cores do HotSpot3D ocupa também a linha das expansões, que ali são só duas
  duplo <- function(g, j) cond$application[j] == "hotspot3d" && g == "Tensor Cores"
  pula <- function(g, j) cond$application[j] == "hotspot3d" && g == "Expansões e controles"
  stopifnot(!any(GRUPOS$application == "hotspot3d" & GRUPOS$grupo == "Expansões e controles"))
  nomes_grupo <- c("Estado em 32 bits" = "Estado em\n32 bits", "Estado em 16 bits" = "Estado em\n16 bits", "Tensor Cores" = "Tensor\nCores",
                   "Expansões e controles" = "Expansões\ne controles", "Emulação em software" = "Emulação\nem software", "FP64 e emulações" = "FP64 e\nemulações")
  rotulo_x <- list(fletcher = function(w) { r <- sub("³", "", rotulo_carga(w)); r[c(2, 4, 6, 7)] <- ""; r }, hotspot3d = function(w) { r <- sub("512²×8", "8*", sub("^1024²×", "", rotulo_carga(w))); r[c(5, 7)] <- ""; r })
  # Faixa do eixo de cada grupo, em log10: as curvas, os seus IC e o FP32; a mesma nas duas GPUs do Fletcher, para que os
  # dados das duas se leiam juntos.
  fp32 <- d %>% filter(precision == "fp32") %>% group_by(application) %>% summarise(f_lo = min(t_ms), f_hi = max(t_ms), .groups = "drop")
  faixas_y <- d %>% inner_join(GRUPOS %>% select(application, precision, grupo), by = c("application", "precision")) %>%
    group_by(application, grupo) %>% summarise(lo = min(lo_ms), hi = max(hi_ms), .groups = "drop") %>% inner_join(fp32, by = "application") %>%
    mutate(a = log10(pmin(lo, f_lo)), b = log10(pmax(hi, f_hi)), folga = 0.07 * pmax(b - a, 0.3), a = a - folga, b = b + folga)
  l2 <- attr(d, "l2")
  painel <- function(g, j) {
    k <- cond[j, ]; ultimo <- g == last(grupos); primeiro <- g == grupos[1]; linhas <- if (duplo(g, j)) 2 else 1
    base_ <- d %>% filter(application == k$application, gpu == k$gpu) %>% ordem_cargas()
    x <- base_ %>% inner_join(GRUPOS %>% filter(grupo == g), by = c("application", "precision")); r <- base_ %>% filter(precision == "fp32")
    n <- nlevels(x$carga); f <- faixas_y %>% filter(application == k$application, grupo == g); lim <- c(f$a, f$b)
    cargas <- x %>% distinct(carga, workload_id) %>% arrange(carga) %>% pull(workload_id)
    # o rótulo de cada curva vai ao lado do seu último ponto, afastado dos vizinhos (um corpo de letra por rótulo)
    fim <- x %>% filter(as.integer(carga) == n) %>% mutate(yr = espalha_log(t_ms, lim, passo = 0.105 / linhas))
    faixas <- if (k$application == "hotspot3d") {
      cabe32 <- which(cargas %in% l2$workload_id[l2$precision == "fp32" & l2$na_l2])
      cabe16 <- which(cargas %in% l2$workload_id[l2$precision == "fp16c" & l2$na_l2] & !cargas %in% l2$workload_id[l2$precision == "fp32" & l2$na_l2])
      list(faixa_fundo("#E6F2EA", xmin = min(cabe32) - 0.5, xmax = max(cabe32) + 0.5, ymin = 0), faixa_fundo("#C9E5D4", xmin = min(cabe16) - 0.5, xmax = max(cabe16) + 0.5, ymin = 0))
    }
    # as cores de cada linha são as mesmas nas duas GPUs do Fletcher: os nomes ficam só no painel da GH200
    rotula <- !(k$application == "fletcher" && k$gpu == GPU_E3)
    ggplot(x, aes(as.integer(carga), t_ms)) + faixas +
      geom_line(aes(group = precision, colour = factor(k)), linewidth = 0.45) +
      geom_line(data = r, linetype = "22", colour = "grey25", linewidth = 0.4) +
      geom_errorbar(aes(ymin = lo_ms, ymax = hi_ms, colour = factor(k)), width = 0.45, linewidth = 0.4) +
      geom_point(aes(fill = factor(k), shape = factor(k)), colour = "white", stroke = 0.2, size = 1.25) +
      (if (rotula) list(geom_segment(data = fim, aes(x = n + 0.25, xend = n + 0.75, yend = yr, colour = factor(k)), linewidth = 0.25),
                        geom_text(data = fim, aes(x = n + 0.85, y = yr, label = rotulo, colour = factor(k)), hjust = 0, size = rotulo_pt / ggplot2::.pt, family = FIG_FONT))) +
      scale_colour_manual(values = CORES_CURVA, guide = "none") + scale_fill_manual(values = CORES_CURVA, guide = "none") + scale_shape_manual(values = FORMAS_CURVA, guide = "none") +
      scale_x_continuous(breaks = seq_len(n), labels = if (ultimo) rotulo_x[[k$application]](cargas) else NULL, limits = c(0.5, if (rotula) n + 6.6 else n + 0.5), expand = c(0, 0)) +
      scale_y_log10(limits = 10^lim, breaks = quebras_tempo, labels = num_br(accuracy = 0.1, drop0trailing = TRUE), expand = c(0, 0)) +
      labs(x = if (!ultimo || (k$application == "fletcher" && k$gpu != GPU_E3)) NULL else if (k$application == "fletcher") "Carga: lado do cubo (células), nas duas GPUs" else "Carga: planos de 1024² (* 512²)",
           y = if (j == 1) nomes_grupo[[g]] else NULL, subtitle = if (primeiro) paste0(APLICACOES[[k$application]], ", ", k$gpu) else NULL) +
      tema(base = base, plot.subtitle = element_text(size = rel(1.05), hjust = 0, margin = margin(b = 1)), panel.grid.major.x = element_blank(), panel.grid.minor = element_blank(),
           plot.margin = margin(1, 2, 1, 1), axis.text.x = element_text(size = rel(if (k$application == "hotspot3d") 0.68 else 0.78)), axis.text.y = element_text(size = rel(0.82)),
           axis.title.y = element_text(size = rel(0.95), lineheight = 0.9), axis.title.x = element_text(size = rel(0.9), hjust = 0))
  }
  # uma linha por grupo e uma coluna por condição; o painel duplo cobre a sua linha e a seguinte. À esquerda, o título do eixo
  # y, que vale para todas as linhas (o nome do grupo fica ao lado de cada uma); embaixo de cada coluna, o do eixo x.
  eixo_y <- wrap_elements(full = grid::textGrob("Tempo para atualizar um bilhão de células (ms, escala log)", rot = 90,
                                                gp = grid::gpar(fontfamily = FIG_FONT, fontsize = base * 1.05)))
  paineis <- list(eixo_y); areas <- list(area(1, 1, length(grupos), 1))
  for (i in seq_along(grupos)) for (j in 1:3) {
    g <- grupos[i]
    if (pula(g, j)) next
    paineis <- c(paineis, list(painel(g, j)))
    areas <- c(areas, list(area(i, j + 1, i + if (duplo(g, j)) 1 else 0, j + 1)))
  }
  wrap_plots(paineis, design = do.call(c, areas), widths = c(0.07, 0.78, 1.12, 1.12)) &
    theme(plot.margin = margin(1, 2, 1, 1))
}
