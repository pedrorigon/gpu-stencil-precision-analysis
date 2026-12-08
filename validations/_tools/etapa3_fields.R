#!/usr/bin/env Rscript
# Etapa 3, desenvolvimento: figuras do campo de todas as estratégias no mesmo passo, como as Figuras 21 e 22 da Etapa 2,
# a partir das amostras gravadas por etapa3_dev_driver.py (fields/APLICAÇÃO/ESTRATÉGIA/step_*.bin e manifest.json).
#   Fletcher: pressão no plano xz que passa pela fonte, em t = 0,40 s (248³, 400 passos).
#   HotSpot3D: temperatura na camada z = nz/2 depois de 5.000 passos (512×512×8).
# Para cada aplicação, uma figura do campo e uma da diferença absoluta para o FP64, com a mesma escala logarítmica em
# todas as estratégias, e a tabela de classificação (consistente, degradada, divergente, falhou).
# Uso: Rscript etapa3_fields.R FIELDS_DIR OUT_DIR
suppressPackageStartupMessages({
  library(ggplot2)
  library(jsonlite)
})
args <- commandArgs(trailingOnly = TRUE)
fields <- args[1]
out <- args[2]
dir.create(out, showWarnings = FALSE, recursive = TRUE)

catalog <- read.csv(text = "
application,strategy,label,category
hotspot3d,fp64,FP64,Referência
hotspot3d,fp32,FP32,FP32 e formulações
hotspot3d,fp32d,FP32 incremento,FP32 e formulações
hotspot3d,fp32dsr,FP32 incremento SR,FP32 e formulações
hotspot3d,fp32dc,FP32 centrado,FP32 e formulações
hotspot3d,exmyd,exmyd E8M23 (controle),FP32 e formulações
hotspot3d,fp16,FP16,Cálculo em 16 bits
hotspot3d,bf16,BF16,Cálculo em 16 bits
hotspot3d,fp16c,FP16 centrado compensado,Cálculo em 16 bits
hotspot3d,bf16c,BF16 centrado compensado,Cálculo em 16 bits
hotspot3d,fp16a32,FP16 acum. FP32,Precisão mista
hotspot3d,bf16a32,BF16 acum. FP32,Precisão mista
hotspot3d,fp16res,Dois FP16,Precisão mista
hotspot3d,fp16wsr,FP16 soma FP32 SR,Precisão mista
hotspot3d,bf16wsr,BF16 soma FP32 SR,Precisão mista
hotspot3d,fp16t32,Tendência FP16 estado FP32,Precisão mista
hotspot3d,bf16t32,Tendência BF16 estado FP32,Precisão mista
hotspot3d,i16q12,I16Q12,Aritmética inteira
hotspot3d,i32q24,I32Q24,Aritmética inteira
hotspot3d,i16q12sr,I16Q12 SR,Aritmética inteira
hotspot3d,emue4m3,E4M3 software,Aritmética emulada
hotspot3d,emue5m2,E5M2 software,Aritmética emulada
hotspot3d,emufp6,E3M2 software,Aritmética emulada
hotspot3d,emufp4,E2M1 software,Aritmética emulada
hotspot3d,emue5m10,E5M10 emulado (controle),Aritmética emulada
hotspot3d,emue8m7,E8M7 emulado (controle),Aritmética emulada
hotspot3d,emue6m9,E6M9,Aritmética emulada
hotspot3d,emue8m10,E8M10,Aritmética emulada
hotspot3d,emue8m13,E8M13,Aritmética emulada
hotspot3d,emue8m16,E8M16,Aritmética emulada
hotspot3d,emue8m19,E8M19,Aritmética emulada
hotspot3d,emufp16sr,FP16 SR em toda op.,Aritmética emulada
hotspot3d,emubf16sr,BF16 SR em toda op.,Aritmética emulada
hotspot3d,emup16,Posit(16 1),Aritmética emulada
hotspot3d,tc16,TC FP16,Tensor Cores
hotspot3d,tc16h,TC FP16 acum. FP16,Tensor Cores
hotspot3d,tcbf16,TC BF16,Tensor Cores
hotspot3d,tce4m3,TC E4M3,Tensor Cores
hotspot3d,tce5m2,TC E5M2,Tensor Cores
hotspot3d,tctf32,TC TF32,Tensor Cores
hotspot3d,tcbf16x9,TC BF16x9,Emulação superior
hotspot3d,tctf32x3,TC 3xTF32,Emulação superior
hotspot3d,oz64,FP64 Ozaki,Emulação superior
hotspot3d,dw32,Palavra dupla,Emulação superior
hotspot3d,tci8fp64,FP64 INT8 TC,Emulação superior
hotspot3d,tci8crt,FP64 CRT TC,Emulação superior
hotspot3d,dp4afp64,FP64 DP4A,Emulação superior
fletcher,fp64,FP64,Referência
fletcher,fp32,FP32,FP32 e formulações
fletcher,tc32control,FP32 ladrilhos TC,FP32 e formulações
fletcher,fp32diff,FP32 diferenças,FP32 e formulações
fletcher,fp32nd,FP32 adimensional,FP32 e formulações
fletcher,bf16,BF16 diferenças,Cálculo em 16 bits
fletcher,fp16nd,FP16 adimensional,Cálculo em 16 bits
fletcher,bf16nd,BF16 adimensional,Cálculo em 16 bits
fletcher,fp16ndsr,FP16 soma FP32 SR,Precisão mista
fletcher,fp16t32,Tendência FP16 estado FP32,Precisão mista
fletcher,bf16t32,Tendência BF16 estado FP32,Precisão mista
fletcher,fp16ndk,FP16 integração compensada,Precisão mista
fletcher,i16q12,I16Q12,Aritmética inteira
fletcher,i32q24,I32Q24,Aritmética inteira
fletcher,i16q12sr,I16Q12 SR,Aritmética inteira
fletcher,emue4m3,E4M3 software,Aritmética emulada
fletcher,emue5m2,E5M2 software,Aritmética emulada
fletcher,emufp6,E3M2 software,Aritmética emulada
fletcher,emufp4,E2M1 software,Aritmética emulada
fletcher,emue5m10,E5M10 emulado (controle),Aritmética emulada
fletcher,emue8m7,E8M7 emulado (controle),Aritmética emulada
fletcher,emue6m9,E6M9,Aritmética emulada
fletcher,emue8m10,E8M10,Aritmética emulada
fletcher,emue8m13,E8M13,Aritmética emulada
fletcher,emue8m16,E8M16,Aritmética emulada
fletcher,emue8m19,E8M19,Aritmética emulada
fletcher,emup16,Posit(16 1),Aritmética emulada
fletcher,tc16,TC FP16,Tensor Cores
fletcher,tc16h,TC FP16 acum. FP16,Tensor Cores
fletcher,tcs16,Aritmética do TC FP16 em CUDA Cores,Tensor Cores
fletcher,tcbf16,TC BF16,Tensor Cores
fletcher,tcsbf16,Aritmética do TC BF16 em CUDA Cores,Tensor Cores
fletcher,tce4m3,TC E4M3,Tensor Cores
fletcher,tce5m2,TC E5M2,Tensor Cores
fletcher,tctf32,TC TF32,Tensor Cores
fletcher,bfp16tc16,TC FP16 escala/bloco,Tensor Cores
fletcher,bfp8tc16,TC E4M3/bloco prod. FP16,Tensor Cores
fletcher,bfp8tce4m3,TC E4M3/bloco,Tensor Cores
fletcher,tcbf16x3,TC BF16x3,Emulação superior
fletcher,tcbf16x6,TC BF16x6,Emulação superior
fletcher,tcbf16x9,TC BF16x9,Emulação superior
fletcher,tctf32x3,TC 3xTF32,Emulação superior
fletcher,dw32,Palavra dupla,Emulação superior
fletcher,tci8fp64,FP64 INT8 TC,Emulação superior
fletcher,tci8crt,FP64 CRT TC,Emulação superior
fletcher,dp4afp64,FP64 DP4A,Emulação superior
", strip.white = TRUE)
categories <- c("Referência", "FP32 e formulações", "Cálculo em 16 bits", "Precisão mista", "Aritmética inteira",
                "Aritmética emulada", "Tensor Cores", "Emulação superior")

half_to_double <- function(u, ebits, mbits) {
  bias <- 2^(ebits - 1) - 1
  s <- ifelse(bitwAnd(bitwShiftR(u, ebits + mbits), 1L) == 1L, -1, 1)
  e <- bitwAnd(bitwShiftR(u, mbits), 2^ebits - 1)
  m <- bitwAnd(u, 2^mbits - 1)
  v <- ifelse(e == 0, m * 2^(1 - bias - mbits), (1 + m / 2^mbits) * 2^(e - bias))
  v[e == 2^ebits - 1] <- NA
  s * v
}
read_values <- function(path, dtype, n, skip) {
  size <- switch(dtype, f64 = 8, f32 = 4, f16 = 2, bf16 = 2, stop("dtype não suportado: ", dtype))
  con <- file(path, "rb")
  on.exit(close(con))
  seek(con, skip * size)
  if (dtype %in% c("f64", "f32")) return(readBin(con, "double", n = n, size = size, endian = "little"))
  u <- readBin(con, "integer", n = n, size = 2, signed = FALSE, endian = "little")
  if (dtype == "f16") half_to_double(u, 5, 10) else half_to_double(u, 8, 7)
}
# Plano do campo na última amostra (ou na primeira, com first = TRUE): xz no Fletcher (passa pela fonte), xy no HotSpot3D
# (camada nz/2).
read_plane <- function(dir, app, first = FALSE) {
  m <- fromJSON(file.path(dir, "manifest.json"))
  step <- if (first) min(m$steps) else max(m$steps)
  path <- file.path(dir, sprintf("step_%08d.bin", step))
  if (app == "fletcher") {
    v <- read_values(path, m$dtype, m$nx * m$nz, m$nx * m$ny)
    data.frame(i = rep(seq_len(m$nx), times = m$nz), j = rep(seq_len(m$nz), each = m$nx), value = v)
  } else {
    v <- read_values(path, m$dtype, m$nx * m$ny, 0)
    keep <- (rep(seq_len(m$nx), times = m$ny) %% 2 == 1) & (rep(seq_len(m$ny), each = m$nx) %% 2 == 1)
    data.frame(i = rep(seq_len(m$nx), times = m$ny)[keep], j = rep(seq_len(m$ny), each = m$nx)[keep], value = v[keep])
  }
}

for (app in c("fletcher", "hotspot3d")) {
  base <- file.path(fields, app)
  if (!dir.exists(base)) next
  summary <- read.csv(file.path(fields, "summary.csv"))
  summary <- summary[summary$application == app, ]
  cat_app <- catalog[catalog$application == app, ]
  cat_app$category <- factor(cat_app$category, levels = categories)
  cat_app <- cat_app[order(cat_app$category, match(cat_app$strategy, cat_app$strategy)), ]
  reference <- read_plane(file.path(base, "fp64"), app)
  initial <- read_plane(file.path(base, "fp64"), app, first = TRUE)
  m0 <- fromJSON(file.path(base, "fp64", "manifest.json"))
  if (min(m0$steps) == max(m0$steps)) initial$value <- 0  # Fletcher: a onda parte do repouso (campo nulo no passo 0)
  evolution <- sqrt(mean((reference$value - initial$value)^2))  # o quanto a referência mudou desde o passo 0
  planes <- list()
  rel_evolution <- c()
  for (k in seq_len(nrow(cat_app))) {
    s <- cat_app$strategy[k]
    d <- file.path(base, s)
    if (!file.exists(file.path(d, "manifest.json"))) next
    p <- read_plane(d, app)
    p$diff <- abs(p$value - reference$value)
    p$strategy <- s
    planes[[s]] <- p
    rel_evolution[s] <- sqrt(mean((p$value - reference$value)^2, na.rm = TRUE)) / evolution
  }
  data <- do.call(rbind, planes)
  data$panel <- factor(paste0(cat_app$label[match(data$strategy, cat_app$strategy)], "\n", data$strategy),
                       levels = paste0(cat_app$label, "\n", cat_app$strategy))
  ncol <- 8
  if (app == "fletcher") {
    lim <- max(abs(reference$value), na.rm = TRUE)
    data$shown <- pmax(pmin(data$value, lim), -lim)
    g <- ggplot(data, aes(i, j, fill = shown)) + geom_raster() +
      scale_fill_gradient2(low = "#2166AC", mid = "white", high = "#B2182B", limits = c(-lim, lim),
                           name = "Pressão (unidades do solver)") + scale_y_reverse()
    title <- "Fletcher 248³: pressão no plano xz que passa pela fonte, t = 0,40 s"
  } else {
    # A faixa cobre o estado inicial e o final da referência: um campo que não evoluiu aparece com as cores do início.
    lim <- c(min(initial$value, na.rm = TRUE), max(reference$value, na.rm = TRUE))
    data$shown <- pmax(pmin(data$value, lim[2]), lim[1])
    g <- ggplot(data, aes(i, j, fill = shown)) + geom_raster() +
      scale_fill_viridis_c(option = "inferno", limits = lim, name = "Temperatura (K)")
    title <- sprintf("HotSpot3D 512×512×8: temperatura na camada z = 4 depois de 5.000 passos (início: %.0f a %.0f K)",
                     min(initial$value), max(initial$value))
  }
  theme_fields <- theme_void(base_size = 8) +
    theme(strip.text = element_text(size = 6.5, margin = margin(1, 0, 1, 0)), legend.position = "top",
          plot.title = element_text(size = 10), panel.spacing = unit(2, "pt"),
          plot.background = element_rect(fill = "white", colour = NA))
  g <- g + facet_wrap(~panel, ncol = ncol) + coord_fixed() + labs(title = title) + theme_fields
  rows <- ceiling(nlevels(droplevels(data$panel)) / ncol)
  ggsave(file.path(out, paste0(app, "_campo.png")), g, width = 12, height = 1.7 * rows + 1.2, dpi = 130, bg = "white")
  data$logdiff <- log10(pmax(data$diff, 1e-14))
  d <- ggplot(data, aes(i, j, fill = logdiff)) + geom_raster() +
    scale_fill_viridis_c(option = "magma", limits = c(-14, if (app == "fletcher") 0 else 3),
                         name = "log10 |diferença para o FP64|", oob = scales::squish) +
    facet_wrap(~panel, ncol = ncol) + coord_fixed() + labs(title = paste0(title, " — diferença para o FP64")) +
    theme_fields + (if (app == "fletcher") scale_y_reverse() else NULL)
  ggsave(file.path(out, paste0(app, "_diferenca.png")), d, width = 12, height = 1.7 * rows + 1.2, dpi = 130, bg = "white")
  # Classificação: divergente se L2 >= 1 ou valores não finitos; falhou se o executável não terminou com 0.
  merged <- merge(cat_app, summary, by = c("application", "strategy"), all.x = TRUE)
  # E: raiz do erro quadrático médio no plano da figura dividida pela da evolução da referência desde o passo 0 (no
  # Fletcher, o campo inicial é nulo e E é o L2 relativo do plano). E >= 0,5: o campo é outro (estagnação, ruído ou
  # apagamento); 0,1 <= E < 0,5: degradado; abaixo: consistente.
  merged$erro_relativo_evolucao <- unname(rel_evolution[merged$strategy])
  merged$classe <- with(merged, ifelse(is.na(exit_code) | exit_code != 0, "falhou",
                   ifelse(strategy == "fp64", "referência",
                   ifelse(!is.na(nonfinite_candidate) & nonfinite_candidate > 0, "divergente (não finito)",
                   ifelse(!is.na(relative_l2_error) & relative_l2_error >= 1, "divergente (L2 >= 1)",
                   ifelse(!is.na(erro_relativo_evolucao) & erro_relativo_evolucao >= 0.5, "campo diferente (E >= 0,5)",
                   ifelse(!is.na(erro_relativo_evolucao) & erro_relativo_evolucao >= 0.1, "degradado (0,1 <= E < 0,5)",
                          "consistente")))))))
  merged <- merged[order(merged$category, match(merged$strategy, cat_app$strategy)), ]
  keep <- intersect(c("category", "strategy", "label", "classe", "erro_relativo_evolucao", "exit_code", "relative_l2_error", "max_abs_error",
                      "max_abs_error_rel_running_plane_max_interior", "relative_l2_error_interior", "operands", "backend",
                      "wall_s"), names(merged))
  write.csv(merged[, keep], file.path(out, paste0(app, "_classificacao.csv")), row.names = FALSE)
  print(merged[, intersect(c("strategy", "classe", "erro_relativo_evolucao", "relative_l2_error", "max_abs_error",
                             "max_abs_error_rel_running_plane_max_interior", "wall_s"), names(merged))], row.names = FALSE)
}
