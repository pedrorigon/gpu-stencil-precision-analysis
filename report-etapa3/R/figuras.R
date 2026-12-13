# Figuras do relatório da Etapa 3, no padrão das figuras da Etapa 2 (rubrica ARTE; aula 13): TeX Gyre Heros, sem título
# (o texto fica no \caption), legenda no topo, aplicação na faixa à direita, estratégias pelo nome e sempre na mesma
# ordem (classe do estado e razão mediana contra o FP32), cor pela classe e forma pela unidade, incerteza visível e
# escalas log onde a grandeza é uma razão. PDF vetorial (fontes embutidas) e PNG de prévia.
suppressPackageStartupMessages({
  library(patchwork)
  library(ggrepel)
})

PT <- FIG_BASE_PT / ggplot2::.pt   # corpo das figuras em geom_text (mm)
tema <- function(base = 8, ...) theme_article(base_size = base) +
  theme(legend.box = "vertical", legend.spacing.y = unit(0.5, "pt"), legend.margin = margin(0, 0, 0, 0)) + theme(...)

cells_de <- function(workload_id) {
  fl <- as.numeric(str_match(workload_id, "fl-tti-c(\\d+)-")[, 2])
  hs <- str_match(workload_id, "hs3d-(\\d+)x(\\d+)x(\\d+)-")
  ifelse(!is.na(fl), fl^3, as.numeric(hs[, 2]) * as.numeric(hs[, 3]) * as.numeric(hs[, 4]))
}
ordem_cargas <- function(d, rotulo = rotulo_carga) {
  ids <- unique(d$workload_id)
  d %>% mutate(carga = factor(rotulo(workload_id), levels = unique(rotulo(ids[order(cells_de(ids))]))))
}
rotulo_eixo <- function(workload_id) sub("×", "\n×", rotulo_carga(workload_id), fixed = TRUE)

# Ordem fixa das estratégias em todas as figuras: classe do estado e, dentro dela, razão mediana contra o FP32. A chave
# "aplicação|nome" separa nomes iguais nas duas aplicações; o eixo mostra só o nome.
ordem_estrategias <- function(res) {
  med <- res$razoes %>% filter(referencia == "fp32") %>% group_by(application, precision) %>%
    summarise(m = median(razao), .groups = "drop")
  CATALOGO %>% left_join(med, by = c("application", "precision")) %>%
    mutate(m = ifelse(precision == "fp32", 1, m)) %>% arrange(application, classe, m) %>%
    mutate(chave = paste(application, nome, sep = "|"))
}
so_nome <- function(x) sub("^[^|]*\\|", "", x)
com_catalogo <- function(d, ord) {
  d %>% inner_join(ord %>% select(application, precision, nome, classe, unidade, familia, chave),
                   by = c("application", "precision")) %>%
    mutate(chave = factor(chave, levels = rev(ord$chave)),
           app = factor(APLICACOES[application], levels = APLICACOES))
}
escalas_classe <- function(drop = TRUE) list(
  scale_fill_manual(values = CORES_CLASSE, name = NULL, drop = drop),
  scale_shape_manual(values = FORMAS_UNIDADE, name = NULL, drop = drop),
  guides(fill = guide_legend(order = 1, override.aes = list(shape = 21, size = 2.2, colour = "white")),
         shape = guide_legend(order = 2, override.aes = list(fill = "grey45", size = 2, colour = "white"))))
pontos <- function(size = 1.8) geom_point(aes(fill = classe, shape = unidade), colour = "white", stroke = 0.25, size = size)
extremos <- function(res) {
  res$razoes %>% distinct(application, workload_id) %>% mutate(c = cells_de(workload_id)) %>%
    group_by(application) %>% filter(c %in% range(c)) %>%
    mutate(coluna = factor(ifelse(c == min(c), "Menor carga", "Maior carga"), levels = c("Menor carga", "Maior carga"))) %>%
    ungroup() %>% select(-c)
}
rotulo_painel <- function(ext) {
  ext %>% mutate(app = factor(APLICACOES[application], levels = APLICACOES), rotulo = rotulo_carga(workload_id))
}
faixa_app <- function() theme(strip.text.y = element_text(angle = 270, size = rel(1)),
                              panel.spacing = unit(3, "pt"), axis.text.y = element_text(size = rel(0.85)))

# Faixa de fundo em coordenadas de dados. Num eixo log, o limite 0 vira -Inf e a faixa encosta na borda do painel sem
# entrar no treino da escala; o aviso que a transformação emite por isso é esperado e silenciado em roda_figuras().
faixa_fundo <- function(cor, xmin = -Inf, xmax = Inf, ymin = -Inf, ymax = Inf) {
  annotate("rect", xmin = xmin, xmax = xmax, ymin = ymin, ymax = ymax, fill = cor, colour = NA)
}
sem_aviso_log <- function(expr) withCallingHandlers(expr, warning = function(w) {
  if (grepl("transformation introduced infinite values", conditionMessage(w), fixed = TRUE)) invokeRestart("muffleWarning")
})

# Rótulos no fim das linhas de um eixo log (lim em log10), com distância mínima entre eles: passo é a fração da altura
# do painel que cada rótulo ocupa.
espalha_log <- function(y, lim, passo = 0.14) {
  z <- log10(y); g <- passo * diff(lim); o <- order(z); w <- z[o]; n <- length(w)
  for (it in 1:500) {
    w[1] <- max(w[1], lim[1] + 0.04 * diff(lim)); w[n] <- min(w[n], lim[2] - 0.04 * diff(lim))
    for (i in seq_len(n)[-1]) if (w[i] - w[i - 1] < g) { f <- (g - (w[i] - w[i - 1])) / 2; w[i - 1] <- w[i - 1] - f; w[i] <- w[i] + f }
  }
  r <- z; r[o] <- w; 10^r
}

# Linhas finas entre as classes do estado, na ordem do eixo (o eixo y discreto vai de 1, embaixo, a n, em cima).
separadores <- function(d) {
  d %>% distinct(app, chave, classe) %>% arrange(app, chave) %>% group_by(app) %>%
    mutate(pos = row_number(), muda = classe != lead(classe)) %>% filter(muda %in% TRUE) %>%
    transmute(app, y = pos + 0.5) %>% ungroup()
}

# ---- Execuções: cada tempo contra o FP32 do mesmo bloco -------------------------------------------------------------------
# A dispersão das figuras vem das execuções: a razão de cada uma contra o FP32 do mesmo bloco, que rodou na mesma placa e
# na mesma sessão. São 10 por configuração na RTX 4090 e 16 na GH200. A estimativa central e o IC de 95% vêm do modelo.
GPU_E3 <- "RTX 4090"
# Na GH200, cada nó (hydra-1 a hydra-4) tem a sua placa, e cada bloco roda inteiro num nó.
carrega_gh200 <- function() {
  map_dfr(1:4, ~ le_csv(file.path(GH200_BRUTOS, paste0("hydra-", .x), "factorial", "runs.csv")) %>% mutate(placa = paste0("hydra-", .x))) %>%
    transmute(gpu = "GH200", application, precision = strategy, workload_id = carga_de_validacao(application, load),
              bloco = block, placa, t = as.numeric(kernel_time_per_sim_s))
}
execucoes_fp32 <- function(rod) {
  d <- bind_rows(rod %>% transmute(gpu = GPU_E3, application, precision, workload_id, bloco = paste(node, replicate), placa = node, t),
                 carrega_gh200())
  ref <- d %>% filter(precision == "fp32") %>% select(gpu, application, workload_id, bloco, t_ref = t)
  out <- d %>% filter(precision != "fp32") %>% inner_join(ref, by = c("gpu", "application", "workload_id", "bloco")) %>%
    mutate(razao = t / t_ref)
  n <- out %>% count(gpu, application, precision, workload_id)
  stopifnot(all(n$n[n$gpu == GPU_E3] == 10), all(n$n[n$gpu == "GH200"] == 16))
  out
}
# As razões recalculadas das execuções têm de bater com as publicadas (modelo misto no E3, média por bloco na GH200).
confere_execucoes <- function(res, ex) {
  m <- ex %>% group_by(gpu, application, precision, workload_id) %>% summarise(r = exp(mean(log(razao))), .groups = "drop") %>%
    inner_join(razoes_gpus(res, "fp32"), by = c("gpu", "application", "precision", "workload_id"))
  stopifnot(nrow(m) == nrow(distinct(ex, gpu, application, precision, workload_id)))
  if (max(abs(m$r / m$razao - 1)) > 1e-3) stop("as razões das execuções não batem com as tabelas registradas")
}
razoes_gh200 <- function(ref) {
  out <- le_csv(file.path(GH200, "razoes.csv")) %>% filter(arquitetura == "GH200", referencia == ref) %>%
    transmute(gpu = "GH200", application = "fletcher", precision = estrategia,
              workload_id = carga_de_validacao(application, carga), razao = as.numeric(razao),
              ic95_inf = as.numeric(ic95_inf), ic95_sup = as.numeric(ic95_sup))
  stopifnot(!anyDuplicated(out[c("precision", "workload_id")]), n_distinct(out$workload_id) == 8)
  out
}
razoes_gpus <- function(res, ref) {
  bind_rows(res$razoes %>% filter(referencia == ref) %>%
              transmute(gpu = GPU_E3, application, precision, workload_id, razao, ic95_inf, ic95_sup), razoes_gh200(ref))
}
# Tempo em segundos com dois algarismos significativos, no formato brasileiro ("0,056", "7,7", "79").
seg <- function(x) sub(",$", "", trimws(formatC(signif(x, 2), format = "fg", digits = 2, decimal.mark = ",", big.mark = ".", flag = "#")))
s2 <- function(x) br(x, 2)   # tempo com duas casas decimais
caixa <- function(...) geom_boxplot(..., outlier.size = 0.35, outlier.stroke = 0.2, linewidth = 0.25, show.legend = FALSE)

# ---- O fatorial inteiro: tempo real de cada estratégia em cada carga ---------------------------------------------------------
# O número é o tempo medido (mediana das execuções), com duas casas: em segundos e, nas três cargas do HotSpot3D em que o
# FP32 leva menos de um segundo, em milissegundos, para as duas casas ainda separarem as estratégias; a cor compara com o FP32 da mesma coluna. A figura dá o
# valor absoluto e o relativo ao mesmo tempo, sem média de razões entre cargas.
tempos_figura <- function(ord, ex, lado_a_lado = FALSE) {
  d <- ex %>% group_by(gpu, application, precision, workload_id) %>% summarise(t = median(t), t_ref = median(t_ref), .groups = "drop")
  d <- bind_rows(d, d %>% distinct(gpu, application, workload_id, t_ref) %>% mutate(precision = "fp32", t = t_ref)) %>%
    mutate(valor = log2(t / t_ref))
  curto <- lado_a_lado
  painel <- function(a, g, nomes = TRUE, corpo = 4.5) {
    em_ms <- function(w) a == "hotspot3d" & w %in% (d %>% filter(application == a, precision == "fp32", t < 1) %>% pull(workload_id))
    x <- d %>% filter(application == a, gpu == g) %>% com_catalogo(ord) %>% ordem_cargas(function(w) paste0(rotulo_carga(w), ifelse(em_ms(w), " (ms)", if (a == "hotspot3d") " (s)" else ""))) %>%
      mutate(t = ifelse(em_ms(workload_id), 1000 * t, t))
    ggplot(x, aes(carga, chave, fill = valor)) + geom_tile(colour = "white", linewidth = 0.25) +
      geom_text(aes(label = s2(t), colour = abs(valor) > 2.1), size = corpo / ggplot2::.pt, family = FIG_FONT, show.legend = FALSE) +
      geom_hline(data = separadores(x), aes(yintercept = y), colour = "grey20", linewidth = 0.3) +
      scale_fill_gradient2(low = DIVERGENTE[["rapida"]], mid = "#f5f5f5", high = DIVERGENTE[["lenta"]], midpoint = 0, limits = c(-3, 3), oob = squish,
                           breaks = -3:3, labels = c("1/8", "1/4", "1/2", "igual", "2×", "4×", "8× ou mais"), name = "Tempo contra o FP32 da mesma carga") +
      scale_colour_manual(values = c(`TRUE` = "white", `FALSE` = "grey10")) +
      scale_y_discrete(labels = so_nome, expand = c(0, 0)) + scale_x_discrete(expand = c(0, 0), position = "top") +
      labs(x = NULL, y = NULL, subtitle = paste0(APLICACOES[[a]], ", ", g, if (a == "fletcher") ": tempo em segundos" else if (curto) ": ms ou s" else ": tempo em milissegundos (ms) ou segundos (s)")) +
      tema(base = 7.2, panel.grid = element_blank(), panel.border = element_blank(), axis.ticks = element_blank(),
           plot.subtitle = element_text(size = rel(1.02), hjust = 0, margin = margin(b = 1)), axis.text.x = element_text(size = rel(0.82)),
           axis.text.y = if (nomes) element_text(size = rel(0.84)) else element_blank(), plot.margin = margin(2, 3, 2, 2),
           legend.key.width = unit(30, "pt"), legend.key.height = unit(5, "pt"), legend.title = element_text(size = rel(0.95)), legend.title.position = "top")
  }
  n <- table(ord$application)
  if (lado_a_lado)   # slides: as três tabelas numa linha
    return((painel("fletcher", GPU_E3) | painel("fletcher", "GH200", FALSE) | painel("hotspot3d", GPU_E3, corpo = 4.5)) +
             plot_layout(guides = "collect", widths = c(1, 1, 1)) &
             theme(legend.position = "bottom", legend.box.spacing = unit(2, "pt"), axis.text.x.top = element_text(angle = 35, hjust = 0, vjust = 0, size = rel(0.78))))
  ((painel("fletcher", GPU_E3) | painel("fletcher", "GH200", FALSE)) / painel("hotspot3d", GPU_E3, corpo = 5.6)) +
    plot_layout(heights = c(n[["fletcher"]], n[["hotspot3d"]]), guides = "collect") & theme(legend.position = "bottom", legend.box.spacing = unit(2, "pt"))
}

# ---- Diferença entre estratégias, em boxplots (aulas 7 e 13) ----------------------------------------------------------------
# A razão contra o FP64, a referência do erro, de cada estratégia em cada carga (modelo registrado), por grupo de estratégias,
# nas três condições: cada ponto é uma estratégia numa carga, com a cor da classe do estado, e a caixa resume o grupo. Os
# grupos são os da Figura 11, com o FP32 numa linha própria e os estados em ponto fixo (Q24 e Q12), que fazem a conta em
# inteiros, à parte dos de ponto flutuante: juntos, formavam dois montes na mesma caixa. A variação entre execuções fica só no
# texto, com as guardas de dados_variacao().
CONDICOES <- tribble(~application, ~gpu, ~titulo,
  "fletcher", GPU_E3, "Fletcher, RTX 4090", "fletcher", "GH200", "Fletcher, GH200", "hotspot3d", GPU_E3, "HotSpot3D, RTX 4090")
GRUPOS_CUSTO <- c("FP32", "Estado em 32 bits", "Estado em 16 bits", "Estado em ponto fixo", "Tensor Cores", "Expansões e controles",
                  "Emulação em software", "Emulações do FP64")
PONTO_FIXO <- c("i32q24", "i16q12", "i16q12sr")
dados_grupos <- function(res, ord) {
  # Aqui, "Tensor Cores" tem só as formulações de uma passada nos Tensor Cores: as expansões e os controles nos CUDA Cores ficam
  # juntos nas duas aplicações (na Figura 11, alguns dividem painel com os Tensor Cores para equilibrar as curvas por painel).
  g <- GRUPOS %>% filter(precision != "fp64") %>% transmute(application, precision, grupo = case_when(
    precision %in% PONTO_FIXO ~ "Estado em ponto fixo", grupo == "FP64 e emulações" ~ "Emulações do FP64",
    precision %in% c("tc32control", "tcbf16x9", "tctf32x3") ~ "Expansões e controles", TRUE ~ as.character(grupo))) %>%
    bind_rows(tibble(application = c("fletcher", "hotspot3d"), precision = "fp32", grupo = "FP32"))
  d <- razoes_gpus(res, "fp64") %>% inner_join(CONDICOES, by = c("application", "gpu")) %>% inner_join(g, by = c("application", "precision")) %>%
    inner_join(ord %>% select(application, precision, classe), by = c("application", "precision")) %>%
    mutate(grupo = factor(grupo, levels = rev(GRUPOS_CUSTO)), titulo = factor(titulo, levels = CONDICOES$titulo))
  # todas as estratégias, menos o FP64, em todas as cargas (o esquema de Ozaki não roda em três cargas do HotSpot3D)
  n_ <- d %>% count(titulo)
  stopifnot(!anyNA(d$grupo), all(n_$n == c(33 * 8, 33 * 8, 30 * 8 - 3)), all(PONTO_FIXO %in% d$precision))
  # As frases do texto. (1) Os estados em ponto flutuante vencem o FP64 em todas as cargas das três condições, e os de ponto
  # fixo ficam sempre à direita dos de ponto flutuante com os mesmos bits (a classe do estado).
  estados <- c("FP32", "Estado em 32 bits", "Estado em 16 bits")
  lados <- d %>% filter(grupo %in% c(estados, "Estado em ponto fixo")) %>% mutate(fixo = precision %in% PONTO_FIXO) %>%
    group_by(titulo, classe) %>% filter(any(fixo)) %>% summarise(ok = min(razao[fixo]) > max(razao[!fixo]), .groups = "drop")
  if (!all(d$razao[d$grupo %in% estados] < 1) || nrow(lados) != 4 || !all(lados$ok))
    stop("o texto deixou de valer: os estados em ponto flutuante vencem sempre o FP64, e os de ponto fixo ficam à direita deles")
  # (2) No Fletcher, o FP64 leva cerca de dez vezes o tempo do FP32 na RTX 4090, e só as emulações não o vencem sempre; na
  # GH200, leva o dobro, só os estados em ponto flutuante o vencem sempre, e a mediana dos outros grupos fica acima dele.
  x <- d %>% filter(grupo == "FP32") %>% group_by(titulo) %>% summarise(x = median(1 / razao)) %>% deframe()
  s <- d %>% group_by(titulo, grupo) %>% summarise(sempre = all(razao < 1), med = median(razao), .groups = "drop")
  rtx <- s %>% filter(titulo == "Fletcher, RTX 4090"); gh <- s %>% filter(titulo == "Fletcher, GH200")
  if (!(x[["Fletcher, RTX 4090"]] > 8 && x[["Fletcher, RTX 4090"]] < 12.5 && x[["Fletcher, GH200"]] > 1.7 && x[["Fletcher, GH200"]] < 2.4) ||
      !setequal(as.character(rtx$grupo[!rtx$sempre]), c("Emulação em software", "Emulações do FP64")) ||
      !setequal(as.character(gh$grupo[gh$sempre]), estados) || !all(gh$med[!gh$sempre] > 1))
    stop("o texto deixou de valer: no Fletcher, só as emulações não vencem sempre o FP64 na RTX 4090, e só os estados em ponto flutuante na GH200")
  # (3) No HotSpot3D, a maior parte das estratégias vence o FP64 (mediana das oito cargas abaixo dele).
  hs <- d %>% filter(application == "hotspot3d") %>% group_by(precision) %>% summarise(vence = median(razao) < 1)
  if (mean(hs$vence) <= 0.5) stop("o texto deixou de valer: no HotSpot3D, a maior parte das estratégias vence o FP64")
  d
}
# rotulos: as marcas com número (no relatório, de quatro em quatro vezes, e as outras ficam só na grade)
grupos_figura <- function(d, base = 8, ponto = 1.1, rotulo_x = "Tempo relativo ao FP64 na mesma carga (log)", rotulos = 2^c(-4, -2, 0, 2, 4)) {
  marcas <- 2^(-4:5)
  nomes <- setNames(c("1/16", "1/8", "1/4", "1/2", 1, 2, 4, 8, 16, 32), marcas)
  ggplot(d, aes(razao, grupo)) +
    geom_vline(xintercept = 1, linetype = "22", linewidth = 0.35, colour = "grey30") +
    geom_point(aes(fill = classe), shape = 21, colour = "white", stroke = 0.15, size = ponto, alpha = 0.9,
               position = position_jitter(width = 0, height = 0.2, seed = 1)) +
    geom_boxplot(fill = NA, colour = "grey10", linewidth = 0.35, width = 0.62, outlier.shape = NA, staplewidth = 0) +
    annotate("text", x = 0.93, y = -Inf, label = "FP64", hjust = 1, vjust = -0.5, size = (base - 1) / ggplot2::.pt, family = FIG_FONT, colour = "grey30") +
    facet_wrap(~ titulo, nrow = 1) +
    scale_x_log10(breaks = marcas, labels = ifelse(marcas %in% rotulos, nomes[as.character(marcas)], ""), limits = c(0.05, 50)) +
    scale_y_discrete(drop = FALSE, expand = expansion(add = c(0.95, 0.6))) +   # embaixo, espaço para o nome do tracejado
    scale_fill_manual(values = CORES_CLASSE, name = NULL, guide = guide_legend(override.aes = list(size = 2.2, alpha = 1))) +
    labs(x = rotulo_x, y = NULL) +
    tema(base = base, panel.grid.major.y = element_blank(), panel.grid.minor = element_blank(), axis.ticks.y = element_blank(),
         strip.text = element_text(size = rel(1), hjust = 0), legend.position = "bottom", legend.box.spacing = unit(2, "pt"))
}
dados_variacao <- function(ex) {
  fp32 <- ex %>% distinct(gpu, application, workload_id, bloco, placa, t = t_ref) %>% mutate(precision = "fp32")
  d <- bind_rows(ex %>% select(gpu, application, precision, workload_id, bloco, placa, t), fp32) %>%
    group_by(gpu, application, precision, workload_id) %>% mutate(desvio = 100 * (t / median(t) - 1)) %>%
    group_by(placa, .add = TRUE) %>% mutate(dentro = 100 * (t / median(t) - 1)) %>% ungroup() %>%
    inner_join(CONDICOES, by = c("application", "gpu")) %>% mutate(titulo = factor(titulo, levels = CONDICOES$titulo))
  stopifnot(n_distinct(d$placa[d$gpu == GPU_E3]) == 2, n_distinct(d$placa[d$gpu == "GH200"]) == 4)
  # As frases do texto: dentro de cada placa, décimos de por cento ou menos; as placas da RTX 4090 diferem em alguns por cento,
  # quase sempre a mesma mais rápida; as quatro da GH200 quase coincidem.
  dentro <- d %>% group_by(titulo) %>% summarise(p90 = quantile(abs(dentro), 0.9))
  if (any(dentro$p90 > 0.2)) stop("o texto deixou de valer: dentro de cada placa, o tempo se repete com décimos de por cento ou menos")
  pl <- d %>% group_by(gpu, application, precision, workload_id, placa) %>% summarise(m = median(t), .groups = "drop") %>%
    group_by(gpu, application, precision, workload_id) %>% summarise(dif = 100 * (max(m) / min(m) - 1), .groups = "drop") %>%
    group_by(gpu, application) %>% summarise(med = median(dif), max = max(dif), .groups = "drop")
  if (!all(pl$med[pl$gpu == GPU_E3] > 1 & pl$max[pl$gpu == GPU_E3] < 8) || !all(pl$med[pl$gpu == "GH200"] < 0.5)) stop("o texto deixou de valer: as placas da RTX 4090 diferem em alguns por cento, e as da GH200 quase coincidem")
  invisible(d)
}
# A figura mostra só a diferença entre estratégias; as frases sobre as execuções continuam guardadas aqui.
custo_figura <- function(res, ord, ex, base = 8) {
  dados_variacao(ex)
  grupos_figura(dados_grupos(res, ord), base = base)
}

# ---- Diagnóstico dos resíduos (aula 7: normalidade, variância constante e independência da ordem) -------------------------------
# Resíduos do logaritmo do tempo na RTX 4090, dentro de cada placa e célula e sem o efeito do bloco, padronizados por aplicação.
dados_residuos <- function(rod) {
  rod %>% mutate(y = log(t)) %>% group_by(application, precision, workload_id, node) %>% mutate(r = y - mean(y)) %>%
    group_by(application, node, replicate) %>% mutate(r = r - mean(r)) %>% group_by(application) %>% mutate(z = r / sd(r), previsto = y - r) %>% ungroup()
}
ordem_execucao <- function() le_csv(file.path(EDICAO, "native", "runs_all.csv")) %>% transmute(application, precision, workload_id, node, replicate, ordem = as.numeric(run_order)) %>%
  group_by(node, replicate) %>% mutate(ordem = rank(ordem)) %>% ungroup()
residuos_figura <- function(rod) {
  d <- dados_residuos(rod) %>% left_join(ordem_execucao(), by = c("application", "precision", "workload_id", "node", "replicate")) %>% mutate(app = factor(APLICACOES[application], levels = APLICACOES))
  stopifnot(!anyNA(d$ordem))
  cor <- c(Fletcher = "#0072B2", HotSpot3D = "#D55E00")
  base <- list(scale_colour_manual(values = cor, name = NULL), coord_cartesian(ylim = c(-6, 6)), tema(base = 7.5, panel.grid.minor = element_blank()),
               guides(colour = guide_legend(override.aes = list(size = 1.6, alpha = 1))))
  q <- d %>% group_by(app) %>% arrange(z) %>% mutate(teo = qnorm(ppoints(n()))) %>% ungroup()
  a <- ggplot(q, aes(teo, z, colour = app)) + geom_abline(linewidth = 0.3, colour = "grey30") + geom_point(size = 0.25, alpha = 0.5) + labs(x = "Quantil normal", y = "Resíduo padronizado") + base
  b <- ggplot(d, aes(exp(previsto), z, colour = app)) + geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey30") + geom_point(size = 0.25, alpha = 0.35) +
    scale_x_log10(labels = num_br(accuracy = 0.1, drop0trailing = TRUE)) + labs(x = "Tempo previsto (s, log)", y = NULL) + base
  e <- ggplot(d, aes(ordem, z, colour = app)) + geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey30") + geom_point(size = 0.25, alpha = 0.35) + labs(x = "Ordem dentro do bloco", y = NULL) + base
  (a | b | e) + plot_layout(guides = "collect") & theme(legend.position = "top", legend.box.spacing = unit(0, "pt"))
}

# ---- Memória: a L2 e o movimento de bytes ------------------------------------------------------------------------------------
# (a) HotSpot3D: banda efetiva (bytes mínimos por atualização × vazão) contra o working set dividido pela L2. Com o
# eixo normalizado, formatos diferentes caem sobre a mesma curva fora da L2. A barra vertical vai da execução mais lenta à
# mais rápida. (b) Na maior carga, a fração do tempo que bastaria para mover os bytes no pico teórico da DRAM.
# mostra: as estratégias do painel da direita, por aplicação, com o nome no eixo (as do texto, por padrão).
memoria_figura <- function(res, rod, mostra = NULL) {
  sel <- c(fp64 = "FP64", fp32 = "FP32", fp16c = "FP16", tc16 = "TC FP16")
  pico <- unique(res$banda_ajustes$pico_gbs)
  d <- rod %>% filter(application == "hotspot3d", precision %in% names(sel)) %>%
    mutate(x = bpu * cells / l2, b = bpu / (t / (cells * steps)) / 1e9) %>%
    group_by(precision, x) %>% summarise(med = median(b), lo = min(b), hi = max(b), .groups = "drop") %>%
    left_join(CATALOGO %>% filter(application == "hotspot3d") %>% select(precision, classe, unidade), by = "precision")
  rot <- tribble(~precision, ~x, ~y, ~h, "fp32", 0.62, 4550, 1, "fp16c", 0.155, 1800, 0, "fp64", 0.62, 1180, 1, "tc16", 22, 480, 1) %>%
    left_join(d %>% distinct(precision, classe), by = "precision")
  a <- ggplot(d, aes(x, med, colour = classe)) +
    annotate("rect", xmin = 0, xmax = 1, ymin = 0, ymax = Inf, fill = "grey94") +
    geom_hline(yintercept = pico, linetype = "22", linewidth = 0.35, colour = "grey25") +
    geom_vline(xintercept = 1, linewidth = 0.3, colour = "grey45") +
    annotate("text", x = 88, y = pico * 1.13, label = "pico da DRAM", hjust = 1, size = 0.8 * PT, family = FIG_FONT, colour = "grey25") +
    annotate("text", x = 0.93, y = 310, label = "cabe na L2", hjust = 1, size = 0.8 * PT, family = FIG_FONT, colour = "grey30") +
    annotate("text", x = 1.08, y = 310, label = "não cabe", hjust = 0, size = 0.8 * PT, family = FIG_FONT, colour = "grey30") +
    geom_line(aes(group = precision), linewidth = 0.45) + geom_linerange(aes(ymin = lo, ymax = hi), linewidth = 0.5) +
    geom_point(aes(fill = classe, shape = unidade), colour = "white", stroke = 0.25, size = 1.8) +
    geom_text(data = rot, aes(x, y, label = sel[precision], hjust = h), size = 0.9 * PT, family = FIG_FONT, show.legend = FALSE) +
    scale_x_log10(breaks = c(0.25, 1, 4, 16, 64), labels = c("¼", "1", "4", "16", "64")) +
    scale_y_log10(breaks = c(500, 1000, 2000, 4000), labels = num_br(accuracy = 1)) +
    coord_cartesian(ylim = c(290, 5200)) +
    scale_colour_manual(values = CORES_CLASSE, guide = "none") + scale_fill_manual(values = CORES_CLASSE, guide = "none") +
    scale_shape_manual(values = FORMAS_UNIDADE, guide = "none") +
    labs(x = "Working set ÷ L2 (escala log)", y = "Banda efetiva (GB/s, escala log)", subtitle = "HotSpot3D, nas oito cargas") +
    tema(plot.subtitle = element_text(size = rel(1), hjust = 0, margin = margin(b = 2)))
  # Direita, na maior carga (nenhum estado cabe na L2): o tempo medido contra o tempo que bastaria para ler e escrever os
  # bytes de uma atualização no pico da DRAM. Esse é o mínimo que a memória impõe; a distância até ele é o que o resto
  # do código custa. Os dois valores aparecem quando os pontos não se sobrepõem.
  if (is.null(mostra)) mostra <- list(fletcher = c(fp16nd = "FP16 adimensional", fp16t32 = "Tend. FP16, estado FP32", fp32 = "FP32", tc16 = "TC FP16", dw32 = "Double-word", fp64 = "FP64"),
                                      hotspot3d = c(fp16c = "FP16 + Inc comp.", fp32 = "FP32", tc16 = "TC FP16", dw32 = "Double-word", fp64 = "FP64"))
  f <- imap_dfr(mostra, function(v, app) res$banda_pontos %>% filter(application == app, precision %in% names(v)) %>%
                  mutate(rotulo = v[precision], ordem = match(precision, names(v)))) %>%
    left_join(CATALOGO %>% select(application, precision, classe), by = c("application", "precision")) %>%
    mutate(app = factor(APLICACOES[application], levels = rev(APLICACOES)), ps = t_atualizacao_ns * 1000, minimo_ps = bpu / pico * 1000,
           afastado = ps / minimo_ps > 1.5,
           chave = factor(paste(application, rotulo, sep = "|"), levels = unique(paste(application, rotulo, sep = "|")[order(application, -ordem)])))
  stopifnot(all(abs(f$minimo_ps / f$ps - f$fracao_pico) < 1e-9), all(f$minimo_ps <= f$ps))
  # a faixa das execuções no tempo medido, da mais rápida à mais lenta, na maior carga (as rodadas são todas da RTX 4090)
  stopifnot(n_distinct(rod$gpu) == 1, grepl(GPU_E3, unique(rod$gpu), fixed = TRUE))
  fx <- rod %>% group_by(application) %>% filter(cells == max(cells)) %>% ungroup() %>%
    group_by(application, precision) %>% summarise(lo_ps = min(t / (cells * steps)) * 1e12, hi_ps = max(t / (cells * steps)) * 1e12, n_exec = n(), .groups = "drop")
  f <- f %>% left_join(fx, by = c("application", "precision"))
  stopifnot(nrow(f) > 0, all(f$n_exec >= 10), all(f$lo_ps <= f$ps & f$hi_ps >= f$ps))
  tipos <- c(minimo = "só mover os dados", medido = "medido")
  b <- ggplot(f, aes(y = chave)) +
    geom_segment(aes(x = minimo_ps, xend = ps, yend = chave), colour = "grey72", linewidth = 0.7) +
    geom_point(aes(x = minimo_ps, shape = tipos[["minimo"]]), fill = "white", colour = "grey25", size = 1.7, stroke = 0.45) +
    geom_linerange(aes(xmin = lo_ps, xmax = hi_ps), colour = "grey15", linewidth = 0.6) +
    geom_point(aes(x = ps, fill = classe, shape = tipos[["medido"]]), colour = "white", size = 2.1, stroke = 0.25) +
    geom_text(data = f %>% filter(afastado), aes(x = minimo_ps / 1.25, label = formatC(minimo_ps, format = "f", digits = 0)), hjust = 1, size = 0.8 * PT, family = FIG_FONT, colour = "grey35") +
    geom_text(aes(x = ps * 1.25, label = paste0(formatC(ps, format = "f", digits = 0), " ps")), hjust = 0, size = 0.8 * PT, family = FIG_FONT, colour = "grey15") +
    facet_grid(app ~ ., scales = "free_y", space = "free_y") +
    scale_y_discrete(labels = so_nome) + scale_fill_manual(values = CORES_CLASSE, guide = "none") +
    scale_shape_manual(values = setNames(c(21, 21), tipos), breaks = unname(tipos), name = NULL,
                       guide = guide_legend(override.aes = list(fill = c("white", "grey40"), colour = c("grey25", "white"), size = 2, stroke = c(0.45, 0.25)))) +
    scale_x_log10(breaks = c(3, 10, 30, 100, 300, 1000), labels = num_br(accuracy = 1), limits = c(3, 4500), expand = c(0, 0)) +
    labs(x = "Tempo por célula (ps, escala log)", y = NULL, subtitle = "Na maior carga, fora da L2") +
    tema(panel.grid.major.y = element_blank(), axis.ticks.y = element_blank(), legend.position = "inside", legend.position.inside = c(0.99, 0.985),
         legend.justification.inside = c(1, 1), legend.direction = "vertical", legend.text = element_text(size = rel(0.85)),
         legend.key.size = unit(8, "pt"), legend.background = element_rect(fill = "white", colour = NA),
         plot.subtitle = element_text(size = rel(1), hjust = 0, margin = margin(b = 1))) + faixa_app()
  (a | b) + plot_layout(widths = c(1.25, 1))
}

# ---- Erro final, em valores absolutos -----------------------------------------------------------------------------------------
# À esquerda, a métrica que decide a aprovação, no próprio valor e com o limite; à direita, o erro RMS do estado final, na
# unidade do campo. Um ponto por carga (mediana das sementes no SR), com o boxplot das oito.
fidelidade_figura <- function(res, ord, lado_a_lado = FALSE) {
  rms <- map_dfr(FIDELIDADE, function(d) le_csv(file.path(d, "fidelity", "summary.csv"))) %>% filter(exit_code == "0", p_rmse != "", strategy != "fp64") %>%
    group_by(application, precision = strategy, workload_id = carga_de_validacao(application, load)) %>%
    summarise(valor = median(as.numeric(p_rmse)), .groups = "drop") %>% com_catalogo(ord)
  crit <- res$t2 %>% filter(!is.na(valor)) %>% com_catalogo(ord)
  teto <- c(fletcher = 1e5, hotspot3d = 1e5)
  painel <- function(app_, dado, nomes) {
    e_crit <- identical(dado, "crit")
    x <- (if (e_crit) crit else rms) %>% filter(application == app_) %>% mutate(fora = valor > teto[[app_]], v = pmin(valor, teto[[app_]]))
    limite <- if (app_ == "fletcher") 0.1 else 1e-3
    eixo <- if (e_crit) (if (app_ == "fletcher") "Maior erro por plano (limite 0,1)" else "Erro máximo (K; limite 0,001)") else
      (if (app_ == "fletcher") "Erro RMS (unidade de pressão)" else "Erro RMS (K)")
    ggplot(x, aes(v, chave)) +
      (if (e_crit) faixa_fundo("grey93", xmin = 0, xmax = limite)) +
      geom_hline(data = separadores(x), aes(yintercept = y), colour = "grey78", linewidth = 0.3) +
      (if (e_crit) geom_vline(xintercept = limite, linetype = "22", linewidth = 0.35, colour = "grey30")) +
      geom_boxplot(aes(fill = classe), colour = "grey45", alpha = 0.3, outlier.shape = NA, linewidth = 0.25, width = 0.62, show.legend = FALSE) +
      geom_point(data = x %>% filter(!fora), aes(fill = classe, shape = unidade), colour = "white", stroke = 0.15, size = 1.15,
                 position = position_jitter(height = 0.18, width = 0, seed = 7)) +
      geom_point(data = x %>% filter(fora), shape = ">", size = 1.8, colour = "grey20", show.legend = FALSE) +
      scale_y_discrete(labels = so_nome) +
      scale_x_log10(breaks = 10^seq(-16, 4, by = 4), labels = label_log(base = 10), expand = expansion(mult = c(0.03, 0.04))) +
      escalas_classe(drop = FALSE) + labs(x = eixo, y = NULL, subtitle = if (nomes) APLICACOES[[app_]] else NULL) +
      tema(base = 7.5, panel.grid.major.y = element_blank(), axis.text.y = if (nomes) element_text(size = rel(0.84)) else element_blank(),
           axis.ticks.y = element_blank(), plot.subtitle = element_text(size = rel(1.05), hjust = 0, margin = margin(b = 1.5)), plot.margin = margin(2, 4, 2, 2))
  }
  if (lado_a_lado)   # slides: as duas aplicações numa linha
    return((painel("fletcher", "crit", TRUE) | painel("fletcher", "rms", FALSE) | painel("hotspot3d", "crit", TRUE) | painel("hotspot3d", "rms", FALSE)) +
             plot_layout(guides = "collect") & theme(legend.position = "bottom", legend.box = "horizontal", legend.box.spacing = unit(2, "pt")))
  ((painel("fletcher", "crit", TRUE) | painel("fletcher", "rms", FALSE)) / (painel("hotspot3d", "crit", TRUE) | painel("hotspot3d", "rms", FALSE))) +
    plot_layout(heights = c(sum(ord$application == "fletcher"), sum(ord$application == "hotspot3d")), guides = "collect") &
    theme(legend.position = "bottom", legend.box = "vertical", legend.spacing.y = unit(0, "pt"), legend.box.spacing = unit(2, "pt"))
}

# ---- Qual estratégia escolher: a mais rápida para cada tolerância de erro -----------------------------------------------------
# Para cada GPU, carga e tolerância, a estratégia mais rápida cujo erro cabe na tolerância, com o ganho sobre o FP64. É a
# fronteira de custo e erro lida ao contrário, nas oito cargas de uma vez. Empates dentro da margem registrada de 5% ficam
# com a mais exata, e um degrau que melhora o erro menos de duas vezes não conta. Vizinhas da mesma solução viram uma região.
SOLUCOES <- c(fp16nd = "16 bits", fp16ndsr = "16 bits", fp16ndk = "16 bits", fp16t32 = "16 bits", fp16c = "16 bits", fp16wsr = "16 bits",
              bf16 = "16 bits", bf16nd = "16 bits", fp32 = "FP32", fp32diff = "FP32", fp32nd = "FP32", fp32d = "FP32", fp32dc = "FP32",
              fp32dsr = "FP32", dw32 = "Double-word", fp64 = "FP64 nativo")
CORES_SOLUCAO <- c(`16 bits` = "#009E73", FP32 = "#D55E00", `Double-word` = "#56B4E9", `FP64 nativo` = "#0072B2")
decisao <- function(res) {
  erro <- res$pareto %>% filter(precision != "fp64") %>%
    transmute(application, precision, workload_id, aprovada, erro = ifelse(application == "fletcher", erro_l2, erro))
  gh <- le_csv(file.path(GH200, "fidelidade_entre_arquiteturas.csv")) %>%
    group_by(precision = estrategia, workload_id = carga_de_validacao(rep("fletcher", length(carga)), carga)) %>%
    summarise(erro_gh = median(as.numeric(l2_p_gh200)), .groups = "drop")
  d <- razoes_gpus(res, "fp64") %>% filter(precision != "fp64") %>% inner_join(erro, by = c("application", "precision", "workload_id")) %>%
    left_join(gh, by = c("precision", "workload_id")) %>%
    mutate(erro = ifelse(gpu == "GH200" & !is.na(erro_gh), erro_gh, erro)) %>% filter(is.finite(erro)) %>%
    select(gpu, application, workload_id, precision, custo = razao, erro)
  d <- bind_rows(d, d %>% distinct(gpu, application, workload_id) %>% mutate(precision = "fp64", custo = 1, erro = 0))
  d %>% group_by(gpu, application, workload_id) %>% group_modify(function(g, k) {
    out <- NULL
    for (e in sort(unique(g$erro), decreasing = TRUE)) {
      s <- g %>% filter(erro <= e); m <- s %>% filter(custo <= min(custo) * 1.05) %>% slice_min(erro, n = 1, with_ties = FALSE)
      if (is.null(out) || (m$precision != last(out$precision) && m$erro < last(out$erro) / 2)) out <- bind_rows(out, m)
    }
    out
  }) %>% ungroup() %>% mutate(solucao = unname(SOLUCOES[precision]))
}
# Leitura direta, com valores reais: as candidatas em ordem de tempo, o tempo de cada uma na maior carga e, ao lado, o erro
# final nas oito cargas. Vale a primeira linha cujo erro se aceita.
# larguras: das colunas de tempo, dos números e do erro (o slide alarga a dos números).
escolha_figura <- function(res, ex, erro_metodo, ord, lado_a_lado = FALSE, base = 8, larguras = c(1, 0.55, 1)) {
  cand <- ord %>% select(application, precision, nome)   # todas as estratégias do experimento de tempo
  indicada <- c(fletcher = "fp32", hotspot3d = "fp32dsr")
  maior <- c(fletcher = "fl-tti-c536-a16-t0.5", hotspot3d = "hs3d-1024x1024x256-s5000")
  fp32 <- ex %>% distinct(gpu, application, workload_id, bloco, t_ref) %>% mutate(precision = "fp32", t = t_ref)
  tp <- bind_rows(ex, fp32) %>% filter(workload_id == maior[application]) %>% inner_join(cand, by = c("application", "precision"))
  er <- res$pareto %>% transmute(application, precision, workload_id, aprovada = aprovada %in% TRUE, erro = ifelse(application == "fletcher", erro_l2, erro)) %>%
    inner_join(cand, by = c("application", "precision"))
  stopifnot(setequal(paste(tp$application, tp$precision), paste(cand$application, cand$precision)))
  # a faixa amarela marca a mais rápida, na RTX 4090, entre as estratégias aprovadas em todas as cargas
  todas <- er %>% filter(precision != "fp64") %>% group_by(application, precision) %>% filter(all(aprovada)) %>% distinct(application, precision) %>%
    inner_join(tp %>% filter(gpu == GPU_E3) %>% group_by(application, precision) %>% summarise(m = median(t), .groups = "drop"), by = c("application", "precision")) %>%
    group_by(application) %>% slice_min(m, n = 1) %>% ungroup()
  stopifnot(identical(indicada[todas$application], setNames(todas$precision, todas$application)))
  painel <- function(a) {
    o <- tp %>% filter(application == a, gpu == GPU_E3) %>% group_by(nome, precision) %>% summarise(m = median(t), .groups = "drop") %>% arrange(desc(m))
    faixa <- tibble(y = which(o$precision == indicada[[a]]))
    niv <- function(d) d %>% filter(application == a) %>% mutate(nome = factor(nome, levels = o$nome))
    med <- tp %>% niv() %>% group_by(nome, gpu) %>% summarise(m = median(t), .groups = "drop")
    # a faixa começa em 0, que nos eixos log (o tempo e o erro) é a borda esquerda
    destaque <- function() geom_rect(data = faixa, aes(ymin = y - 0.5, ymax = y + 0.5, xmin = 0, xmax = Inf), inherit.aes = FALSE, fill = "#FFF3C4")
    t <- tema(base = base, plot.subtitle = element_text(size = rel(1.05), hjust = 0, margin = margin(b = 2)), panel.grid.major.y = element_blank(), panel.grid.minor = element_blank())
    cores_arq <- list(scale_colour_manual(values = CORES_ARQ, name = NULL, drop = FALSE, limits = names(CORES_ARQ)),
                      scale_fill_manual(values = CORES_ARQ, name = NULL, drop = FALSE, limits = names(CORES_ARQ)))
    p1 <- ggplot(tp %>% niv(), aes(t, nome, colour = gpu, fill = gpu)) + scale_y_discrete(limits = o$nome) + destaque() +
      geom_boxplot(aes(group = interaction(nome, gpu)), width = 0.7, linewidth = 0.45, alpha = 0.6, position = "identity", outlier.size = 0.4, key_glyph = "boxplot", show.legend = TRUE) +
      scale_x_log10(labels = num_br(accuracy = 1), breaks = c(5, 10, 20, 50, 100, 200, 500), expand = expansion(mult = 0.06)) + cores_arq +
      labs(x = "Tempo na maior carga (s, log)", y = NULL, subtitle = paste0(APLICACOES[[a]], " ", rotulo_carga(maior[[a]]))) +
      t + theme(axis.text.y = element_text(size = rel(0.82)))
    # as medianas em segundos, uma coluna por GPU, ao lado das caixas
    colunas <- if (a == "fletcher") names(CORES_ARQ) else GPU_E3
    pn <- ggplot(med, aes(factor(gpu, levels = names(CORES_ARQ)), nome)) + scale_y_discrete(limits = o$nome) +
      geom_rect(data = faixa, aes(ymin = y - 0.5, ymax = y + 0.5, xmin = -Inf, xmax = Inf), inherit.aes = FALSE, fill = "#FFF3C4") +
      geom_text(aes(label = s2(m), colour = gpu), size = (base - 2.2) / ggplot2::.pt, family = FIG_FONT, show.legend = FALSE) +
      scale_x_discrete(limits = names(CORES_ARQ), labels = function(b) ifelse(b %in% colunas, b, ""), position = "top") +
      scale_colour_manual(values = CORES_ARQ, guide = "none") + labs(x = NULL, y = NULL) +
      tema(base = base, axis.text.y = element_blank(), axis.ticks = element_blank(), panel.grid.major = element_blank(), panel.grid.major.x = element_blank(), panel.grid.major.y = element_blank(), panel.grid.minor = element_blank(), panel.border = element_blank(), axis.line = element_blank(), axis.text.x.top = element_text(size = rel(0.75)))
    lim <- if (a == "fletcher") list(x = erro_metodo, lab = "erro do passo\nde tempo") else list(x = 1e-3, lab = "limite:\n0,001 K")
    # um ponto por estratégia: o pior erro entre as oito cargas, cheio se a estratégia passa no critério em todas elas (a regra da
    # escolha: se o pior caso passa, todas passam)
    pior <- er %>% niv() %>% filter(precision != "fp64") %>% group_by(nome) %>%
      summarise(aprovada = all(aprovada), erro = if (all(is.na(erro))) NA_real_ else max(erro, na.rm = TRUE), .groups = "drop")
    p2 <- ggplot(pior, aes(erro, nome)) + scale_y_discrete(limits = o$nome) + destaque() +
      geom_vline(xintercept = lim$x, linetype = "22", linewidth = 0.4, colour = "grey20") +
      annotate("text", x = lim$x, y = 1, label = lim$lab, hjust = 1.08, vjust = 0.2, lineheight = 0.9, size = (base - 2) / ggplot2::.pt, family = FIG_FONT, colour = "grey20") +
      geom_point(aes(fill = aprovada), shape = 21, colour = "grey15", stroke = 0.35, size = 1.7) +
      scale_fill_manual(values = c(`TRUE` = "grey15", `FALSE` = "white"), labels = c(`TRUE` = "aprovada nas oito cargas", `FALSE` = "reprovada em alguma"), name = NULL, limits = c("TRUE", "FALSE")) +
      scale_x_log10(labels = label_log(base = 10), breaks = 10^c(-12, -6, 0), limits = if (a == "fletcher") c(1e-16, 3) else c(1e-14, 3e4)) +
      labs(x = if (a == "fletcher") "Pior erro\n(L2 relativo, log)" else "Pior erro\n(K, log)", y = NULL, subtitle = " ") +
      t + theme(axis.text.y = element_blank(), axis.ticks.y = element_blank(), axis.title.x = element_text(lineheight = 0.9))
    list(p1, pn, p2)
  }
  arranjo <- if (lado_a_lado) wrap_plots(c(painel("fletcher"), painel("hotspot3d")), nrow = 1, widths = rep(larguras, 2)) else
    wrap_plots(c(painel("fletcher"), painel("hotspot3d")), ncol = 3, widths = larguras,
               heights = c(sum(ord$application == "fletcher"), sum(ord$application == "hotspot3d")))
  arranjo + plot_layout(guides = "collect") &
    theme(legend.position = "bottom", legend.box = "horizontal", legend.box.spacing = unit(2, "pt"), legend.key.size = unit(7, "pt"))
}

# Erro do passo de tempo do próprio método (V06b, RMS em 184³) na métrica do mapa: dividido pelo RMS da referência.
erro_relativo_metodo <- function() {
  disc <- le_csv(DISCRETIZACAO) %>% filter(application == "fletcher", field == "p") %>% pull(time_rmse) %>% as.numeric()
  f <- map_dfr(FIDELIDADE, function(d) le_csv(file.path(d, "fidelity", "summary.csv"))) %>%
    filter(application == "fletcher", load == "c184", strategy == "bf16", exit_code == "0")
  disc / median(as.numeric(f$p_rmse) / as.numeric(f$p_relative_l2_error))
}

# ---- Gravação -----------------------------------------------------------------------------------------------------------
roda_figuras <- function(res, rod) sem_aviso_log({
  ord <- ordem_estrategias(res)
  ex <- execucoes_fp32(rod)
  confere_execucoes(res, ex)
  desvio <- ex %>% group_by(gpu, application, precision, workload_id) %>% summarise(d = max(abs(razao / median(razao) - 1)), .groups = "drop")
  if (max(desvio$d) > 0.06) stop("o texto deixou de valer: as execuções variam poucos por cento")
  save_figure(tempos_figura(ord, ex), "tempos", LARGURA, 7.1)
  save_figure(custo_figura(res, ord, ex), "custo", LARGURA, 3.5)
  save_figure(curvas_figura(dados_curvas(res, ex, rod)), "curvas", LARGURA, 6.78)
  save_figure(residuos_figura(rod), "residuos", LARGURA, 1.75)
  save_figure(memoria_figura(res, rod), "memoria", LARGURA, 2.75)
  save_figure(fidelidade_figura(res, ord), "fidelidade", LARGURA, 7.0)
  dec <- decisao(res)
  write_table(dec, SAIDA_DADOS, "decisao")
  save_figure(escolha_figura(res, ex, erro_relativo_metodo(), ord), "escolha", LARGURA, 6.95)
  # Valores medidos por trás das frases do texto; o texto não os cita mais, mas eles ficam em tabelas/numeros.tex.
  fp32 <- ex %>% distinct(gpu, application, workload_id, bloco, t_ref) %>% mutate(precision = "fp32", t = t_ref)
  med <- function(g, s, w) { x <- bind_rows(ex, fp32) %>% filter(gpu == g, precision == s, workload_id == w); stopifnot(nrow(x) >= 10); median(x$t) }
  tm <- function(g, s, w) s2(med(g, s, w))
  f <- "fl-tti-c536-a16-t0.5"; h8 <- "hs3d-1024x1024x8-s5000"; h256 <- "hs3d-1024x1024x256-s5000"
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  garante(abs(med("GH200", "fp32", f) / med(GPU_E3, "fp32", f) - 1) < 0.05, "na maior carga do Fletcher, o FP32 leva quase o mesmo tempo na GH200 e na RTX 4090")
  garante(abs(med(GPU_E3, "fp32dsr", h256) / med(GPU_E3, "fp32", h256) - 1) < 0.03, "na maior carga do HotSpot3D, o FP32 com incremento e SR leva o mesmo tempo do FP32")
  garante(between(med(GPU_E3, "fp32dsr", h256) / med(GPU_E3, "fp64", h256), 0.42, 0.55), "na maior carga do HotSpot3D, o FP32 com incremento e SR leva metade do tempo do FP64")
  list(dec = dec, numeros = list(TFlTrintaRtx = tm(GPU_E3, "fp32", f), TFlTrintaGh = tm("GH200", "fp32", f), TFlSessentaRtx = tm(GPU_E3, "fp64", f),
    TFlSessentaGh = tm("GH200", "fp64", f), TFlDezesseisRtx = tm(GPU_E3, "fp16nd", f), THsTrintaOito = tm(GPU_E3, "fp32", h8), THsDezesseisOito = tm(GPU_E3, "fp16c", h8),
    THsTrintaGr = tm(GPU_E3, "fp32", h256), THsDezesseisGr = tm(GPU_E3, "fp16c", h256), THsSessentaGr = tm(GPU_E3, "fp64", h256)))
})
