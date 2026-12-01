suppressPackageStartupMessages({
  library(optparse)
  library(Seurat)
  library(monocle3)
  library(ggplot2)
  library(patchwork)
  library(dplyr)
  library(tidyr)
  library(ggridges)
  library(viridis)
  library(pheatmap)
  set.seed(1234)
})

# =============================================================================
# 命令行参数
# =============================================================================
option_list <- list(
  # 输入输出
  make_option(c("-i", "--input"), type = "character", default = NULL, help = "输入Seurat RDS文件 [必需]"),
  make_option(c("-o", "--outdir"), type = "character", default = "./monocle3_results", help = "输出目录"),
  # 核心参数
  make_option(c("--celltype_col"), type = "character", default = "celltype", help = "细胞类型列名"),
  make_option(c("--group_col"), type = "character", default = "", help = "分组列名(用于密度图等分组着色，留空则跳过)"),
  make_option(c("--sample_col"), type = "character", default = "sample", help = "样本列名(分层下采样用)"),
  make_option(c("--subsample_prop"), type = "double", default = 1.0, help = "下采样比例(0-1, 1=不下采样)"),
  # UMAP转移
  make_option(c("--umap_key"), type = "character", default = "umap", help = "Seurat中UMAP的reduction名称"),
  # 轨迹参数
  make_option(c("--root_type"), type = "character", default = "", help = "起始细胞类型名(留空=自动选择)"),
  make_option(c("--close_loop"), type = "character", default = "false", help = "是否闭合轨迹环路"),
  make_option(c("--num_dim"), type = "integer", default = 50, help = "PCA维度数"),
  # graph_test参数
  make_option(c("--morans_i_cutoff"), type = "double", default = 0.05, help = "Moran's I 筛选阈值"),
  make_option(c("--qval_cutoff"), type = "double", default = 0.05, help = "graph_test q-value 阈值"),
  # gene module参数
  make_option(c("--resolution"), type = "double", default = 1e-2, help = "gene module 聚类分辨率"),
  make_option(c("--top_genes"), type = "integer", default = 50, help = "可视化top基因数"),
  # 并行与输出
  make_option(c("--workers"), type = "integer", default = 4, help = "并行核心数"),
  make_option(c("--width"), type = "double", default = 10, help = "图片宽度(英寸)"),
  make_option(c("--height"), type = "double", default = 8, help = "图片高度(英寸)"),
  make_option(c("--dpi"), type = "integer", default = 300, help = "图片分辨率")
)

opt_parser <- OptionParser(option_list = option_list, usage = "%prog -i <input.rds> -o <output_dir> [options]")
opt <- parse_args(opt_parser)

# 布尔参数转换
opt$close_loop <- tolower(as.character(opt$close_loop)) %in% c("true", "1", "yes")

# 参数检查
if (is.null(opt$input)) {
  print_help(opt_parser)
  stop("错误: 必须指定 --input", call. = FALSE)
}
if (!file.exists(opt$input)) stop(paste("错误: 文件不存在:", opt$input), call. = FALSE)
if (!dir.exists(opt$outdir)) dir.create(opt$outdir, recursive = TRUE)

# 空字符串转NULL
if (opt$group_col == "") opt$group_col <- NULL
if (opt$root_type == "") opt$root_type <- NULL

cat("=== Monocle3 拟时序分析 ===\n")
cat("输入:", opt$input, "| 输出:", opt$outdir, "\n")
cat("细胞类型列:", opt$celltype_col, "| UMAP key:", opt$umap_key, "\n")
if (!is.null(opt$group_col)) cat("分组列:", opt$group_col, "\n")
if (!is.null(opt$root_type)) cat("起始细胞类型:", opt$root_type, "\n")

# =============================================================================
# 辅助函数
# =============================================================================

# 根据细胞类型找到最近的主图节点作为根节点
get_root_node <- function(cds, celltype_col, target_type) {
  cell_ids <- which(colData(cds)[[celltype_col]] == target_type)
  if (length(cell_ids) == 0) {
    warning(paste("未找到细胞类型:", target_type, "，将自动选择根节点"))
    return(NULL)
  }

  closest_vertex <- cds@principal_graph_aux[["UMAP"]]$pr_graph_cell_proj_closest_vertex
  closest_vertex <- as.matrix(closest_vertex[colnames(cds), ])
  root_pr_nodes <- igraph::V(principal_graph(cds)[["UMAP"]])$name[
    as.numeric(names(which.max(table(closest_vertex[cell_ids, ]))))
  ]
  root_pr_nodes
}

# 安全保存ggplot
safe_ggsave <- function(filename, plot, ...) {
  tryCatch(
    ggsave(filename, plot, ...),
    error = function(e) warning(paste("保存失败:", basename(filename), "-", e$message))
  )
}

# =============================================================================
# Step 1: 数据加载
# =============================================================================
cat("\n[Step 1] 加载数据...\n")
seurat_obj <- readRDS(opt$input)
cat("细胞数:", ncol(seurat_obj), "| 基因数:", nrow(seurat_obj), "\n")

# 校验列名
if (!opt$celltype_col %in% colnames(seurat_obj@meta.data)) {
  stop(paste("错误: metadata中不存在列:", opt$celltype_col), call. = FALSE)
}
if (!is.null(opt$group_col) && !opt$group_col %in% colnames(seurat_obj@meta.data)) {
  stop(paste("错误: metadata中不存在分组列:", opt$group_col), call. = FALSE)
}

# 校验UMAP
if (!opt$umap_key %in% Reductions(seurat_obj)) {
  avail <- paste(Reductions(seurat_obj), collapse = ", ")
  stop(paste0("错误: 未找到 reduction '", opt$umap_key, "'。可用: ", avail), call. = FALSE)
}

cat("\n细胞类型分布:\n")
print(table(seurat_obj@meta.data[[opt$celltype_col]]))

# =============================================================================
# Step 2: 下采样 (可选)
# =============================================================================
if (opt$subsample_prop < 1.0) {
  cat("\n[Step 2] 分层下采样, 比例:", opt$subsample_prop, "\n")

  sample_col_use <- if (opt$sample_col %in% colnames(seurat_obj@meta.data)) opt$sample_col else NULL

  meta <- seurat_obj@meta.data
  meta$..cell_id <- rownames(meta)

  if (!is.null(sample_col_use)) {
    subset_ids <- meta %>%
      group_by(!!sym(opt$celltype_col), !!sym(sample_col_use)) %>%
      slice_sample(prop = opt$subsample_prop) %>%
      pull(..cell_id)
  } else {
    subset_ids <- meta %>%
      group_by(!!sym(opt$celltype_col)) %>%
      slice_sample(prop = opt$subsample_prop) %>%
      pull(..cell_id)
  }

  seurat_obj <- seurat_obj[, subset_ids]
  cat("下采样后细胞数:", ncol(seurat_obj), "\n")
} else {
  cat("\n[Step 2] 不下采样\n")
}

# =============================================================================
# Step 3: Seurat → CDS 转换
# =============================================================================
cat("\n[Step 3] 构建 CDS 对象...\n")
data <- GetAssayData(seurat_obj, assay = "RNA", layer = "counts")
cell_metadata <- seurat_obj@meta.data
gene_metadata <- data.frame(
  gene_short_name = rownames(data),
  row.names = rownames(data)
)

cds <- new_cell_data_set(
  expression_data = data,
  cell_metadata = cell_metadata,
  gene_metadata = gene_metadata
)
cat("CDS 创建完成:", ncol(cds), "cells x", nrow(cds), "genes\n")

# =============================================================================
# Step 4: 预处理 + 转移 UMAP 嵌入
# =============================================================================
cat("\n[Step 4] 预处理 + 转移 Seurat UMAP 嵌入...\n")

# Monocle3 内部预处理 (normalize + PCA)
cds <- preprocess_cds(cds, num_dim = opt$num_dim, method = "PCA")

# 先生成 monocle 自身 UMAP (占位)
cds <- reduce_dimension(cds, reduction_method = "UMAP", preprocess_method = "PCA")

# 转移 Seurat UMAP 坐标
seurat_umap <- Embeddings(seurat_obj, reduction = opt$umap_key)
seurat_umap <- seurat_umap[colnames(cds), ]
cds@int_colData@listData$reducedDims$UMAP <- seurat_umap
cat("已将 Seurat UMAP ('", opt$umap_key, "') 转移至 CDS\n")

# =============================================================================
# Step 5: 聚类 + 分区
# =============================================================================
cat("\n[Step 5] 聚类 & 分区...\n")
cds <- cluster_cells(cds)
cat("Partition 数:", length(unique(partitions(cds))), "\n")
cat("Cluster 数:", length(unique(clusters(cds))), "\n")

# =============================================================================
# Step 6: 学习轨迹
# =============================================================================
cat("\n[Step 6] 学习轨迹图 (close_loop=", opt$close_loop, ")...\n")
cds <- learn_graph(cds, use_partition = TRUE, close_loop = opt$close_loop)
cat("轨迹图构建完成\n")

# =============================================================================
# Step 7: Root 选择 + 排序
# =============================================================================
cat("\n[Step 7] 选择根节点 & 计算 Pseudotime...\n")

if (!is.null(opt$root_type)) {
  root_node <- get_root_node(cds, opt$celltype_col, opt$root_type)
  if (!is.null(root_node)) {
    cds <- order_cells(cds, root_pr_nodes = root_node)
    cat("根节点: ", root_node, " (基于细胞类型: ", opt$root_type, ")\n")
  } else {
    cat("警告: 自动选择根节点失败，使用交互模式选择的默认行为\n")
    # 选择degree最大（即最中心）的节点作为备选
    graph_nodes <- igraph::V(principal_graph(cds)[["UMAP"]])
    root_node <- names(which.max(igraph::degree(principal_graph(cds)[["UMAP"]])))
    cds <- order_cells(cds, root_pr_nodes = root_node)
    cat("自动选择根节点:", root_node, "\n")
  }
} else {
  # 未指定root_type: 选择degree最大的节点
  cat("未指定 --root_type，自动选择中心度最高的节点\n")
  root_node <- names(which.max(igraph::degree(principal_graph(cds)[["UMAP"]])))
  cds <- order_cells(cds, root_pr_nodes = root_node)
  cat("自动选择根节点:", root_node, "\n")
}

pt <- pseudotime(cds)
cat("Pseudotime 范围: [", round(min(pt[is.finite(pt)]), 2), ",",
    round(max(pt[is.finite(pt)]), 2), "]\n")
cat("Inf 细胞数:", sum(is.infinite(pt)), "/", length(pt), "\n")

# =============================================================================
# Step 8: 轨迹可视化
# =============================================================================
cat("\n[Step 8] 生成轨迹可视化...\n")

# 8.1 细胞类型着色
p_celltype <- plot_cells(cds,
  color_cells_by = opt$celltype_col,
  label_groups_by_cluster = FALSE,
  label_leaves = TRUE,
  label_branch_points = TRUE,
  graph_label_size = 3
) + ggtitle("Trajectory — Cell Type")
safe_ggsave(file.path(opt$outdir, "trajectory_celltype.png"), p_celltype,
            width = opt$width, height = opt$height, dpi = opt$dpi)

# 8.2 Pseudotime着色
p_pseudo <- plot_cells(cds,
  color_cells_by = "pseudotime",
  label_cell_groups = FALSE,
  label_leaves = FALSE,
  label_branch_points = FALSE
) + scale_color_viridis_c() + ggtitle("Trajectory — Pseudotime")
safe_ggsave(file.path(opt$outdir, "trajectory_pseudotime.png"), p_pseudo,
            width = opt$width, height = opt$height, dpi = opt$dpi)

# 8.3 Partition着色
p_partition <- plot_cells(cds,
  color_cells_by = "partition",
  show_trajectory_graph = FALSE
) + ggtitle("Partitions")
safe_ggsave(file.path(opt$outdir, "trajectory_partition.png"), p_partition,
            width = opt$width, height = opt$height, dpi = opt$dpi)

# 8.4 分组着色 (可选)
if (!is.null(opt$group_col)) {
  p_group <- plot_cells(cds,
    color_cells_by = opt$group_col,
    label_groups_by_cluster = FALSE,
    label_leaves = FALSE,
    label_branch_points = FALSE
  ) + ggtitle(paste("Trajectory —", opt$group_col))
  safe_ggsave(file.path(opt$outdir, "trajectory_group.png"), p_group,
              width = opt$width, height = opt$height, dpi = opt$dpi)
}

# 8.5 组合图
p_combined <- (p_celltype + p_pseudo) / (p_partition + if (!is.null(opt$group_col)) p_group else plot_spacer())
safe_ggsave(file.path(opt$outdir, "trajectory_combined.png"), p_combined,
            width = opt$width * 2, height = opt$height * 2, dpi = opt$dpi, limitsize = FALSE)

# =============================================================================
# Step 9: Pseudotime 分布可视化
# =============================================================================
cat("[Step 9] Pseudotime 分布可视化...\n")

pseudotime_df <- data.frame(
  pseudotime = pseudotime(cds),
  cell_type = colData(cds)[[opt$celltype_col]]
)
if (!is.null(opt$group_col)) {
  pseudotime_df$group <- colData(cds)[[opt$group_col]]
}
pseudotime_df <- pseudotime_df[is.finite(pseudotime_df$pseudotime), ]

# 山脊图：各细胞类型的 Pseudotime 分布
p_ridge <- ggplot(pseudotime_df, aes(x = pseudotime, y = cell_type, fill = after_stat(x))) +
  geom_density_ridges_gradient(scale = 3, rel_min_height = 0.01) +
  scale_fill_viridis_c(name = "Pseudotime", option = "C") +
  labs(title = "Pseudotime Distribution Across Cell Types", x = "Pseudotime", y = NULL) +
  theme_classic() +
  theme(axis.text.y = element_text(size = 10))
safe_ggsave(file.path(opt$outdir, "pseudotime_ridge.png"), p_ridge,
            width = opt$width, height = opt$height, dpi = opt$dpi)

# 密度图: 按分组
if (!is.null(opt$group_col)) {
  p_density <- ggplot(pseudotime_df, aes(x = pseudotime, fill = group)) +
    geom_density(alpha = 0.5) +
    labs(title = "Pseudotime Distribution by Group",
         x = "Pseudotime", y = "Density", fill = opt$group_col) +
    theme_classic()
  safe_ggsave(file.path(opt$outdir, "pseudotime_density.png"), p_density,
              width = opt$width, height = opt$height * 0.7, dpi = opt$dpi)

  # 分面密度图: 按细胞类型 × 分组
  p_facet <- ggplot(pseudotime_df, aes(x = pseudotime, fill = group)) +
    geom_density(alpha = 0.5) +
    facet_wrap(~cell_type, scales = "free_y") +
    labs(title = "Pseudotime by Cell Type and Group", fill = opt$group_col) +
    theme_classic() +
    theme(strip.text = element_text(size = 8))
  safe_ggsave(file.path(opt$outdir, "pseudotime_density_facet.png"), p_facet,
              width = opt$width * 1.5, height = opt$height * 1.2, dpi = opt$dpi, limitsize = FALSE)
}

# =============================================================================
# Step 10: graph_test — 轨迹 DEG
# =============================================================================
cat("\n[Step 10] graph_test (Moran's I)...\n")
cat("  使用", opt$workers, "核心并行计算\n")

Track_genes <- graph_test(cds,
  neighbor_graph = "principal_graph",
  cores = opt$workers
)

Track_genes_sig <- Track_genes %>%
  filter(q_value < opt$qval_cutoff, morans_I > opt$morans_i_cutoff) %>%
  arrange(desc(morans_I))

cat("  显著轨迹基因:", nrow(Track_genes_sig), " (q <", opt$qval_cutoff,
    ", Moran's I >", opt$morans_i_cutoff, ")\n")

# 保存结果
write.csv(Track_genes, file.path(opt$outdir, "graph_test_all.csv"), row.names = TRUE)
write.csv(Track_genes_sig, file.path(opt$outdir, "graph_test_significant.csv"), row.names = TRUE)

# Top基因在UMAP上的表达
if (nrow(Track_genes_sig) >= 6) {
  top6 <- head(Track_genes_sig$gene_short_name, 6)
  p_top_umap <- plot_cells(cds,
    genes = top6,
    show_trajectory_graph = FALSE,
    label_cell_groups = FALSE,
    label_leaves = FALSE
  )
  safe_ggsave(file.path(opt$outdir, "top_genes_umap.png"), p_top_umap,
              width = opt$width * 1.5, height = opt$height, dpi = opt$dpi, limitsize = FALSE)
}

# Top基因沿Pseudotime的表达趋势
top_genes_plot <- head(Track_genes_sig$gene_short_name, min(10, nrow(Track_genes_sig)))
if (length(top_genes_plot) > 0) {
  top_genes_plot <- as.character(top_genes_plot)
  valid_genes <- intersect(top_genes_plot, rownames(cds))

  if (length(valid_genes) > 0) {
    tryCatch({
      p_genes_pt <- plot_genes_in_pseudotime(cds[valid_genes, ],
        color_cells_by = opt$celltype_col,
        min_expr = 0.5,
        ncol = 2
      )
      safe_ggsave(file.path(opt$outdir, "genes_in_pseudotime.png"), p_genes_pt,
                  width = opt$width, height = opt$height * 1.5, dpi = opt$dpi, limitsize = FALSE)
    }, error = function(e) warning(paste("genes_in_pseudotime 绘图失败:", e$message)))
  }
}

# =============================================================================
# Step 11: 共表达模块分析 (Gene Modules)
# =============================================================================
cat("\n[Step 11] 共表达模块分析...\n")

module_genes <- Track_genes_sig %>%
  head(min(500, nrow(Track_genes_sig))) %>%
  pull(gene_short_name) %>%
  as.character()

if (length(module_genes) >= 20) {
  tryCatch({
    gene_module_df <- find_gene_modules(cds[module_genes, ],
      resolution = opt$resolution,
      cores = opt$workers
    )

    n_modules <- length(unique(gene_module_df$module))
    cat("  模块数:", n_modules, "\n")
    print(table(gene_module_df$module))

    # 保存模块分配
    write.csv(gene_module_df, file.path(opt$outdir, "gene_modules.csv"), row.names = FALSE)

    # 按细胞类型的模块聚合热图
    cell_group <- tibble::tibble(
      cell = rownames(colData(cds)),
      cell_group = as.character(colData(cds)[[opt$celltype_col]])
    )

    agg_mat <- aggregate_gene_expression(cds, gene_module_df, cell_group)
    rownames(agg_mat) <- paste0("Module ", rownames(agg_mat))

    tryCatch({
      png(file.path(opt$outdir, "gene_modules_heatmap.png"),
          width = opt$width, height = opt$height, units = "in", res = opt$dpi)
      pheatmap(agg_mat,
        scale = "row",
        clustering_method = "ward.D2",
        fontsize_row = 10,
        fontsize_col = 9,
        color = colorRampPalette(c("navy", "white", "firebrick3"))(100),
        main = "Gene Modules × Cell Types"
      )
      dev.off()
    }, error = function(e) { try(dev.off(), silent = TRUE); warning(paste("热图失败:", e$message)) })

    # 按分组的模块聚合热图 (可选)
    if (!is.null(opt$group_col)) {
      cell_group_cond <- tibble::tibble(
        cell = rownames(colData(cds)),
        cell_group = paste(
          as.character(colData(cds)[[opt$celltype_col]]),
          as.character(colData(cds)[[opt$group_col]]),
          sep = " | "
        )
      )
      agg_mat2 <- aggregate_gene_expression(cds, gene_module_df, cell_group_cond)
      rownames(agg_mat2) <- paste0("Module ", rownames(agg_mat2))

      tryCatch({
        png(file.path(opt$outdir, "gene_modules_heatmap_by_group.png"),
            width = opt$width * 1.5, height = opt$height, units = "in", res = opt$dpi)
        pheatmap(agg_mat2,
          scale = "row",
          clustering_method = "ward.D2",
          fontsize_row = 10,
          fontsize_col = 7,
          color = colorRampPalette(c("navy", "white", "firebrick3"))(100),
          main = "Gene Modules × Cell Type | Group"
        )
        dev.off()
      }, error = function(e) { try(dev.off(), silent = TRUE); warning(paste("分组热图失败:", e$message)) })
    }
  }, error = function(e) warning(paste("共表达模块分析失败:", e$message)))
} else {
  cat("  显著基因不足20个，跳过模块分析\n")
}

# =============================================================================
# Step 12: 保存结果
# =============================================================================
cat("\n[Step 12] 保存结果...\n")
saveRDS(cds, file.path(opt$outdir, "monocle3_cds.rds"))

cat("\n=== Monocle3 分析完成 ===\n")
cat("输出目录:", opt$outdir, "\n")
cat("\n轨迹可视化:\n")
cat("  trajectory_celltype.png     - 按细胞类型着色的轨迹图\n")
cat("  trajectory_pseudotime.png   - Pseudotime 着色\n")
cat("  trajectory_partition.png    - Partition 着色\n")
if (!is.null(opt$group_col)) {
  cat("  trajectory_group.png        - 按分组着色\n")
}
cat("  trajectory_combined.png     - 组合图\n")
cat("\nPseudotime 分布:\n")
cat("  pseudotime_ridge.png        - 各细胞类型山脊图\n")
if (!is.null(opt$group_col)) {
  cat("  pseudotime_density.png      - 分组密度图\n")
  cat("  pseudotime_density_facet.png - 按细胞类型分面密度图\n")
}
cat("\n基因分析:\n")
cat("  graph_test_all.csv          - 全部 graph_test 结果\n")
cat("  graph_test_significant.csv  - 显著轨迹基因\n")
cat("  top_genes_umap.png          - Top基因UMAP表达\n")
cat("  genes_in_pseudotime.png     - Top基因沿Pseudotime趋势\n")
cat("  gene_modules.csv            - 共表达模块分配\n")
cat("  gene_modules_heatmap.png    - 模块聚合热图\n")
cat("  monocle3_cds.rds            - CDS对象\n")
