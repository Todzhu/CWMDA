suppressPackageStartupMessages({
  library(optparse)
  library(tidyverse)
  library(Seurat)
  library(schard)
  library(monocle)
  library(ggpubr)
  library(ggsci)
  library(patchwork)
  set.seed(1234)
})

# =============================================================================
# 命令行参数
# =============================================================================
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])))
source(file.path(script_dir, "../../../common/scripts/analysis_utils.R"))

option_list <- list(
  # 输入输出
  make_option(c("-i", "--input"), type = "character", default = NULL, help = "输入RDS文件 [必需]"),
  make_option(c("-o", "--outdir"), type = "character", default = "./monocle2_results", help = "输出目录"),
  # 数据处理
  make_option(c("-g", "--groupby"), type = "character", default = "celltype", help = "分组列名"),
  make_option(c("-s", "--sample_col"), type = "character", default = "sample", help = "样本列名(用于分层下采样)"),
  make_option(c("-p", "--subsample_prop"), type = "double", default = 1, help = "下采样比例(0-1)"),
  # Monocle参数
  make_option(c("--ncores"), type = "integer", default = 4, help = "差异分析核心数(1-8)"),
  make_option(c("--min_expr"), type = "double", default = 0.1, help = "基因最小表达阈值"),
  make_option(c("--min_cells"), type = "integer", default = 10, help = "基因最少表达细胞数"),
  make_option(c("--qval_cutoff"), type = "double", default = 0.01, help = "差异基因qval阈值"),
  make_option(c("--num_dim"), type = "integer", default = 20, help = "兼容旧任务参数；DDRTree固定为二维，此参数不参与计算"),
  make_option(c("--root_state"), type = "integer", default = NULL, help = "起始状态(可选)"),
  # Heatmap参数
  make_option(c("--top_genes"), type = "integer", default = 50, help = "热图top基因数"),
  make_option(c("--num_clusters"), type = "integer", default = 4, help = "热图聚类数"),
  # BEAM分析
  make_option(c("--run_beam"), type = "character", default = "false", help = "运行BEAM分析"),
  make_option(c("--branch_point"), type = "integer", default = 1, help = "BEAM分支点ID"),
  make_option(c("--beam_cores"), type = "integer", default = 4, help = "BEAM并行核心数"),
  make_option(c("--beam_top_genes"), type = "integer", default = 100, help = "BEAM热图基因数")
)

opt_parser <- OptionParser(option_list = option_list, usage = "%prog -i <input.rds> -o <output_dir> [options]")
opt <- parse_args(opt_parser)

# 将字符串类型的 run_beam 转换为逻辑值
opt$run_beam <- tolower(as.character(opt$run_beam)) %in% c("true", "1", "yes")

# 参数检查
if (is.null(opt$input)) {
  print_help(opt_parser)
  stop("错误: 必须指定 --input", call. = FALSE)
}
if (!file.exists(opt$input)) stop(paste("错误: 文件不存在:", opt$input), call. = FALSE)
if (opt$subsample_prop <= 0 || opt$subsample_prop > 1) {
  stop("错误: --subsample_prop 必须在 (0, 1] 范围内", call. = FALSE)
}

check_number(opt$ncores, "ncores", 1, 8, TRUE)
check_number(opt$beam_cores, "beam_cores", 1, 8, TRUE)
check_number(opt$min_cells, "min_cells", 1, 10000, TRUE)
check_number(opt$top_genes, "top_genes", 2, 500, TRUE)
check_number(opt$beam_top_genes, "beam_top_genes", 2, 500, TRUE)
check_number(opt$num_clusters, "num_clusters", 2, 20, TRUE)
check_number(opt$qval_cutoff, "qval_cutoff", 1e-10, 1)
if (!dir.exists(opt$outdir)) dir.create(opt$outdir, recursive = TRUE)

cat("=== Monocle2 拟时序分析 ===\n")
cat("输入:", opt$input, "| 输出:", opt$outdir, "| 分组:", opt$groupby, "\n")

# =============================================================================
# Step 1: 数据加载
# =============================================================================
cat("\n[Step 1] 加载数据...\n")
seurat_obj <- readRDS(opt$input)
if (!inherits(seurat_obj, "Seurat")) {
  stop("错误: 输入文件必须是 Seurat RDS 对象", call. = FALSE)
}
cat("细胞数:", ncol(seurat_obj), "\n")

metadata_cols <- colnames(seurat_obj@meta.data)
if (!opt$groupby %in% metadata_cols) {
  stop(paste("错误: metadata 中不存在分组列:", opt$groupby, "\n可用列:", paste(metadata_cols, collapse = ", ")), call. = FALSE)
}
if (opt$subsample_prop < 1.0 && !opt$sample_col %in% metadata_cols) {
  stop(paste("错误: metadata 中不存在样本列:", opt$sample_col, "\n可用列:", paste(metadata_cols, collapse = ", ")), call. = FALSE)
}

# 分层下采样
if (opt$subsample_prop < 1.0) {
  cat("[Step 1.1] 下采样, 比例:", opt$subsample_prop, "\n")
  subset_idx <- seurat_obj[[]] %>%
    rownames_to_column("cell_id") %>%
    group_by(!!sym(opt$groupby), !!sym(opt$sample_col)) %>%
    slice_sample(prop = opt$subsample_prop) %>%
    pull(cell_id)
  seurat_obj <- seurat_obj[, subset_idx]
  cat("下采样后:", ncol(seurat_obj), "\n")
}

cat("\n细胞分布:\n")
print(table(seurat_obj[[opt$groupby]]))

# =============================================================================
# Step 2: 构建CellDataSet
# =============================================================================
cat("\n[Step 2] 构建CellDataSet...\n")
seurat_obj <- prepare_rna(seurat_obj)
labels <- validate_labels(seurat_obj@meta.data[[opt$groupby]], opt$groupby)
if (length(unique(labels)) < 2) stop("排序基因检验需要至少两个分组")
expr_matrix <- as(GetAssayData(seurat_obj, assay = "RNA", layer = "counts"), "sparseMatrix")
pd_data <- seurat_obj@meta.data
pd_data$.ordering_group <- factor(labels)
pd <- new("AnnotatedDataFrame", data = pd_data)
fd <- new("AnnotatedDataFrame", data = data.frame(gene_short_name = rownames(expr_matrix), row.names = rownames(expr_matrix)))
cds <- newCellDataSet(expr_matrix, phenoData = pd, featureData = fd, lowerDetectionLimit = 0.5, expressionFamily = negbinomial.size())

# =============================================================================
# Step 3: 预处理
# =============================================================================
cat("[Step 3] estimateSizeFactors & estimateDispersions...\n")
cds <- estimateSizeFactors(cds)
cds <- estimateDispersions(cds)

cat("[Step 4] 过滤基因...\n")
cds <- detectGenes(cds, min_expr = opt$min_expr)
expressed_genes <- row.names(subset(fData(cds), num_cells_expressed >= opt$min_cells))
cat("表达基因数:", length(expressed_genes), "\n")

# =============================================================================
# Step 4: 选择排序基因
# =============================================================================
cat("\n[Step 5] 差异分析 (~", opt$groupby, ")...\n")
diff_test_res <- differentialGeneTest(cds[expressed_genes, ], fullModelFormulaStr = "~.ordering_group", cores = opt$ncores)
ordering_genes <- row.names(subset(diff_test_res, qval < opt$qval_cutoff))
cat("排序基因数:", length(ordering_genes), "\n")
if (length(ordering_genes) < 10) {
  warning("排序基因过少，自动使用 qval 最小的前 50 个表达基因作为排序基因")
  ordering_genes <- diff_test_res %>%
    arrange(qval) %>%
    head(min(50, nrow(.))) %>%
    rownames()
}

if (length(ordering_genes) < 3) stop("有效排序基因不足3个，不能拟合轨迹")
cds <- setOrderingFilter(cds, ordering_genes)
ggsave(file.path(opt$outdir, "ordering_genes.png"), plot_ordering_genes(cds), width = 8, height = 6)

# =============================================================================
# Step 5: 降维与排序
# =============================================================================
cat("\n[Step 6] DDRTree二维轨迹；旧 num_dim 参数不参与计算\n")
cds <- reduceDimension(cds, max_components = 2, method = "DDRTree")
cds <- orderCells(cds)
if (!is.null(opt$root_state)) {
  if (!opt$root_state %in% unique(pData(cds)$State)) stop("root_state 不在当前轨迹状态中")
  cat("root_state:", opt$root_state, "\n")
  cds <- orderCells(cds, root_state = opt$root_state)
}

# =============================================================================
# Step 6: 可视化 - 轨迹图
# =============================================================================
cat("\n[Step 7] 轨迹可视化...\n")
p_state <- plot_cell_trajectory(cds, color_by = "State") + scale_color_npg() + ggtitle("State")
p_pseudo <- plot_cell_trajectory(cds, color_by = "Pseudotime") + ggtitle("Pseudotime")
p_group <- plot_cell_trajectory(cds, color_by = opt$groupby) + scale_color_npg() + ggtitle(opt$groupby)
ggsave(file.path(opt$outdir, "trajectory_combined.png"), (p_state + p_pseudo) / p_group, width = 10, height = 10)

p_facet <- plot_cell_trajectory(cds, color_by = opt$groupby) + facet_wrap(vars(!!sym(opt$groupby)), nrow = 2) + scale_color_npg()
ggsave(file.path(opt$outdir, "trajectory_facet.png"), p_facet, width = 12, height = 8)

# =============================================================================
# Step 7: 可视化 - 密度图
# =============================================================================
cat("[Step 8] Pseudotime密度图...\n")
df_pdata <- pData(cds)
p_density <- ggplot(df_pdata, aes(x = Pseudotime, color = !!sym(opt$groupby), fill = !!sym(opt$groupby))) +
  geom_density(bw = 0.5, linewidth = 1, alpha = 0.5) +
  theme_classic2() +
  scale_fill_npg() +
  scale_color_npg()
ggsave(file.path(opt$outdir, "pseudotime_density.png"), p_density, width = 10, height = 6)

# =============================================================================
# Step 8: 可视化 - 基因表达
# =============================================================================
cat("[Step 9] 基因表达沿Pseudotime...\n")
# 使用排序基因中的top5，确保基因在CDS中存在
genes_to_plot <- intersect(head(ordering_genes, 5), rownames(cds))
tryCatch(
  {
    if (length(genes_to_plot) > 0) {
      p_genes <- plot_genes_in_pseudotime(cds[genes_to_plot, ], color_by = opt$groupby) + scale_color_npg()
      ggsave(file.path(opt$outdir, "genes_in_pseudotime.png"), p_genes, width = 10, height = 8)
    } else {
      warning("没有可用于绘制 Pseudotime 表达曲线的排序基因")
    }
  },
  error = function(e) warning(paste("plot_genes_in_pseudotime 失败:", e$message))
)

# =============================================================================
# Step 9: Pseudotime热图
# =============================================================================
cat("[Step 10] Pseudotime热图...\n")
pseudotime_diff <- differentialGeneTest(cds[expressed_genes, ], fullModelFormulaStr = "~sm.ns(Pseudotime)", cores = opt$ncores)
top_genes <- pseudotime_diff %>%
  slice_min(order_by = qval, n = opt$top_genes) %>%
  pull(gene_short_name) %>%
  as.character()
top_genes <- intersect(top_genes, rownames(cds))
if (length(top_genes) < 2) {
  warning("Pseudotime 热图基因过少，跳过热图和基因聚类输出")
} else {
heatmap_clusters <- min(opt$num_clusters, length(top_genes))
p_heatmap <- plot_pseudotime_heatmap(cds[top_genes, ], num_clusters = heatmap_clusters, show_rownames = TRUE, return_heatmap = TRUE)
ggsave(file.path(opt$outdir, "pseudotime_heatmap.png"), p_heatmap, width = 8, height = 10)

# 基因聚类
clusters <- cutree(p_heatmap$tree_row, k = heatmap_clusters)
write.table(data.frame(gene = names(clusters), cluster = clusters), file.path(opt$outdir, "gene_clusters.tsv"), sep = "\t", row.names = FALSE, quote = FALSE)
}

# =============================================================================
# Step 10: BEAM分析 (可选)
# =============================================================================
if (opt$run_beam) {
  cat("\n[Step 11] BEAM分析...\n")
  num_bp <- length(cds@auxOrderingData[["DDRTree"]]$branch_points)

  if (num_bp < 1) {
    warning("无分支点，跳过BEAM")
  } else {
    cat("分支点数:", num_bp, "| 使用:", opt$branch_point, "\n")
    if (opt$branch_point < 1 || opt$branch_point > num_bp) stop(sprintf("branch_point 应为 1..%s，不能自动替换用户选择", num_bp))

    beam_res <- BEAM(cds[expressed_genes, ], branch_point = opt$branch_point, progenitor_method = "duplicate", cores = opt$beam_cores)
    beam_res <- beam_res[order(beam_res$qval), ]
    beam_sig <- subset(beam_res, qval < opt$qval_cutoff)
    cat("BEAM显著基因:", nrow(beam_sig), "\n")
    write.table(data.frame(gene_id = rownames(beam_res), beam_res, check.names = FALSE), file.path(opt$outdir, "beam_results.tsv"), sep = "\t", row.names = FALSE, quote = TRUE)

    if (nrow(beam_sig) >= 10) {
      beam_genes <- head(row.names(beam_sig), opt$beam_top_genes)
      p_beam <- plot_genes_branched_heatmap(cds[beam_genes, ],
        branch_point = opt$branch_point, num_clusters = min(opt$num_clusters, length(beam_genes)),
        cores = opt$beam_cores, use_gene_short_name = TRUE, show_rownames = TRUE, return_heatmap = TRUE
      )
      ggsave(file.path(opt$outdir, "beam_heatmap.png"), p_beam$ph_res, width = 10, height = 12)

      beam_clusters <- cutree(p_beam$ph_res$tree_row, k = min(opt$num_clusters, length(beam_genes)))
      write.table(data.frame(gene = names(beam_clusters), cluster = beam_clusters), file.path(opt$outdir, "beam_gene_clusters.tsv"), sep = "\t", row.names = FALSE, quote = FALSE)

      p_branch <- plot_genes_branched_pseudotime(cds[head(beam_genes, 6), ], branch_point = opt$branch_point, color_by = opt$groupby, ncol = 2) + scale_color_npg()
      ggsave(file.path(opt$outdir, "beam_genes_pseudotime.png"), p_branch, width = 10, height = 12)
    } else {
      warning("BEAM显著基因过少")
    }
  }
} else {
  cat("\n[Step 11] 跳过BEAM (--run_beam 开启)\n")
}

# =============================================================================
# Step 11: 保存结果
# =============================================================================
cat("\n[Step 12] 保存结果...\n")
saveRDS(cds, file.path(opt$outdir, "monocle_cds.rds"))
write.table(data.frame(gene_id = rownames(diff_test_res), diff_test_res, check.names = FALSE), file.path(opt$outdir, "differential_genes.tsv"), sep = "\t", row.names = FALSE, quote = TRUE)
write.table(data.frame(gene_id = rownames(pseudotime_diff), pseudotime_diff, check.names = FALSE), file.path(opt$outdir, "pseudotime_diff_genes.tsv"), sep = "\t", row.names = FALSE, quote = TRUE)

cat("\n=== 完成 ===\n输出文件:\n")
cat("  trajectory_combined.png, trajectory_facet.png, pseudotime_density.png\n")
cat("  genes_in_pseudotime.png, pseudotime_heatmap.png, ordering_genes.png\n")
cat("  gene_clusters.tsv, differential_genes.tsv, pseudotime_diff_genes.tsv, monocle_cds.rds\n")
if (opt$run_beam) cat("  beam_results.tsv, beam_heatmap.png, beam_gene_clusters.tsv, beam_genes_pseudotime.png\n")

opt$num_dim <- NULL
write_run_info(opt)
