suppressPackageStartupMessages({library(dplyr); library(readr); library(tidyr)})
raw <- readRDS("raw.rds")
fl <- raw |> filter(application == "fletcher") |> distinct(workload_id, strategy_id, .keep_all = TRUE)
cells <- fl |> filter(comp == "cross", m >= 7, m <= 11, cm >= 5, cm <= 9)
so <- fl |> filter(comp == "state", e == 8) |> select(workload_id, m, s_p = l2p, s_q = l2q, s_pr = err)
co <- fl |> filter(comp == "coefficients", e == 8) |> select(workload_id, cm = m, c_p = l2p, c_q = l2q, c_pr = err)
fp32 <- fl |> filter(strategy_id == "fp32") |> select(workload_id, f_p = l2p, f_q = l2q)
q <- cells |> select(workload_id, m, cm, o_p = l2p, o_q = l2q, o_pr = err) |> left_join(so, by = c("workload_id", "m")) |>
  left_join(co, by = c("workload_id", "cm")) |> left_join(fp32, by = "workload_id")
long <- bind_rows(
  q |> transmute(workload_id, field = "p", m, cm, o = o_p, s = s_p, c = c_p, f = f_p),
  q |> transmute(workload_id, field = "q", m, cm, o = o_q, s = s_q, c = c_q, f = f_q)) |>
  mutate(pred = sqrt(s^2 + c^2), lr = log2(o / pred), out = abs(lr) > 0.25,
         rho = (o^2 - s^2 - c^2) / (2 * s * c),
         # floor-corrected (remove one copy of the FP32 floor counted twice in the prediction)
         pred_fc = sqrt(pmax(s^2 + c^2 - f^2, 0)), lr_fc = log2(o / pred_fc),
         maxlin = log2((s + c) / pred), bal = pmin(s, c) / pmax(s, c))
sm <- long |> group_by(workload_id, field) |> group_modify(function(d, k) {
  f <- lm(lr ~ I(m - 9) + I(cm - 7), data = d); ci <- confint(f); b <- coef(f)
  tibble(cells = nrow(d), median = median(d$lr), q1 = quantile(d$lr, .25), q3 = quantile(d$lr, .75), frac_out = mean(d$out),
         b_s = b[2], b_s_lo = ci[2,1], b_s_hi = ci[2,2], b_c = b[3], b_c_lo = ci[3,1], b_c_hi = ci[3,2],
         span = abs(b[2]) * 4 + abs(b[3]) * 4, max_abs_lr = max(abs(d$lr)),
         rho_bal_median = median(d$rho[d$bal > 0.5]), rho_bal_range = paste(sprintf("%.3f", range(d$rho[d$bal > 0.5])), collapse = ".."),
         n_bal = sum(d$bal > 0.5), max_abs_lr_fc = max(abs(d$lr_fc)))
}) |> ungroup()
print(as.data.frame(sm |> mutate(across(where(is.numeric), ~signif(.x, 3)))), row.names = FALSE)
# Power: expected outcome under the alternative of correlated errors with correlation rho (additive errors)
cat("\nPower of the registered criterion against correlated (non-quadrature) addition, using the observed e_S and e_C:\n")
for (r in c(0.25, 0.5, 0.75, 1, -0.5)) {
  pw <- long |> mutate(lr_alt = 0.5 * log2(1 + 2 * r * s * c / (s^2 + c^2)), out_alt = abs(lr_alt) > 0.25) |>
    group_by(workload_id, field) |> group_modify(function(d, k) {
      f <- lm(lr_alt ~ I(m - 9) + I(cm - 7), data = d); b <- coef(f)
      tibble(frac_out = mean(d$out_alt), span = abs(b[2]) * 4 + abs(b[3]) * 4, max_lr = max(abs(d$lr_alt)))
    }) |> ungroup()
  cat(sprintf("rho=%5.2f: %s\n", r, paste(sprintf("%s/%s out=%.2f span=%.2f maxlr=%.2f", substr(pw$workload_id, 8, 11), pw$field, pw$frac_out, pw$span, pw$max_lr), collapse = " | ")))
}
# Plane-ratio metric (DEC-046) quadrature, exploratory
pr <- q |> mutate(pred = sqrt(s_pr^2 + c_pr^2), lr = log2(o_pr / pred), lin = log2(o_pr / pmax(s_pr, c_pr)))
cat("\nPlane-ratio metric (exploratory): log2(obs/quadrature) by workload\n")
print(pr |> group_by(workload_id) |> summarise(median = median(lr), q1 = quantile(lr, .25), q3 = quantile(lr, .75), frac_out = mean(abs(lr) > 0.25), min = min(lr), max = max(lr)))
write_csv(long, "h3_mine.csv")
