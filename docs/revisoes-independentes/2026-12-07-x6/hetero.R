suppressPackageStartupMessages({library(dplyr); library(nlme); library(tidyr)})
E <- "/home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis/experiments-results/precision-tradeoff/analyses/b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816"
runs <- read.csv(file.path(E, "native/runs_all.csv"), stringsAsFactors = FALSE)
t1 <- read.csv(file.path(E, "factorial/tables/t1_razoes_tempo.csv"), stringsAsFactors = FALSE)
d0 <- runs %>% mutate(y = log(kernel_time_per_sim_s), cell = paste(precision, workload_id, sep="|"),
                      sessao = paste(campaign, session, sep="/"))
# (1) per-contrast session-level paired analysis: difference of logs within block, averaged within session, t with J-1 df
res <- list()
for (i in seq_len(nrow(t1))) {
  r <- t1[i,]
  d <- d0 %>% filter(node == r$node, application == r$application, workload_id == r$workload_id, precision %in% c(r$precision, r$referencia))
  w <- d %>% select(sessao, replicate, precision, y) %>% pivot_wider(names_from = precision, values_from = y)
  w$diff <- w[[r$precision]] - w[[r$referencia]]
  s <- w %>% group_by(sessao) %>% summarise(m = mean(diff), .groups = "drop")
  J <- nrow(s); m <- mean(s$m); se <- sd(s$m)/sqrt(J)
  tq <- qt(.975, J - 1)
  # block-level (ignoring sessions): 14 blocks, 13 df
  mb <- mean(w$diff); seb <- sd(w$diff)/sqrt(nrow(w)); tb <- qt(.975, nrow(w) - 1)
  res[[i]] <- data.frame(node = r$node, app = r$application, wl = substr(r$workload_id,1,12), s = r$precision, ref = r$referencia,
                         ratio = r$razao, hw_model = r$ic95_sup/r$razao - 1, se_model = r$ep_log,
                         se_sess = se, hw_sess = exp(tq*se) - 1, se_blk = seb, hw_blk = exp(tb*seb) - 1,
                         lo_sess = exp(m - tq*se), hi_sess = exp(m + tq*se))
}
res <- bind_rows(res) %>% mutate(se_ratio_sess_model = se_sess/se_model)
options(width = 200)
print(res %>% mutate(across(c(ratio, hw_model, hw_sess, hw_blk, se_ratio_sess_model), ~signif(.x, 3))) %>%
        select(node, app, wl, s, ref, ratio, hw_model, hw_sess, hw_blk, se_ratio_sess_model), row.names = FALSE)
cat("\nContrasts with session-level half-width > model half-width:", sum(res$hw_sess > res$hw_model), "of", nrow(res), "\n")
cat("Max session-level half-width:", max(res$hw_sess), " ; contrasts > 0.5%:", sum(res$hw_sess > 0.005), "\n")
print(res %>% filter(hw_sess > 0.005) %>% select(node, app, wl, s, ref, ratio, hw_model, hw_sess))
cat("Max model half-width:", max(res$hw_model), "\n")
write.csv(res, "/tmp/claude-1000/s/709688110583/scratchpad/review-x6/out/per_contrast.csv", row.names = FALSE)

# (2) heteroscedastic mixed model: varIdent by cell
cat("\n== varIdent model comparison\n")
for (nd in c("grace2","tupi2")) for (ap in c("fletcher","hotspot3d")) {
  d <- d0 %>% filter(node == nd, application == ap) %>% mutate(cell = factor(cell), sessao = factor(sessao), bloco = factor(replicate))
  ctrl <- lmeControl(maxIter = 500, msMaxIter = 500, returnObject = TRUE, opt = "optim")
  inter <- list(sessao = pdBlocked(list(pdIdent(~1), pdIdent(~0 + cell))), bloco = ~1)
  f0 <- suppressWarnings(lme(y ~ 0 + cell, random = inter, data = d, method = "REML", control = ctrl))
  f1 <- suppressWarnings(lme(y ~ 0 + cell, random = inter, data = d, method = "REML", control = ctrl, weights = varIdent(form = ~1 | cell)))
  lr <- 2*(as.numeric(logLik(f1)) - as.numeric(logLik(f0))); dfd <- nlevels(d$cell) - 1
  cat(sprintf("%s/%s: logLik hom %.1f het %.1f LR=%.1f df=%d p=%.2g AIC hom %.1f het %.1f\n", nd, ap, logLik(f0), logLik(f1), lr, dfd,
              pchisq(lr, dfd, lower.tail = FALSE), AIC(f0), AIC(f1)))
}
