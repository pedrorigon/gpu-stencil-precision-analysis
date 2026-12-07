suppressPackageStartupMessages({library(dplyr); library(readr); library(tidyr)})
raw <- readRDS("raw.rds")
ci <- function(m, y) { f <- lm(y ~ m); s <- summary(f)$coefficients; h <- qt(0.975, f$df.residual) * s[2,2]; sprintf("%.3f [%.3f, %.3f] n=%d", s[2,1], s[2,1]-h, s[2,1]+h, length(m)) }
rn <- raw |> filter(application == "hotspot3d", comp == "increment", !sr, m >= 6, m <= 10)
for (w in unique(rn$workload_id)) {
  x <- rn |> filter(workload_id == w) |> arrange(trial_id)
  cat(w, "\n  with duplicate rows (no dedup):", ci(x$m, log2(x$err)), "\n")
  xd <- x |> distinct(strategy_id, .keep_all = TRUE)
  for (drop in 6:10) { z <- xd |> filter(m != drop); cat(sprintf("  drop M=%d: %s\n", drop, ci(z$m, log2(z$err)))) }
}
# Fletcher state: slope under L2 metrics (exploratory)
fs <- raw |> filter(application == "fletcher", comp == "state", e == 8, m >= 6, m <= 12) |> distinct(workload_id, strategy_id, .keep_all = TRUE)
for (w in unique(fs$workload_id)) { x <- fs |> filter(workload_id == w)
  cat(w, " plane-ratio:", ci(x$m, log2(x$err)), " L2 p:", ci(x$m, log2(x$l2p)), " L2 q:", ci(x$m, log2(x$l2q)), "\n") }
# Fletcher coefficients (descriptive) slope for curiosity
fc <- raw |> filter(application == "fletcher", comp == "coefficients", e == 8, m >= 4, m <= 10)
for (w in unique(fc$workload_id)) { x <- fc |> filter(workload_id == w)
  cat(w, " coeff plane-ratio:", ci(x$m, log2(x$err)), " L2 p:", ci(x$m, log2(x$l2p)), "\n") }
# Transitions per component and workload: smallest M meeting the limit, plus monotonicity of adequacy
lim <- function(app) ifelse(app == "fletcher", 0.1, 0.001)
tr <- raw |> filter(comp %in% c("state", "coefficients", "increment"), !finite, e %in% c(5, 8), m < 23) |>
  group_by(application, workload_id, comp, sr, m) |> summarise(err_max = max(err), err_min = min(err), err_gm = exp(mean(log(err))), n = n(), .groups = "drop") |>
  mutate(meets_all = err_max <= lim(application), meets_any = err_min <= lim(application))
print(as.data.frame(tr |> arrange(application, comp, sr, workload_id, m) |> mutate(across(c(err_max, err_min, err_gm), ~signif(.x, 3)))), row.names = FALSE)
