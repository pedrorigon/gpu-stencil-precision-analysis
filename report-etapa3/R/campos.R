# Imagens do estado de cada estratégia, como as Figuras 21 e 22 da Etapa 2. As amostras vêm das três rodadas de validação
# das estratégias da Etapa 3 no tupi1 (alocação 843694, passos 4 a 6; validations/etapa3-strategies/README.md): o mesmo
# plano, no mesmo passo, para todas as estratégias. Entre a última rodada (bac2135) e a revisão do E3 (5025528) só mudaram
# metadados de integração, nenhum kernel; a terceira rodada conferiu os campos idênticos bit a bit aos das anteriores.
#   Fletcher 248³: pressão no plano xz que passa pela fonte, em t = 0,40 s (400 passos).
#   HotSpot3D 512×512×8: temperatura na camada z = 4, depois de 5.000 passos.
# Quando uma estratégia aparece em mais de uma rodada, vale a mais recente; a referência FP64 é a da primeira rodada
# (validations/_tools/etapa3_merge_fields.py).

CAMPOS_RODADAS <- file.path(ROOT, "validations", "raw-output", "etapa3-dev", "tupi1",
                            c("e3a-843694-4", "e3b-843694-5", "e3c-843694-6"))

# Rótulos das estratégias que ficaram fora do fatorial (os das 65 do E3 vêm do CATALOGO).
FORA_DO_FATORIAL <- tibble::tribble(
  ~application, ~precision, ~nome, ~grupo,
  "fletcher", "emue4m3", "E4M3 emulado", "8 bits",
  "fletcher", "emue5m2", "E5M2 emulado", "8 bits",
  "fletcher", "tce4m3", "TC E4M3", "8 bits",
  "fletcher", "tce5m2", "TC E5M2", "8 bits",
  "fletcher", "bfp8tce4m3", "TC E4M3 + escala por bloco", "8 bits",
  "fletcher", "bfp8tc16", "TC E4M3 por bloco, produto FP16", "8 bits",
  "fletcher", "i16q12", "Q12 em 16 bits", "16 bits",
  "fletcher", "i16q12sr", "Q12 em 16 bits + SR", "16 bits",
  "hotspot3d", "emue4m3", "E4M3 emulado", "8 bits",
  "hotspot3d", "emue5m2", "E5M2 emulado", "8 bits",
  "hotspot3d", "emufp6", "E3M2 emulado", "8 bits",
  "hotspot3d", "emufp4", "E2M1 emulado", "8 bits",
  "hotspot3d", "tce4m3", "TC E4M3", "8 bits",
  "hotspot3d", "tce5m2", "TC E5M2", "8 bits",
  "hotspot3d", "fp16", "FP16", "16 bits",
  "hotspot3d", "bf16", "BF16", "16 bits",
  "hotspot3d", "fp16a32", "FP16 + soma FP32", "16 bits",
  "hotspot3d", "bf16a32", "BF16 + soma FP32", "16 bits",
  "hotspot3d", "bf16c", "BF16 + Inc centrado comp.", "16 bits",
  "hotspot3d", "tcbf16", "TC BF16", "16 bits",
  "hotspot3d", "emue6m9", "E6M9 emulado", "16 bits")

# Diretório da amostra de cada (aplicação, estratégia): a rodada mais recente, salvo a referência.
amostras_campo <- function() {
  achadas <- list()
  for (r in CAMPOS_RODADAS) for (app in names(APLICACOES)) {
    base <- file.path(r, "fields", app)
    for (s in list.dirs(base, recursive = FALSE, full.names = FALSE)) {
      if (!file.exists(file.path(base, s, "manifest.json"))) next
      chave <- paste(app, s)
      if (s == "fp64" && !is.null(achadas[[chave]])) next
      achadas[[chave]] <- file.path(base, s)
    }
  }
  tibble(chave = names(achadas), dir = unlist(achadas)) %>%
    tidyr::separate(chave, c("application", "precision"), sep = " ")
}

# Valores de 16 bits a partir dos bits (IEEE binary16 ou bfloat16), com subnormais, infinitos e NaN.
decodifica_16 <- function(u, tipo) {
  e_bits <- if (tipo == "f16") 5L else 8L
  m_bits <- 15L - e_bits
  vies <- 2^(e_bits - 1) - 1
  sinal <- ifelse(bitwAnd(u, 0x8000L) > 0, -1, 1)
  e <- bitwAnd(bitwShiftR(u, m_bits), 2L^e_bits - 1L)
  mant <- bitwAnd(u, 2L^m_bits - 1L) / 2^m_bits
  v <- ifelse(e == 0, 2^(1 - vies) * mant, 2^(e - vies) * (1 + mant))
  v[e == 2^e_bits - 1] <- ifelse(mant[e == 2^e_bits - 1] == 0, Inf, NaN)
  sinal * v
}

# Plano das figuras no último passo gravado: Fletcher, xz[nz][nx]; HotSpot3D, xy[ny][nx]. Devolve uma matriz com as
# linhas na ordem do arquivo (z no Fletcher, y no HotSpot3D) e x nas colunas.
le_plano <- function(dir, passo = NULL) {
  m <- jsonlite::fromJSON(file.path(dir, "manifest.json"))
  if (is.null(passo)) passo <- max(m$steps)
  if (!passo %in% m$steps) stop("passo sem amostra: ", passo, " em ", dir)
  arq <- file.path(dir, sprintf("step_%08d.bin", passo))
  tam <- switch(m$dtype, f32 = 4L, f64 = 8L, f16 = 2L, bf16 = 2L, stop("tipo de amostra inesperado: ", m$dtype))
  v <- if (tam >= 4) readBin(arq, "numeric", n = file.size(arq) / tam, size = tam, endian = "little") else
    decodifica_16(readBin(arq, "integer", n = file.size(arq) / 2, size = 2, signed = FALSE, endian = "little"), m$dtype)
  if (grepl("^fletcher", m$schema)) {
    ini <- m$nx * m$ny
    plano <- matrix(v[ini + seq_len(m$nz * m$nx)], nrow = m$nz, ncol = m$nx, byrow = TRUE)
  } else {
    plano <- matrix(v[seq_len(m$ny * m$nx)], nrow = m$ny, ncol = m$nx, byrow = TRUE)
  }
  attr(plano, "passo") <- passo
  plano
}

# Reduz a matriz por blocos f×f (média para o campo, máximo para a diferença), para que cada painel tenha poucos pixels.
reduz <- function(m, f, fun = c("media", "maximo")) {
  fun <- match.arg(fun)
  if (f == 1) return(m)
  nr <- nrow(m) %/% f; nc <- ncol(m) %/% f
  blocos <- unlist(lapply(0:(f - 1), function(a) lapply(0:(f - 1), function(b)
    m[seq(1 + a, by = f, length.out = nr), seq(1 + b, by = f, length.out = nc), drop = FALSE])), recursive = FALSE)
  if (fun == "maximo") Reduce(pmax, blocos) else Reduce(`+`, blocos) / length(blocos)
}
para_df <- function(m) tibble(x = rep(seq_len(ncol(m)), each = nrow(m)), y = rep(seq_len(nrow(m)), times = ncol(m)), v = as.vector(m))

# Tabela longa com o campo e a diferença absoluta para o FP64 de cada estratégia de uma aplicação.
campos_app <- function(app, amostras, fator = 1) {
  a <- amostras %>% filter(application == app)
  ref <- le_plano(a$dir[a$precision == "fp64"])
  purrr::map_dfr(seq_len(nrow(a)), function(i) {
    p <- le_plano(a$dir[i])
    if (!identical(dim(p), dim(ref)) || attr(p, "passo") != attr(ref, "passo")) stop("amostra incompatível: ", a$dir[i])
    campo <- para_df(reduz(p, fator, "media"))
    dif <- para_df(reduz(abs(p - ref), fator, "maximo"))
    tibble(application = app, precision = a$precision[i], x = campo$x, y = campo$y, campo = campo$v, dif = dif$v)
  })
}

# ---- Figuras: estado e diferença lado a lado ------------------------------------------------------------------------------
# Cada painel junta duas imagens da mesma estratégia, o estado e a diferença absoluta para o FP64, já convertidas em cores:
# assim cada estratégia ocupa um só painel, com um só rótulo, e as duas escalas ficam na legenda.
cor_divergente <- function(v, lim) {
  f <- scales::gradient_n_pal(c(DIVERGENTE[["rapida"]], "white", DIVERGENTE[["lenta"]]))
  f((pmin(pmax(v, -lim), lim) + lim) / (2 * lim))
}
cor_seq <- function(v, lim, opcao) scales::gradient_n_pal(viridisLite::viridis(256, option = opcao))((pmin(pmax(v, lim[1]), lim[2]) - lim[1]) / diff(lim))
ESCALAS_CAMPO <- list(
  fletcher = list(dif = c(-12, -2), un = "unid. do solver", estado = "Pressão"),
  hotspot3d = list(dif = c(-12, 1), un = "K", estado = "Temperatura (K)"))

pinta <- function(d, app) {
  e <- ESCALAS_CAMPO[[app]]
  ref <- d$campo[d$precision == "fp64"]
  lim <- if (app == "fletcher") max(abs(ref)) else range(d$campo[is.finite(d$campo)])
  d %>% mutate(cor_estado = if (app == "fletcher") cor_divergente(campo, lim) else cor_seq(campo, lim, "inferno"),
               cor_dif = ifelse(precision == "fp64", "#F4F4F4", cor_seq(log10(pmax(dif, 1e-300)), e$dif, "viridis")))
}
barra <- function(titulo, cores, marcas, rotulos) {
  n <- length(cores)
  ggplot(tibble(x = seq_len(n), c = cores), aes(x, 1, fill = c)) + geom_raster() + scale_fill_identity() +
    scale_x_continuous(breaks = marcas * (n - 1) + 1, labels = rotulos, expand = c(0, 0)) + scale_y_continuous(expand = c(0, 0)) +
    labs(x = NULL, y = NULL, subtitle = titulo) +
    tema(base = 7) + theme(axis.text.y = element_blank(), axis.ticks.y = element_blank(), panel.grid = element_blank(), panel.border = element_blank(),
                           plot.subtitle = element_text(size = rel(0.95), hjust = 0.5, margin = margin(b = 1)), plot.margin = margin(1, 16, 1, 16))
}
legendas_campo <- function(d, app) {
  e <- ESCALAS_CAMPO[[app]]
  t <- seq(0, 1, length.out = 200)
  ref <- d$campo[d$precision == "fp64"]
  if (app == "fletcher") {
    lim <- max(abs(ref)); a <- barra(e$estado, cor_divergente(-lim + 2 * lim * t, lim), c(0, 0.5, 1), c("−", "0", "+"))
  } else {
    lim <- range(d$campo[is.finite(d$campo)]); m <- pretty(lim, 4); m <- m[m > lim[1] & m < lim[2]]
    a <- barra(e$estado, cor_seq(lim[1] + diff(lim) * t, lim, "inferno"), (m - lim[1]) / diff(lim), m)
  }
  b <- seq(e$dif[1], e$dif[2] - e$dif[2] %% 2, by = 2)
  list(a, barra(paste0("Diferença para o FP64 (", e$un, ", escala log)"), cor_seq(e$dif[1] + diff(e$dif) * t, e$dif, "viridis"),
                (b - e$dif[1]) / diff(e$dif), parse(text = paste0("10^", b))))
}
# Estado e diferença num só painel: lado a lado (grade do apêndice) ou um sobre o outro (figura do texto).
figura_pares <- function(d, nomes, ncol, quebra, empilha = FALSE) {
  nx <- max(d$x); ny <- max(d$y); vao <- ceiling(0.04 * nx)
  l <- bind_rows(d %>% transmute(precision, x, y, cor = cor_estado),
                 d %>% transmute(precision, x = x + if (empilha) 0 else nx + vao, y = y + if (empilha) ny + vao else 0, cor = cor_dif),
                 # o vão entre as duas imagens, em branco, mantém a grade de pixels regular
                 (if (empilha) tidyr::expand_grid(precision = unique(d$precision), x = seq_len(nx), y = ny + seq_len(vao)) else
                   tidyr::expand_grid(precision = unique(d$precision), x = nx + seq_len(vao), y = seq_len(ny))) %>% mutate(cor = "white")) %>%
    mutate(nome = factor(nomes[precision], levels = unname(nomes)))
  ggplot(l, aes(x, y, fill = cor)) + geom_raster() + scale_fill_identity() +
    facet_wrap(~ nome, ncol = ncol, labeller = label_wrap_gen(width = quebra)) +
    scale_y_reverse(expand = c(0, 0)) + scale_x_continuous(expand = c(0, 0)) + coord_equal() + labs(x = NULL, y = NULL) +
    tema(base = 7) + theme(axis.text = element_blank(), axis.ticks = element_blank(), panel.grid = element_blank(), panel.border = element_blank(),
                           panel.spacing.x = unit(4, "pt"), panel.spacing.y = unit(1, "pt"), strip.text = element_text(size = rel(0.88), margin = margin(1, 0, 1, 0), vjust = 0),
                           strip.clip = "off")
}
# Só a diferença para o FP64, uma imagem por estratégia (visão geral dos slides): a mesma cor e a mesma escala das Figuras 14 e 15.
figura_diferencas <- function(d, nomes, ncol, quebra = 14, base = 7) {
  l <- d %>% transmute(precision, x, y, cor = cor_dif) %>% mutate(nome = factor(nomes[precision], levels = unname(nomes)))
  ggplot(l, aes(x, y, fill = cor)) + geom_raster() + scale_fill_identity() +
    facet_wrap(~ nome, ncol = ncol, labeller = label_wrap_gen(width = quebra)) +
    scale_y_reverse(expand = c(0, 0)) + scale_x_continuous(expand = c(0, 0)) + coord_equal() + labs(x = NULL, y = NULL) +
    tema(base = base) + theme(axis.text = element_blank(), axis.ticks = element_blank(), panel.grid = element_blank(), panel.border = element_blank(),
                              panel.spacing.x = unit(3, "pt"), panel.spacing.y = unit(1, "pt"), strip.text = element_text(size = rel(0.8), lineheight = 0.85, margin = margin(1, 0, 1, 0), vjust = 0),
                              strip.clip = "off")
}
nomes_campo <- function(app, ord) {
  e3 <- ord %>% filter(application == app); fora <- FORA_DO_FATORIAL %>% filter(application == app)
  ref <- e3$precision == "fp64"
  c(setNames("FP64 (referência)", "fp64"), setNames(e3$nome[!ref], e3$precision[!ref]), setNames(paste(fora$nome, "†"), fora$precision))
}
roda_campos <- function(res) sem_aviso_log({
  ord <- ordem_estrategias(res)
  amostras <- amostras_campo()
  falta <- anti_join(CATALOGO %>% select(application, precision), amostras, by = c("application", "precision"))
  if (nrow(falta)) stop("estratégias do E3 sem amostra de campo: ", paste(falta$precision, collapse = ", "))
  d <- map(setNames(names(APLICACOES), names(APLICACOES)), function(app) {
    nomes <- nomes_campo(app, ord)
    x <- campos_app(app, amostras %>% filter(precision %in% names(nomes)), fator = if (app == "fletcher") 1 else 2) %>% pinta(app)
    if (!setequal(unique(x$precision), names(nomes))) stop("grade de campos incompleta: ", app)
    x
  })
  grade <- function(app, altura) {
    # no tamanho impresso, um pixel a cada dois basta
    x <- d[[app]] %>% filter(x %% 2 == 1, y %% 2 == 1) %>% mutate(x = (x + 1) / 2, y = (y + 1) / 2)
    p <- figura_pares(x, nomes_campo(app, ord), 6, 17)
    save_figure((p / wrap_plots(legendas_campo(d[[app]], app), nrow = 1)) + plot_layout(heights = c(altura - 0.4, 0.09)), paste0("campos_", app), LARGURA, altura)
  }
  grade("fletcher", 5.6); grade("hotspot3d", 6.2)
  # Resumo das imagens e as guardas das frases do texto sobre elas.
  resumo <- bind_rows(d) %>% group_by(application, precision) %>%
    summarise(max_dif = max(dif), minimo = min(campo), maximo = max(campo), media = mean(campo), .groups = "drop")
  write_table(resumo, SAIDA_DADOS, "campos_resumo")
  r <- function(app, s, col = "max_dif") resumo[[col]][resumo$application == app & resumo$precision %in% s]
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  f64 <- CATALOGO$precision[CATALOGO$classe == "FP64 e emulações" & CATALOGO$precision != "fp64"]
  garante(c(r("fletcher", f64) < 1e-12, r("hotspot3d", f64) < 1e-9), "emulações de FP64 indistinguíveis da referência nas imagens")
  garante(between(r("hotspot3d", "fp32"), 1e-3, 0.1), "FP32 do HotSpot3D erra centésimos de kelvin")
  garante(r("hotspot3d", "fp32dsr") < 1e-3, "incremento com SR abaixo de um milésimo de kelvin")
  garante(r("hotspot3d", CATALOGO$precision[CATALOGO$application == "hotspot3d" & CATALOGO$classe == "16 bits"]) >= 0.1,
          "estados de 16 bits erram de décimos a dezenas de kelvins")
  garante(r("hotspot3d", "i16q12", "media") - r("hotspot3d", "fp64", "media") < -5, "o Q12 termina vários kelvins abaixo da referência")
  garante(min(r("fletcher", c("bf16", "bf16nd"))) > 5 * max(r("fletcher", c("fp16nd", "fp16ndsr"))), "BF16 erra bem mais que FP16 no Fletcher")
  fora <- FORA_DO_FATORIAL$precision[FORA_DO_FATORIAL$application == "hotspot3d"]
  garante(r("hotspot3d", fora, "maximo") < r("hotspot3d", "fp64", "minimo"), "as excluídas do HotSpot3D ficam abaixo de toda a temperatura final")
  inicio <- mean(le_plano(amostras$dir[amostras$application == "hotspot3d" & amostras$precision == "fp64"], passo = 0))
  garante(r("hotspot3d", "fp64", "media") - inicio > 30, "a referência esquenta dezenas de kelvins")
  invisible(TRUE)
})
