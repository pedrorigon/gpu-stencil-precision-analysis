#!/usr/bin/env Rscript
# Etapa 3 · segunda arquitetura, descritiva. Compara o fatorial do Fletcher na GH200 (job OAR 2085441, driver de
# validação, classe automation_validation_only: DEC-080 e DEC-102) com o fatorial do E3 nas RTX 4090 (edição final do
# precision-strategies-e3). As duas arquiteturas passam pelo mesmo estimador: razão de tempos dentro do bloco, média
# geométrica entre os blocos e bootstrap percentil de blocos, estratificado por nó. É diagnóstico: não confirma hipóteses.
# Antes de comparar, o script confere a completude dos blocos, a igualdade do problema simulado e do protocolo de tempo
# célula a célula, e reproduz as razões da edição do E3 com o estimador daqui.
# Uso: Rscript etapa3_gh200_compare.R --gh200 RUN_DIR --e3 EDICAO_DIR --output DIR
script <- sub("^--file=", "", grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)[1])
root <- normalizePath(file.path(dirname(script), "..", ".."))
source(file.path(root, "analysis", "factorial", "R", "util.R"))
suppressPackageStartupMessages(library(ggplot2))
fix_locale()

args <- commandArgs(trailingOnly = TRUE)
arg <- function(name) {
  i <- match(paste0("--", name), args)
  if (is.na(i) || i == length(args)) stop("falta --", name)
  args[[i + 1]]
}
gh_dir <- normalizePath(arg("gh200"))
e3_dir <- normalizePath(arg("e3"))
out <- arg("output")
dir.create(out, recursive = TRUE, showWarnings = FALSE)

SEMENTE <- 20261210L
B <- 10000L
SESOI <- 0.05  # o do E3 (D-E3-10)
ROTULOS <- c("mais_rapida", "mais_lenta", "equivalente", "inconclusiva")  # os do E3
CARGAS <- paste0("c", c(120, 184, 248, 312, 376, 440, 504, 536))
PARES <- tibble(par = c("tc16/tcs16", "tcbf16/tcsbf16", "dw32/fp64"), a = c("tc16", "tcbf16", "dw32"),
                b = c("tcs16", "tcsbf16", "fp64"), hipotese_e3 = c("H2", "H2", "H3"), limite = 0.95)
ALTERNATIVAS_FP64 <- c("fp32", "dw32", "tci8fp64", "tci8crt", "dp4afp64")
NUM <- c("kernel_time_per_sim_s", "nvml_sm_clock_min_mhz", "nvml_sm_clock_max_mhz", "nvml_mem_clock_min_mhz",
         "nvml_mem_clock_max_mhz", "nvml_power_mean_mw", "nvml_power_max_mw", "nvml_temp_min_c", "nvml_temp_max_c")

verificacoes <- tibble(verificacao = character(), aprovada = logical(), detalhe = character())
confere <- function(nome, ok, detalhe) {
  verificacoes <<- bind_rows(verificacoes, tibble(verificacao = nome, aprovada = isTRUE(ok), detalhe = detalhe))
  message(if (isTRUE(ok)) "[ok] " else "[FALHA] ", nome, ": ", detalhe)
  if (!isTRUE(ok)) stop("verificação falhou: ", nome)
}

# ---- Dados -------------------------------------------------------------------------------------------------------------
le_csv <- function(path) read_csv(path, col_types = cols(.default = col_character()), progress = FALSE)

gh_files <- sort(Sys.glob(file.path(gh_dir, "hydra-*", "factorial", "runs.csv")))
confere("GH200: um runs.csv por nó", length(gh_files) == 4,
        paste(basename(dirname(dirname(gh_files))), collapse = ", "))
gh_all <- bind_rows(lapply(gh_files, function(f) le_csv(f) %>% mutate(node = basename(dirname(dirname(f))))))
confere("GH200: todas as tentativas com código 0", all(gh_all$exit_code == "0"),
        sprintf("%d tentativas, %d com código diferente de 0", nrow(gh_all), sum(gh_all$exit_code != "0")))
gh <- gh_all %>%
  mutate(arquitetura = "GH200", no = node, bloco = paste(node, sprintf("%02d", as.integer(block))), estrategia = strategy,
         carga = load, semente = seed, checksum = final_checksum, eventos = nvml_clock_event_reasons_union,
         across(all_of(NUM), parse_num))

e3_runs <- file.path(e3_dir, "native", "runs_all.csv")
e3_razoes_path <- file.path(e3_dir, "e3", "tables", "e3_razoes_agregadas.csv")
e3_all <- le_csv(e3_runs) %>% filter(application == "fletcher")
confere("RTX 4090: linhas do Fletcher válidas, na tentativa final", all(e3_all$valid == "True" &
        e3_all$final_attempt == "True" & e3_all$status == "ok"), sprintf("%d linhas", nrow(e3_all)))
rtx <- e3_all %>%
  mutate(arquitetura = "RTX 4090", no = node, bloco = paste(node, sprintf("%02d", as.integer(replicate))),
         estrategia = implementation_id, carga = sub("^fl-tti-(c[0-9]+)-.*$", "\\1", workload_id),
         semente = rounding_seed, checksum = final_checksum, eventos = nvml_clock_event_reasons_union,
         across(all_of(NUM), parse_num))

estrategias <- sort(unique(rtx$estrategia))
celulas <- expand_grid(estrategia = estrategias, carga = CARGAS) %>% mutate(celula = paste(estrategia, carga, sep = "|"))
completo <- function(df, nome) {
  por_bloco <- df %>% count(bloco, estrategia, carga)
  blocos <- unique(df$bloco)
  ok <- nrow(por_bloco) == length(blocos) * nrow(celulas) && all(por_bloco$n == 1) &&
    setequal(unique(paste(df$estrategia, df$carga, sep = "|")), celulas$celula)
  confere(paste0(nome, ": blocos completos"), ok, sprintf("%d blocos × %d configurações, uma linha cada", length(blocos),
                                                          nrow(celulas)))
}
completo(gh, "GH200")
completo(rtx, "RTX 4090")
confere("GH200: mesmas 34 estratégias do E3", setequal(unique(gh$estrategia), estrategias),
        paste(length(unique(gh$estrategia)), "estratégias"))

# ---- Comparabilidade: mesmo problema e mesmo protocolo de tempo, célula a célula ----------------------------------------
normaliza <- function(x) {
  x <- as.character(x)
  x[x %in% c("TRUE", "True", "true")] <- "1"
  x[x %in% c("FALSE", "False", "false")] <- "0"
  n <- suppressWarnings(as.numeric(x))
  ifelse(is.na(n), x, sprintf("%.15g", n))
}
CAMPOS <- c("nx", "ny", "nz", "steps", "absorb", "sx", "sy", "sz", "cells", "cell_updates", "precision_storage",
            "precision_compute", "precision_accumulation", "precision_model", "precision_tile", "fp64_kind", "cuda_graph",
            "warmup_ms", "min_region_s", "block_shape", "build_fmad")
amostra_gh <- gh_all %>% filter(node == "hydra-1", block == "1")
config_gh <- bind_rows(lapply(seq_len(nrow(amostra_gh)), function(i) {
  r <- amostra_gh[i, ]
  j <- fromJSON(file.path(gh_dir, "hydra-1", "factorial", "runs", sprintf("b%02d-%03d-%s-%s-a%s.json", as.integer(r$block),
                                                                          as.integer(r$order), r$strategy, r$load, r$attempt)))
  cfg <- j$config
  valores <- c(lapply(CAMPOS[1:16], function(k) cfg[[k]] %||% NA), list(cfg$cuda_graph, cfg$warmup_ms, cfg$min_region_s,
               paste(cfg$requested_block, collapse = "x"), j$build$fmad))
  tibble(estrategia = r$strategy, carga = r$load, campo = CAMPOS, gh200 = normaliza(unlist(lapply(valores, as.character))),
         regs_gh200 = j$build$kernel_num_regs, nvcc_gh200 = j$build$cuda_compiler, commit_gh200 = j$build$git_commit)
}))
config_rtx <- rtx %>% select(estrategia, carga, all_of(CAMPOS)) %>% distinct()
confere("RTX 4090: configuração constante em cada célula", nrow(config_rtx) == nrow(celulas),
        sprintf("%d combinações distintas para %d células", nrow(config_rtx), nrow(celulas)))
config_rtx <- config_rtx %>% pivot_longer(all_of(CAMPOS), names_to = "campo", values_to = "rtx4090") %>%
  mutate(rtx4090 = normaliza(rtx4090))
comparacao_config <- config_gh %>% select(estrategia, carga, campo, gh200) %>%
  inner_join(config_rtx, by = c("estrategia", "carga", "campo"))
diferentes <- comparacao_config %>% filter(is.na(gh200) | is.na(rtx4090) | gh200 != rtx4090)
confere("Mesmo problema e protocolo nas duas arquiteturas", nrow(comparacao_config) == nrow(celulas) * length(CAMPOS) &&
        nrow(diferentes) == 0, sprintf("%d campos × %d células comparados, %d diferentes (%s)", length(CAMPOS),
        nrow(celulas), nrow(diferentes), paste(unique(diferentes$campo), collapse = ", ")))
regs <- config_gh %>% distinct(estrategia, carga, regs_gh200) %>%
  inner_join(rtx %>% distinct(estrategia, carga, regs_rtx4090 = parse_num(build_kernel_num_regs)), by = c("estrategia", "carga"))
compilador <- tibble(arquitetura = c("RTX 4090", "GH200"),
                     nvcc = c(paste(unique(rtx$build_cuda_compiler), collapse = "; "), paste(unique(config_gh$nvcc_gh200), collapse = "; ")),
                     commit = c(paste(unique(rtx$build_git_commit), collapse = "; "), paste(unique(config_gh$commit_gh200), collapse = "; ")))

# ---- Matrizes de log-tempo (linhas: células; colunas: blocos) e pesos do bootstrap ------------------------------------
matriz <- function(df) {
  w <- df %>% mutate(celula = paste(estrategia, carga, sep = "|"), lt = log(kernel_time_per_sim_s)) %>%
    select(celula, bloco, lt) %>% arrange(bloco) %>% pivot_wider(names_from = bloco, values_from = lt)
  m <- as.matrix(w[, -1])
  rownames(m) <- w$celula
  m[celulas$celula, , drop = FALSE]
}
L <- list("RTX 4090" = matriz(rtx), "GH200" = matriz(gh))
nos_de <- function(m) sub(" .*$", "", colnames(m))
# Pesos de bootstrap: em cada réplica, os blocos de cada nó são reamostrados com reposição dentro do nó.
pesos <- function(nos, B) {
  W <- matrix(0, B, length(nos))
  for (g in split(seq_along(nos), nos)) {
    for (j in seq_along(g)) {
      col <- g[sample.int(length(g), B, replace = TRUE)]
      W[cbind(seq_len(B), col)] <- W[cbind(seq_len(B), col)] + 1
    }
  }
  W / length(nos)
}
set_seed(SEMENTE)
W <- lapply(L, function(m) pesos(nos_de(m), B))
quantis <- function(bt) t(apply(bt, 1, quantile, probs = c(0.025, 0.975, 0.05, 0.95), names = FALSE, type = 7))

# ---- Razões dentro de cada arquitetura, contra o FP32 e o FP64 -----------------------------------------------------
razoes_arq <- function(arq, ref) {
  m <- L[[arq]]
  d <- m - m[paste(ref, celulas$carga, sep = "|"), , drop = FALSE]
  manter <- celulas$estrategia != ref
  d <- d[manter, , drop = FALSE]
  q <- quantis(d %*% t(W[[arq]]))
  celulas[manter, ] %>%
    transmute(arquitetura = arq, referencia = ref, carga, estrategia, razao = exp(rowMeans(d)),
              ic95_inf = exp(q[, 1]), ic95_sup = exp(q[, 2]), ic90_inf = exp(q[, 3]), ic90_sup = exp(q[, 4]),
              n_blocos = ncol(m), n_nos = length(unique(nos_de(m))))
}
razoes <- bind_rows(lapply(names(L), function(a) bind_rows(lapply(c("fp32", "fp64"), function(r) razoes_arq(a, r))))) %>%
  mutate(classificacao = classify_ratio(ic95_inf, ic95_sup, ic90_inf, ic90_sup, SESOI, ROTULOS)) %>%
  arrange(arquitetura, referencia, factor(carga, levels = CARGAS), estrategia)

# O estimador daqui reproduz a média geométrica da edição do E3 nas RTX 4090?
edicao <- le_csv(e3_razoes_path) %>% filter(application == "fletcher") %>%
  transmute(referencia, carga = sub("^fl-tti-(c[0-9]+)-.*$", "\\1", workload_id), estrategia = precision,
            razao_mg_edicao = parse_num(razao_mg), classificacao_boot_edicao = classificacao_boot)
reproducao <- razoes %>% filter(arquitetura == "RTX 4090") %>% inner_join(edicao, by = c("referencia", "carga", "estrategia"))
dif_max <- max(abs(log(reproducao$razao) - log(reproducao$razao_mg_edicao)))
confere("RTX 4090: razões da edição do E3 reproduzidas", nrow(reproducao) == nrow(edicao) && dif_max < 1e-8,
        sprintf("%d razões; maior diferença em log %.2g; classes do bootstrap iguais às da edição em %d de %d", nrow(reproducao),
                dif_max, sum(reproducao$classificacao == reproducao$classificacao_boot_edicao), nrow(reproducao)))

# ---- Tempo absoluto: GH200 / RTX 4090 por célula ------------------------------------------------------------------------
dp_intra_no <- function(m) {
  nos <- nos_de(m)
  ss <- 0
  gl <- 0
  for (g in split(seq_along(nos), nos)) {
    x <- m[, g, drop = FALSE]
    ss <- ss + rowSums((x - rowMeans(x))^2)
    gl <- gl + length(g) - 1
  }
  sqrt(ss / gl)
}
amplitude_nos <- function(m) {
  medias <- sapply(split(seq_len(ncol(m)), nos_de(m)), function(g) rowMeans(m[, g, drop = FALSE]))
  apply(medias, 1, function(x) exp(max(x) - min(x)) - 1)
}
q_abs <- quantis(L[["GH200"]] %*% t(W[["GH200"]]) - L[["RTX 4090"]] %*% t(W[["RTX 4090"]]))
absoluta <- celulas %>%
  transmute(carga, estrategia,
            tempo_rtx4090_s = exp(rowMeans(L[["RTX 4090"]])), tempo_gh200_s = exp(rowMeans(L[["GH200"]])),
            razao_gh200_rtx4090 = tempo_gh200_s / tempo_rtx4090_s, ic95_inf = exp(q_abs[, 1]), ic95_sup = exp(q_abs[, 2]),
            dp_log_intra_no_rtx4090 = dp_intra_no(L[["RTX 4090"]]), dp_log_intra_no_gh200 = dp_intra_no(L[["GH200"]]),
            amplitude_nos_rtx4090 = amplitude_nos(L[["RTX 4090"]]), amplitude_nos_gh200 = amplitude_nos(L[["GH200"]])) %>%
  arrange(factor(carga, levels = CARGAS), estrategia)
resumo_absoluto <- absoluta %>% group_by(estrategia) %>%
  summarise(mediana_razao = exp(median(log(razao_gh200_rtx4090))), min_razao = min(razao_gh200_rtx4090),
            max_razao = max(razao_gh200_rtx4090), cargas_gh200_mais_rapida = sum(ic95_sup < 1),
            cargas_gh200_mais_lenta = sum(ic95_inf > 1), .groups = "drop") %>%
  arrange(mediana_razao)

# ---- Concordância das razões entre arquiteturas -----------------------------------------------------------------------
lado <- razoes %>% select(arquitetura, referencia, carga, estrategia, razao, ic95_inf, ic95_sup, classificacao) %>%
  pivot_wider(names_from = arquitetura, values_from = c(razao, ic95_inf, ic95_sup, classificacao), names_sep = "_")
names(lado) <- sub("RTX 4090$", "rtx4090", sub("GH200$", "gh200", names(lado)))
comparacao_razoes <- lado %>%
  mutate(razao_de_razoes = razao_gh200 / razao_rtx4090, classe_mudou = classificacao_gh200 != classificacao_rtx4090) %>%
  arrange(referencia, factor(carga, levels = CARGAS), estrategia)
# Ordem das estratégias pelo tempo em cada carga (o τ_b não depende da referência), com e sem o FP64, e quantas
# classificações mudam de uma arquitetura para a outra em cada referência.
tau <- function(carga_i, sem = character()) {
  manter <- celulas$carga == carga_i & !celulas$estrategia %in% sem
  cor(rowMeans(L[["RTX 4090"]][manter, ]), rowMeans(L[["GH200"]][manter, ]), method = "kendall")
}
mudancas <- comparacao_razoes %>% group_by(carga, referencia) %>% summarise(n = sum(classe_mudou), .groups = "drop") %>%
  pivot_wider(names_from = referencia, values_from = n, names_prefix = "classes_mudaram_contra_")
concordancia <- tibble(carga = CARGAS, n_estrategias = length(estrategias),
                       tau_b_todas = sapply(CARGAS, tau), tau_b_sem_fp64 = sapply(CARGAS, tau, sem = "fp64")) %>%
  left_join(mudancas, by = "carga")
transicoes <- comparacao_razoes %>% count(referencia, classificacao_rtx4090, classificacao_gh200, name = "n_celulas") %>%
  arrange(referencia, classificacao_rtx4090, classificacao_gh200)

# ---- Pares das hipóteses H2 e H3 do E3, descritivos nas duas arquiteturas -----------------------------------------------
pares <- bind_rows(lapply(names(L), function(arq) bind_rows(lapply(seq_len(nrow(PARES)), function(i) {
  p <- PARES[i, ]
  m <- L[[arq]]
  d <- m[paste(p$a, CARGAS, sep = "|"), , drop = FALSE] - m[paste(p$b, CARGAS, sep = "|"), , drop = FALSE]
  q <- quantis(d %*% t(W[[arq]]))
  tibble(arquitetura = arq, par = p$par, hipotese_e3 = p$hipotese_e3, carga = CARGAS, razao = exp(rowMeans(d)),
         ic95_inf = exp(q[, 1]), ic95_sup = exp(q[, 2]), limite = p$limite, abaixo_do_limite = exp(q[, 2]) < p$limite)
})))) %>% arrange(par, arquitetura, factor(carga, levels = CARGAS))

# ---- Checksum final entre arquiteturas (mesma estratégia, carga e semente) ----------------------------------------------
chk <- function(df) df %>% group_by(estrategia, carga, semente) %>%
  summarise(valores = paste(sort(unique(checksum)), collapse = ";"), .groups = "drop")
checksums <- inner_join(chk(rtx), chk(gh), by = c("estrategia", "carga", "semente"), suffix = c("_rtx4090", "_gh200"))
confere("Checksum único por estratégia, carga e semente em cada arquitetura",
        !any(grepl(";", c(checksums$valores_rtx4090, checksums$valores_gh200))),
        sprintf("%d grupos em comum (%d sementes)", nrow(checksums), length(unique(checksums$semente))))
checksums_estrategia <- checksums %>% group_by(estrategia) %>%
  summarise(grupos = n(), iguais = sum(valores_rtx4090 == valores_gh200), .groups = "drop") %>%
  mutate(situacao = case_when(iguais == grupos ~ "igual bit a bit", iguais == 0 ~ "diferente em todos", TRUE ~ "misto")) %>%
  arrange(situacao, estrategia)

# ---- Condições de medida por nó ----------------------------------------------------------------------------------------
limite_gh <- sapply(sort(unique(gh$no)), function(n) {
  txt <- readLines(file.path(gh_dir, n, "nvidia-smi-q.txt"), warn = FALSE)
  sub("^.*:\\s*", "", grep("^\\s*Current Power Limit", txt, value = TRUE)[1])
})
nome_gh <- sapply(sort(unique(gh$no)), function(n) {
  txt <- readLines(file.path(gh_dir, n, "nvidia-smi-q.txt"), warn = FALSE)
  trimws(sub("^.*:\\s*", "", grep("^\\s*Product Name", txt, value = TRUE)[1]))
})
condicoes <- bind_rows(
  rtx %>% mutate(gpu = gpu_name, trava_sm_mhz = gpu_lock_mhz, limite_potencia = paste(gpu_power_limit_w, "W")),
  gh %>% mutate(gpu = nome_gh[no], trava_sm_mhz = "sem trava", limite_potencia = limite_gh[no])) %>%
  group_by(arquitetura, no) %>%
  summarise(gpu = first(gpu), blocos = n_distinct(bloco), linhas = n(), trava_sm_mhz = paste(unique(trava_sm_mhz), collapse = ";"),
            limite_potencia = first(limite_potencia), sm_mhz_min = min(nvml_sm_clock_min_mhz), sm_mhz_max = max(nvml_sm_clock_max_mhz),
            mem_mhz_min = min(nvml_mem_clock_min_mhz), mem_mhz_max = max(nvml_mem_clock_max_mhz),
            temp_c_min = min(nvml_temp_min_c), temp_c_max = max(nvml_temp_max_c),
            potencia_media_mediana_w = median(nvml_power_mean_mw) / 1000, potencia_pico_w = max(nvml_power_max_mw) / 1000,
            linhas_com_evento_clock = sum(eventos != "0"),
            codigos_evento = paste(sort(unique(eventos[eventos != "0"])), collapse = ";"), .groups = "drop") %>%
  arrange(desc(arquitetura), no)
precisao <- tibble(arquitetura = names(L),
                   dp_log_intra_no_mediana = sapply(L, function(m) median(dp_intra_no(m))),
                   amplitude_nos_mediana = sapply(L, function(m) median(amplitude_nos(m))),
                   blocos = sapply(L, ncol), nos = sapply(L, function(m) length(unique(nos_de(m)))))

# ---- Figuras -----------------------------------------------------------------------------------------------------------
TINTA <- "#191919"
TINTA_2 <- "#666666"
GRADE <- "#e7e7e7"
EIXO <- "#c2c2c2"
CORES_ARQ <- c("RTX 4090" = "#257de0", "GH200" = "#f47230")  # posições 1 e 2 da paleta categórica validada
rotulo_carga <- function(x) paste0(sub("^c", "", x), "³")
virgula <- function(x) vapply(x, function(v) sub(".", ",", format(v, trim = TRUE, drop0trailing = TRUE, scientific = FALSE),
                                                  fixed = TRUE), character(1))
tema <- theme_minimal(base_size = 9, base_family = "sans") +
  theme(text = element_text(colour = TINTA), axis.text = element_text(colour = TINTA_2), panel.grid.minor = element_blank(),
        panel.grid.major = element_line(colour = GRADE, linewidth = 0.3), plot.title.position = "plot",
        plot.title = element_text(face = "bold", size = 10), plot.subtitle = element_text(colour = TINTA_2),
        plot.caption = element_text(colour = TINTA_2, hjust = 0), legend.title = element_text(colour = TINTA_2),
        strip.text = element_text(face = "bold", hjust = 0))
figuras <- character()
salva <- function(p, nome, largura, altura) {
  path <- file.path(out, paste0(nome, ".png"))
  ggsave(path, p, width = largura, height = altura, dpi = 200, bg = "white")
  figuras[[length(figuras) + 1]] <<- path
}

# Figura 1: tempo absoluto, GH200 / RTX 4090, por estratégia e carga. Escala divergente em log2, cinza em 1 e polos de
# mesma luminosidade (OKLab L 0,55 e 0,56); a cor satura em 1/2 e 2, e as células fora disso trazem o valor escrito.
ordem <- resumo_absoluto$estrategia
quebras <- c(0.5, 0.7, 1, 1.4, 2)
dados1 <- absoluta %>% mutate(estrategia = factor(estrategia, levels = rev(ordem)), carga = factor(carga, levels = CARGAS),
                              fora = abs(log2(razao_gh200_rtx4090)) > 1, texto = sub(".", ",", sprintf("%.2f", razao_gh200_rtx4090), fixed = TRUE))
p1 <- ggplot(dados1, aes(carga, estrategia, fill = log2(razao_gh200_rtx4090))) +
  geom_tile(colour = "white", linewidth = 0.5) +
  geom_text(data = filter(dados1, fora), aes(label = texto), colour = "white", size = 2.5, fontface = "bold") +
  scale_fill_gradient2(low = "#2370cd", mid = "#efefef", high = "#c8393a", midpoint = 0, limits = c(-1, 1),
                       oob = scales::squish, breaks = log2(quebras), labels = virgula(quebras)) +
  scale_x_discrete(labels = rotulo_carga, position = "top") +
  labs(title = "Tempo de kernels por simulação: GH200 / RTX 4090", x = NULL, y = NULL, fill = "GH200 /\nRTX 4090",
       subtitle = "Média geométrica dos blocos (16 na GH200, 10 nas RTX 4090). Azul: GH200 mais rápida.",
       caption = paste("Fletcher TTI, cargas de 120³ a 536³ (t = 0,5 s); estratégias pela mediana da razão.",
                       "A cor satura em 1/2 e 2; as células além disso trazem o valor.", sep = "\n")) +
  tema + theme(panel.grid = element_blank(), legend.position = "right", legend.key.height = unit(28, "pt"))
salva(p1, "fig1_tempo_absoluto", 6.2, 7.6)

# Figura 2: alternativas ao FP64 contra o FP64 nativo, nas duas arquiteturas.
fig2 <- razoes %>% filter(referencia == "fp64", estrategia %in% ALTERNATIVAS_FP64) %>%
  mutate(estrategia = factor(estrategia, levels = ALTERNATIVAS_FP64), x = match(carga, CARGAS),
         arquitetura = factor(arquitetura, levels = names(CORES_ARQ)))
p2 <- ggplot(fig2, aes(x, razao, colour = arquitetura)) +
  geom_hline(yintercept = 1, colour = EIXO, linewidth = 0.4) +
  geom_line(linewidth = 0.6) +
  geom_linerange(aes(ymin = ic95_inf, ymax = ic95_sup), linewidth = 0.6) +
  geom_point(size = 1.6) +
  facet_wrap(~estrategia, nrow = 1) +
  scale_x_continuous(breaks = seq_along(CARGAS), labels = rotulo_carga(CARGAS)) +
  scale_y_log10(labels = virgula) +
  scale_colour_manual(values = CORES_ARQ) +
  labs(title = "Alternativas ao FP64 contra o FP64 nativo", x = "Carga", y = "Razão do tempo contra o FP64 (log)",
       colour = NULL, subtitle = "Abaixo de 1: mais rápida que o FP64 da mesma GPU. Barras: IC de 95% do bootstrap de blocos.",
       caption = "fp32: FP32 nativo; dw32: palavra dupla em FP32; tci8fp64 e tci8crt: FP64 por componentes INT8 nos Tensor Cores; dp4afp64: idem por DP4A.") +
  tema + theme(legend.position = "top", legend.justification = "left", axis.text.x = element_text(angle = 90, vjust = 0.5))
salva(p2, "fig2_alternativas_fp64", 9, 3.6)

# Figura 3: razão contra o FP32 nas duas arquiteturas (cada ponto, uma estratégia; diagonal: mesma razão).
fig3 <- comparacao_razoes %>% filter(referencia == "fp32") %>% mutate(carga = factor(carga, levels = CARGAS, labels = rotulo_carga(CARGAS)))
lims3 <- range(c(fig3$razao_rtx4090, fig3$razao_gh200))
p3 <- ggplot(fig3, aes(razao_rtx4090, razao_gh200)) +
  geom_abline(slope = 1, intercept = 0, colour = EIXO, linewidth = 0.4) +
  geom_point(colour = CORES_ARQ[["RTX 4090"]], size = 1.3, alpha = 0.85) +
  geom_text(data = filter(fig3, estrategia == "fp64"), aes(label = "fp64"), colour = TINTA_2, size = 2.6, hjust = 0,
            nudge_x = 0.12) +
  facet_wrap(~carga, nrow = 2) +
  scale_x_log10(limits = lims3, labels = virgula) + scale_y_log10(limits = lims3, labels = virgula) + coord_equal() +
  labs(title = "Razão do tempo contra o FP32 em cada arquitetura", x = "RTX 4090 (log)", y = "GH200 (log)",
       subtitle = "Cada ponto é uma das 33 estratégias; na diagonal, a razão é a mesma nas duas GPUs.") +
  tema
salva(p3, "fig3_razoes_fp32", 8, 4.8)

# ---- Gravação ------------------------------------------------------------------------------------------------------------
tabelas <- list(
  verificacoes = verificacoes,
  comparabilidade = comparacao_config %>% count(campo, iguais = gh200 == rtx4090, name = "celulas") %>% arrange(campo),
  registradores = regs %>% arrange(estrategia, factor(carga, levels = CARGAS)),
  compilacao = compilador,
  condicoes_medida = condicoes,
  precisao_por_arquitetura = precisao,
  tempo_absoluto = absoluta,
  tempo_absoluto_por_estrategia = resumo_absoluto,
  razoes = razoes %>% select(-n_nos),
  comparacao_razoes = comparacao_razoes,
  concordancia = concordancia,
  transicoes_de_classe = transicoes,
  pares_h2_h3 = pares,
  checksums_entre_arquiteturas = checksums_estrategia,
  reproducao_edicao_e3 = reproducao %>% select(referencia, carga, estrategia, razao, razao_mg_edicao, classificacao,
                                               classificacao_boot_edicao) %>%
    arrange(referencia, factor(carga, levels = CARGAS), estrategia))
caminhos <- vapply(names(tabelas), function(n) write_table(tabelas[[n]], out, n), character(1))
gh_manifest <- file.path(gh_dir, "MANIFEST.sha256")
entradas <- c(gh_files, gh_manifest, e3_runs, e3_razoes_path)
ident <- git_identity(root)
write_json_file(list(
  script = "validations/_tools/etapa3_gh200_compare.R", commit = ident$commit,
  alteracoes_locais = length(system2("git", c("-C", shQuote(root), "status", "--porcelain", "--",
                                              "validations/_tools/etapa3_gh200_compare.R", "analysis/factorial/R/util.R"),
                                     stdout = TRUE)) > 0,
  r = R.version.string, ggplot2 = as.character(packageVersion("ggplot2")), semente = SEMENTE, bootstrap = B, sesoi = SESOI,
  edicao_e3 = basename(e3_dir), job_gh200 = "2085441",
  entradas = lapply(entradas, function(p) list(caminho = sub(paste0("^", root, "/"), "", p), sha256 = sha256_file(p)))),
  file.path(out, "inputs.json"))
saidas <- sort(c(caminhos, figuras, file.path(out, "inputs.json")))
writeLines(sprintf("%s  %s", vapply(saidas, sha256_file, character(1)), basename(saidas)), file.path(out, "outputs.sha256"))
message("saídas em ", out)
