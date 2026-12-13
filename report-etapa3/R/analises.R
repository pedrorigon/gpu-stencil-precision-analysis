# Análises que faltavam ao relatório da Etapa 3, sobre a edição final do E3 (6cf61841…) e a
# fidelidade do passo de validação. Nada aqui muda as estimativas registradas; tudo é descritivo, salvo o que a edição
# já confirmou (H1 a H3).
#   Q2  fidelidade e aprovação pelo critério do plano (accuracy.R, as mesmas regras da edição);
#   Q3  expoente de escala do tempo com o número de células, no regime em que o conjunto de trabalho já está na DRAM;
#   Q4  fronteira de Pareto custo × erro por carga (a regra de dominância do pareto_front registrado);
#   MODEL  modelo de banda: tempo por atualização contra bytes por atualização nas estratégias limitadas pela memória;
#   H4  descritiva (o pré-registro a rebaixou): inclinação de log2 do erro por bit de mantissa no Fletcher.

# ---- Leitura ---------------------------------------------------------------------------------------------------------
carrega_razoes <- function() {
  le_csv(file.path(EDICAO, "e3", "tables", "e3_razoes_agregadas.csv")) %>%
    mutate(across(c(log_razao, ep_log, razao, ic95_inf, ic95_sup, ic90_inf, ic90_sup, gl), as.numeric)) %>%
    select(application, precision, workload_id, referencia, razao, ic95_inf, ic95_sup, ic90_inf, ic90_sup, gl,
           classificacao)
}

carrega_rodadas <- function() {
  r <- le_csv(file.path(EDICAO, "native", "runs_all.csv"))
  stopifnot(all(parse_lgl(r$valid)))
  r %>% transmute(application, precision, workload_id, node, replicate, stochastic = parse_lgl(stochastic),
                  cells = as.numeric(cells), steps = as.numeric(steps), bpu = as.numeric(mem_min_bytes_per_update),
                  t = as.numeric(kernel_time_per_sim_s), l2 = as.numeric(gpu_l2_cache_bytes),
                  barramento = as.numeric(gpu_memory_bus_width_bits), clock_mem = as.numeric(gpu_memory_lock_mhz),
                  clock_sm = as.numeric(gpu_lock_mhz), clock_medio = as.numeric(nvml_sm_clock_mean_mhz), gpu = gpu_name)
}

# Uma linha por tarefa de fidelidade, no formato das colunas acc_* que a análise registrada usa (campo principal: p no
# Fletcher, temperatura no HotSpot3D; o q do Fletcher em acc_q_*).
carrega_fidelidade <- function(sr) {
  fid <- map_dfr(FIDELIDADE, function(d) le_csv(file.path(d, "fidelity", "summary.csv")) %>%
                   mutate(node = str_match(d, "fid-(tupi\\d+)-")[, 2]))
  dup <- fid %>% count(application, load, strategy, seed, node) %>% filter(n > 1)
  stopifnot(nrow(dup) == 0)
  ref <- fid %>% filter(strategy == "fp64")
  cand <- fid %>% filter(strategy != "fp64")
  num <- function(x) suppressWarnings(as.numeric(x))
  acc <- cand %>% transmute(
    application, precision = strategy, workload_id = carga_de_validacao(application, load), node,
    stochastic = precision %in% sr, rounding_seed = seed, exit_code,
    acc_relative_l2_error = num(p_relative_l2_error), acc_max_abs_error = num(p_max_abs_error),
    acc_max_abs_error_rel_running_plane_max_interior = num(p_max_abs_error_rel_running_plane_max_interior),
    acc_rmse = num(p_rmse),
    acc_q_relative_l2_error = num(q_relative_l2_error), acc_q_max_abs_error = num(q_max_abs_error),
    acc_q_max_abs_error_rel_running_plane_max_interior = num(q_max_abs_error_rel_running_plane_max_interior),
    acc_nonfinite_candidate = num(p_nonfinite_candidate), acc_q_nonfinite_candidate = num(q_nonfinite_candidate),
    acc_error = ifelse(exit_code == "0", "", paste0("exit ", exit_code, ": ", stderr)), acc_q_error = acc_error,
    acc_nonfinite_reference = 0, acc_q_nonfinite_reference = 0,
    acc_criterion_pass = NA, acc_criterion_metric = NA_character_)
  list(acc = acc, referencias = ref, recusas = cand %>% filter(exit_code != "0") %>%
         transmute(application, precision = strategy, workload_id = carga_de_validacao(application, load), exit_code,
                   motivo = str_squish(str_sub(stderr, 1, 120))))
}

carrega_plano <- function() jsonlite::fromJSON(PLANO, simplifyVector = TRUE)

# ---- Q2: fidelidade e aprovação ------------------------------------------------------------------------------------------
fidelidade <- function(acc, plano) {
  linhas <- acceptance_rows(acc, plano)
  t2 <- acceptance_table(linhas)
  # Erro L2 relativo do campo principal (mediana entre sementes no SR), para as curvas de erro × carga e a H4.
  l2 <- linhas %>% filter(exit_code == "0") %>%
    group_by(application, precision, workload_id, stochastic) %>%
    summarise(l2 = median(acc_relative_l2_error), l2_min = min(acc_relative_l2_error), l2_max = max(acc_relative_l2_error),
              l2_q = if (all(is.na(acc_q_relative_l2_error))) NA_real_ else median(acc_q_relative_l2_error),
              n_sementes = n_distinct(rounding_seed), .groups = "drop")
  list(t2 = t2, l2 = l2)
}

# ---- Médias por configuração ---------------------------------------------------------------------------------------------
# Média geométrica dos 10 blocos (2 nós × 5) de cada estratégia e carga; tempo por atualização de célula e o conjunto de
# trabalho mínimo (bytes por atualização × células, o que o kernel lê e escreve por passo).
medias_configuracao <- function(rod) {
  rod %>% group_by(application, precision, workload_id, cells, steps, bpu, l2) %>%
    summarise(n = n(), t = exp(mean(log(t))), .groups = "drop") %>%
    mutate(t_atualizacao_ns = t / (cells * steps) * 1e9, conjunto_bytes = bpu * cells,
           na_l2 = conjunto_bytes <= l2)
}

# ---- Q3: expoente de escala ------------------------------------------------------------------------------------------------
# log T = a + k log(células), por estratégia, nas cargas em que o conjunto de trabalho de todas as estratégias já excede
# a L2 (Fletcher: todas; HotSpot3D: a partir de 1024²×16). k = 1 é tempo proporcional às células.
escala <- function(med) {
  regime_dram <- med %>% group_by(application, workload_id) %>% filter(all(!na_l2)) %>% ungroup()
  regime_dram %>% group_by(application, precision) %>%
    group_modify(function(g, k) {
      fit <- lm(log(t) ~ log(cells), data = g)
      ci <- suppressMessages(confint(fit))
      tibble(n_cargas = nrow(g), expoente = unname(coef(fit)[2]), expoente_inf = ci[2, 1], expoente_sup = ci[2, 2],
             r2 = summary(fit)$r.squared)
    }) %>% ungroup()
}

# ---- Modelo de banda ----------------------------------------------------------------------------------------------------
# Na maior carga de cada aplicação: tempo por atualização (ns) = a + b × bytes por atualização, ajustado só nas
# estratégias cuja aritmética é nativa em CUDA Cores, sem SR e sem emulação (escolhidas antes de olhar os tempos). Com a
# perto de 0, o tempo é proporcional aos bytes e 1/b é a banda efetiva (GB/s); um a grande é um custo por atualização que
# não depende dos bytes (cálculo ou latência), e então 1/b não é banda. Quem fica acima da reta gasta mais que ela prevê.
LIMITADAS_MEMORIA <- list(
  hotspot3d = c("fp32", "fp32d", "fp32dc", "fp16c", "fp16res", "fp16t32", "bf16t32"),
  fletcher = c("fp32", "fp32diff", "fp32nd", "bf16", "fp16nd", "bf16nd", "fp16t32", "bf16t32", "fp16ndk"))

banda <- function(med, rod) {
  pico <- rod %>% distinct(application, barramento, clock_mem) %>%
    mutate(pico_gbs = 2 * clock_mem * 1e6 * barramento / 8 / 1e9)
  stopifnot(n_distinct(pico$pico_gbs) == 1)
  maior <- med %>% group_by(application) %>% filter(cells == max(cells)) %>% ungroup() %>%
    mutate(banda_gbs = bpu / t_atualizacao_ns, fracao_pico = banda_gbs / pico$pico_gbs[1],
           referencia_banda = map2_lgl(application, precision, ~ .y %in% LIMITADAS_MEMORIA[[.x]]))
  ajustes <- maior %>% filter(referencia_banda) %>% group_by(application) %>%
    group_modify(function(g, k) {
      fit <- lm(t_atualizacao_ns ~ bpu, data = g)
      ci <- suppressMessages(confint(fit))
      tibble(n = nrow(g), intercepto_ns = unname(coef(fit)[1]), inclinacao_ns_por_byte = unname(coef(fit)[2]),
             banda_gbs = 1 / unname(coef(fit)[2]), banda_inf = 1 / ci[2, 2], banda_sup = 1 / ci[2, 1],
             r2 = summary(fit)$r.squared)
    }) %>% ungroup() %>% mutate(pico_gbs = pico$pico_gbs[1])
  fp32 <- maior %>% filter(precision == "fp32") %>% select(application, t_fp32 = t_atualizacao_ns)
  ajustes <- ajustes %>% left_join(fp32, by = "application") %>% mutate(fracao_fixa_fp32 = intercepto_ns / t_fp32) %>%
    select(-t_fp32)
  maior <- maior %>% left_join(ajustes %>% select(application, intercepto_ns, inclinacao_ns_por_byte), by = "application") %>%
    mutate(previsto_ns = intercepto_ns + inclinacao_ns_por_byte * bpu, excesso = t_atualizacao_ns / previsto_ns) %>%
    select(-intercepto_ns, -inclinacao_ns_por_byte)
  list(pontos = maior, ajustes = ajustes)
}

# ---- Q4: fronteira de Pareto ---------------------------------------------------------------------------------------------
# Custo = razão de tempo contra o FP64 (modelo agregado da edição, com IC de 95%); erro = valor do critério de aprovação
# (SR: mediana entre sementes). A regra é a do pareto_front registrado: ordena por custo e erro e fica na fronteira quem
# baixa o menor erro visto; sem erro medido (recusa de domínio) ou com erro não finito, fica fora e marcado.
# Desvio declarado: o FP64 entra com custo 1 e erro 0 (a referência contra si mesma), em vez de ficar de fora por não ter
# erro medido. Sem isso, uma estratégia mais lenta e menos exata que o FP64 ficaria na fronteira.
# A figura usa uma segunda fronteira, só entre as aprovadas pelo critério, em custo × erro L2 relativo do campo principal:
# a razão por plano do Fletcher decide a aprovação, mas não mede o tamanho do erro (vale 1 quando o formato zera valores
# minúsculos à frente da onda, e explode no posit). As duas fronteiras ficam na tabela.
fronteira <- function(custo, erro, elegivel) {
  ok <- elegivel & is.finite(custo) & !is.na(erro) & is.finite(erro)
  front <- rep(FALSE, length(custo))
  best <- Inf
  for (j in which(ok)[order(custo[ok], erro[ok])]) if (erro[j] < best) { front[j] <- TRUE; best <- erro[j] }
  front
}
pareto <- function(razoes, t2, l2) {
  custo <- razoes %>% filter(referencia == "fp64") %>%
    select(application, precision, workload_id, custo = razao, custo_inf = ic95_inf, custo_sup = ic95_sup)
  referencia <- custo %>% distinct(application, workload_id) %>%
    mutate(precision = "fp64", custo = 1, custo_inf = 1, custo_sup = 1)
  bind_rows(custo, referencia) %>%
    left_join(t2 %>% select(application, precision, workload_id, erro = valor, erro_min = valor_min, erro_max = valor_max,
                            aprovada, tipo, limite), by = c("application", "precision", "workload_id")) %>%
    left_join(l2 %>% select(application, precision, workload_id, erro_l2 = l2, erro_l2_min = l2_min, erro_l2_max = l2_max),
              by = c("application", "precision", "workload_id")) %>%
    mutate(erro = ifelse(precision == "fp64", 0, erro), erro_min = ifelse(precision == "fp64", 0, erro_min),
           erro_max = ifelse(precision == "fp64", 0, erro_max), aprovada = ifelse(precision == "fp64", TRUE, aprovada),
           erro_l2 = ifelse(precision == "fp64", 0, erro_l2), tipo = ifelse(precision == "fp64", "referência", tipo)) %>%
    group_by(application, workload_id) %>%
    mutate(na_fronteira = fronteira(custo, erro, TRUE),
           na_fronteira_aprovadas = fronteira(custo, erro_l2, aprovada %in% TRUE),
           situacao = case_when(is.na(erro) ~ "sem medida de erro", !is.finite(erro) ~ "erro não finito", TRUE ~ "medido")) %>%
    ungroup() %>% arrange(application, workload_id, custo)
}

# ---- H4 descritiva ----------------------------------------------------------------------------------------------------
# Fletcher, aritmética emulada corretamente arredondada E8M10 a E8M19: inclinação de log2(L2 relativo de p) por bit de
# mantissa em cada carga (pré-registro: −1 ± 0,2 seria meio erro por bit).
h4 <- function(l2) {
  l2 %>% filter(application == "fletcher", precision %in% c("emue8m10", "emue8m13", "emue8m16", "emue8m19")) %>%
    mutate(bits = as.numeric(str_match(precision, "m(\\d+)$")[, 2])) %>%
    group_by(workload_id) %>%
    group_modify(function(g, k) {
      fit <- lm(log2(l2) ~ bits, data = g)
      ci <- suppressMessages(confint(fit))
      tibble(n = nrow(g), inclinacao = unname(coef(fit)[2]), inclinacao_inf = ci[2, 1], inclinacao_sup = ci[2, 2])
    }) %>% ungroup()
}

# ---- Verificações (antes de qualquer figura) --------------------------------------------------------------------------
verificacoes <- function(res) {
  v <- tibble(verificacao = character(), aprovada = logical(), detalhe = character())
  confere <- function(nome, ok, detalhe) {
    v <<- bind_rows(v, tibble(verificacao = nome, aprovada = isTRUE(ok), detalhe = detalhe))
    message(if (isTRUE(ok)) "[ok] " else "[FALHA] ", nome, ": ", detalhe)
    if (!isTRUE(ok)) stop("verificação falhou: ", nome)
  }
  snap <- jsonlite::fromJSON(file.path(EDICAO, "snapshot.json"), simplifyVector = FALSE)
  usados <- c("e3/tables/e3_razoes_agregadas.csv", "native/runs_all.csv")
  confere("Edição do E3 íntegra", all(map_lgl(usados, ~ identical(snap$outputs[[.x]], sha256_file(file.path(EDICAO, .x))))),
          paste(usados, collapse = " e "))
  manifestos <- map_lgl(FIDELIDADE, function(d) {
    m <- read_lines(file.path(d, "MANIFEST.sha256"))
    linha <- m[str_detect(m, "  \\./fidelity/summary\\.csv$")]
    length(linha) == 1 && identical(str_sub(linha, 1, 64), sha256_file(file.path(d, "fidelity", "summary.csv")))
  })
  confere("Resumos da fidelidade conferem com os manifestos", all(manifestos), paste(basename(FIDELIDADE), collapse = ", "))
  ref <- res$referencias_fidelidade %>% count(application, load)
  confere("Referência FP64 com um só checksum por carga nos três nós", all(ref$n == 1) && nrow(ref) == 16,
          sprintf("%d cargas, %d execuções", nrow(ref), sum(res$referencias_fidelidade$execucoes)))
  faltam <- res$razoes %>% distinct(application, precision, workload_id) %>% filter(precision != "fp64") %>%
    anti_join(res$t2 %>% filter(!is.na(valor)), by = c("application", "precision", "workload_id")) %>%
    anti_join(res$recusas, by = c("application", "precision", "workload_id"))
  confere("Toda configuração de tempo tem fidelidade, salvo recusa de domínio", nrow(faltam) == 0,
          sprintf("%d recusas (%s)", nrow(res$recusas), paste(unique(res$recusas$precision), collapse = ", ")))
  confere("Sem valores não finitos na fidelidade", sum(res$t2$nao_finitos, na.rm = TRUE) == 0, "0 linhas")
  confere("Determinísticas com um só valor entre nós e tentativas", !any(res$t2$valores_inconsistentes, na.rm = TRUE), "")
  pares <- pares_checksum()
  confere("Estado final igual entre o passo de validação e as execuções de tempo",
          nrow(pares) > 0 && all(pares$chk_validacao == pares$chk_tempo),
          sprintf("%d pares (configuração e, no SR, semente)", nrow(pares)))
  v
}

# Pares de estado final entre o passo de validação e as execuções de tempo do E3: mesma configuração e, nas estratégias
# com SR, mesma semente. O checksum do tempo tem de ser um só por chave (entre blocos e nós).
pares_checksum <- function() {
  fid <- map_dfr(FIDELIDADE, function(d) le_csv(file.path(d, "fidelity", "summary.csv"))) %>%
    filter(exit_code == "0") %>%
    transmute(application, precision = strategy, workload_id = carga_de_validacao(application, load), seed,
              chk_validacao = final_checksum)
  tempo <- le_csv(file.path(EDICAO, "native", "runs_all.csv")) %>%
    transmute(application, precision, workload_id, seed = ifelse(parse_lgl(stochastic), seed, NA_character_),
              chk_tempo = final_checksum) %>% distinct()
  if (anyDuplicated(tempo %>% select(-chk_tempo))) stop("execuções de tempo com mais de um checksum na mesma chave")
  bind_rows(fid %>% inner_join(tempo %>% filter(is.na(seed)) %>% select(-seed), by = c("application", "precision", "workload_id")),
            fid %>% inner_join(tempo %>% filter(!is.na(seed)), by = c("application", "precision", "workload_id", "seed")))
}

# ---- Execução -----------------------------------------------------------------------------------------------------------
roda_analises <- function() {
  razoes <- carrega_razoes() %>% left_join(CATALOGO %>% select(application, precision, familia), by = c("application", "precision"))
  stopifnot(!any(is.na(razoes$familia)))
  rod <- carrega_rodadas()
  sr <- rod %>% filter(stochastic) %>% distinct(precision) %>% pull()
  fid <- carrega_fidelidade(sr)
  plano <- carrega_plano()
  f <- fidelidade(fid$acc, plano)
  med <- medias_configuracao(rod)
  out <- list(
    razoes = razoes, medias = med, t2 = f$t2, erro_l2 = f$l2, recusas = fid$recusas,
    escala = escala(med), pareto = pareto(razoes, f$t2, f$l2), h4 = h4(f$l2))
  b <- banda(med, rod)
  out$banda_pontos <- b$pontos
  out$banda_ajustes <- b$ajustes
  out$condicoes <- rod %>% group_by(gpu, node) %>%
    summarise(clock_sm = paste(sort(unique(clock_sm)), collapse = ";"), clock_mem = paste(sort(unique(clock_mem)), collapse = ";"),
              linhas = n(), .groups = "drop")
  out$referencias_fidelidade <- fid$referencias %>% count(application, load, final_checksum, name = "execucoes")
  out$verificacoes <- verificacoes(out)
  out
}

grava_analises <- function(res) {
  dir.create(SAIDA_DADOS, recursive = TRUE, showWarnings = FALSE)
  caminhos <- imap_chr(res, function(df, nome) write_table(df, SAIDA_DADOS, nome))
  entradas <- c(file.path(EDICAO, "snapshot.json"), file.path(EDICAO, "e3", "tables", "e3_razoes_agregadas.csv"),
                file.path(EDICAO, "native", "runs_all.csv"), PLANO,
                file.path(FIDELIDADE, "fidelity", "summary.csv"), map_chr(MANIFESTOS, "arquivo"),
                file.path(c(X6, X1, X2, EVOL_EDICAO), "snapshot.json"), DISCRETIZACAO)
  rel <- function(p) sub(paste0("^", ROOT, "/"), "", p)
  id <- git_identity(ROOT)
  write_json_file(list(script = "report-etapa3/R/analises.R", commit = id$commit,
                       alteracoes_locais = length(system2("git", c("-C", shQuote(ROOT), "status", "--porcelain", "--",
                                                                   "report-etapa3/R", "analysis"), stdout = TRUE)) > 0,
                       r = R.version.string,
                       entradas = map(entradas, ~ list(caminho = rel(.x), sha256 = sha256_file(.x)))),
                  file.path(SAIDA_DADOS, "entradas.json"))
  todos <- sort(c(caminhos, file.path(SAIDA_DADOS, "entradas.json")))
  writeLines(sprintf("%s  %s", map_chr(todos, sha256_file), basename(todos)), file.path(SAIDA_DADOS, "saidas.sha256"))
  invisible(caminhos)
}
