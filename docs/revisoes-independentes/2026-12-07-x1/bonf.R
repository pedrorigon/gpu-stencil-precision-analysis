lev <- 1 - 0.05/6
cat("t quantiles:", qt(1 - (1-lev)/2, 5), qt(1 - (1-lev)/2, 4), qt(1 - (1-lev)/2, 3), "\n")
# Fletcher c376 RN: slope and se from 95% CI
f <- function(b, lo, df, k = 0.975) { se <- (b - lo) / qt(k, df); h <- qt(1 - (1-lev)/2, df) * se; sprintf("%.4f [%.4f, %.4f]", b, b - h, b + h) }
cat("Fletcher c376:", f(-1.0037030723749065, -1.0583605738228574, 5), "\n")
cat("HS3D state SR 1024:", f(-0.9798548875603914, -0.9937843152010423, 4), "\n")
cat("HS3D incr SR 1024:", f(-0.9878988762316708, -1.009498908592386, 4), "\n")
cat("HS3D incr RN 1024:", f(-0.5737900254377101, -1.560489283862724, 3), "\n")
