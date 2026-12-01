#!/usr/bin/env Rscript
# =============================================================================
# CytoTRACE 2 分化潜能预测分析
# 基于官方 plotData() 绘图函数，绘图样式与官方一致
# 参考: https://github.com/digitalcytometry/cytotrace2
# =============================================================================

suppressPackageStartupMessages({
  library(optparse)
  library(Seurat)
  library(CytoTRACE2)
  library(ggplot2)
  set.seed(1234)
})

`%||%` <- function(x, y) {
  if (is.null(x)) y else x
}

# =============================================================================
# 命令行参数
# =============================================================================
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])))
source(file.path(script_dir, "../../../common/scripts/analysis_utils.R"))

option_list <- list(
  make_option(c("-i", "--input"), type = "character", default = NULL, help = "输入Seurat RDS文件 [必需]"),
  make_option(c("-o", "--outdir"), type = "character", default = "./cytotrace2_results", help = "输出目录"),
  make_option(c("--celltype_col"), type = "character", default = NULL, help = "细胞类型/表型列名(用于分组可视化)"),
  make_option(c("--species"), type = "character", default = "auto", help = "物种: auto、human 或 mouse"),
  make_option(c("--slot_type"), type = "character", default = "counts", help = "表达矩阵slot: counts 或 data"),
  make_option(c("--batch_size"), type = "integer", default = 10000, help = "批量处理大小(大数据集用)"),
  make_option(c("--ncores"), type = "integer", default = 4, help = "并行核心数"),
  make_option(c("--width"), type = "double", default = 8, help = "图片宽度(英寸)"),
  make_option(c("--height"), type = "double", default = 6, help = "图片高度(英寸)"),
  make_option(c("--dpi"), type = "integer", default = 300, help = "图片分辨率")
)

opt_parser <- OptionParser(option_list = option_list, usage = "%prog -i <input.rds> -o <output_dir>")
opt <- parse_args(opt_parser)

if (is.null(opt$input)) { print_help(opt_parser); stop("错误: 必须指定 --input", call. = FALSE) }
if (!file.exists(opt$input)) stop(paste("错误: 文件不存在:", opt$input), call. = FALSE)
if (!dir.exists(opt$outdir)) dir.create(opt$outdir, recursive = TRUE)

cat("=== CytoTRACE 2 分化潜能分析 ===\n")
cat("输入:", opt$input, "\n")
cat("输出目录:", opt$outdir, "\n")

infer_species <- function(genes) {
  genes <- as.character(genes)
  genes <- genes[!is.na(genes) & nzchar(genes)]
  if (length(genes) == 0) return("human")

  sample_genes <- head(genes, 5000)
  mouse_pattern <- grepl("^Gm[0-9]+$|Rik$|^[A-Z][a-z0-9]+[a-z0-9]$", sample_genes)
  human_pattern <- grepl("^[A-Z0-9.-]+$", sample_genes)
  mouse_score <- mean(mouse_pattern)
  human_score <- mean(human_pattern)

  if (mouse_score > 0.2 && mouse_score > human_score) {
    return("mouse")
  }
  "human"
}

normalize_species <- function(requested_species, genes) {
  requested_species <- tolower(trimws(requested_species %||% "auto"))
  inferred_species <- if (requested_species == "auto") infer_species(genes) else requested_species

  if (!requested_species %in% c("auto", "human", "mouse")) {
    stop("错误: --species 只能是 auto、human 或 mouse", call. = FALSE)
  }

  if (requested_species == "auto") {
    cat("物种: auto ->", inferred_species, "\n")
    return(inferred_species)
  }

  cat("物种:", requested_species, "\n")
  requested_species
}

# =============================================================================
# 1. 读取数据
# =============================================================================
cat("\n[1/4] 读取数据...\n")
check_number(opt$ncores, "ncores", 1, 8, TRUE)
check_number(opt$batch_size, "batch_size", 100, 100000, TRUE)
if (opt$slot_type != "counts") stop("只支持原始 RNA counts；Seurat data 通常已取log，不能直接用于 CytoTRACE2")
seu <- readRDS(opt$input)

# 判断输入格式: Seurat 对象 or list(expression_data, annotation)
is_seurat_input <- inherits(seu, "Seurat")
annotation <- NULL

if (is_seurat_input) {
  seu <- prepare_rna(seu)
  cat("输入类型: Seurat 对象\n")
  cat("数据:", ncol(seu), "cells x", nrow(seu), "genes\n")

  # 提取 annotation（如果指定了 celltype_col）
  if (!is.null(opt$celltype_col)) {
    if (!opt$celltype_col %in% colnames(seu@meta.data)) {
      avail <- paste(colnames(seu@meta.data), collapse = ", ")
      stop(paste("错误: metadata中不存在列:", opt$celltype_col, "\n可用列:", avail), call. = FALSE)
    }
    annotation <- data.frame(
      phenotype = seu@meta.data[[opt$celltype_col]],
      row.names = colnames(seu)
    )
    cat("细胞类型:", paste(unique(annotation$phenotype), collapse = ", "), "\n")
  }
} else if (is.list(seu) && !is.null(seu$expression_data)) {
  # 官方 Pancreas 格式: list(expression_data, annotation)
  cat("输入类型: List (官方格式)\n")
  if ("expression_data" %in% names(seu)) {
    expression_data <- seu$expression_data
    cat("数据:", nrow(expression_data), "genes x", ncol(expression_data), "cells\n")
  }
  if ("annotation" %in% names(seu)) {
    annotation <- seu$annotation
    cat("注释:", nrow(annotation), "cells\n")
  }
} else {
  stop("输入必须为 Seurat 或含 expression_data 的 list")
}
if (!is_seurat_input) validate_counts(expression_data)
if (!is.null(annotation)) {
  cells <- if (is_seurat_input) colnames(seu) else colnames(expression_data)
  if (is.null(rownames(annotation)) || !all(cells %in% rownames(annotation))) stop("annotation 缺少表达矩阵中的细胞")
  annotation <- annotation[cells, , drop = FALSE]
}

genes_for_species <- if (is_seurat_input) {
  rownames(seu)
} else {
  rownames(expression_data)
}
if (any(grepl("^ENS(MUS)?G[0-9]", genes_for_species))) stop("CytoTRACE2 需要基因符号，请先将 Ensembl ID 映射为所选物种的 gene symbol")
opt$species <- normalize_species(opt$species, genes_for_species)

# =============================================================================
# 2. 运行 CytoTRACE 2
# =============================================================================
cat("\n[2/4] 运行 CytoTRACE 2 预测...\n")

if (is_seurat_input) {
  # Seurat 对象输入
  cytotrace2_result <- cytotrace2(seu,
    is_seurat = TRUE,
    slot_type = opt$slot_type,
    species = opt$species,
    batch_size = opt$batch_size,
    ncores = opt$ncores
  )
} else {
  # 矩阵输入 (官方 Pancreas 格式)
  cytotrace2_result <- cytotrace2(expression_data,
    species = opt$species,
    batch_size = opt$batch_size,
    ncores = opt$ncores
  )
}

cat("CytoTRACE 2 预测完成!\n")

# =============================================================================
# 3. 保存结果表
# =============================================================================
cat("\n[3/4] 保存结果...\n")

if (inherits(cytotrace2_result, "Seurat")) {
  # Seurat 返回值 -> 提取 metadata
  ct2_cols <- grep("CytoTRACE2|preKNN", colnames(cytotrace2_result@meta.data), value = TRUE)
  scores <- cytotrace2_result@meta.data[, ct2_cols, drop = FALSE]
} else {
  scores <- cytotrace2_result
}

write.csv(data.frame(cell_id = rownames(scores), scores, check.names = FALSE), file.path(opt$outdir, "cytotrace2_scores.csv"), row.names = FALSE)
saveRDS(cytotrace2_result, file.path(opt$outdir, "cytotrace2_result.rds"))
writeLines("CytoTRACE2 分数为转录组分化潜能预测。当前版本的 plotData 会重新计算 UMAP，并非输入对象原有的 UMAP。", file.path(opt$outdir, "interpretation.txt"))
cat("评分表:", file.path(opt$outdir, "cytotrace2_scores.csv"), "\n")

# 打印概览
if ("CytoTRACE2_Potency" %in% colnames(scores)) {
  cat("\n潜能分类分布:\n")
  print(table(scores$CytoTRACE2_Potency))
}

# =============================================================================
# 4. 使用官方 plotData() 绘图
# =============================================================================
cat("\n[4/4] 使用官方 plotData() 生成可视化...\n")

tryCatch({
  if (is_seurat_input && inherits(cytotrace2_result, "Seurat")) {
    # Seurat 模式: plotData 需要 expression_data 参数
    expression_data_for_plot <- GetAssayData(cytotrace2_result, assay = "RNA", layer = "counts")
    result_for_plot <- cytotrace2_result@meta.data[, grep("CytoTRACE2|preKNN", colnames(cytotrace2_result@meta.data), value = TRUE)]

    plots <- plotData(
      cytotrace2_result = result_for_plot,
      annotation = annotation,
      expression_data = expression_data_for_plot,
      is_seurat = FALSE
    )
  } else {
    plots <- plotData(
      cytotrace2_result = cytotrace2_result,
      annotation = annotation,
      expression_data = expression_data
    )
  }

  # 保存所有官方绘图
  plot_names <- names(plots)
  for (pname in plot_names) {
    fname <- paste0(pname, ".png")
    ggsave(file.path(opt$outdir, fname), plots[[pname]],
      width = opt$width, height = opt$height, dpi = opt$dpi,
      bg = "white"
    )
    cat("图片:", fname, "\n")
  }
}, error = function(e) {
  cat("官方绘图出错:", conditionMessage(e), "\n")
  cat("  尝试使用备用绘图方式...\n")

  # 备用:手动绘制
  tryCatch({
    if ("CytoTRACE2_Score" %in% colnames(scores)) {
      df <- scores
      if (!is.null(annotation)) df$phenotype <- annotation$phenotype[match(rownames(df), rownames(annotation))]

      # 箱线图
      if (!is.null(annotation) && "phenotype" %in% colnames(df)) {
        ct_order <- aggregate(CytoTRACE2_Score ~ phenotype, df, median)
        ct_order <- ct_order[order(-ct_order$CytoTRACE2_Score), ]
        df$phenotype <- factor(df$phenotype, levels = ct_order$phenotype)

        p <- ggplot(df, aes(x = phenotype, y = CytoTRACE2_Score, fill = phenotype)) +
          geom_boxplot(outlier.size = 0.3) +
          labs(title = "CytoTRACE 2 Score by Phenotype", x = "", y = "Potency Score") +
          theme_classic(base_size = 12) +
          theme(axis.text.x = element_text(angle = 45, hjust = 1), legend.position = "none")
        ggsave(file.path(opt$outdir, "CytoTRACE2_Boxplot_byPheno.png"), p,
          width = opt$width, height = opt$height, dpi = opt$dpi, bg = "white")
        cat("备用箱线图: CytoTRACE2_Boxplot_byPheno.png\n")
      }
    }
  }, error = function(e2) cat("备用绘图也失败:", conditionMessage(e2), "\n"))
})

# =============================================================================
# 完成
# =============================================================================
cat("\n=== 分析完成 ===\n")
cat("输出文件:\n")
for (f in list.files(opt$outdir, full.names = FALSE)) {
  fsize <- file.size(file.path(opt$outdir, f))
  cat(sprintf("  %-40s %s\n", f, ifelse(fsize > 1e6,
    paste0(round(fsize / 1e6, 1), " MB"),
    paste0(round(fsize / 1024, 1), " KB")
  )))
}

write_run_info(opt)
