suppressPackageStartupMessages({library(dplyr); library(readr); library(tidyr)})
ed <- "/home/pedro-rigon/Desktop/mestrado/gpu-stencil-precision-analysis/experiments-results/precision-boundaries/analyses/83c9ae2a39a225fc20e991b0dcd6659d0ba3193f2bbdc08db2cdae7e735e9b25"
raw <- read_csv("raw_trials.csv", col_types = cols(.default = col_character()), show_col_types = FALSE)
num <- function(x) suppressWarnings(as.numeric(x))
mx <- function(...) { v <- cbind(...); apply(v, 1, function(z) if (all(is.na(z))) NA_real_ else max(z, na.rm = TRUE)) }
raw <- raw |> mutate(
  sr = endsWith(strategy_id, "-sr"),
  comp = case_when(grepl("^logical-state-e[0-9]+m[0-9]+-coefficients", strategy_id) ~ "cross",
                   grepl("^logical-state", strategy_id) ~ "state",
                   grepl("^logical-coefficients", strategy_id) ~ "coefficients",
                   grepl("^logical-increment", strategy_id) ~ "increment", TRUE ~ NA_character_),
  e = as.integer(sub("^logical-[a-z]+-e([0-9]+)m([0-9]+).*$", "\\1", strategy_id)),
  m = as.integer(sub("^logical-[a-z]+-e([0-9]+)m([0-9]+).*$", "\\2", strategy_id)),
  cm = as.integer(ifelse(comp == "cross", sub("^.*coefficients-e[0-9]+m([0-9]+)$", "\\1", strategy_id), NA)),
  finite = grepl("-finite", strategy_id),
  err = ifelse(application == "fletcher", pmax(num(acc_max_abs_error_rel_running_plane_max_interior),
                                              num(acc_q_max_abs_error_rel_running_plane_max_interior)),
               num(acc_max_abs_error)),
  l2p = num(acc_relative_l2_error_interior), l2q = num(acc_q_relative_l2_error_interior),
  ulf = mx(num(diag_p_nonzero_update_rounded_away)/num(diag_p_stores), num(diag_q_nonzero_update_rounded_away)/num(diag_q_stores),
           num(diag_temperature_nonzero_update_rounded_away)/num(diag_temperature_stores)),
  izf = num(diag_increment_nonzero_rounded_to_zero)/num(diag_increment_stores),
  oor = rowSums(cbind(num(diag_p_out_of_range_before_store), num(diag_q_out_of_range_before_store),
                      num(diag_temperature_out_of_range_before_store)), na.rm = TRUE),
  ioor = num(diag_increment_out_of_range_before_store),
  nonfin = rowSums(cbind(num(diag_p_nonfinite_before_store), num(diag_q_nonfinite_before_store),
                         num(diag_temperature_nonfinite_before_store)), na.rm = TRUE),
  sat = num(saturated_count))
# Cross-check with the edition's grade_em
g <- read_csv(file.path(ed, "evidence/tables/grade_em.csv"), col_types = cols(rounding_seed = col_character(), trial_id = col_character()), show_col_types = FALSE)
chk <- inner_join(raw |> select(trial_id, strategy_id, workload_id, err, l2p, l2q, ulf, izf, oor, ioor, nonfin, sat),
                  g |> select(trial_id, strategy_id, workload_id, error, l2_p, l2_q, update_lost_fraction, increment_zeroed_fraction,
                              out_of_range_stores, increment_out_of_range, nonfinite_stores, saturated_final),
                  by = c("trial_id", "strategy_id", "workload_id"))
cat("joined", nrow(chk), "of grade_em", nrow(g), "\n")
same <- function(a, b) all((is.na(a) & is.na(b)) | (!is.na(a) & !is.na(b) & abs(a - b) <= 1e-12 * pmax(abs(a), abs(b), 1e-300)))
cat("err", same(chk$err, chk$error), " l2p", same(chk$l2p, chk$l2_p), " l2q", same(chk$l2q, chk$l2_q),
    " ulf", same(chk$ulf, chk$update_lost_fraction), " izf", same(chk$izf, chk$increment_zeroed_fraction), "\n")
cat("any out-of-range (state)", sum(chk$oor > 0, na.rm=TRUE), " increment oor", sum(chk$ioor > 0, na.rm=TRUE),
    " nonfinite", sum(chk$nonfin > 0, na.rm=TRUE), " saturated", sum(chk$sat > 0, na.rm=TRUE), "\n")
print(raw |> filter(!is.na(comp)) |> group_by(application, comp, sr) |> summarise(n = n(), oor = sum(oor > 0), ioor = sum(ioor > 0, na.rm=TRUE), sat = sum(sat > 0, na.rm=TRUE), max_ulf = max(ulf, na.rm=TRUE), max_izf = suppressWarnings(max(izf, na.rm=TRUE)), .groups = "drop"))
saveRDS(raw, "raw.rds")
