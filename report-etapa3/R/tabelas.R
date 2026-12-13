# Números e tabelas do texto (tabelas/numeros.tex e tabelas/*.tex): todo valor citado no relatório sai daqui, a partir
# da edição do E3, das análises deste diretório e das tabelas da validação da GH200. Nenhum número é digitado no .tex.

# Negativos com o sinal de menos tipográfico; faixa com as duas pontas iguais vira um valor só.
tex_num <- function(x, digits = 2) sub("^-", "$-$", br(x, digits))
tex_sig <- function(x, sig = 2) sub("^-", "$-$", br_sig(x, sig))
faixa <- function(x, digits = 2, sep = "--") {
  lo <- tex_num(min(x), digits); hi <- tex_num(max(x), digits)
  if (identical(lo, hi)) lo else paste0(lo, sep, hi)
}
pct <- function(x, digits = 0) paste0(tex_num(100 * x, digits), "\\,\\%")
# Enumeração com "e" antes do último item.
lista_e <- function(x) if (length(x) <= 1) x else paste(paste(head(x, -1), collapse = ", "), "e", tail(x, 1))
escapa <- function(x) gsub("_", "\\\\_", x)

numeros <- function(res) {
  rz <- res$razoes
  sub <- le_csv(file.path(EDICAO, "e3", "tables", "e3_confirmatorias_subtestes.csv")) %>%
    mutate(across(c(razao, ic95_inf, ic95_sup), as.numeric))
  conf <- le_csv(file.path(EDICAO, "e3", "tables", "e3_confirmatorias.csv")) %>%
    mutate(across(c(razao_max_ic95_sup, p_holm), as.numeric))
  vc <- le_csv(file.path(EDICAO, "e3", "tables", "e3_componentes_variancia.csv")) %>% mutate(dp = as.numeric(dp))
  tau <- le_csv(file.path(EDICAO, "factorial", "tables", "h4_concordancia_nos.csv")) %>% mutate(tau_b = as.numeric(tau_b))
  classes <- le_csv(file.path(EDICAO, "e3", "tables", "e3_classes_resumo.csv")) %>% mutate(n = as.integer(n))
  atip <- le_csv(file.path(EDICAO, "factorial", "tables", "atipicos.csv"))
  r <- function(app, s, ref, cond = TRUE) rz %>% filter(application == app, precision %in% s, referencia == ref)
  dram <- function(d) d %>% filter(cells_de(workload_id) >= 1024 * 1024 * 16)
  n <- list()
  # Coleta e desenho
  n$NumLinhas <- format(sum(res$medias$n), big.mark = ".", decimal.mark = ",")
  n$NumBlocos <- as.character(sum(res$medias$n) / sum(res$medias %>% distinct(application, precision, workload_id) %>% nrow()))
  n$NumEstrFl <- as.character(sum(CATALOGO$application == "fletcher"))
  n$NumEstrHs <- as.character(sum(CATALOGO$application == "hotspot3d"))
  n$NumAtipicos <- as.character(nrow(atip))
  n$NumTauMin <- tex_num(min(tau$tau_b), 2)
  if (min(tau$tau_b) < 0.9) stop("o texto diz que a ordem das estratégias é praticamente a mesma nos dois nós")
  n$NumParesChecksum <- as.character(nrow(pares_checksum()))
  # Classes
  cl <- function(app, ref, k) as.character(sum(classes$n[classes$application == app & classes$referencia == ref & classes$classificacao == k]))
  tot <- function(app, ref) as.character(sum(classes$n[classes$application == app & classes$referencia == ref]))
  for (app in c("fletcher", "hotspot3d")) for (ref in c("fp32", "fp64")) {
    tag <- paste0(if (app == "fletcher") "Fl" else "Hs", if (ref == "fp32") "Trinta" else "Sessenta")
    n[[paste0("NumRapida", tag)]] <- cl(app, ref, "mais_rapida")
    n[[paste0("NumLenta", tag)]] <- cl(app, ref, "mais_lenta")
    n[[paste0("NumEquiv", tag)]] <- cl(app, ref, "equivalente")
    n[[paste0("NumInconc", tag)]] <- cl(app, ref, "inconclusiva")
    n[[paste0("NumTotal", tag)]] <- tot(app, ref)
  }
  # Fletcher contra FP32
  n$FlDezesseis <- faixa(r("fletcher", c("bf16", "fp16nd", "bf16nd", "fp16ndsr"), "fp32")$razao)
  n$FlMistas <- faixa(r("fletcher", c("fp16t32", "fp16ndk", "bf16t32"), "fp32")$razao)
  n$FlTC <- faixa(r("fletcher", c("tc16", "tc16h", "tcbf16", "bfp16tc16", "tctf32"), "fp32")$razao, 1)
  n$FlExpansoes <- faixa(r("fletcher", c("tcbf16x3", "tcbf16x6", "tcbf16x9", "tctf32x3"), "fp32")$razao, 1)
  n$FlFPsessentaquatro <- faixa(r("fletcher", "fp64", "fp32")$razao, 1)
  n$FlFPtrintadoisSobreSessenta <- faixa(r("fletcher", "fp32", "fp64")$razao, 3)
  n$FlLentasFPsessentaquatro <- faixa(r("fletcher", c("tci8fp64", "dp4afp64", "tci8crt"), "fp64")$razao, 1)
  n$FlCtrlTC <- faixa(r("fletcher", "tc32control", "fp32")$razao, 1, " a ")
  # HotSpot3D contra FP32
  h <- function(s, ref = "fp32") r("hotspot3d", s, ref)
  n$HsFPdezesseisCPequena <- faixa(h("fp16c") %>% filter(workload_id %in% c("hs3d-512x512x8-s5000", "hs3d-1024x1024x4-s5000")) %>% pull(razao))
  n$HsFPdezesseisCOito <- tex_num(h("fp16c") %>% filter(workload_id == "hs3d-1024x1024x8-s5000") %>% pull(razao))
  n$HsFPdezesseisCDram <- faixa(h("fp16c") %>% dram() %>% pull(razao))
  n$HsWsrOito <- faixa(h(c("fp16wsr", "bf16wsr")) %>% filter(workload_id == "hs3d-1024x1024x8-s5000") %>% pull(razao))
  n$HsWsrDram <- faixa(h(c("fp16wsr", "bf16wsr")) %>% dram() %>% pull(razao))
  n$HsWsrPequena <- faixa(h(c("fp16wsr", "bf16wsr")) %>% filter(workload_id %in% c("hs3d-512x512x8-s5000", "hs3d-1024x1024x4-s5000")) %>% pull(razao))
  n$HsTCPequena <- faixa(h(c("tc16", "tc16h")) %>% filter(workload_id %in% c("hs3d-512x512x8-s5000", "hs3d-1024x1024x4-s5000")) %>% pull(razao), 1)
  n$HsTCDram <- faixa(h(c("tc16", "tc16h")) %>% filter(cells_de(workload_id) >= 1024 * 1024 * 8) %>% pull(razao))
  n$HsFPsessentaquatroPequena <- faixa(h("fp64") %>% filter(workload_id %in% c("hs3d-512x512x8-s5000", "hs3d-1024x1024x4-s5000")) %>% pull(razao), 1)
  n$HsFPsessentaquatroDram <- faixa(h("fp64") %>% filter(cells_de(workload_id) >= 1024 * 1024 * 8) %>% pull(razao), 1)
  # Hipóteses
  hh <- function(k) conf %>% filter(hipotese == k)
  n$HUmMax <- tex_num(hh("H1")$razao_max_ic95_sup, 2)
  n$HDoisFaixa <- faixa(sub %>% filter(hipotese == "H2") %>% pull(razao))
  n$HDoisMax <- tex_num(hh("H2")$razao_max_ic95_sup, 2)
  n$HTresAtendem <- hh("H3")$atendem
  n$HTresFl <- faixa(sub %>% filter(hipotese == "H3", application == "fletcher") %>% pull(razao))
  n$HTresHsPequena <- tex_num(sub %>% filter(hipotese == "H3", carga == "hs3d-512x512x8-s5000") %>% pull(razao))
  n$HTresHsGrande <- faixa(sub %>% filter(hipotese == "H3", application == "hotspot3d", carga != "hs3d-512x512x8-s5000") %>% pull(razao))
  n$HTresHsSup <- tex_num(hh("H3")$razao_max_ic95_sup, 2)
  # Componentes de variância (desvio-padrão em log, lido como %)
  v <- function(app, comp) pct(vc$dp[vc$application == app & vc$componente == comp], 2)
  n$VcHsNo <- v("hotspot3d", "no"); n$VcHsNoCelula <- v("hotspot3d", "no_celula"); n$VcHsBloco <- v("hotspot3d", "bloco")
  n$VcFlNoCelula <- v("fletcher", "no_celula"); n$VcFlBloco <- v("fletcher", "bloco"); n$VcFlNo <- v("fletcher", "no")
  n$VcFlResiduo <- v("fletcher", "residuo"); n$VcHsResiduo <- v("hotspot3d", "residuo")
  # Fidelidade
  t2 <- res$t2 %>% semi_join(CATALOGO, by = c("application", "precision"))  # sem os controles do emulador
  ap <- function(app, tipo_ = NULL) { d <- t2 %>% filter(application == app, if (is.null(tipo_)) TRUE else tipo == tipo_)
    c(aprov = sum(d$aprovada %in% TRUE), total = sum(!is.na(d$aprovada))) }
  for (app in c("fletcher", "hotspot3d")) {
    a <- ap(app); tag <- if (app == "fletcher") "Fl" else "Hs"
    n[[paste0("NumAprov", tag)]] <- as.character(a[["aprov"]]); n[[paste0("NumAvaliadas", tag)]] <- as.character(a[["total"]])
  }
  n$HsFPtrintadoisAprov <- as.character(sum(t2$aprovada[t2$application == "hotspot3d" & t2$precision == "fp32"] %in% TRUE))
  n$FlDezesseisAprovPequenas <- as.character(sum(t2$aprovada[t2$application == "fletcher" & t2$precision == "fp16nd"] %in% TRUE))
  n$HQuatroFaixa <- faixa(res$h4$inclinacao, 2, " a ")
  n$HQuatroIC <- paste0("[", tex_num(min(res$h4$inclinacao_inf), 2), "; ", tex_num(max(res$h4$inclinacao_sup), 2), "]")
  ag <- t2 %>% filter(!is.na(aprovada)) %>% group_by(application, precision) %>%
    summarise(a = sum(aprovada), k = n(), .groups = "drop")
  n$FlAprovTodas <- as.character(sum(ag$application == "fletcher" & ag$a == ag$k))
  n$FlAprovNenhuma <- as.character(sum(ag$application == "fletcher" & ag$a == 0))
  n$HsAprovTodas <- as.character(sum(ag$application == "hotspot3d" & ag$a == ag$k))
  n$HsAprovNenhuma <- as.character(sum(ag$application == "hotspot3d" & ag$a == 0))
  art <- t2 %>% filter(application == "fletcher", aprovada %in% FALSE, abs(valor - 1) < 1e-12)
  n$FlArtefatoN <- as.character(nrow(art)); n$FlArtefatoEstr <- as.character(n_distinct(art$precision))
  n$FlArtefatoLdois <- faixa(res$erro_l2 %>% semi_join(art, by = c("application", "precision", "workload_id")) %>% pull(l2), 4)
  n$NumRazoesTotal <- format(nrow(rz), big.mark = ".", decimal.mark = ",")
  if (mean(le_csv(file.path(EDICAO, "e3", "tables", "e3_razoes_agregadas.csv"))$classificacoes_concordam == "TRUE") < 0.95)
    stop("o texto diz que o bootstrap confirma quase todas as classes")
  n$NumConcordamBoot <- format(sum(le_csv(file.path(EDICAO, "e3", "tables", "e3_razoes_agregadas.csv"))$classificacoes_concordam == "TRUE"),
                               big.mark = ".", decimal.mark = ",")
  n$HsFPtrintadoisErro <- faixa(t2 %>% filter(application == "hotspot3d", precision == "fp32") %>% pull(valor), 4)
  conj <- function(s, w) { x <- res$medias %>% filter(application == "hotspot3d", precision == s, workload_id == w); x$conjunto_bytes / 2^20 }
  n$HsConjFPdezesseisOito <- tex_num(conj("fp16c", "hs3d-1024x1024x8-s5000"), 0)
  n$HsConjFPtrintadoisOito <- tex_num(conj("fp32", "hs3d-1024x1024x8-s5000"), 0)
  # Fronteiras de Pareto (entre as aprovadas) na menor e na maior carga de cada aplicação
  pf <- res$pareto %>% mutate(c = cells_de(workload_id)) %>% group_by(application) %>% filter(c %in% range(c)) %>% ungroup()
  for (app in c("fletcher", "hotspot3d")) for (lado in c("Peq", "Gr")) {
    d <- pf %>% filter(application == app, if (lado == "Peq") c == min(c[application == app]) else c == max(c[application == app]))
    f <- d %>% filter(na_fronteira_aprovadas, precision != "fp64") %>% arrange(custo)
    tag <- paste0("Pareto", if (app == "fletcher") "Fl" else "Hs", lado)
    n[[paste0(tag, "Lista")]] <- lista_e(sprintf("\\strat{%s}", f$precision))
    n[[paste0(tag, "Min")]] <- tex_num(min(f$custo), 3)
    n[[paste0(tag, "Primeira")]] <- sprintf("\\strat{%s}", f$precision[1])
  }
  # Fidelidade das estratégias com estado diferente na GH200
  fg <- le_csv(file.path(GH200, "fidelidade_por_estrategia.csv")) %>% filter(estrategia != "fp32") %>%
    mutate(across(c(razao_l2_p_min, razao_l2_p_max), as.numeric))
  maiores <- c("tcbf16x6", "tcbf16x9")
  n$GhFidN <- as.character(nrow(fg)); n$GhFidPerto <- as.character(sum(!fg$estrategia %in% maiores))
  n$GhFidFaixa <- paste0(tex_num(min(fg$razao_l2_p_min[!fg$estrategia %in% maiores]), 2), "--",
                         tex_num(max(fg$razao_l2_p_max[!fg$estrategia %in% maiores]), 2))
  n$GhFidMaiores <- paste0(tex_num(min(fg$razao_l2_p_min[fg$estrategia %in% maiores]), 2), "--",
                           tex_num(max(fg$razao_l2_p_max[fg$estrategia %in% maiores]), 2))
  mw <- rz %>% mutate(m = ic95_sup / razao - 1) %>% group_by(application) %>% summarise(m = median(m), .groups = "drop")
  n$MeiaLarguraFl <- pct(mw$m[mw$application == "fletcher"], 2); n$MeiaLarguraHs <- pct(mw$m[mw$application == "hotspot3d"], 1)
  salto <- res$medias %>% filter(application == "hotspot3d",
                                 precision %in% c("fp32", "fp32d", "fp32dc", "fp16c", "fp16res", "fp16t32", "bf16t32", "fp16wsr")) %>%
    group_by(precision) %>% arrange(conjunto_bytes, .by_group = TRUE) %>%
    summarise(s = first(t_atualizacao_ns[!na_l2]) / last(t_atualizacao_ns[na_l2]), .groups = "drop")
  n$HsSaltoLdois <- faixa(salto$s, 1, " a ")
  if (any(salto$s < 1.6 | salto$s > 4)) stop("o texto diz que o tempo por atualização dobra ou triplica ao sair da L2")
  # Tensor Cores FP16: o mesmo salto (em %) e o tempo por atualização em 1024²×4 contra 1024²×8.
  tcm <- res$medias %>% filter(application == "hotspot3d", precision %in% c("tc16", "tc16h"))
  salto_tc <- tcm %>% group_by(precision) %>% arrange(conjunto_bytes, .by_group = TRUE) %>%
    summarise(s = first(t_atualizacao_ns[!na_l2]) / last(t_atualizacao_ns[na_l2]), .groups = "drop")
  n$HsSaltoTC <- paste0(faixa(100 * (salto_tc$s - 1), 0, " a "), "\\,\\%")
  quatro <- tcm %>% group_by(precision) %>%
    summarise(q = t_atualizacao_ns[workload_id == "hs3d-1024x1024x4-s5000"] / t_atualizacao_ns[workload_id == "hs3d-1024x1024x8-s5000"],
              maior = workload_id[which.max(t_atualizacao_ns)], .groups = "drop")
  if (any(quatro$maior != "hs3d-1024x1024x4-s5000")) stop("o texto diz que 1024²×4 tem o maior tempo por atualização dos TC")
  n$HsTCQuatro <- faixa(quatro$q, 1)
  # Plataformas
  cond <- le_csv(file.path(GH200, "condicoes_medida.csv"))
  gh <- cond %>% filter(arquitetura == "GH200"); rtx <- cond %>% filter(arquitetura != "GH200") %>% arrange(no)
  n$GhLinhas <- format(sum(as.numeric(gh$linhas)), big.mark = ".", decimal.mark = ",")
  n$GhBlocos <- as.character(sum(as.numeric(gh$blocos))); n$GhNos <- as.character(nrow(gh))
  n$GhSm <- format(max(as.numeric(gh$sm_mhz_max)), big.mark = ".", decimal.mark = ",")
  n$GhMem <- format(max(as.numeric(gh$mem_mhz_max)), big.mark = ".", decimal.mark = ",")
  n$GhPotencia <- tex_num(as.numeric(sub(" W$", "", unique(gh$limite_potencia))), 0)
  n$RtxClockA <- format(as.numeric(rtx$trava_sm_mhz[1]), big.mark = ".", decimal.mark = ",")
  n$RtxClockB <- format(as.numeric(rtx$trava_sm_mhz[2]), big.mark = ".", decimal.mark = ",")
  n$RtxMem <- format(as.numeric(rtx$mem_mhz_max[1]), big.mark = ".", decimal.mark = ",")
  n$RtxPotA <- tex_num(as.numeric(sub(" W$", "", rtx$limite_potencia[1])), 0)
  n$RtxPotB <- tex_num(as.numeric(sub(" W$", "", rtx$limite_potencia[2])), 0)
  # Modelos de escala e de banda
  e <- res$escala
  n$EscFlFaixa <- faixa(e$expoente[e$application == "fletcher"], 2, " a ")
  n$EscFlMediana <- tex_num(median(e$expoente[e$application == "fletcher"]), 2)
  n$EscFlAbaixo <- as.character(sum(e$expoente[e$application == "fletcher"] < 1))
  n$EscHsFaixa <- faixa(e$expoente[e$application == "hotspot3d"], 2, " a ")
  n$EscHsMediana <- tex_num(median(e$expoente[e$application == "hotspot3d"]), 2)
  b <- res$banda_ajustes
  bh <- b %>% filter(application == "hotspot3d"); bf <- b %>% filter(application == "fletcher")
  n$BandaPico <- tex_num(bh$pico_gbs, 0)
  n$BandaHs <- tex_num(bh$banda_gbs, 0); n$BandaHsIC <- paste0(tex_num(bh$banda_inf, 0), "--", tex_num(bh$banda_sup, 0))
  n$BandaHsFracao <- pct(bh$banda_gbs / bh$pico_gbs); n$BandaHsRdois <- tex_num(bh$r2, 3)
  n$BandaHsIntercepto <- tex_num(bh$intercepto_ns * 1000, 1)
  n$BandaFlIntercepto <- tex_num(bf$intercepto_ns * 1000, 0); n$BandaFlInclinacao <- tex_num(bf$inclinacao_ns_por_byte * 1000, 2)
  n$BandaFlFracaoFixa <- pct(bf$fracao_fixa_fp32); n$BandaFlRdois <- tex_num(bf$r2, 2)
  bp <- res$banda_pontos
  n$BandaFlFPtrintadois <- tex_num(bp$banda_gbs[bp$application == "fletcher" & bp$precision == "fp32"], 0)
  n$BandaFlBFdezesseis <- tex_num(bp$banda_gbs[bp$application == "fletcher" & bp$precision == "bf16"], 0)
  n$BandaHsFPtrintadois <- tex_num(bp$banda_gbs[bp$application == "hotspot3d" & bp$precision == "fp32"], 0)
  n$BandaFlFPtrintadoisPico <- pct(bp$banda_gbs[bp$application == "fletcher" & bp$precision == "fp32"] / bh$pico_gbs)
  n$BandaFlBFdezesseisPico <- pct(bp$banda_gbs[bp$application == "fletcher" & bp$precision == "bf16"] / bh$pico_gbs)
  # Figura da memória, à direita: tempo medido por célula e o mínimo que a memória impõe (bytes no pico da DRAM), em ps
  fl16 <- bp %>% filter(application == "fletcher", precision == "fp16nd")
  n$MemFlDezesseisMedido <- tex_num(fl16$t_atualizacao_ns * 1000, 0); n$MemFlDezesseisMinimo <- tex_num(fl16$bpu / bh$pico_gbs * 1000, 0)
  # GH200 (validação etapa3-gh200)
  abs <- le_csv(file.path(GH200, "tempo_absoluto.csv")) %>% mutate(r = as.numeric(razao_gh200_rtx4090))
  rzg <- le_csv(file.path(GH200, "razoes.csv")) %>% mutate(razao = as.numeric(razao))
  comp <- le_csv(file.path(GH200, "comparacao_razoes.csv"))
  conc <- le_csv(file.path(GH200, "concordancia.csv")) %>% mutate(across(c(tau_b_todas, tau_b_sem_fp64), as.numeric))
  g <- function(s) abs %>% filter(estrategia %in% s) %>% pull(r)
  n$GhFPsessentaquatro <- faixa(g("fp64"))
  n$GhTC <- faixa(g(c("tctf32", "tc16h", "tc16", "dp4afp64", "tcbf16", "tc32control", "bfp16tc16", "tci8fp64")))
  n$GhFPtrintadoisPequena <- faixa(abs %>% filter(estrategia %in% c("fp32", "fp32diff", "fp32nd"), carga == min(carga)) %>% pull(r))
  n$GhFPtrintadoisGrande <- faixa(abs %>% filter(estrategia %in% c("fp32", "fp32diff", "fp32nd"), carga == max(carga)) %>% pull(r))
  dez <- c("bf16", "bf16nd", "fp16nd", "bf16t32", "fp16ndsr", "fp16t32", "fp16ndk")
  n$GhDezesseisPequena <- faixa(abs %>% filter(estrategia %in% dez, carga == min(carga)) %>% pull(r))
  n$GhDezesseisGrande <- faixa(abs %>% filter(estrategia %in% dez, carga == max(carga)) %>% pull(r))
  outras <- setdiff(unique(abs$estrategia), c("fp64", "fp32", "fp32diff", "fp32nd", dez, "tctf32", "tc16h", "tc16", "dp4afp64", "tcbf16",
                                              "tc32control", "bfp16tc16", "tci8fp64"))
  n$GhOutrasN <- as.character(length(outras)); n$GhOutras <- faixa(g(outras))
  sm_gh <- max(as.numeric(gh$sm_mhz_max)); sm_rtx <- as.numeric(rtx$trava_sm_mhz)
  n$GhClock <- paste0(tex_num(min(sm_rtx) / sm_gh, 2), "--", tex_num(max(sm_rtx) / sm_gh, 2))
  ph <- le_csv(file.path(GH200, "pares_h2_h3.csv")) %>% mutate(razao = as.numeric(razao))
  n$GhHDois <- faixa(ph$razao[ph$arquitetura == "GH200" & ph$hipotese_e3 == "H2"])
  fp32fp64 <- rzg %>% filter(referencia == "fp64", estrategia == "fp32")
  n$GhFPtrintadoisSobreSessentaGh <- faixa(fp32fp64$razao[fp32fp64$arquitetura == "GH200"], 2)
  n$GhFPtrintadoisSobreSessentaRtx <- faixa(fp32fp64$razao[fp32fp64$arquitetura != "GH200"], 3)
  c64 <- comp %>% filter(referencia == "fp64")
  n$GhViraramLentas <- as.character(sum(c64$classificacao_rtx4090 == "mais_rapida" & c64$classificacao_gh200 == "mais_lenta"))
  n$GhTotalFPsessentaquatro <- as.character(nrow(c64))
  c32 <- comp %>% filter(referencia == "fp32")
  n$GhClassesMudaram <- as.character(sum(c32$classe_mudou == "TRUE")); n$GhTotalFPtrintadois <- as.character(nrow(c32))
  n$GhTau <- faixa(conc$tau_b_todas, 2); n$GhTauSemFPsessentaquatro <- faixa(conc$tau_b_sem_fp64, 2)
  par <- function(num, den, arq) rzg %>% filter(arquitetura == arq, estrategia == num, referencia == den)
  n$GhDwGh <- faixa((rzg %>% filter(arquitetura == "GH200", estrategia == "dw32", referencia == "fp64"))$razao, 1)
  chk <- le_csv(file.path(GH200, "checksums_entre_arquiteturas.csv"))
  n$GhEstadoIgual <- as.character(sum(chk$situacao == "igual bit a bit")); n$GhEstadoDiferente <- as.character(sum(chk$situacao != "igual bit a bit"))
  n
}

escreve_numeros <- function(n) {
  dir.create(SAIDA_TABELAS, recursive = TRUE, showWarnings = FALSE)
  linhas <- c("% Gerado por report-etapa3/R/tabelas.R; não editar.", sprintf("\\newcommand{\\%s}{%s}", names(n), unlist(n)))
  writeLines(linhas, file.path(SAIDA_TABELAS, "numeros.tex"))
}

# ---- Tabelas --------------------------------------------------------------------------------------------------------------
tabela_hipoteses <- function() {
  conf <- le_csv(file.path(EDICAO, "e3", "tables", "e3_confirmatorias.csv"))
  decisao <- c(confirmada = "confirmada", nao_confirmada = "não confirmada")
  previsao <- c(H1 = "Os 16~bits ganham mais quando o FP32 deixa de caber na L2",
                H2 = "Os Tensor Cores superam os CUDA Cores na mesma aritmética",
                H3 = "O double-word supera o FP64 nativo em todas as cargas")
  linhas <- sprintf("%s & %s & %s/%s & %s \\\\", c(H1 = "Cache", H2 = "Unidade", H3 = "Emulação")[conf$hipotese], previsao[conf$hipotese], conf$atendem, conf$subtestes, decisao[conf$decisao])
  writeLines(c("\\begin{tabular}{@{}llrl@{}}", "\\toprule", "& Previsão & Subtestes & Decisão \\\\", "\\midrule",
               linhas, "\\bottomrule", "\\end{tabular}"), file.path(SAIDA_TABELAS, "hipoteses.tex"))
}

# As regressões de tempo, uma linha por ajuste, com a inclinação, o seu IC de 95%, o R² e o número de pontos. As de erro contra
# os bits estão anotadas na figura.
tabela_modelos <- function(res) {
  b <- res$banda_ajustes; e <- res$escala %>% filter(precision == "fp32")
  num <- function(x, d = 2) sub(",", "{,}", tex_num(x, d))
  linha <- function(rot, app, incl, lo, hi, r2, n) sprintf("%s & %s & $%s$ & $[%s;\\ %s]$ & %s & %d \\\\", rot, APLICACOES[[app]], num(incl), num(lo), num(hi), if (r2 > 0.9995) "$>$\\,0,999" else tex_num(r2, 3), as.integer(n))
  l1 <- map_chr(1:2, function(i) { a <- c("hotspot3d", "fletcher")[i]; x <- b %>% filter(application == a)
    linha(if (i == 1) "Tempo por célula (ps) por byte movido" else "", a, 1000 * x$inclinacao_ns_por_byte, 1000 / x$banda_sup, 1000 / x$banda_inf, x$r2, x$n) })
  l2 <- map_chr(1:2, function(i) { a <- c("hotspot3d", "fletcher")[i]; x <- e %>% filter(application == a)
    linha(if (i == 1) "Tempo do FP32 contra as células (log--log)" else "", a, x$expoente, x$expoente_inf, x$expoente_sup, x$r2, x$n_cargas) })
  writeLines(c("\\begin{tabular}{@{}llrlrr@{}}", "\\toprule", "Regressão & Aplicação & Inclinação & IC de 95\\,\\% & $R^2$ & $n$ \\\\", "\\midrule",
               l1, l2, "\\bottomrule", "\\end{tabular}"), file.path(SAIDA_TABELAS, "modelos.tex"))
}

# Recursos na maior carga da RTX 4090, com as métricas da proposta: memória alocada na GPU, tempo dos kernels, tempo total
# (alocação, cópias, grafo, kernels e liberação) e ganho contra o FP64.
tabela_recursos <- function() {
  sel <- tribble(~application, ~precision, ~nome,
    "fletcher", "fp64", "FP64", "fletcher", "dw32", "Double-word", "fletcher", "fp32", "FP32", "fletcher", "tc16", "TC FP16", "fletcher", "fp16nd", "FP16",
    "hotspot3d", "fp64", "FP64", "hotspot3d", "dw32", "Double-word", "hotspot3d", "fp32dsr", "FP32 + Inc + SR", "hotspot3d", "tc16", "TC FP16", "hotspot3d", "fp16c", "FP16 + Inc comp.")
  r <- le_csv(file.path(EDICAO, "native", "runs_all.csv")) %>% mutate(across(c(cells, mem_app_device_bytes, kernel_time_per_sim_s, time_total_s, nvml_util_gpu_mean_pct), as.numeric))
  garante <- function(ok, frase) if (!isTRUE(ok)) stop("deixou de valer: ", frase)
  garante(quantile(r$nvml_util_gpu_mean_pct, 0.05, na.rm = TRUE) > 99.9, "a utilização da GPU pela NVML é de 100% em quase todas as execuções")
  d <- r %>% group_by(application) %>% filter(cells == max(cells)) %>% ungroup() %>% inner_join(sel, by = c("application", "precision")) %>% group_by(application, precision, nome) %>%
    summarise(n = n(), mems = n_distinct(mem_app_device_bytes), mem = first(mem_app_device_bytes) / 2^30, k = median(kernel_time_per_sim_s), tot = median(time_total_s), .groups = "drop")
  stopifnot(nrow(d) == nrow(sel), all(d$n == 10), all(d$mems == 1))
  d <- sel %>% left_join(d, by = c("application", "precision", "nome")) %>% group_by(application) %>% mutate(ganho = k[precision == "fp64"] / k, rmem = mem / mem[precision == "fp64"]) %>% ungroup()
  v <- function(a, p, campo) d[[campo]][d$application == a & d$precision == p]
  garante(abs(v("hotspot3d", "fp16c", "rmem") - 0.25) < 0.01 && between(v("fletcher", "fp16nd", "rmem"), 0.25, 0.3), "16 bits: um quarto da memória no HotSpot3D e pouco mais no Fletcher")
  garante(v("fletcher", "fp64", "mem") > 20 && v("fletcher", "fp64", "mem") / v("fletcher", "fp16nd", "mem") > 3.5, "a maior malha do Fletcher em FP64 quase enche a placa, e em 16 bits caberia outra três vezes maior")
  garante(between(v("fletcher", "fp32", "ganho"), 9, 11) && between(v("hotspot3d", "fp32dsr", "ganho"), 1.9, 2.3), "contra o FP64, o FP32 ganha dez vezes no Fletcher e duas no HotSpot3D")
  garante(all(d$tot >= d$k) && all(d$tot / d$k < 1.15), "o tempo total fica poucos por cento acima do dos kernels")
  linhas <- sprintf("%s & %s & %s & %s & %s & %s & %s \\\\", ifelse(duplicated(d$application), "", APLICACOES[d$application]), d$nome, tex_num(d$mem, 2), tex_num(100 * (1 - d$rmem), 0) %>% paste0("\\,\\%"),
                    tex_num(d$k, 2), tex_num(d$tot, 2), paste0(tex_num(d$ganho, 2), "$\\times$"))
  linhas <- append(linhas, "\\addlinespace", after = sum(d$application == "fletcher"))
  writeLines(c("\\begin{tabular}{@{}llrrrrr@{}}", "\\toprule", "& Estratégia & Memória (GiB) & Redução & Kernels (s) & Total (s) & Ganho \\\\", "\\midrule",
               linhas, "\\bottomrule", "\\end{tabular}"), file.path(SAIDA_TABELAS, "recursos.tex"))
}

# As frases do texto sobre a variação das medidas, as réplicas, os resíduos, o relógio e o tamanho das cargas.
garante_medicao <- function(res, rod) {
  garante <- function(ok, frase) if (!isTRUE(ok)) stop("deixou de valer: ", frase)
  cv <- rod %>% group_by(application, precision, workload_id) %>% summarise(cv = sd(t) / mean(t), .groups = "drop") %>% group_by(application) %>% summarise(cv = median(cv), .groups = "drop")
  garante(all(cv$cv > 0.005 & cv$cv < 0.016), "o coeficiente de variação mediano fica em torno de um por cento")
  vc <- le_csv(file.path(EDICAO, "e3", "tables", "e3_componentes_variancia.csv")) %>% mutate(dp = as.numeric(dp))
  comp <- function(a, k) vc$dp[vc$application == a & vc$componente == k]
  garante(all(map_lgl(names(APLICACOES), ~ comp(.x, "residuo") < 0.002 && comp(.x, "no_celula") > 5 * comp(.x, "residuo"))), "dentro da placa o tempo se repete com décimos de por cento ou menos, e a placa domina o IC")
  rz <- res$razoes %>% filter(referencia == "fp32")
  garante(all(rz$ic95_sup / rz$razao - 1 < 0.05), "a meia-largura do IC fica abaixo da margem de 5%")
  d <- dados_residuos(rod) %>% left_join(ordem_execucao(), by = c("application", "precision", "workload_id", "node", "replicate"))
  rho <- d %>% group_by(application) %>% summarise(o = cor(z, ordem, method = "spearman"), p = cor(z, previsto, method = "spearman"), f3 = mean(abs(z) > 3), .groups = "drop")
  garante(all(abs(rho$o) < 0.1, abs(rho$p) < 0.1), "os resíduos não têm tendência com a ordem nem com o tempo previsto")
  garante(all(rho$f3 > 0.01), "os resíduos têm caudas mais pesadas que a normal")
  reg <- le_csv(file.path(EDICAO, "factorial", "tables", "modelo_residuos_resumo.csv")) %>% filter(application == "hotspot3d")
  garante(all(between(as.numeric(reg$spearman_temperatura), 0.2, 0.4)), "no HotSpot3D, os resíduos crescem um pouco com a temperatura inicial da placa")
  ba <- res$banda_ajustes; garante(ba$inclinacao_ns_por_byte[ba$application == "fletcher"] < ba$inclinacao_ns_por_byte[ba$application == "hotspot3d"] / 2 &&
    ba$fracao_fixa_fp32[ba$application == "fletcher"] > 0.5 && ba$fracao_fixa_fp32[ba$application == "hotspot3d"] < 0.05, "a reta do HotSpot3D passa quase pela origem, e a do Fletcher tem menos da metade da inclinação e a maior parcela fixa")
  garante(min(rod$t) > 0.02, "a simulação mais curta leva dezenas de milissegundos")
  m <- res$medias %>% filter(precision == "fp32") %>% mutate(mib = conjunto_bytes / 2^20)
  f <- function(a) range(m$mib[m$application == a])
  garante(all(round(f("hotspot3d")) == c(24, 3072), round(f("fletcher")[1]) == 250, round(f("fletcher")[2] / 1024) == 11), "conjuntos de trabalho do FP32: 24 MiB a 3 GiB e 250 MiB a 11 GiB")
}

# Evidência dos controles e da plataforma em cada execução (colunas de runs_all.csv da edição) e a diferença entre nós.
numeros_controle <- function(res, rod) {
  r <- le_csv(file.path(EDICAO, "native", "runs_all.csv"))
  num <- function(x) suppressWarnings(as.numeric(x))
  n <- list()
  fmt <- function(x, d = 0) tex_num(x, d)
  n$CtrlEventos <- format(sum(r$nvml_clock_event_reasons_union != "0"), big.mark = ".", decimal.mark = ",")
  n$CtrlEventosCodigos <- paste(sort(unique(r$nvml_clock_event_reasons_union[r$nvml_clock_event_reasons_union != "0"])), collapse = ", ")
  n$CtrlTempIni <- paste0(fmt(min(num(r$start_temp_c))), " a ", fmt(max(num(r$start_temp_c))))
  n$CtrlTempMax <- fmt(max(num(r$nvml_temp_max_c)))
  n$CtrlConcorrentes <- as.character(sum(num(r$concurrent_apps_before) > 0 | num(r$concurrent_apps_after) > 0))
  n$CtrlAfinidade <- paste(unique(r$cpu_affinity), collapse = "; ")
  n$CtrlAmostrasNvml <- fmt(median(num(r$nvml_n_samples_in_region)))
  n$CtrlCustoNvml <- fmt(median(num(r$nvml_sample_cost_mean_s)) * 1e6, 0)
  n$CtrlRepeticoes <- paste0(fmt(min(num(r$repetitions))), " a ", format(max(num(r$repetitions)), big.mark = ".", decimal.mark = ","))
  n$CtrlRegiaoMin <- tex_num(min(num(r$region_wall_s)), 1)
  n$CtrlSujos <- as.character(sum(parse_lgl(r$build_git_dirty) %in% TRUE))
  n$CtrlClockOk <- format(sum(parse_lgl(r$sm_clock_as_expected) %in% TRUE), big.mark = ".", decimal.mark = ",")
  n$CtrlPotPico <- fmt(max(num(r$nvml_power_max_mw)) / 1000)
  n$GpuMemoria <- format(round(max(num(r$mem_cuda_total_bytes)) / 2^20), big.mark = ".", decimal.mark = ",")
  n$GpuSms <- unique(r$gpu_multiprocessor_count)
  n$GpuBarramento <- unique(r$gpu_memory_bus_width_bits)
  # Diferença entre os nós na maior carga: razão das médias geométricas tupi4/tupi6 por configuração.
  ext <- res$razoes %>% distinct(application, workload_id) %>% mutate(c = cells_de(workload_id)) %>%
    group_by(application) %>% filter(c == max(c)) %>% ungroup()
  nd <- rod %>% semi_join(ext, by = c("application", "workload_id")) %>% group_by(application, precision, node) %>%
    summarise(g = exp(mean(log(t))), .groups = "drop") %>% pivot_wider(names_from = node, values_from = g) %>%
    mutate(dif = tupi4 / tupi6 - 1,
           memoria = map2_lgl(application, precision, ~ .y %in% LIMITADAS_MEMORIA[[.x]]))
  if (any(nd$dif <= 0)) stop("o texto diz que o tupi4 é mais lento em todas as estratégias na maior carga")
  n$NoDifMem <- pct(median(abs(nd$dif[nd$memoria])), 1)
  n$NoDifMax <- pct(max(abs(nd$dif)), 1)
  if (max(abs(nd$dif)) > 0.1) stop("o texto diz que o tupi4 é mais lento por até alguns por cento")
  n$NoDifHs <- paste0(faixa(100 * nd$dif[nd$application == "hotspot3d"], 1, " a "), "\\,\\%")
  n$NoDifFl <- paste0(faixa(100 * nd$dif[nd$application == "fletcher"], 1, " a "), "\\,\\%")
  ck <- rod %>% distinct(node, clock_sm)
  n$NoDifClock <- pct(max(ck$clock_sm) / min(ck$clock_sm) - 1, 1)
  ev <- r %>% filter(nvml_clock_event_reasons_union != "0") %>% count(node)
  n$CtrlEventosA <- format(ev$n[ev$node == "tupi4"], big.mark = ".", decimal.mark = ",")
  n$CtrlEventosB <- format(ev$n[ev$node == "tupi6"], big.mark = ".", decimal.mark = ",")
  n
}

# Diagnóstico dos resíduos do modelo por nó (tabela da edição): caudas e correlação de Spearman com a ordem de execução
# e com a temperatura inicial da GPU.
numeros_residuos <- function() {
  r <- le_csv(file.path(EDICAO, "factorial", "tables", "modelo_residuos_resumo.csv")) %>%
    mutate(across(c(curtose_excesso, fracao_acima_de_3, spearman_ordem, spearman_temperatura), as.numeric))
  list(ResOrdem = faixa(r$spearman_ordem, 2, " e "),
       ResTempHs = faixa(r$spearman_temperatura[r$application == "hotspot3d"], 2, " e "),
       ResTempFl = faixa(r$spearman_temperatura[r$application == "fletcher"], 2, " e "),
       ResCurtose = faixa(r$curtose_excesso, 0, " a "),
       ResAcimaTres = paste0(faixa(100 * r$fracao_acima_de_3, 1, " a "), "\\,\\%"))
}

# Inventário da GPU nas 4.352 execuções da GH200 (bloco device/nvml_device de cada JSON bruto) e a L2 das RTX 4090.
numeros_gh200_inventario <- function(rod) {
  arquivos <- list.files(GH200_BRUTOS, pattern = "\\.json$", recursive = TRUE, full.names = TRUE)
  arquivos <- arquivos[grepl("/hydra-[0-9]+/factorial/runs/", arquivos)]
  inv <- map_dfr(arquivos, function(f) {
    j <- jsonlite::fromJSON(f, simplifyVector = FALSE)
    tibble(nome = j$device$name, sms = j$device$multiprocessor_count, l2 = j$device$l2_cache_bytes,
           barramento = j$device$memory_bus_width_bits, memoria = j$nvml_device$memory_total_bytes,
           driver = j$nvml_device$driver_version)
  }) %>% distinct()
  linhas <- sum(as.numeric(le_csv(file.path(GH200, "condicoes_medida.csv")) %>% filter(arquitetura == "GH200") %>% pull(linhas)))
  if (length(arquivos) != linhas || nrow(inv) != 1) stop("inventário da GH200 inesperado: ", length(arquivos), " execuções")
  list(GhSms = as.character(inv$sms), GhMemoria = format(round(inv$memoria / 2^20), big.mark = ".", decimal.mark = ","),
       GhBarramento = format(inv$barramento, big.mark = ".", decimal.mark = ","), GhLdois = tex_num(inv$l2 / 2^20, 0),
       GhDriver = inv$driver, RtxLdois = tex_num(unique(rod$l2) / 2^20, 0))
}

# ---- Q5: contrastes de uma dimensão ------------------------------------------------------------------------------------
# Pares de estratégias que diferem numa só dimensão do contrato numérico, gerados do catálogo pela análise registrada
# (tabela da edição, por nó). Aqui, as 8 cargas dos 2 nós de cada par: mediana, faixa e contagem das classes.
DIMENSOES <- c(precision_accumulation = "acumulação", precision_storage = "armazenamento", precision_compute = "cálculo",
               rounding = "arredondamento", update_form = "forma da atualização", storage_scaled = "escala do estado",
               precision_tile = "tile")

contrastes <- function() {
  le_csv(file.path(EDICAO, "factorial", "tables", "contrastes_uma_dimensao.csv")) %>%
    filter(n_cargas == "1") %>% mutate(razao = as.numeric(razao)) %>%
    group_by(application, dimensao, a, b) %>%
    summarise(mediana = median(razao), minimo = min(razao), maximo = max(razao), n = n(),
              reduz = sum(classificacao == "reduz_tempo"), equivalente = sum(classificacao == "equivalente"),
              aumenta = sum(classificacao == "aumenta_tempo"), .groups = "drop") %>%
    mutate(outras = n - reduz - equivalente - aumenta,
           dimensao = factor(dimensao, levels = names(DIMENSOES)), application = factor(application, levels = names(APLICACOES))) %>%
    arrange(application, dimensao, mediana)
}

numeros_contrastes <- function() {
  ct <- contrastes()
  if (any(is.na(ct$dimensao))) stop("dimensão sem rótulo na Q5")
  tcmax <- le_csv(file.path(EDICAO, "factorial", "tables", "contrastes_uma_dimensao.csv")) %>%
    filter(n_cargas == "1", application == "hotspot3d", a == "fp32dc") %>% mutate(razao = as.numeric(razao)) %>%
    slice_max(razao, n = 1, with_ties = FALSE)
  if (tcmax$workload_id != "hs3d-1024x1024x4-s5000") stop("o texto diz que o maior custo dos TC contra fp32dc é em 1024²×4")
  m <- function(app, a_, b_) { x <- ct %>% filter(application == app, a %in% a_, b %in% b_); stopifnot(nrow(x) > 0); x$mediana }
  list(QcTotal = as.character(nrow(ct)), QcFl = as.character(sum(ct$application == "fletcher")),
       QcHs = as.character(sum(ct$application == "hotspot3d")), QcN = as.character(unique(ct$n)),
       QcFlSR = tex_num(m("fletcher", "fp16nd", "fp16ndsr")),
       QcFlArmaz = tex_num(m("fletcher", "fp16t32", "fp16ndsr")),
       QcFlUnidade = faixa(c(m("fletcher", "tcs16", c("tc16", "bfp16tc16")), m("fletcher", "tcsbf16", "tcbf16"))),
       QcFlTCmin = tex_num(m("fletcher", "fp32", "tctf32"), 1), QcFlTCmax = tex_num(m("fletcher", "fp32", "tcbf16x9"), 1),
       QcFlCtrlTF = tex_num(m("fletcher", "tc32control", "tctf32")),
       QcFlCtrlBF = tex_num(m("fletcher", "tc32control", "tcbf16x9")),
       QcFlBFseis = tex_num(m("fletcher", "tcbf16x3", "tcbf16x6")), QcFlBFnove = tex_num(m("fletcher", "tcbf16x6", "tcbf16x9")),
       QcFlIntoito = tex_num(m("fletcher", "dp4afp64", "tci8fp64")),
       QcHsSR = faixa(c(m("hotspot3d", "fp32d", "fp32dsr"), m("hotspot3d", "i16q12", "i16q12sr"))),
       QcHsForma = faixa(c(m("hotspot3d", "fp32", "fp32d"), m("hotspot3d", "fp32d", "fp32dc"))),
       QcHsQ = tex_num(m("hotspot3d", "i32q24", "i16q12")),
       QcHsTC = faixa(m("hotspot3d", "fp32dc", c("tctf32", "tctf32x3", "tcbf16x9"))),
       QcHsTCmax = tex_num(max(ct$maximo[ct$application == "hotspot3d" & ct$a == "fp32dc"]), 1),
       QcHsIntoito = faixa(m("hotspot3d", "tci8crt", c("dp4afp64", "tci8fp64"))))
}

# Alocação da variação do fatorial (aula 7): que parte da soma de quadrados do log do tempo por atualização vem da
# estratégia, da carga, da interação entre as duas e das execuções. O HotSpot3D fica sem o esquema de Ozaki, que não roda em
# três cargas, para o fatorial ser completo.
alocacao_variacao <- function(rod) {
  map_dfr(names(APLICACOES), function(a) {
    d <- rod %>% filter(application == a, precision != "oz64") %>% mutate(y = log(t / (cells * steps)))
    stopifnot(n_distinct(count(d, precision, workload_id)$n) == 1)
    q <- anova(lm(y ~ precision * workload_id, data = d))[["Sum Sq"]]
    tibble(application = a, estrategia = q[1], carga = q[2], interacao = q[3], execucoes = q[4]) %>% mutate(across(-application, ~ .x / sum(q)))
  })
}
tabela_variacao <- function(rod) {
  v <- alocacao_variacao(rod)
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  garante(v$estrategia[v$application == "fletcher"] > 0.97, "no Fletcher, quase toda a variação vem da estratégia")
  garante(between(v$interacao[v$application == "hotspot3d"], 0.1, 0.15), "no HotSpot3D, mais de um décimo vem da interação com a carga")
  garante(v$execucoes < 0.001, "a variação entre execuções é desprezível")
  p <- function(x) ifelse(x < 0.001, "$<$\\,0,1\\,\\%", paste0(tex_num(100 * x, 1), "\\,\\%"))
  writeLines(c("\\begin{tabular}{@{}lrrrr@{}}", "\\toprule", "& Estratégia & Carga & Interação & Execuções \\\\", "\\midrule",
               sprintf("%s & %s & %s & %s & %s \\\\", APLICACOES[v$application], p(v$estrategia), p(v$carga), p(v$interacao), p(v$execucoes)),
               "\\bottomrule", "\\end{tabular}"), file.path(SAIDA_TABELAS, "variacao.tex"))
}

# Os contrastes citados no texto: uma mudança por linha, com a mediana e a faixa nas oito cargas.
CONTRASTES_TEXTO <- tribble(
  ~application, ~a, ~b, ~mudanca,
  "fletcher", "tcs16", "tc16", "CUDA Cores $\\to$ Tensor Cores, mesma aritmética FP16",
  "fletcher", "tc32control", "tctf32", "FP32 em tiles $\\to$ TF32 nos Tensor Cores",
  "fletcher", "tcbf16x3", "tcbf16x9", "três $\\to$ nove produtos BF16 por operação",
  "fletcher", "fp16nd", "fp16ndsr", "FP16 $\\to$ FP16 com soma FP32 e SR",
  "hotspot3d", "fp32", "fp32d", "FP32 $\\to$ FP32 com incremento",
  "hotspot3d", "fp32d", "fp32dsr", "RN $\\to$ SR no incremento",
  "hotspot3d", "i32q24", "i16q12", "ponto fixo de 32 $\\to$ 16~bits")
tabela_contrastes <- function() {
  ct <- contrastes() %>% mutate(application = as.character(application))
  d <- CONTRASTES_TEXTO %>% left_join(ct, by = c("application", "a", "b"))
  stopifnot(!anyNA(d$mediana))
  linhas <- sprintf("%s & %s & %s & %s \\\\", ifelse(!duplicated(d$application), APLICACOES[d$application], ""), d$mudanca,
                    tex_num(d$mediana), faixa_vec(d$minimo, d$maximo))
  linhas <- append(linhas, "\\addlinespace", after = sum(d$application == "fletcher"))
  writeLines(c("\\begin{tabular}{@{}llrr@{}}", "\\toprule", "& Mudança & Tempo & Faixa \\\\", "\\midrule",
               linhas, "\\bottomrule", "\\end{tabular}"), file.path(SAIDA_TABELAS, "contrastes.tex"))
}

# Faixa por linha: "mín.--máx." com duas casas, ou o valor só quando as pontas coincidem.
faixa_vec <- function(lo, hi) map2_chr(lo, hi, ~ faixa(c(.x, .y)))

# Uma linha por estratégia das duas aplicações, agrupadas pela classe do estado.
tabela_catalogo <- function() {
  d <- CATALOGO %>% group_by(precision, classe) %>%
    summarise(nome = first(nome), nomes = n_distinct(nome), unidade = first(unidade), ordem = min(ordem), fl = "fletcher" %in% application,
              hs = "hotspot3d" %in% application, .groups = "drop") %>% arrange(classe, unidade, ordem)
  stopifnot(all(d$nomes == 1), !anyDuplicated(d$precision))
  un <- c("CUDA Cores" = "CUDA", "Tensor Cores" = "Tensor", "Emulação em software" = "software")
  x <- function(v) ifelse(v, "$\\bullet$", "")
  # duas metades lado a lado, com duas classes em cada uma
  metade <- function(ks) {
    linhas <- unlist(map(ks, function(k) {
      e <- d %>% filter(classe == k)
      c(sprintf("\\multicolumn{5}{@{}l}{\\textit{%s}} \\\\", sub("16 bits", "16~bits", k)),
        sprintf("%s & \\strat{%s} & %s & %s & %s \\\\", e$nome, escapa(e$precision), un[as.character(e$unidade)], x(e$fl), x(e$hs)),
        if (k != last(ks)) "\\addlinespace[2pt]")
    }))
    c("\\begin{tabular}[t]{@{}lllcc@{}}", "\\toprule", "Nome nas figuras & Código & Unidade & F & H \\\\", "\\midrule", linhas, "\\bottomrule", "\\end{tabular}")
  }
  stopifnot(length(CLASSES) == 4)
  writeLines(c(metade(CLASSES[1:2]), "\\hfill", metade(CLASSES[3:4])), file.path(SAIDA_TABELAS, "catalogo.tex"))
}

# As frases sobre a memória e sobre o mapa de decisão.
garante_decisao <- function(res, dec) {
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  # tempo medido ÷ o que bastaria para mover os bytes no pico da DRAM, na maior carga (o inverso da fração do pico)
  f <- function(app, s) 1 / res$banda_pontos$fracao_pico[res$banda_pontos$application == app & res$banda_pontos$precision %in% s]
  t <- function(app, s) res$banda_pontos$t_atualizacao_ns[res$banda_pontos$application == app & res$banda_pontos$precision == s]
  garante(f("hotspot3d", c("fp16c", "fp32", "fp64", "dw32")) < 1.25 & f("hotspot3d", "tc16") > 1.4, "no HotSpot3D, os dois tempos quase coincidem, exceto nos Tensor Cores")
  garante(between(t("hotspot3d", "fp16c") / t("hotspot3d", "fp32"), 0.45, 0.55), "no HotSpot3D, metade dos bytes dá metade do tempo")
  garante(f("fletcher", "fp32") < 1.3, "no Fletcher, o FP32 fica perto do mínimo da memória")
  garante(between(f("fletcher", "fp16nd"), 1.9, 2.2), "no Fletcher, o FP16 leva o dobro do mínimo da memória")
  garante(between(f("fletcher", c("fp64", "tc16", "dw32")), 5, 6.5), "FP64, double-word e Tensor Cores levam cinco a seis vezes o mínimo da memória no Fletcher")
  fora <- res$medias %>% filter(application == "hotspot3d", precision %in% c("fp64", "fp32", "fp16c"), conjunto_bytes / l2 > 2) %>%
    mutate(b = bpu / t_atualizacao_ns / unique(res$banda_ajustes$pico_gbs))
  garante(between(fora$b, 0.84, 0.94), "fora da L2, FP64, FP32 e FP16 ficam na mesma banda, perto do pico da DRAM")
  g <- function(gpu_, app, sol) 1 / dec$custo[dec$gpu == gpu_ & dec$application == app & dec$solucao %in% sol]
  garante(between(g("RTX 4090", "fletcher", "FP32"), 9, 13.5) , "FP32 cerca de dez vezes mais rápido que o FP64 no Fletcher, na RTX 4090")
  garante(between(g("GH200", "fletcher", "FP32"), 1.6, 2.3), "FP32 cerca de duas vezes mais rápido que o FP64 na GH200")
  garante(between(g("RTX 4090", "fletcher", "Double-word"), 1.05, 2.2) , "o double-word vence o FP64 por até duas vezes na RTX 4090")
  garante(!any(dec$gpu == "GH200" & dec$solucao == "Double-word"), "o double-word some do mapa na GH200")
  limite <- dec %>% filter(application == "hotspot3d") %>% group_by(workload_id) %>% filter(erro <= 1e-3) %>% slice_max(erro, n = 1) %>% ungroup()
  garante(c(nrow(limite) == 8, limite$solucao == "FP32", between(1 / limite$custo, 2, 6.6)),
          "no limite de 0,001 K, o FP32 com incremento é o mais rápido em todas as cargas, de duas a seis vezes o FP64")
  garante(all(dec$erro[dec$application == "fletcher" & dec$solucao == "16 bits" & dec$precision %in% c("fp16nd", "fp16ndk")] < erro_relativo_metodo() / 4),
          "o erro do FP16 no Fletcher fica abaixo do erro do passo de tempo")
  invisible(TRUE)
}

# ---- Texto em linguagem natural ------------------------------------------------------------------------------------------
# O texto usa poucos números e muitas expressões qualitativas ("cerca de dez vezes", "menos de um quarto"). Cada uma está
# amarrada aqui a uma condição sobre os dados: se a condição falhar, o relatório para, e o texto tem de ser revisto.
numeros_texto <- function(res) {
  rz <- res$razoes
  r <- function(app, s, ref = "fp32") rz %>% filter(application == app, precision %in% s, referencia == ref) %>% pull(razao)
  ganho <- function(x) paste0(faixa(round(100 * (1 - x)), 0, " a "), "\\,\\%")
  perda <- function(x) paste0(faixa(round(100 * (x - 1)), 0, " a "), "\\,\\%")
  pequenas <- c("hs3d-512x512x8-s5000", "hs3d-1024x1024x4-s5000")
  hs <- function(s, cond) rz %>% filter(application == "hotspot3d", precision %in% s, referencia == "fp32") %>% filter(cond(workload_id)) %>% pull(razao)
  em_l2 <- function(w) w %in% pequenas
  dram <- function(w) cells_de(w) >= 1024 * 1024 * 16
  oito <- function(w) w == "hs3d-1024x1024x8-s5000"
  de_oito <- function(w) cells_de(w) >= 1024 * 1024 * 8
  garante <- function(ok, frase) if (!isTRUE(all(ok))) stop("o texto deixou de valer: ", frase)
  # Fletcher
  garante(between(r("fletcher", "fp64"), 8, 13), "FP64 cerca de dez vezes o FP32 no Fletcher")
  garante(between(r("fletcher", c("fp16t32", "fp16ndk", "bf16t32")), 0.9, 1.0), "formas mistas a poucos por cento do FP32")
  garante(between(r("fletcher", c("tc16", "tc16h", "tcbf16", "bfp16tc16", "tctf32")), 2, 4.5), "TC de duas a quatro vezes e meia o FP32")
  garante(r("fletcher", c("emue6m9", "emue8m10", "emue8m13", "emue8m16", "emue8m19", "emup16")) >= 9, "emulações ao menos nove vezes o FP32")
  garante(between(r("fletcher", "fp32", "fp64"), 0.07, 0.11), "FP32 cerca de um décimo do FP64 na RTX 4090")
  # HotSpot3D
  garante(hs("fp16c", oito) < 0.25, "FP16 abaixo de um quarto do FP32 em 1024²×8")
  garante(between(hs(c("fp16c", "fp16wsr", "bf16wsr"), dram), 0.4, 0.6), "16 bits em cerca de metade do FP32 na DRAM")
  garante(between(hs(c("tc16", "tc16h"), em_l2), 2.5, 6), "TC várias vezes mais lentos enquanto tudo cabe na L2")
  garante(all(hs(c("tc16", "tc16h"), de_oito) < 1) && min(hs(c("tc16", "tc16h"), de_oito)) > max(hs("fp16c", de_oito)),
          "TC ganham do FP32 na DRAM sem alcançar o FP16 escalar")
  garante(between(res$banda_ajustes$fracao_fixa_fp32[res$banda_ajustes$application == "fletcher"], 2 / 3, 0.75),
          "custo fixo do Fletcher acima de dois terços do tempo do FP32")
  # Tensor Cores contra a melhor estratégia escalar de mesma classe, em cada carga
  tc <- rz %>% filter(referencia == "fp32") %>% inner_join(CATALOGO %>% select(application, precision, classe, unidade), by = c("application", "precision")) %>%
    group_by(application, workload_id, classe) %>%
    summarise(tc = min(razao[unidade == "Tensor Cores"], Inf), escalar = min(c(razao[unidade != "Tensor Cores"], if (first(classe) == "32 bits") 1)), .groups = "drop") %>%
    filter(is.finite(tc))
  garante(tc$tc > tc$escalar, "Tensor Cores nunca superam a melhor escalar de mesma classe")
  # Fidelidade e Pareto
  t2 <- res$t2 %>% semi_join(CATALOGO, by = c("application", "precision")) %>% filter(!is.na(aprovada))
  fr <- function(app) mean(t2$aprovada[t2$application == app])
  garante(between(fr("fletcher"), 0.6, 0.72), "cerca de dois terços aprovadas no Fletcher")
  garante(between(fr("hotspot3d"), 0.28, 0.38), "cerca de um terço aprovadas no HotSpot3D")
  pf <- res$pareto %>% filter(na_fronteira_aprovadas, precision != "fp64") %>% group_by(application, workload_id) %>%
    summarise(m = min(custo), .groups = "drop") %>% mutate(c = cells_de(workload_id)) %>% group_by(application) %>%
    filter(c %in% range(c)) %>% ungroup()
  garante(between(pf$m[pf$application == "fletcher"], 0.08, 0.12), "fronteira do Fletcher em cerca de um décimo do FP64")
  garante(between(min(pf$m[pf$application == "hotspot3d"]), 0.17, 0.23) && max(pf$m[pf$application == "hotspot3d"]) < 0.5,
          "fronteira do HotSpot3D entre um quinto e menos da metade do FP64")
  # GH200
  abs <- le_csv(file.path(GH200, "tempo_absoluto.csv")) %>% mutate(r = as.numeric(razao_gh200_rtx4090))
  f64 <- abs$r[abs$estrategia == "fp64"]
  garante(between(1 / max(f64), 3.5, 4.5) && between(1 / min(f64), 4.5, 5.5), "FP64 da GH200 de quatro a cinco vezes mais rápido")
  rzg <- le_csv(file.path(GH200, "razoes.csv")) %>% mutate(razao = as.numeric(razao))
  garante(between(rzg$razao[rzg$arquitetura == "GH200" & rzg$estrategia == "fp32" & rzg$referencia == "fp64"], 0.4, 0.6),
          "FP32 em cerca de metade do FP64 na GH200")
  garante(mean(rz$razao[rz$referencia == "fp32"] > 1) > 0.5 &&
            mean(rzg$razao[rzg$arquitetura == "GH200" & rzg$referencia == "fp32" & rzg$estrategia != "fp32"] > 1) > 0.5,
          "a maior parte das combinações é mais lenta que o FP32, na RTX 4090 e na GH200")
  comp <- le_csv(file.path(GH200, "comparacao_razoes.csv")) %>% filter(referencia == "fp64")
  garante(between(mean(comp$classificacao_rtx4090 == "mais_rapida" & comp$classificacao_gh200 == "mais_lenta"), 0.4, 0.5),
          "quase metade das configurações passa a perder do FP64 na GH200")
  garante(between(rzg$razao[rzg$arquitetura == "GH200" & rzg$estrategia == "dw32" & rzg$referencia == "fp64"], 3, 5.05),
          "double-word de três a cinco vezes o FP64 na GH200")
  dez <- c("bf16", "bf16nd", "fp16nd", "bf16t32", "fp16ndsr", "fp16t32", "fp16ndk")
  garante(all(abs$r[abs$estrategia %in% dez & abs$carga == max(abs$carga)] < 1), "16 bits mais rápidos na GH200 na maior carga")
  garante(mean(le_csv(file.path(GH200, "comparacao_razoes.csv")) %>% filter(referencia == "fp32") %>% pull(classe_mudou) == "FALSE") >= 0.95,
          "classes contra o FP32 iguais em quase todas as configurações na GH200")
  fx <- le_csv(file.path(GH200, "fidelidade_entre_arquiteturas.csv"))
  garante(all(fx$dec046_rtx4090 == fx$dec046_gh200), "critério de aprovação igual nas duas arquiteturas")
  # Gargalo
  m <- res$medias %>% filter(application == "hotspot3d")
  tcm <- m %>% filter(precision %in% c("tc16", "tc16h"))
  q4 <- tcm$t_atualizacao_ns[tcm$workload_id == "hs3d-1024x1024x4-s5000"] / tcm$t_atualizacao_ns[tcm$workload_id == "hs3d-1024x1024x8-s5000"]
  garante(between(q4, 1.6, 2.0), "TC quase o dobro por atualização em 1024²×4")
  # Listas de aprovação e reprovação citadas no texto
  ag <- t2 %>% group_by(application, precision) %>% summarise(a = sum(aprovada), k = n(), .groups = "drop")
  todas <- function(app) sort(ag$precision[ag$application == app & ag$a == ag$k])
  nenhuma <- function(app) sort(ag$precision[ag$application == app & ag$a == 0])
  garante(setequal(todas("fletcher"), c("fp32", "fp32diff", "fp32nd", "tc32control", "tctf32", "tctf32x3", "tcbf16x3", "tcbf16x6",
                                        "tcbf16x9", "emue8m10", "emue8m13", "emue8m16", "emue8m19", "dw32", "dp4afp64", "tci8fp64",
                                        "tci8crt", "bfp16tc16")), "lista das aprovadas em todas as cargas do Fletcher")
  garante(setequal(nenhuma("fletcher"), c("bf16", "bf16nd", "tcbf16", "tcsbf16")), "lista das reprovadas em todas as cargas do Fletcher")
  garante(setequal(todas("hotspot3d"), c("fp32dsr", "dw32", "oz64", "dp4afp64", "tci8fp64", "tci8crt")), "lista das aprovadas no HotSpot3D")
  garante(all(CATALOGO$precision[CATALOGO$application == "hotspot3d" & CATALOGO$classe == "16 bits"] %in% nenhuma("hotspot3d")),
          "nenhum estado de 16 bits aprovado no HotSpot3D")
  garante(sum(t2$aprovada[t2$application == "hotspot3d" & t2$precision == "fp32"]) == 2, "o FP32 passa em duas das oito cargas")
  art <- t2 %>% filter(application == "fletcher", !aprovada, abs(valor - 1) < 1e-12)
  garante(all(cells_de(art$workload_id) >= 312^3), "o artefato só aparece a partir de 312³")
  garante(all(ag$a[ag$application == "fletcher" & ag$precision %in% art$precision] > 0), "as estratégias do artefato passam nas cargas pequenas")
  dw <- res$pareto %>% filter(application == "fletcher", precision == "dw32", cells_de(workload_id) %in% range(cells_de(workload_id)))
  garante(between(dw$erro_l2, 1e-14, 1e-12), "double-word com erro da ordem de 1e-13 no Fletcher")
  garante(all(t2$aprovada[t2$application == "fletcher" & t2$precision == "fp32"]), "FP32 aprovado em todas as cargas do Fletcher")
  # Q5
  ct <- contrastes()
  mq <- function(app, a_, b_) ct$mediana[ct$application == app & ct$a %in% a_ & ct$b %in% b_]
  garante(between(c(mq("fletcher", "fp16nd", "fp16ndsr"), mq("hotspot3d", "fp32d", "fp32dsr"), mq("hotspot3d", "i16q12", "i16q12sr"),
                    mq("hotspot3d", "fp32", "fp32d"), mq("hotspot3d", "fp32d", "fp32dc")), 0.95, 1.05),
          "SR, acumulação, forma e escala sem custo nos pares da Q5")
  garante(mq("fletcher", "tc32control", "tctf32") < 1 && mq("hotspot3d", "i32q24", "i16q12") > 1, "TF32 acelera o tile; Q12 mais lento que Q24")
  # Frações aproximadas usadas no texto no lugar dos números exatos.
  fl16 <- r("fletcher", c("bf16", "fp16nd", "bf16nd", "fp16ndsr"))
  garante(all(fl16 < 1) && max(1 - fl16) < 0.2, "16 bits do Fletcher ganham do FP32 por no máximo um quinto")
  garante(between(1 - hs("fp16c", em_l2), 0.12, 0.18), "FP16 economiza cerca de 15% enquanto tudo cabe na L2")
  garante(min(rz$razao[rz$application == "hotspot3d" & rz$referencia == "fp32" & em_l2(rz$workload_id)]) > 0.8,
          "nenhuma estratégia ganha muito do FP32 enquanto o estado FP32 cabe na L2")
  garante(between(max(hs(c("fp16wsr", "bf16wsr"), em_l2)) - 1, 0.2, 0.27), "soma FP32 com SR chega a custar um quarto a mais na L2")
  garante(between(1 - hs(c("tc16", "tc16h"), de_oito), 0.15, 0.3), "TC ganham do FP32 de um quinto a um quarto na DRAM")
  gtc <- abs$r[abs$estrategia %in% c("tctf32", "tc16h", "tc16", "dp4afp64", "tcbf16", "tc32control", "bfp16tc16", "tci8fp64")]
  garante(between(1 - gtc, 0.15, 0.3), "TC e FP64 por inteiros de um sexto a um quarto mais rápidos na GH200")
  list(FlDezesseisGanho = ganho(r("fletcher", c("bf16", "fp16nd", "bf16nd", "fp16ndsr"))),
       HsFPdezesseisCPequenaGanho = ganho(hs("fp16c", em_l2)),
       HsWsrPequenaPerda = perda(hs(c("fp16wsr", "bf16wsr"), em_l2)),
       HsTCDramGanho = ganho(hs(c("tc16", "tc16h"), de_oito)),
       GhTCGanho = ganho(abs$r[abs$estrategia %in% c("tctf32", "tc16h", "tc16", "dp4afp64", "tcbf16", "tc32control", "bfp16tc16", "tci8fp64")]))
}

roda_tabelas <- function(res, rod = NULL, extra = list(), dec = NULL) {
  n <- c(numeros(res), numeros_residuos(), numeros_contrastes(), numeros_texto(res), extra)
  if (!is.null(rod)) n <- c(n, numeros_controle(res, rod), numeros_gh200_inventario(rod))
  if (anyDuplicated(names(n))) stop("macro repetida: ", paste(names(n)[duplicated(names(n))], collapse = ", "))
  escreve_numeros(n)
  if (!is.null(dec)) garante_decisao(res, dec)
  tabela_catalogo()
  garante_medicao(res, rod)
  tabela_variacao(rod)
  tabela_hipoteses()
  tabela_contrastes()
  tabela_modelos(res)
  tabela_recursos()
  invisible(TRUE)
}
