suppressPackageStartupMessages({library(dplyr); library(readr); library(tidyr)})
raw <- readRDS("raw.rds")
# Deduplicate: RN cells once (first trial), SR once per seed
d <- raw |> filter(!is.na(comp)) |> arrange(trial_id) |>
  distinct(workload_id, strategy_id, key = ifelse(sr, rounding_seed, "RN"), .keep_all = TRUE)
floor_tab <- d |> filter(comp == "state", e == 8, m == 23, !sr) |> select(workload_id, floor = err)
series <- list(
  list(app = "fletcher", comp = "state", e = 8, sr = FALSE, lo = 6, hi = 12),
  list(app = "hotspot3d", comp = "state", e = 5, sr = TRUE, lo = 1, hi = 10),
  list(app = "hotspot3d", comp = "increment", e = 5, sr = TRUE, lo = 1, hi = 7),
  list(app = "hotspot3d", comp = "increment", e = 5, sr = FALSE, lo = 6, hi = 10))
ols <- function(x, y) { f <- lm(y ~ x); s <- summary(f)$coefficients; c(b = s[2,1], se = s[2,2], df = f$df.residual) }
cat(sprintf("%-38s %-24s %3s %3s %8s %8s %8s %s\n", "series", "workload", "n", "k", "slope", "low", "high", "verdict"))
verd <- function(lo, hi) if (is.na(lo)) "indeterminada" else if (lo >= -1.2 && hi <= -0.8) "confirma" else if (hi < -1.2 || lo > -0.8) "contraria" else "inconclusiva"
out <- list()
for (s in series) for (w in unique(d$workload_id[d$application == s$app])) {
  x <- d |> filter(application == s$app, comp == s$comp, e == s$e, sr == s$sr, !finite, m >= s$lo, m <= s$hi, workload_id == w) |>
    left_join(floor_tab, by = "workload_id")
  excl <- with(x, !is.finite(err) | err <= 0 | coalesce(nonfin, 0) > 0 | coalesce(oor, 0) > 0 | coalesce(sat, 0) > 0 | coalesce(ioor, 0) > 0 |
                 (!sr & (coalesce(ulf, 0) >= 0.5 | coalesce(izf, 0) >= 0.5)) | coalesce(err <= 2 * floor, FALSE))
  x <- x[!excl, ]
  lab <- sprintf("%s %s E%d %s", s$app, s$comp, s$e, ifelse(s$sr, "SR", "RN"))
  if (!s$sr) {
    o <- ols(x$m, log2(x$err)); h <- qt(0.975, o[["df"]]) * o[["se"]]
    cat(sprintf("%-38s %-24s %3d %3d %8.4f %8.4f %8.4f %s\n", lab, w, nrow(x), 1, o[["b"]], o[["b"]] - h, o[["b"]] + h, verd(o[["b"]] - h, o[["b"]] + h)))
  } else {
    ps <- x |> group_by(rounding_seed) |> filter(n() >= 4) |> summarise(b = coef(lm(log2(err) ~ m))[2], q = coef(lm(log2(err) ~ m + I(m^2)))[3], .groups = "drop")
    k <- nrow(ps); mb <- mean(ps$b); h <- qt(0.975, k - 1) * sd(ps$b) / sqrt(k)
    cat(sprintf("%-38s %-24s %3d %3d %8.4f %8.4f %8.4f %s   per-seed: %s\n", lab, w, nrow(x), k, mb, mb - h, mb + h, verd(mb - h, mb + h), paste(sprintf("%.3f", ps$b), collapse = " ")))
    # curvature: per-seed quadratic coefficient, t-test across seeds
    tq <- t.test(ps$q)
    cat(sprintf("     curvature (quadratic coef per seed): mean %.4f  95%% CI [%.4f, %.4f]  p=%.2g\n", mean(ps$q), tq$conf.int[1], tq$conf.int[2], tq$p.value))
  }
  out[[length(out) + 1]] <- x |> mutate(series = lab)
}
pts <- bind_rows(out)
saveRDS(pts, "h4_points_mine.rds")
cat("\nLocal slopes (log2 ratio of successive M, geometric mean over seeds for SR):\n")
loc <- pts |> group_by(series, workload_id, m) |> summarise(lg = mean(log2(err)), .groups = "drop") |>
  group_by(series, workload_id) |> arrange(m, .by_group = TRUE) |> mutate(local = lg - lag(lg)) |> ungroup()
for (k in unique(paste(loc$series, loc$workload_id))) {
  z <- loc[paste(loc$series, loc$workload_id) == k, ]
  cat(sprintf("%-60s %s\n", k, paste(sprintf("%d:%.2f", z$m[-1], z$local[-1]), collapse = " ")))
}
