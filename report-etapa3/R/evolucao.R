# Propagação do erro ao longo dos passos, em valor absoluto e em ULP do formato em que cada estratégia guarda o estado. As
# amostras vêm da validação precision-e1a-fields (tupi2, 28/11/2026): o campo de cada estratégia e o da referência FP64, no
# mesmo passo, a cada décimo da simulação. Fletcher 184³ (três planos e um volume) e HotSpot3D 512²×8 (o mesmo).
EVOL_BRUTOS <- Sys.glob(file.path(ROOT, "validations", "raw-output", "precision-e1a-fields", "tupi2", "*", "sessions", "0001", "attempt-0001", "artifacts"))
EVOL_EDICAO <- Sys.glob(file.path(ROOT, "validations", "results", "precision-e1a-fields", "analyses", "*"))
stopifnot(length(EVOL_BRUTOS) == 1, length(EVOL_EDICAO) == 1)

# Nome e marca † das estratégias da validação que não estão no experimento de tempo; as outras levam o nome do catálogo.
NOMES_EVOLUCAO <- tribble(
  ~application, ~precision, ~nome,
  "fletcher", "fp16s", "FP16 no estado", "fletcher", "fp8e4m3s", "E4M3 no estado", "fletcher", "emue4m3", "E4M3 emulado",
  "fletcher", "i16q12", "Q12 em 16 bits", "hotspot3d", "fp16s", "FP16 no estado", "hotspot3d", "bf16", "BF16",
  "hotspot3d", "fp8e4m3s", "E4M3 no estado", "hotspot3d", "fp16d", "FP16 + Inc", "hotspot3d", "fp16dsr", "FP16 + Inc + SR",
  "hotspot3d", "emue4m3", "E4M3 emulado")
# Formato em que cada estratégia guarda o estado, como o contrato numérico de cada execução o grava: bits de significando além do
# primeiro (m) e menor expoente normal (emin), ou o quantum do ponto fixo. A palavra dupla e o par de FP16 contam com 48 e 22 bits
# de significando.
FORMATOS_ULP <- tribble(
  ~formato, ~m, ~emin, ~quantum,
  "fp64", 52, -1022, NA, "fp32", 23, -126, NA, "fp16", 10, -14, NA, "bf16", 7, -126, NA,
  "fp8-e4m3", 3, -6, NA, "logical-e4m3", 3, -6, NA, "dw32", 47, -126, NA, "fp16+fp16-residual", 21, -14, NA,
  "i16q12", NA, NA, 2^-12)
CORES_EVOLUCAO <- c(CORES_CLASSE, `8 bits` = "#8C8C8C")

# Distância entre valores vizinhos (1 ULP) em torno de y, na unidade do campo. No HotSpot3D, alguns estados são guardados deslocados
# e escalados (valor = deslocamento + guardado × passo): o ULP é o do valor guardado, convertido de volta.
ulp_estado <- function(y, formato, passo = 1, deslocamento = 0) {
  f <- FORMATOS_ULP[FORMATOS_ULP$formato == formato, ]
  if (nrow(f) != 1) stop("formato sem ULP definido: ", formato)
  if (!is.na(f$quantum)) return(rep(f$quantum * passo, length(y)))
  2^(pmax(floor(log2(abs((y - deslocamento) / passo))), f$emin) - f$m) * passo
}
ulp <- function(x, formato) ulp_estado(x, c(f64 = "fp64", f32 = "fp32", f16 = "fp16", bf16 = "bf16")[[formato]])

# Formato, codificação e nome de cada estratégia, lidos do resultado da própria execução.
meta_evolucao <- function(corr) {
  m <- corr %>% filter(precision != "fp64") %>% select(application, precision, run_dir) %>%
    pmap_dfr(function(application, precision, run_dir) {
      cfg <- jsonlite::fromJSON(file.path(EVOL_BRUTOS, run_dir, "candidate", "result.json"), simplifyVector = FALSE)$config
      cod <- cfg$storage_codec
      passo <- if (!is.null(cod$temperature_lsb)) cod$temperature_lsb else if (!is.null(cod$temperature_scale)) 1 / cod$temperature_scale else 1
      tibble(application, precision, formato = cfg$numerical_contract$storage_format, passo = passo,
             deslocamento = if (is.null(cod$temperature_offset)) 0 else cod$temperature_offset)
    })
  m %>% left_join(CATALOGO %>% transmute(application, precision, nome_cat = nome, classe = as.character(classe)), by = c("application", "precision")) %>%
    left_join(NOMES_EVOLUCAO, by = c("application", "precision")) %>%
    mutate(fora = is.na(nome_cat), nome = ifelse(fora, paste(nome, "†"), nome_cat),
           classe = ifelse(!fora, classe, ifelse(grepl("e4m3", formato), "8 bits", "16 bits"))) %>% select(-nome_cat)
}

# FP8 E4M3 (variante FN da OCP, a das GPUs NVIDIA): sinal, 4 bits de expoente com viés 7 e 3 de mantissa, sem infinito.
decodifica_e4m3 <- function(b) {
  e <- bitwAnd(bitwShiftR(b, 3L), 15L); m <- bitwAnd(b, 7L)
  v <- ifelse(e == 0, 2^-6 * m / 8, 2^(e - 7) * (1 + m / 8))
  v[e == 15 & m == 7] <- NaN
  ifelse(bitwAnd(b, 128L) > 0, -v, v)
}
le_amostra <- function(dir, passo, dtype) {
  arq <- file.path(dir, sprintf("step_%08d.bin", passo))
  if (dtype == "e4m3") return(decodifica_e4m3(readBin(arq, "integer", n = file.size(arq), size = 1, signed = FALSE)))
  tam <- c(f32 = 4L, f64 = 8L, f16 = 2L, bf16 = 2L)[[dtype]]
  if (tam >= 4) readBin(arq, "numeric", n = file.size(arq) / tam, size = tam, endian = "little") else
    decodifica_16(readBin(arq, "integer", n = file.size(arq) / 2, size = 2, signed = FALSE, endian = "little"), dtype)
}

dados_evolucao <- function() {
  snap <- jsonlite::fromJSON(file.path(EVOL_EDICAO, "snapshot.json"), simplifyVector = FALSE)
  for (f in c("native/runs_all.csv", "native/evolution_all.csv"))
    if (!identical(snap$outputs[[f]], sha256_file(file.path(EVOL_EDICAO, f)))) stop("edição da evolução com hash diferente: ", f)
  corr <- le_csv(file.path(EVOL_EDICAO, "native", "runs_all.csv"))
  meta <- meta_evolucao(corr)
  if (anyNA(meta$nome) || nrow(meta) != 21) stop("estratégias da evolução sem nome ou fora do esperado")
  d <- pmap_dfr(meta %>% select(application, precision, formato, passo, deslocamento), function(application, precision, formato, passo, deslocamento) {
    dir <- file.path(EVOL_BRUTOS, corr$run_dir[corr$application == application & corr$precision == precision])
    stopifnot(length(dir) == 1)
    a <- file.path(dir, c("candidate", "reference"), "states"); m <- map(file.path(a, "manifest.json"), jsonlite::fromJSON)
    stopifnot(identical(m[[1]]$steps, m[[2]]$steps))
    map_dfr(m[[1]]$steps, function(s) {
      x <- le_amostra(a[1], s, m[[1]]$dtype); y <- le_amostra(a[2], s, m[[2]]$dtype); e <- abs(x - y)
      # Onde o campo é quase nulo, o ULP encolhe com ele e perde o sentido: as curvas usam os pontos acima de um décimo do maior
      # valor do passo (as frentes de onda, no Fletcher; todos os pontos, no HotSpot3D). O RMS e o máximo usam todos.
      k <- abs(y) >= 0.1 * max(abs(y)); q <- c(0.05, 0.25, 0.5, 0.75, 0.95); u <- e[k] / ulp_estado(y[k], formato, passo, deslocamento)
      # o erro relativo ao FP64: a diferença dividida pelo valor da referência no mesmo ponto e passo; e o degrau do formato no
      # mesmo valor, também relativo (a resolução do formato ali: um ULP dividido pelo valor)
      r <- e[k] / abs(y[k]); g <- ulp_estado(y[k], formato, passo, deslocamento) / abs(y[k])
      tibble(application, precision, passo = s, rms = sqrt(mean(e^2)), maximo = max(e),
             erro_p5 = quantile(e[k], q[1]), erro_q1 = quantile(e[k], q[2]), erro = quantile(e[k], q[3]), erro_q3 = quantile(e[k], q[4]), erro_p95 = quantile(e[k], q[5]),
             ulp_p5 = quantile(u, q[1]), ulp_q1 = quantile(u, q[2]), ulp = quantile(u, q[3]), ulp_q3 = quantile(u, q[4]), ulp_p95 = quantile(u, q[5]),
             rel_q1 = quantile(r, q[2]), rel = quantile(r, q[3]), rel_q3 = quantile(r, q[4]), degrau = quantile(g, q[3]), zero = mean(x[k] == 0))
    })
  })
  # O RMS recalculado das amostras tem de bater com o que a edição registrou.
  reg <- le_csv(file.path(EVOL_EDICAO, "native", "evolution_all.csv")) %>% filter(field %in% c("p", "temperature")) %>%
    transmute(application, precision, passo = as.numeric(step), reg = as.numeric(rmse))
  chk <- d %>% inner_join(reg, by = c("application", "precision", "passo")) %>% filter(reg > 0)
  if (nrow(chk) < nrow(d) - 12 || max(abs(chk$rms / chk$reg - 1)) > 1e-9) stop("a evolução recalculada não bate com a registrada")
  d <- d %>% filter(passo > 0)
  attr(d, "meta") <- meta
  d
}

# As estratégias com a evolução gravada, reunidas em gráficos de estratégias parecidas: FP64 e 32 bits, 16 bits e 8 bits, em cada
# aplicação, com o erro absoluto e o ULP. Em cada gráfico, a linha liga a mediana dos pontos em cada instante, e a barra vai do 1º ao
# 3º quartil; o nome fica no fim da linha. O eixo é log, porque as estratégias de um grupo diferem em ordens de grandeza.
GRUPOS_EVOLUCAO <- c("FP64 e 32 bits", "16 bits", "8 bits")
grupo_evolucao <- function(classe) factor(ifelse(classe %in% c("FP64 e emulações", "32 bits"), "FP64 e 32 bits", ifelse(classe == "8 bits", "8 bits", "16 bits")),
                                          levels = GRUPOS_EVOLUCAO)
# Marcas do eixo log: potências de 10 quando a faixa passa de uma década; senão, 1, 2 e 5 vezes uma potência.
eixo_log <- function(l) {
  b <- 10^seq(floor(log10(l[1])), ceiling(log10(l[2])))
  if (sum(b >= l[1] & b <= l[2]) < 2) b <- as.vector(outer(c(1, 2, 5), 10^seq(floor(log10(l[1])), ceiling(log10(l[2])))))
  b <- b[b >= l[1] & b <= l[2]]
  if (length(b) > 4) b <- b[seq(1, length(b), by = ceiling(length(b) / 4))]
  b
}
# Números corridos entre 0,001 e 10.000; fora disso, potência de 10 (com o fator, quando não é 1).
rotulo_log <- function(b) {
  ok <- b[!is.na(b)]
  if (length(ok) && all(ok >= 1e-3 & ok <= 1e4)) return(vapply(b, function(v) if (is.na(v)) NA_character_ else formatC(v, format = "fg", digits = 1, decimal.mark = ",", big.mark = "."), ""))
  e <- floor(log10(b) + 1e-9); m <- round(b / 10^e)
  parse(text = ifelse(is.na(b), "''", ifelse(m == 1, paste0("10^", e), paste0(m, "%.%10^", e))))
}
rotulo_ulp <- function(b) vapply(b, function(v) if (is.na(v)) NA_character_ else formatC(v, format = "fg", digits = 1, decimal.mark = ",", big.mark = "."), "")
figura_evolucao <- function(d, base = 7.8, rotulo_pt = 6, paisagem = FALSE, limiar = TRUE) {
  meta <- attr(d, "meta") %>% mutate(grupo = grupo_evolucao(classe))
  fim <- d %>% group_by(application) %>% filter(passo == max(passo)) %>% ungroup() %>% select(application, precision, final = erro)
  meta <- meta %>% inner_join(fim, by = c("application", "precision")) %>% arrange(application, grupo, final) %>%
    group_by(application, grupo) %>% mutate(k = row_number()) %>% ungroup()
  stopifnot(max(meta$k) <= 6)
  painel <- function(a, g, met, primeira_coluna, ultima_linha) {
    m <- meta %>% filter(application == a, grupo == g); n <- nrow(m)
    ult <- max(d$passo[d$application == a])
    x <- d %>% inner_join(m %>% select(application, precision, nome, k), by = c("application", "precision")) %>%
      transmute(k, nome, passo, xx = passo + (k - (n + 1) / 2) * ult / 10 * 0.11,
                med = .data[[met]], q1 = .data[[paste0(met, "_q1")]], q3 = .data[[paste0(met, "_q3")]]) %>%
      mutate(across(c(med, q1, q3), ~ ifelse(.x > 0, .x, NA_real_)))
    lim <- range(log10(c(x$q1, x$q3, x$med)), na.rm = TRUE); lim <- lim + c(-0.06, 0.06) * max(diff(lim), 1)
    ponta <- x %>% filter(passo == ult) %>% mutate(yr = espalha_log(med, lim))
    tem_limiar <- limiar && met == "erro" && a == "hotspot3d" && 10^lim[1] < 1e-3 && 10^lim[2] > 1e-3
    ggplot(x, aes(xx, med, colour = factor(k))) +
      (if (tem_limiar) geom_hline(yintercept = 1e-3, linetype = "22", linewidth = 0.3, colour = "grey30")) +
      geom_errorbar(aes(ymin = q1, ymax = q3), width = 0, linewidth = 0.45, alpha = 0.75) +
      geom_line(aes(group = k), linewidth = 0.4, alpha = 0.9) +
      geom_point(aes(fill = factor(k), shape = factor(k)), colour = "white", stroke = 0.2, size = 1.25) +
      geom_segment(data = ponta, aes(x = ult * 1.05, xend = ult * 1.13, y = med, yend = yr), linewidth = 0.2) +
      geom_text(data = ponta, aes(x = ult * 1.15, y = yr, label = if (paisagem) stringr::str_wrap(nome, 13) else nome), hjust = 0, lineheight = 0.85,
                size = rotulo_pt / ggplot2::.pt, family = FIG_FONT) +
      scale_colour_manual(values = CORES_CURVA, guide = "none") + scale_fill_manual(values = CORES_CURVA, guide = "none") + scale_shape_manual(values = FORMAS_CURVA, guide = "none") +
      scale_x_continuous(breaks = c(0, ult / 2, ult), labels = if (ultima_linha) num_br(accuracy = 1) else NULL, limits = c(-ult * 0.04, ult * if (paisagem) 2.25 else 1.95), expand = c(0, 0)) +
      scale_y_log10(limits = 10^lim, breaks = eixo_log, labels = if (met == "ulp") rotulo_ulp else rotulo_log, expand = c(0, 0)) +
      labs(x = if (ultima_linha) "Passo" else NULL, y = if (primeira_coluna) (if (met == "erro") "Erro" else "ULP") else NULL,
           subtitle = if (met != "erro") NULL else if (paisagem) paste0(APLICACOES[[a]], ": ", g) else g) +
      tema(base = base, panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(), axis.text = element_text(size = rel(0.8)),
           axis.title.x = element_text(size = rel(0.85), hjust = 0.25), plot.margin = margin(1, 3, 1, 1),
           plot.subtitle = element_text(size = rel(0.92), face = "bold", hjust = 0, margin = margin(b = 1)))
  }
  apps <- names(APLICACOES)
  if (paisagem) {   # slides: uma coluna por aplicação e grupo, o erro em cima e o ULP embaixo
    cols <- tidyr::expand_grid(a = apps, g = GRUPOS_EVOLUCAO)
    topo <- pmap(cols, function(a, g) painel(a, g, "erro", g == GRUPOS_EVOLUCAO[1], FALSE))
    base_ <- pmap(cols, function(a, g) painel(a, g, "ulp", g == GRUPOS_EVOLUCAO[1], TRUE))
    return(wrap_plots(c(topo, base_), ncol = nrow(cols), byrow = TRUE))
  }
  linhas <- list()
  for (g in GRUPOS_EVOLUCAO) for (met in c("erro", "ulp")) for (a in apps)
    linhas[[length(linhas) + 1]] <- painel(a, g, met, a == apps[1], g == last(GRUPOS_EVOLUCAO) && met == "ulp")
  cabecalho <- map(c("Fletcher 184³: erro na unidade de pressão", "HotSpot3D 512²×8: erro em kelvins"), function(t)
    ggplot() + labs(subtitle = t) + theme_void(base_family = FIG_FONT) + theme(plot.subtitle = element_text(size = base * 1.08, face = "bold", margin = margin(1, 0, 1, 0))))
  wrap_plots(c(cabecalho, linhas), ncol = 2, heights = c(0.05, rep(1, 6)))
}

roda_evolucao <- function() sem_aviso_log({
  d <- dados_evolucao()
  write_table(d, SAIDA_DADOS, "evolucao")
  save_figure(figura_evolucao(d), "evolucao", LARGURA, 6.9)
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  v <- function(app, s, p, col = "rms") d[[col]][d$application == app & d$precision == s & d$passo == p]
  fl <- c("bf16", "fp16nd", "tc16", "fp32")
  garante(map_lgl(fl, ~ between(v("fletcher", .x, 500) / v("fletcher", .x, 250), 0.9, 1.2)), "no Fletcher, o erro para de crescer na segunda metade")
  # em relação aos valores (ULP), o erro do Fletcher cresce; o absoluto para porque a amplitude da frente cai (erro/ULP é o
  # espaçamento do formato no valor típico da frente)
  garante(between(v("fletcher", "fp16nd", 100, "ulp"), 1, 3) && v("fletcher", "fp16nd", 500, "ulp") > 3 * v("fletcher", "fp16nd", 100, "ulp"),
          "no Fletcher, o FP16 passa de cerca de dois a dez ULP da referência")
  garante(between(v("fletcher", "fp16nd", 100, "rel"), 5e-4, 2e-3) && between(v("fletcher", "fp16nd", 500, "rel"), 5e-3, 1e-2),
          "em relação ao FP64, o erro do FP16 no Fletcher vai de cerca de um milésimo a menos de um por cento")
  e4 <- d %>% filter(application == "fletcher", precision == "emue4m3", passo >= 250)
  garante(all(e4$rel > 0.99) && all(e4$zero > 0.5),
          "a partir da metade da simulação, o E4M3 erra 100% do valor do FP64: guarda zero na maior parte da frente da onda")
  amp <- function(p) v("fletcher", "fp16nd", p, "erro") / v("fletcher", "fp16nd", p, "ulp")
  garante(amp(100) / amp(500) > 10, "no Fletcher, a onda perde amplitude ao se espalhar")
  garante(between(v("hotspot3d", "fp32", 5000) / v("hotspot3d", "fp32", 500), 3.5, 6), "no HotSpot3D, o erro do FP32 cresce até o fim")
  garante(v("hotspot3d", "fp16dsr", 5000) < v("hotspot3d", "fp16dsr", 1000) / 3, "com SR, o erro do incremento FP16 cai")
  garante(v("hotspot3d", "fp16dsr", 5000) < v("hotspot3d", "fp16d", 5000) / 50, "o SR erra muito menos que o RN no incremento FP16")
  garante(max(d$rms[d$precision == "fp16d"]) > 2, "com RN, o incremento FP16 chega a errar alguns kelvins")
  garante(between(v("hotspot3d", "fp16dsr", 5000), 1e-3, 1e-2), "com SR, termina em milésimos de kelvin")
  garante(v("hotspot3d", "fp32", 5000, "ulp") > 500, "o FP32 do HotSpot3D termina a centenas de ULP da referência")
  garante(v("hotspot3d", "fp32d", 5000, "ulp") < v("hotspot3d", "fp32", 5000, "ulp") / 10, "o incremento reduz o erro do FP32 em mais de dez vezes")
  garante(map_lgl(c("fp16nd", "tc16", "bf16"), ~ between(v("fletcher", .x, 500, "ulp"), 2, 20)), "os 16 bits do Fletcher ficam a cerca de dez ULP")
  oito <- c("fp16s", "bf16", "fp8e4m3s", "emue4m3", "i16q12")
  garante(map_lgl(oito, ~ between(v("hotspot3d", .x, 5000, "erro"), 10, 100)), "os estados de 8 e 16 bits do HotSpot3D terminam dezenas de kelvins longe da referência")
  garante(between(v("hotspot3d", "fp16dsr", 5000, "ulp"), 0.5, 2), "com SR, o incremento FP16 termina a cerca de um ULP do próprio formato")
  # em kelvins, o erro do incremento FP16 com SR cai porque o formato guarda a diferença para 400 K, e em ULP fica perto de um
  sr16 <- d %>% filter(application == "hotspot3d", precision == "fp16dsr")
  garante(attr(d, "meta")$deslocamento[attr(d, "meta")$application == "hotspot3d" & attr(d, "meta")$precision == "fp16dsr"] == 400 && all(between(sr16$ulp, 0.5, 1.5)),
          "o FP16 com SR guarda a diferença para 400 K e fica perto de um ULP em toda a simulação")
  garante(nrow(attr(d, "meta")) == 21, "a figura traz as 21 estratégias com a evolução gravada")
  garante(v("fletcher", "fp32", 500, "ulp") > 10 * v("fletcher", "fp16nd", 500, "ulp"), "em ULP, o FP32 acumula mais que o FP16")
  invisible(d)
})
