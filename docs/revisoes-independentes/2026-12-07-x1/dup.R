suppressPackageStartupMessages({library(dplyr)})
raw <- readRDS("raw.rds")
x <- raw |> filter(application == "fletcher", comp == "state", e == 8, m >= 6, m <= 12, workload_id == "fl-tti-c376-a16-t0.5")
f <- lm(log2(err) ~ m, data = x); s <- summary(f)$coefficients; h <- qt(.975, f$df.residual) * s[2,2]
cat(sprintf("Fletcher c376 with duplicate (n=%d): %.4f [%.4f, %.4f]\n", nrow(x), s[2,1], s[2,1]-h, s[2,1]+h))
