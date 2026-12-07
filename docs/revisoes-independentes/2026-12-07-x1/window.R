suppressPackageStartupMessages({library(dplyr)})
raw <- readRDS("raw.rds")
d <- raw |> filter(application == "hotspot3d", comp %in% c("state", "increment"), e == 5, sr, !finite)
verd <- function(lo, hi) if (lo >= -1.2 && hi <= -0.8) "confirma" else if (hi < -1.2 || lo > -0.8) "contraria" else "inconclusiva"
for (cp in c("state", "increment")) for (w in unique(d$workload_id)) for (lo in (if (cp == "state") c(1, 3, 4, 5, 6, 7) else c(1, 2, 3, 4))) {
  hi <- if (cp == "state") 10 else 7
  x <- d |> filter(comp == cp, workload_id == w, m >= lo, m <= hi)
  ps <- x |> group_by(rounding_seed) |> summarise(b = coef(lm(log2(err) ~ m))[2], .groups = "drop")
  k <- nrow(ps); mb <- mean(ps$b); h <- qt(.975, k - 1) * sd(ps$b) / sqrt(k)
  cat(sprintf("%-9s %-24s M %2d..%2d  slope %.3f [%.3f, %.3f] %s\n", cp, w, lo, hi, mb, mb - h, mb + h, verd(mb - h, mb + h)))
}
