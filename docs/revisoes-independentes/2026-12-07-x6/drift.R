suppressPackageStartupMessages({library(dplyr); library(tidyr)})
E <- "/home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis/experiments-results/precision-tradeoff/analyses/b3f0d8506359de5d026fa9afb6c3fe2c65dc513e1fec46f1dbcba18f20944816"
runs <- read.csv(file.path(E, "native/runs_all.csv"), stringsAsFactors = FALSE)
d <- runs %>% mutate(y = log(kernel_time_per_sim_s), cell = paste(application, precision, substr(workload_id,1,12), sep="|"),
                     sess = as.integer(session), t = as.POSIXct(sub("Z$","",sub("T"," ",start_utc)), tz="UTC")) %>%
  arrange(node, t)
# order within node (global), previous trial's cell and power
d <- d %>% group_by(node) %>% mutate(pos = row_number(), prev_cell = lag(cell), prev_power = lag(energy_region_mj/energy_region_s/1000),
                                     prev_end = lag(as.POSIXct(sub("Z$","",sub("T"," ",end_utc)), tz="UTC")),
                                     gap_s = as.numeric(t - prev_end, units="secs")) %>% ungroup()
cat("gap between trials (s): median", median(d$gap_s, na.rm=TRUE), " range", range(d$gap_s, na.rm=TRUE), "\n")
# (1) Drift: per-cell slope of log T on session index (1..7), in % per session, and range of session means
dr <- d %>% group_by(node, cell, sess) %>% summarise(m = mean(y), .groups="drop") %>%
  group_by(node, cell) %>% summarise(slope_pct_per_sess = 100*coef(lm(m ~ sess))[2],
                                     range_pct = 100*(exp(max(m)-min(m))-1), .groups="drop")
options(width=200)
cat("\n== Drift across sessions (sentinel criterion would be 0.5%):\n")
print(dr %>% arrange(desc(range_pct)) %>% mutate(across(where(is.numeric), ~signif(.x,3))), n=40)
cat("cells with session-mean range > 0.5%:", sum(dr$range_pct > 0.5), "of", nrow(dr), "\n")
# (2) Block 1 effect: mean deviation of block-1 run from cell mean of other blocks, in %
b1 <- d %>% group_by(node, cell) %>% summarise(dev_b1_pct = 100*(exp(y[replicate==1] - mean(y[replicate!=1]))-1),
                                               z = (y[replicate==1] - mean(y[replicate!=1]))/sd(y[replicate!=1]),
                                               temp_b1 = start_temp_c[replicate==1], temp_others = median(start_temp_c[replicate!=1]), .groups="drop")
cat("\n== Block 1 deviation from other blocks (%), z-score, start temp:\n")
print(b1 %>% arrange(desc(abs(z))) %>% mutate(across(where(is.numeric), ~signif(.x,3))), n=40)
cat("mean z of block1:", mean(b1$z), " ; mean start temp diff b1-others:", mean(b1$temp_b1 - b1$temp_others), "\n")
# (3) Start temperature association with log T within cell (deviation from cell mean)
d <- d %>% group_by(node, cell) %>% mutate(dev = y - mean(y), tdev = start_temp_c - mean(start_temp_c)) %>% ungroup()
cat("\n== Within-cell association of log T deviation with start temp, by node/app (slope % per degC, Spearman):\n")
print(d %>% group_by(node, application) %>% summarise(slope_pct_per_C = 100*coef(lm(dev ~ tdev))[2],
          rho = cor(dev, tdev, method="spearman"), temp_sd = sd(tdev), .groups="drop"))
cat("\n== Per cell (largest |rho|):\n")
pc <- d %>% group_by(node, cell) %>% summarise(rho = cor(dev, tdev, method="spearman"), slope_pct_per_C = 100*coef(lm(dev ~ tdev))[2],
                                               tmin = min(start_temp_c), tmax = max(start_temp_c), .groups="drop")
print(pc %>% arrange(desc(abs(rho))) %>% mutate(across(where(is.numeric), ~signif(.x,3))), n=12)
# (4) Carryover: previous trial power -> current deviation
cat("\n== Carryover: within-cell deviation vs previous trial's mean power (W):\n")
print(d %>% filter(!is.na(prev_power)) %>% group_by(node, application) %>%
        summarise(rho_prevpower = cor(dev, prev_power, method="spearman"),
                  rho_prevpower_temp = cor(tdev, prev_power, method="spearman"), .groups="drop"))
write.csv(d %>% select(node, cell, replicate, sess, pos, start_temp_c, prev_cell, prev_power, gap_s, dev), "/tmp/claude-1000/s/709688110583/scratchpad/review-x6/out/order.csv", row.names=FALSE)
