suppressPackageStartupMessages({library(dplyr); library(tidyr)})
E <- "/home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis/experiments-results/precision-tradeoff/analyses/b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816"
runs <- read.csv(file.path(E, "native/runs_all.csv"), stringsAsFactors = FALSE)
h3 <- read.csv(file.path(E, "factorial/tables/h3_interacao_carga.csv"), stringsAsFactors = FALSE)
d <- runs %>% filter(application == "hotspot3d") %>% mutate(y = log(kernel_time_per_sim_s), sess = paste(campaign, session),
       size = ifelse(grepl("1024", workload_id), "L", "S"))
out <- list()
for (i in seq_len(nrow(h3))) {
  r <- h3[i,]
  w <- d %>% filter(node == r$node, precision %in% c(r$precision, r$referencia)) %>%
    mutate(key = paste0(ifelse(precision == r$precision, "s", "r"), size)) %>%
    select(sess, replicate, key, y) %>% pivot_wider(names_from = key, values_from = y) %>%
    mutate(inter = (sL - rL) - (sS - rS))
  s <- w %>% group_by(sess) %>% summarise(m = mean(inter), .groups = "drop")
  m <- mean(s$m); se <- sd(s$m)/sqrt(nrow(s)); up <- exp(m + qt(.975, nrow(s)-1)*se)
  out[[i]] <- data.frame(node = r$node, s = r$precision, ref = r$referencia, ratio_model = r$razao, up_model = r$ic95_sup,
                         ratio_sess = exp(m), up_sess = up, se_model = r$ep_log, se_sess = se)
}
print(bind_rows(out) %>% mutate(across(where(is.numeric), ~signif(.x, 4))), row.names = FALSE)
# closest-to-threshold Q1 contrasts: margin between upper CI and 0.95
t1 <- read.csv(file.path(E, "factorial/tables/t1_razoes_tempo.csv"), stringsAsFactors = FALSE)
pc <- read.csv("/tmp/claude-1000/s/709688110583/scratchpad/review-x6/out/per_contrast.csv", stringsAsFactors = FALSE)
cat("\nQ1 contrasts nearest the 0.95 threshold (ratios < 1):\n")
print(pc %>% filter(ratio < 1) %>% mutate(margin = 0.95 - hi_sess) %>% arrange(margin) %>% head(6) %>%
        select(node, app, wl, s, ref, ratio, hi_sess, margin))
