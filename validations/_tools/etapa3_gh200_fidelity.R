#!/usr/bin/env Rscript
# Etapa 3 · segunda arquitetura, descritiva: fidelidade, na GH200, das estratégias do Fletcher cujo estado final muda
# entre a GH200 e as RTX 4090 (as 9 com MMA de ponto flutuante e o bf16), com o FP32 de controle (estado igual bit a bit
# nas duas). Compara as métricas do stencil_compare contra o FP64 da mesma GPU (L2 relativo e razão por plano da DEC-046,
# em p e q) com as da fidelidade do E3 nas RTX 4090. Diagnóstico (DEC-080): não confirma hipóteses.
# Antes de comparar, confere que a execução está completa, que a referência FP64 de cada carga tem o mesmo checksum nas
# duas arquiteturas, que o controle repete as métricas das RTX 4090 e que cada estado da GH200 é o do fatorial de tempo
# na mesma semente.
# Uso: Rscript etapa3_gh200_fidelity.R --gh200 RUN_DIR --rtx DIR[,DIR...] --factorial RUN_DIR --output DIR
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
rtx_dirs <- normalizePath(strsplit(arg("rtx"), ",")[[1]])
fat_dir <- normalizePath(arg("factorial"))
out <- arg("output")
dir.create(out, recursive = TRUE, showWarnings = FALSE)

CARGAS <- paste0("c", c(120, 184, 248, 312, 376, 440, 504, 536))
CONTROLE <- "fp32"
LIMITE_DEC046 <- 0.1  # razão por plano em p e em q (DEC-046)
METRICAS <- c("relative_l2_error", "max_abs_error_rel_running_plane_max_interior", "relative_l2_error_interior", "rmse",
              "max_abs_error", "nonfinite_candidate")

verificacoes <- tibble(verificacao = character(), aprovada = logical(), detalhe = character())
confere <- function(nome, ok, detalhe) {
  verificacoes <<- bind_rows(verificacoes, tibble(verificacao = nome, aprovada = isTRUE(ok), detalhe = detalhe))
  message(if (isTRUE(ok)) "[ok] " else "[FALHA] ", nome, ": ", detalhe)
  if (!isTRUE(ok)) stop("verificação falhou: ", nome)
}
le_csv <- function(path) read_csv(path, col_types = cols(.default = col_character()), progress = FALSE)

# ---- Dados -------------------------------------------------------------------------------------------------------------
gh_files <- sort(Sys.glob(file.path(gh_dir, "hydra-*", "fidelity", "summary.csv")))
confere("GH200: resumo da fidelidade presente", length(gh_files) >= 1, paste(basename(dirname(dirname(gh_files))), collapse = ", "))
gh <- bind_rows(lapply(gh_files, function(f) le_csv(f) %>% mutate(no = basename(dirname(dirname(f)))))) %>%
  filter(application == "fletcher")
plano <- bind_rows(lapply(sort(Sys.glob(file.path(gh_dir, "hydra-*", "fidelity", "plan.json"))), function(f) {
  p <- fromJSON(f)
  tibble(no = basename(dirname(dirname(f))), parte = p$part, tarefas = p$tasks, so = paste(p$only, collapse = ","))
}))
estrategias <- sort(strsplit(plano$so[1], ",")[[1]])
rtx_files <- file.path(rtx_dirs, "fidelity", "summary.csv")
confere("RTX 4090: resumos da fidelidade do E3 presentes", all(file.exists(rtx_files)), paste(basename(rtx_dirs), collapse = ", "))
rtx <- bind_rows(lapply(rtx_files, function(f) le_csv(f) %>% mutate(no = sub("^fid-([a-z0-9]+)-.*$", "\\1", basename(dirname(dirname(f))))))) %>%
  filter(application == "fletcher")

candidatos_gh <- gh %>% filter(strategy != "fp64")
confere("GH200: todas as tarefas do plano, com código 0",
        sum(plano$tarefas) == nrow(candidatos_gh) && all(gh$exit_code == "0") &&
          setequal(unique(candidatos_gh$strategy), estrategias) && setequal(unique(candidatos_gh$load), CARGAS) &&
          nrow(distinct(candidatos_gh, strategy, load, seed)) == nrow(candidatos_gh),
        sprintf("%d tarefas de %d no plano, %d estratégias × %d cargas, %d linhas com código diferente de 0",
                nrow(candidatos_gh), sum(plano$tarefas), length(estrategias), length(CARGAS), sum(gh$exit_code != "0")))
confere("GH200: o controle está no plano", CONTROLE %in% estrategias, paste(estrategias, collapse = ", "))

# ---- Referência FP64: o mesmo estado nas duas arquiteturas --------------------------------------------------------------
referencias <- bind_rows(gh %>% filter(strategy == "fp64") %>% mutate(arquitetura = "GH200"),
                         rtx %>% filter(strategy == "fp64") %>% mutate(arquitetura = "RTX 4090")) %>%
  group_by(load) %>%
  summarise(execucoes = n(), checksums = n_distinct(final_checksum), checksum = first(final_checksum),
            arquiteturas = paste(sort(unique(arquitetura)), collapse = " e "), .groups = "drop")
confere("Referência FP64 igual bit a bit nas duas arquiteturas, em cada carga",
        nrow(referencias) == length(CARGAS) && all(referencias$checksums == 1) && all(referencias$arquiteturas == "GH200 e RTX 4090"),
        sprintf("%d cargas, %d execuções da referência, um checksum por carga", nrow(referencias), sum(referencias$execucoes)))

# ---- Pares GH200 × RTX 4090 por estratégia, carga e semente ------------------------------------------------------------
longo <- function(df, arq) df %>% filter(strategy != "fp64", strategy %in% estrategias) %>%
  select(strategy, load, seed, final_checksum, any_of(as.vector(outer(c("p_", "q_"), METRICAS, paste0)))) %>%
  pivot_longer(-c(strategy, load, seed, final_checksum), names_to = c("campo", "metrica"), names_pattern = "^([pq])_(.*)$") %>%
  mutate(value = parse_num(value)) %>% rename(!!paste0("checksum_", arq) := final_checksum, !!arq := value)
pares <- inner_join(longo(gh, "gh200"), longo(rtx, "rtx4090"), by = c("strategy", "load", "seed", "campo", "metrica"))
confere("Pares completos entre as arquiteturas", nrow(distinct(pares, strategy, load, seed)) == nrow(candidatos_gh),
        sprintf("%d configurações com par nas RTX 4090", nrow(distinct(pares, strategy, load, seed))))
controle <- pares %>% filter(strategy == CONTROLE)
confere("Controle FP32: estado e métricas idênticos nas duas arquiteturas",
        all(controle$checksum_gh200 == controle$checksum_rtx4090) && isTRUE(all.equal(controle$gh200, controle$rtx4090, tolerance = 0)),
        sprintf("%d cargas, %d métricas comparadas", n_distinct(controle$load), nrow(controle)))

# O estado da fidelidade na GH200 é o do fatorial de tempo na GH200 (mesma estratégia, carga e semente)?
fatorial <- bind_rows(lapply(sort(Sys.glob(file.path(fat_dir, "hydra-*", "factorial", "runs.csv"))), le_csv)) %>%
  filter(exit_code == "0") %>% distinct(strategy, load, seed, checksum_fatorial = final_checksum)
mesmo_estado <- candidatos_gh %>% select(strategy, load, seed, final_checksum) %>% inner_join(fatorial, by = c("strategy", "load", "seed"))
confere("GH200: o estado da fidelidade é o do fatorial de tempo, na mesma semente",
        nrow(mesmo_estado) == nrow(candidatos_gh) && all(mesmo_estado$final_checksum == mesmo_estado$checksum_fatorial) &&
          !any(duplicated(mesmo_estado[c("strategy", "load", "seed")])),
        sprintf("%d de %d configurações com o mesmo checksum", sum(mesmo_estado$final_checksum == mesmo_estado$checksum_fatorial),
                nrow(candidatos_gh)))

# ---- Comparação ---------------------------------------------------------------------------------------------------------
largo <- pares %>% select(-starts_with("checksum_")) %>%
  pivot_wider(names_from = c(campo, metrica), values_from = c(gh200, rtx4090), names_glue = "{campo}_{metrica}_{.value}")
estados <- pares %>% distinct(strategy, load, seed, checksum_gh200, checksum_rtx4090)
dec046 <- function(pp, qp, pn, qn) case_when(is.na(pp) | is.na(qp) ~ NA_character_,
                                             pp <= LIMITE_DEC046 & qp <= LIMITE_DEC046 & pn %in% 0 & qn %in% 0 ~ "atende",
                                             TRUE ~ "nao_atende")
fidelidade <- largo %>% inner_join(estados, by = c("strategy", "load", "seed")) %>%
  transmute(estrategia = strategy, carga = load, semente = seed, estado_igual = checksum_gh200 == checksum_rtx4090,
            l2_p_rtx4090 = p_relative_l2_error_rtx4090, l2_p_gh200 = p_relative_l2_error_gh200,
            razao_l2_p = l2_p_gh200 / l2_p_rtx4090,
            l2_q_rtx4090 = q_relative_l2_error_rtx4090, l2_q_gh200 = q_relative_l2_error_gh200,
            razao_l2_q = l2_q_gh200 / l2_q_rtx4090,
            plano_p_rtx4090 = p_max_abs_error_rel_running_plane_max_interior_rtx4090,
            plano_p_gh200 = p_max_abs_error_rel_running_plane_max_interior_gh200,
            plano_q_rtx4090 = q_max_abs_error_rel_running_plane_max_interior_rtx4090,
            plano_q_gh200 = q_max_abs_error_rel_running_plane_max_interior_gh200,
            nao_finitos_gh200 = p_nonfinite_candidate_gh200 + q_nonfinite_candidate_gh200,
            dec046_rtx4090 = dec046(plano_p_rtx4090, plano_q_rtx4090, p_nonfinite_candidate_rtx4090, q_nonfinite_candidate_rtx4090),
            dec046_gh200 = dec046(plano_p_gh200, plano_q_gh200, p_nonfinite_candidate_gh200, q_nonfinite_candidate_gh200)) %>%
  arrange(estrategia, factor(carga, levels = CARGAS))
por_estrategia <- fidelidade %>% group_by(estrategia) %>%
  summarise(estado_igual = all(estado_igual), l2_p_rtx4090_min = min(l2_p_rtx4090), l2_p_rtx4090_max = max(l2_p_rtx4090),
            l2_p_gh200_min = min(l2_p_gh200), l2_p_gh200_max = max(l2_p_gh200),
            razao_l2_p_mediana = exp(median(log(razao_l2_p))), razao_l2_p_min = min(razao_l2_p), razao_l2_p_max = max(razao_l2_p),
            razao_l2_q_mediana = exp(median(log(razao_l2_q))),
            dec046_atende_rtx4090 = sum(dec046_rtx4090 == "atende"), dec046_atende_gh200 = sum(dec046_gh200 == "atende"),
            dec046_mudou = sum(dec046_rtx4090 != dec046_gh200), nao_finitos_gh200 = sum(nao_finitos_gh200), .groups = "drop") %>%
  arrange(desc(estado_igual), estrategia)

# ---- Figura 4: L2 relativo de p contra o FP64, por carga, nas duas arquiteturas -----------------------------------------
CORES_ARQ <- c("RTX 4090" = "#257de0", "GH200" = "#f47230")  # posições 1 e 2 da paleta categórica validada
rotulo_carga <- function(x) paste0(sub("^c", "", x), "³")
virgula <- function(x) vapply(x, function(v) if (is.na(v)) NA_character_ else
  sub("e-0?", "e-", sub(".", ",", format(signif(v, 3), trim = TRUE, scientific = TRUE, drop0trailing = TRUE), fixed = TRUE)),
  character(1))
dados4 <- fidelidade %>% select(estrategia, carga, `RTX 4090` = l2_p_rtx4090, GH200 = l2_p_gh200) %>%
  pivot_longer(c(`RTX 4090`, GH200), names_to = "arquitetura", values_to = "l2") %>%
  mutate(x = match(carga, CARGAS), arquitetura = factor(arquitetura, levels = names(CORES_ARQ)),
         estrategia = factor(estrategia, levels = por_estrategia$estrategia))
# Forma além da cor: anel vazado nas RTX 4090 e ponto cheio na GH200, para a coincidência das duas ficar visível.
p4 <- ggplot(dados4, aes(x, l2, colour = arquitetura, shape = arquitetura)) +
  geom_line(linewidth = 0.5) +
  geom_point(aes(size = arquitetura), stroke = 0.8) +
  scale_shape_manual(values = c("RTX 4090" = 1, "GH200" = 16)) +
  scale_size_manual(values = c("RTX 4090" = 2.4, "GH200" = 1.1)) +
  facet_wrap(~estrategia, nrow = 2, scales = "free_y") +
  scale_x_continuous(breaks = c(1, 4, 8), labels = rotulo_carga(CARGAS[c(1, 4, 8)])) +
  scale_y_log10(labels = virgula) +
  scale_colour_manual(values = CORES_ARQ) +
  labs(title = "Fidelidade contra o FP64 da mesma GPU: L2 relativo de p", x = "Carga", y = "L2 relativo (log)",
       colour = NULL, shape = NULL, size = NULL,
       subtitle = paste("As estratégias com estado final diferente entre as arquiteturas e o FP32 de controle;",
                        "escala própria em cada painel."),
       caption = "Fletcher TTI em t = 0,5 s, uma execução por configuração, mesma semente nas duas GPUs.") +
  theme_minimal(base_size = 9, base_family = "sans") +
  theme(text = element_text(colour = "#191919"), axis.text = element_text(colour = "#666666"),
        panel.grid.minor = element_blank(), panel.grid.major = element_line(colour = "#e7e7e7", linewidth = 0.3),
        plot.title.position = "plot", plot.title = element_text(face = "bold", size = 10),
        plot.subtitle = element_text(colour = "#666666"), plot.caption = element_text(colour = "#666666", hjust = 0),
        strip.text = element_text(face = "bold", hjust = 0), legend.position = "top", legend.justification = "left")
fig4 <- file.path(out, "fig4_fidelidade_l2.png")
ggsave(fig4, p4, width = 9, height = 4.4, dpi = 200, bg = "white")

# ---- Gravação ------------------------------------------------------------------------------------------------------------
tabelas <- list(fidelidade_verificacoes = verificacoes, fidelidade_referencias = referencias,
                fidelidade_entre_arquiteturas = fidelidade, fidelidade_por_estrategia = por_estrategia)
caminhos <- vapply(names(tabelas), function(n) write_table(tabelas[[n]], out, n), character(1))
entradas <- c(gh_files, Sys.glob(file.path(gh_dir, "hydra-*", "fidelity", "plan.json")), file.path(gh_dir, "MANIFEST.sha256"),
              rtx_files, file.path(rtx_dirs, "MANIFEST.sha256"), sort(Sys.glob(file.path(fat_dir, "hydra-*", "factorial", "runs.csv"))))
entradas <- entradas[file.exists(entradas)]
ident <- git_identity(root)
write_json_file(list(
  script = "validations/_tools/etapa3_gh200_fidelity.R", commit = ident$commit,
  alteracoes_locais = length(system2("git", c("-C", shQuote(root), "status", "--porcelain", "--",
                                              "validations/_tools/etapa3_gh200_fidelity.R", "analysis/factorial/R/util.R"),
                                     stdout = TRUE)) > 0,
  r = R.version.string, ggplot2 = as.character(packageVersion("ggplot2")), limite_dec046 = LIMITE_DEC046, controle = CONTROLE,
  entradas = lapply(entradas, function(p) list(caminho = sub(paste0("^", root, "/"), "", p), sha256 = sha256_file(p)))),
  file.path(out, "inputs_fidelidade.json"))
saidas <- sort(c(caminhos, fig4, file.path(out, "inputs_fidelidade.json")))
writeLines(sprintf("%s  %s", vapply(saidas, sha256_file, character(1)), basename(saidas)), file.path(out, "outputs_fidelidade.sha256"))
message("saídas em ", out)
