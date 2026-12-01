#!/usr/bin/env Rscript

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2L) {
  stop("Usage: plot_ggplot2.R <figure_data.json> <output_dir>")
}
if (!requireNamespace("ggplot2", quietly = TRUE)) {
  stop("R package ggplot2 is required")
}
if (!requireNamespace("jsonlite", quietly = TRUE)) {
  stop("R package jsonlite is required")
}

library(ggplot2)

input_path <- args[[1L]]
output_dir <- args[[2L]]
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
payload <- jsonlite::fromJSON(input_path, simplifyVector = FALSE)
samples <- payload$samples
if (length(samples) == 0L) stop("No samples to plot")
palette <- unlist(payload$palette, use.names = TRUE)
sample_ids <- vapply(samples, function(item) item$sample_id, character(1L))
sample_levels <- rev(sample_ids)
base_family <- "Noto Sans CJK SC"

apply_figure_style <- function() {
  theme_classic(base_family = base_family, base_size = 10.5) +
    theme(
      plot.title = element_blank(),
      axis.title = element_text(size = 10.5, colour = "#26343F"),
      axis.text = element_text(size = 9, colour = "#34424D"),
      axis.line = element_line(colour = "#68747C", linewidth = 0.45),
      axis.ticks = element_line(colour = "#68747C", linewidth = 0.4),
      axis.ticks.length = grid::unit(3, "pt"),
      panel.grid.minor = element_blank(),
      panel.grid.major.y = element_blank(),
      panel.grid.major.x = element_line(colour = "#E2E5E6", linewidth = 0.3),
      panel.spacing = grid::unit(8, "pt"),
      strip.text = element_text(size = 9.5, face = "plain", colour = "#26343F", margin = margin(4, 3, 4, 3)),
      strip.background = element_rect(fill = "#F0F2F2", colour = "#C8CED2", linewidth = 0.4),
      legend.position = "top",
      legend.justification = "left",
      legend.title = element_blank(),
      legend.text = element_text(size = 9, colour = "#34424D"),
      legend.key = element_blank(),
      legend.margin = margin(0, 0, 3, 0),
      plot.margin = margin(6, 12, 5, 8)
    )
}

save_svg <- function(plot, filename, width, height) {
  path <- file.path(output_dir, filename)
  if (requireNamespace("svglite", quietly = TRUE)) {
    ggplot2::ggsave(path, plot = plot, device = svglite::svglite, width = width,
                    height = height, units = "in", bg = "white", limitsize = FALSE)
  } else {
    ggplot2::ggsave(path, plot = plot, device = grDevices::svg, width = width,
                    height = height, units = "in", bg = "white", limitsize = FALSE)
  }
}

percent_label <- function(value) sprintf("%d%%", round(value * 100))

# Raw/Clean bases: zero-based grouped bars preserve absolute magnitude.
bases_data <- do.call(rbind, lapply(samples, function(item) {
  data.frame(
    sample_id = item$sample_id,
    dataset = c("Raw", "Clean"),
    bases = c(item$raw_bases, item$clean_bases),
    stringsAsFactors = FALSE
  )
}))
bases_data$sample_id <- factor(bases_data$sample_id, levels = sample_levels)
bases_data$dataset <- factor(bases_data$dataset, levels = c("Raw", "Clean"))
paired_bases <- ggplot(bases_data, aes(x = sample_id, y = bases / 1e9, fill = dataset)) +
  geom_col(position = position_dodge2(width = 0.76, preserve = "single"), width = 0.68) +
  coord_flip() +
  scale_fill_manual(values = c(Raw = palette[["raw"]], Clean = palette[["clean"]])) +
  scale_y_continuous(limits = c(0, NA), expand = expansion(mult = c(0, 0.05))) +
  labs(title = "Raw 与 Clean 数据量", x = NULL, y = "碱基数（Gb）") +
  apply_figure_style()
save_svg(paired_bases, "paired_bases.svg", 11.6, max(4.2, 1.45 + 0.66 * length(samples)))

# Raw/Clean reads use the same colour binding as bases throughout the report.
reads_data <- do.call(rbind, lapply(samples, function(item) {
  data.frame(
    sample_id = item$sample_id,
    dataset = c("Raw", "Clean"),
    reads = c(item$raw_reads, item$clean_reads),
    stringsAsFactors = FALSE
  )
}))
reads_data$sample_id <- factor(reads_data$sample_id, levels = sample_levels)
reads_data$dataset <- factor(reads_data$dataset, levels = c("Raw", "Clean"))
paired_reads <- ggplot(reads_data, aes(x = sample_id, y = reads / 1e6, fill = dataset)) +
  geom_col(position = position_dodge2(width = 0.76, preserve = "single"), width = 0.68) +
  coord_flip() +
  scale_fill_manual(values = c(Raw = palette[["raw"]], Clean = palette[["clean"]])) +
  scale_y_continuous(limits = c(0, NA), expand = expansion(mult = c(0, 0.05))) +
  labs(title = "Raw 与 Clean Reads 数量", x = NULL, y = "Reads 数（M）") +
  apply_figure_style()
save_svg(paired_reads, "paired_reads.svg", 11.6, max(4.2, 1.45 + 0.66 * length(samples)))

# fastp filtering_result partitions Raw Reads into mutually exclusive outcomes.
# Adapter trimming is intentionally absent because it can overlap passed reads.
filter_keys <- c("passed_reads", "low_quality_reads", "too_many_n_reads", "too_short_reads", "too_long_reads")
filter_labels <- c("通过过滤（Clean）", "低质量", "N 过多", "过短", "过长")
filter_colours <- c(palette[["passed"]], palette[["low_quality"]], palette[["too_many_n"]],
                    palette[["too_short"]], palette[["too_long"]])
filter_rows <- lapply(samples, function(item) {
  all_values <- vapply(
    filter_keys,
    function(key) as.numeric(item$filtering[[key]]), numeric(1L)
  )
  total <- max(1, sum(all_values))
  data.frame(
    sample_id = item$sample_id,
    outcome = filter_labels,
    rate = all_values / total,
    clean_rate = all_values[["passed_reads"]] / total,
    stringsAsFactors = FALSE
  )
})
filter_data <- do.call(rbind, filter_rows)
filter_data$sample_id <- factor(filter_data$sample_id, levels = sample_levels)
filter_data$outcome <- factor(filter_data$outcome, levels = filter_labels)
filter_totals <- unique(filter_data[c("sample_id", "clean_rate")])
filtering <- ggplot(filter_data, aes(x = sample_id, y = rate, fill = outcome)) +
  geom_col(width = 0.68) +
  geom_text(
    data = filter_totals,
    aes(x = sample_id, y = 0.5, label = sprintf("Clean %.2f%%", clean_rate * 100)),
    inherit.aes = FALSE, hjust = 0.5, size = 3.1, family = base_family, colour = "white"
  ) +
  coord_flip() +
  scale_fill_manual(values = setNames(filter_colours, filter_labels), drop = FALSE) +
  scale_y_continuous(limits = c(0, 1), labels = percent_label, expand = expansion(mult = c(0, 0))) +
  labs(title = "Raw Reads 的互斥过滤结果", x = NULL, y = "占 Raw Reads 比例") +
  apply_figure_style() +
  guides(fill = guide_legend(nrow = 2, byrow = TRUE))
save_svg(filtering, "filtering.svg", 11.6, max(3.7, 1.3 + 0.56 * length(samples)))

# A second zero-based chart magnifies only the failed mutually exclusive
# outcomes; it complements, rather than replaces, the truthful 100% partition.
rejection_data <- subset(filter_data, outcome != "通过过滤（Clean）" & rate > 0)
rejection_data$outcome <- droplevels(rejection_data$outcome)
rejection_rates <- ggplot(rejection_data, aes(x = sample_id, y = rate, fill = outcome)) +
  geom_col(position = position_dodge2(width = 0.8, preserve = "single"), width = 0.68) +
  coord_flip() +
  scale_fill_manual(values = setNames(filter_colours, filter_labels), drop = TRUE) +
  scale_y_continuous(limits = c(0, NA), labels = function(value) sprintf("%.2f%%", value * 100),
                     expand = expansion(mult = c(0, 0.06))) +
  labs(title = "未通过过滤 Reads 的比例（放大显示）", x = NULL, y = "占 Raw Reads 比例") +
  apply_figure_style()
save_svg(rejection_rates, "rejection_rates.svg", 11.6, max(3.6, 1.25 + 0.58 * length(samples)))

# These rates describe independent fastp operations/estimates and must not be
# interpreted as a partition or summed to 100%.
processing_data <- do.call(rbind, lapply(samples, function(item) {
  data.frame(
    sample_id = item$sample_id,
    metric = c("接头修剪 Reads", "重叠区校正 Reads", "序列重复率"),
    rate = c(item$adapter$trimmed_read_rate, item$correction$corrected_read_rate,
             item$duplication_rate),
    stringsAsFactors = FALSE
  )
}))
processing_data$sample_id <- factor(processing_data$sample_id, levels = sample_levels)
processing_data$metric <- factor(processing_data$metric,
  levels = c("接头修剪 Reads", "重叠区校正 Reads", "序列重复率"))
processing_rates <- ggplot(processing_data, aes(x = sample_id, y = rate, fill = metric)) +
  geom_col(position = position_dodge2(width = 0.8, preserve = "single"), width = 0.68) +
  coord_flip() +
  scale_fill_manual(values = c("接头修剪 Reads" = palette[["adapter"]],
                               "重叠区校正 Reads" = palette[["correction"]],
                               "序列重复率" = palette[["duplication"]])) +
  scale_y_continuous(limits = c(0, NA), labels = function(value) sprintf("%.0f%%", value * 100),
                     expand = expansion(mult = c(0, 0.05))) +
  labs(title = "接头修剪、重叠区校正与序列重复率", x = NULL, y = "占 Raw Reads 比例") +
  apply_figure_style()
save_svg(processing_rates, "processing_rates.svg", 5.7, max(4.3, 1.5 + 0.68 * length(samples)))

quality_data <- do.call(rbind, lapply(samples, function(item) {
  data.frame(
    sample_id = item$sample_id,
    phase = rep(c("Raw", "Clean"), 2),
    metric = rep(c("Q20", "Q30"), each = 2),
    rate = c(item$raw_q20, item$clean_q20, item$raw_q30, item$clean_q30),
    stringsAsFactors = FALSE
  )
}))
quality_data$sample_id <- factor(quality_data$sample_id, levels = sample_levels)
quality_data$phase <- factor(quality_data$phase, levels = c("Raw", "Clean"))
quality_rates <- ggplot(quality_data, aes(x = sample_id, y = rate, fill = phase)) +
  geom_col(position = position_dodge2(width = 0.78, preserve = "single"), width = 0.68) +
  coord_flip() + facet_wrap(~metric, nrow = 1) +
  scale_fill_manual(values = c(Raw = palette[["raw"]], Clean = palette[["clean"]])) +
  scale_y_continuous(limits = c(0, 1), labels = percent_label, expand = expansion(mult = c(0, 0.01))) +
  labs(title = "Raw 与 Clean 数据的 Q20 / Q30 碱基比例", x = NULL, y = "合格碱基比例") +
  apply_figure_style()
save_svg(quality_rates, "quality_rates.svg", 11.6, max(4.4, 1.5 + 0.68 * length(samples)))

gc_data <- do.call(rbind, lapply(samples, function(item) {
  data.frame(sample_id = item$sample_id, phase = c("Raw", "Clean"),
             rate = c(item$raw_gc, item$clean_gc), stringsAsFactors = FALSE)
}))
gc_data$sample_id <- factor(gc_data$sample_id, levels = sample_levels)
gc_data$phase <- factor(gc_data$phase, levels = c("Raw", "Clean"))
gc <- ggplot(gc_data, aes(x = sample_id, y = rate, fill = phase)) +
  geom_col(position = position_dodge2(width = 0.78, preserve = "single"), width = 0.68) +
  coord_flip() +
  scale_fill_manual(values = c(Raw = palette[["raw"]], Clean = palette[["clean"]])) +
  scale_y_continuous(limits = c(0, 1), labels = percent_label, expand = expansion(mult = c(0, 0.01))) +
  labs(title = "Raw 与 Clean 数据的 GC 含量", x = NULL, y = "GC 碱基比例") +
  apply_figure_style() + theme(legend.position = "none")
save_svg(gc, "gc.svg", 5.7, max(4.3, 1.5 + 0.68 * length(samples)))

per_base_page <- function(page_samples, read_key, kind, filename, display_read) {
  if (kind == "quality") {
    data <- do.call(rbind, lapply(page_samples, function(item) {
      values <- as.numeric(unlist(item$reads[[read_key]]$clean$quality))
      data.frame(sample_id = item$sample_id, cycle = seq_along(values), value = values,
                 stringsAsFactors = FALSE)
    }))
    data$sample_id <- factor(data$sample_id, levels = vapply(page_samples, function(x) x$sample_id, character(1L)))
    plot <- ggplot(data, aes(x = cycle, y = value)) +
      geom_hline(yintercept = c(20, 30), colour = "#AAB6C0", linewidth = 0.45, linetype = "dashed") +
      geom_line(colour = palette[["raw"]], linewidth = 0.72, lineend = "round") +
      facet_wrap(~sample_id, ncol = 2) +
      scale_x_continuous(expand = expansion(mult = c(0.01, 0.02))) +
      scale_y_continuous(limits = c(0, 45), breaks = c(0, 10, 20, 30, 40),
                         expand = expansion(mult = c(0, 0.02))) +
      labs(title = paste0(display_read, " 逐碱基平均质量"), x = "测序周期", y = "平均质量值（Phred）") +
      apply_figure_style() + theme(legend.position = "none")
  } else {
    bases <- c("A", "T", "C", "G", "N")
    data <- do.call(rbind, lapply(page_samples, function(item) {
      do.call(rbind, lapply(bases, function(base) {
        values <- as.numeric(unlist(item$reads[[read_key]]$clean$base_content[[base]]))
        data.frame(sample_id = item$sample_id, cycle = seq_along(values), base = base,
                   value = values, stringsAsFactors = FALSE)
      }))
    }))
    data$sample_id <- factor(data$sample_id, levels = vapply(page_samples, function(x) x$sample_id, character(1L)))
    data$base <- factor(data$base, levels = bases)
    plot <- ggplot(data, aes(x = cycle, y = value, colour = base, linetype = base)) +
      geom_line(linewidth = 0.68, lineend = "round") +
      facet_wrap(~sample_id, ncol = 2) +
      scale_colour_manual(values = palette[bases], drop = FALSE) +
      scale_linetype_manual(values = c(A = "solid", T = "22", C = "42", G = "13", N = "longdash"), drop = FALSE) +
      scale_x_continuous(expand = expansion(mult = c(0.01, 0.02))) +
      scale_y_continuous(limits = c(0, 1), breaks = seq(0, 1, 0.2), labels = percent_label,
                         expand = expansion(mult = c(0, 0.02))) +
      labs(title = paste0(display_read, " 逐碱基碱基组成"), x = "测序周期", y = "碱基占比") +
      apply_figure_style()
  }
  rows <- ceiling(length(page_samples) / 2)
  save_svg(plot, filename, 11.6, 1.55 + 2.65 * rows)
}

pages <- list()
for (read_spec in list(c("read1", "R1"), c("read2", "R2"))) {
  for (kind in c("quality", "content")) {
    key <- paste0(kind, "_", tolower(read_spec[[2L]]))
    files <- character(0L)
    page_count <- ceiling(length(samples) / 6L)
    for (page_index in seq_len(page_count)) {
      start <- (page_index - 1L) * 6L + 1L
      end <- min(page_index * 6L, length(samples))
      filename <- sprintf("%s_%02d.svg", key, page_index)
      per_base_page(samples[start:end], read_spec[[1L]], kind, filename, read_spec[[2L]])
      files <- c(files, filename)
    }
    pages[[key]] <- files
  }
}

titles <- list(
  paired_bases = "Raw 与 Clean 数据量",
  paired_reads = "Raw 与 Clean Reads 数量",
  filtering = "Raw Reads 的互斥过滤结果",
  rejection_rates = "未通过过滤 Reads 的比例（放大显示）",
  processing_rates = "接头修剪、重叠区校正与序列重复率",
  quality_rates = "Raw 与 Clean 数据的 Q20 / Q30 碱基比例",
  gc = "Raw 与 Clean 数据的 GC 含量",
  quality_r1 = "R1 逐碱基平均质量",
  quality_r2 = "R2 逐碱基平均质量",
  content_r1 = "R1 逐碱基碱基组成",
  content_r2 = "R2 逐碱基碱基组成"
)
manifest <- list(
  engine = "ggplot2",
  ggplot2_version = as.character(utils::packageVersion("ggplot2")),
  pages = pages,
  titles = titles
)
jsonlite::write_json(manifest, file.path(output_dir, "manifest.json"), auto_unbox = TRUE, pretty = TRUE)
