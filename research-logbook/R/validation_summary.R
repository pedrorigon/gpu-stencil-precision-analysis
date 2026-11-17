# Reprodução descritiva da tabela arquivada da DEC-045.

read_validation_table <- function(path) {
  expected <- "fdc98cd06b92e72419aeae8e4282ea0c4b6d4c223225ace1288de3bb909c13b0"
  if (!file.exists(path)) stop("Tabela de validação ausente em ", path, call. = FALSE)
  if (digest::digest(path, algo = "sha256", file = TRUE) != expected) {
    stop("SHA-256 distinto do artefato registrado para a DEC-045", call. = FALSE)
  }
  result <- readr::read_csv(path, show_col_types = FALSE)
  required <- c("node", "application", "precision", "validas", "tentativas",
                "razao_fp32", "razao_fp64", "tempo_cv", "erro_criterio", "erro_l2_rel")
  stopifnot(all(required %in% names(result)))
  result
}

validation_overview <- function(data) {
  data |>
    dplyr::group_by(node, application) |>
    dplyr::summarise(estrategias = dplyr::n_distinct(precision),
                     linhas_validas = sum(validas), tentativas = sum(tentativas),
                     maior_cv_pct = 100 * max(tempo_cv), .groups = "drop")
}

validation_time_plot <- function(data) {
  selected <- data |>
    dplyr::filter(
      (application == "fletcher" & precision %in% c("fp32", "fp64", "dw32", "tc16")) |
        (application == "hotspot3d" & precision %in% c("fp32", "fp64", "fp16d", "fp16dsr", "fp32t2"))
    )

  ggplot2::ggplot(selected, ggplot2::aes(x = razao_fp32, y = precision, colour = node)) +
    ggplot2::geom_vline(xintercept = 1, linetype = "dashed", colour = "grey55", linewidth = 0.3) +
    ggplot2::geom_point(position = ggplot2::position_dodge(width = 0.45), size = 2) +
    ggplot2::facet_wrap(~ application, scales = "free_y",
                        labeller = ggplot2::as_labeller(c(fletcher = "Fletcher", hotspot3d = "HotSpot3D"))) +
    ggplot2::scale_x_log10() +
    ggplot2::scale_colour_manual(values = c(grace2 = "#0072B2", tupi6 = "#D55E00")) +
    ggplot2::labs(x = "Razão das medianas do tempo de kernel frente ao FP32", y = NULL, colour = "Nó") +
    ggplot2::theme_bw(base_size = 11) +
    ggplot2::theme(legend.position = "bottom", panel.grid.minor = ggplot2::element_blank())
}
