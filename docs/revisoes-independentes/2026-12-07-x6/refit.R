suppressPackageStartupMessages({library(dplyr); library(nlme); library(tidyr)})
E <- "/home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis/experiments-results/precision-tradeoff/analyses/b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816"
runs <- read.csv(file.path(E, "native/runs_all.csv"), stringsAsFactors = FALSE)
cat("rows", nrow(runs), "\n")
t1 <- read.csv(file.path(E, "factorial/tables/t1_razoes_tempo.csv"), stringsAsFactors = FALSE)
d0 <- runs %>% filter(valid %in% c("True","TRUE","true",TRUE)) %>%
  mutate(y = log(kernel_time_per_sim_s), cell = factor(paste(precision, workload_id, sep="|")),
         bloco = factor(replicate), sessao = factor(paste(campaign, session, sep="/")))
cat("valid rows", nrow(d0), "\n")

fit_one <- function(d, opt = "nlminb") {
  ctrl <- lmeControl(maxIter = 500, msMaxIter = 500, returnObject = TRUE, opt = opt)
  inter <- list(sessao = pdBlocked(list(pdIdent(~1), pdIdent(~0 + cell))), bloco = ~1)
  w <- NULL
  f <- withCallingHandlers(lme(y ~ 0 + cell, random = inter, data = d, method = "REML", control = ctrl),
                           warning = function(x) { w <<- c(w, conditionMessage(x)); invokeRestart("muffleWarning") })
  list(fit = f, warn = w)
}
contrast_se <- function(fit, a, b) {
  beta <- fixef(fit); V <- vcov(fit)
  L <- setNames(rep(0, length(beta)), names(beta)); L[paste0("cell", a)] <- 1; L[paste0("cell", b)] <- -1
  c(est = sum(L * beta), se = sqrt(drop(t(L) %*% V %*% L)))
}
out <- list()
for (nd in c("grace2","tupi2")) for (ap in c("fletcher","hotspot3d")) {
  d <- d0 %>% filter(node == nd, application == ap) %>% arrange(row_number())
  d$cell <- droplevels(d$cell); d$sessao <- droplevels(d$sessao); d$bloco <- droplevels(d$bloco)
  r1 <- fit_one(d, "nlminb"); r2 <- fit_one(d, "optim")
  f1 <- r1$fit; f2 <- r2$fit
  vc <- function(f) { m <- as.matrix(f$modelStruct$reStruct); c(sess = sqrt(m$sessao[1,1])*f$sigma, sc = sqrt(m$sessao[2,2])*f$sigma, blk = sqrt(m$bloco[1,1])*f$sigma, res = f$sigma) }
  cat(sprintf("\n== %s/%s n=%d cells=%d sessions=%d\n", nd, ap, nrow(d), nlevels(d$cell), nlevels(d$sessao)))
  cat(" nlminb warn:", paste(r1$warn, collapse=" | "), " logLik:", logLik(f1), "\n")
  cat(" optim  warn:", paste(r2$warn, collapse=" | "), " logLik:", logLik(f2), "\n")
  print(rbind(nlminb = vc(f1), optim = vc(f2)))
  dfi <- n_distinct(paste(d$sessao, d$cell)) - nlevels(d$sessao) - nlevels(d$cell) + 1
  cat(" interaction df:", dfi, "\n")
  # per-cell residual sd (within cell, from session-level and block-level variation): sd of log time
  cs <- d %>% group_by(cell) %>% summarise(sd_log = sd(y), .groups="drop")
  cat(" per-cell sd(log T) range:", signif(min(cs$sd_log),3), "-", signif(max(cs$sd_log),3), " ratio max/min:", signif(max(cs$sd_log)/min(cs$sd_log),3), "\n")
  print(cs %>% arrange(desc(sd_log)) %>% mutate(sd_log = signif(sd_log, 3)), n = 20)
  # compare SE of a reference contrast in both fits
  tt <- t1 %>% filter(node == nd, application == ap)
  for (i in seq_len(nrow(tt))) {
    a <- paste(tt$precision[i], tt$workload_id[i], sep="|"); b <- paste(tt$referencia[i], tt$workload_id[i], sep="|")
    c1 <- contrast_se(f1, a, b); c2 <- contrast_se(f2, a, b)
    out[[length(out)+1]] <- data.frame(node=nd, app=ap, wl=tt$workload_id[i], s=tt$precision[i], ref=tt$referencia[i],
      ratio_tab=tt$razao[i], ratio_nlminb=exp(c1["est"]), se_tab=tt$ep_log[i], se_nlminb=c1["se"], se_optim=c2["se"], df=dfi)
  }
}
res <- bind_rows(out)
cat("\nmax |ratio_tab/ratio_refit - 1|:", max(abs(res$ratio_tab/res$ratio_nlminb - 1)), "\n")
cat("max |se_tab/se_refit - 1|:", max(abs(res$se_tab/res$se_nlminb - 1)), "\n")
cat("max |se_optim/se_nlminb - 1| by group:\n")
print(res %>% group_by(node, app) %>% summarise(se_nlminb = mean(se_nlminb), se_optim = mean(se_optim), rel = max(abs(se_optim/se_nlminb-1)), .groups="drop"))
write.csv(res, "/tmp/claude-1000/s/709688110583/scratchpad/review-x6/out/refit_contrasts.csv", row.names=FALSE)
