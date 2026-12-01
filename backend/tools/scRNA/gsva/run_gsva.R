#!/usr/bin/env Rscript
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])))
.libPaths(c(file.path(script_dir, ".R-library"), .libPaths()))
suppressPackageStartupMessages({
  library(optparse)
  library(Seurat)
  library(GSVA)
  library(msigdbr)
  library(qs)
  library(pheatmap)
  library(ggplot2)
})
source(file.path(script_dir, "../../common/scripts/analysis_utils.R"))
set.seed(1234)
option_list <- list(
  make_option(c("-i", "--input"), type = "character", default = NULL, help = "Seurat .rds/.qs 文件"),
  make_option(c("-o", "--outdir"), type = "character", default = "./gsva_results", help = "输出目录"),
  make_option(c("-g", "--group_col"), type = "character", default = NULL, help = "分组列；默认当前 Idents"),
  make_option(c("-a", "--groupA"), type = "character", default = NULL, help = "描述性评分差值的前景组"),
  make_option(c("-b", "--groupB"), type = "character", default = NULL, help = "描述性评分差值的对照组"),
  make_option(c("-s", "--species"), type = "character", default = "Mus musculus", help = "MSigDB目标物种"),
  make_option(c("-c", "--category"), type = "character", default = "H", help = "MSigDB集合：H/C2/C5/C7/C8")
)
opt <- parse_args(OptionParser(option_list = option_list))
if (is.null(opt$input) || !file.exists(opt$input)) stop("必须提供有效的 --input")
if (!opt$species %in% c("Homo sapiens", "Mus musculus") || !opt$category %in% c("H", "C2", "C5", "C7", "C8")) stop("不支持的物种或基因集类别")
dir.create(opt$outdir, recursive = TRUE, showWarnings = FALSE)
ext <- tolower(tools::file_ext(opt$input))
object <- switch(ext, rds = readRDS(opt$input), qs = qs::qread(opt$input), stop("只支持 .rds/.qs"))
object <- prepare_rna(object)
labels <- if (is.null(opt$group_col) || !nzchar(opt$group_col)) as.character(Idents(object)) else object@meta.data[[opt$group_col]]
labels <- validate_labels(labels, "分组列")
groups <- sort(unique(labels))
if (length(groups) < 2) stop("GSVA需要至少两个有效表达分组；单组无法估计跨组表达分布")
if (length(groups) > 200) stop("分组超过200，请选择合适的分组列，不能使用细胞ID")
opt$groupA <- if (is.null(opt$groupA) || !nzchar(opt$groupA)) groups[1] else opt$groupA
opt$groupB <- if (is.null(opt$groupB) || !nzchar(opt$groupB)) groups[2] else opt$groupB
if (!all(c(opt$groupA, opt$groupB) %in% groups) || opt$groupA == opt$groupB) stop("groupA/groupB必须是数据中两个不同的分组")

# Gaussian GSVA receives log1p of mean library-normalized expression.
object <- NormalizeData(object, assay = "RNA", normalization.method = "LogNormalize", scale.factor = 10000, verbose = FALSE)
expression <- GetAssayData(object, assay = "RNA", layer = "data")
linear <- expm1(expression)
membership <- Matrix::sparseMatrix(i = seq_along(labels), j = match(labels, groups), x = 1,
                                   dims = c(length(labels), length(groups)))
means <- sweep(as.matrix(linear %*% membership), 2, Matrix::colSums(membership), "/")
colnames(means) <- groups
expr_matrix <- log1p(means)
expr_matrix <- expr_matrix[rowSums(expr_matrix) > 0, , drop = FALSE]
write.csv(data.frame(group = groups, cells = as.integer(table(factor(labels, levels = groups)))),
          file.path(opt$outdir, "group_cell_counts.csv"), row.names = FALSE)
cache_file <- file.path(script_dir, "data", paste0(gsub(" ", "_", opt$species), "_", opt$category, ".rds"))
if (!file.exists(cache_file)) stop("缺少已固定版本的基因集缓存，请联系管理员完成GSVA依赖初始化")
m_df <- readRDS(cache_file)
gene_sets <- lapply(split(m_df$gene_symbol, m_df$gs_name), unique)
matched <- vapply(gene_sets, function(genes) sum(genes %in% rownames(expr_matrix)), integer(1))
write.csv(data.frame(pathway = names(matched), matched_genes = matched), file.path(opt$outdir, "gene_set_coverage.csv"), row.names = FALSE)
if (!any(matched >= 5 & matched <= 500)) stop("没有匹配至少5个且不超过500个基因的通路，请检查物种和gene symbol")
parameters <- GSVA::gsvaParam(expr_matrix, gene_sets, kcdf = "Gaussian", minSize = 5, maxSize = 500)
scores <- GSVA::gsva(parameters, verbose = TRUE, BPPARAM = BiocParallel::SerialParam())
if (!nrow(scores) || any(!is.finite(scores))) stop("GSVA输出为空或包含非有限值")
qs::qsave(scores, file.path(opt$outdir, "gsva_results.qs"))
write.csv(data.frame(pathway = rownames(scores), scores, check.names = FALSE),
          file.path(opt$outdir, "gsva_scores.csv"), row.names = FALSE)

# Group averages contain no independent biological replicates: export differences without P values.
differences <- data.frame(pathway = rownames(scores), groupA = opt$groupA, groupB = opt$groupB,
                          scoreA = scores[, opt$groupA], scoreB = scores[, opt$groupB],
                          score_difference = scores[, opt$groupA] - scores[, opt$groupB], row.names = NULL)
differences <- differences[order(-abs(differences$score_difference)), ]
write.csv(differences, file.path(opt$outdir, "gsva_diff_pathways.csv"), row.names = FALSE)
interpretation <- c("本工具按分组汇总细胞平均表达，并进行描述性GSVA评分。",
  "每组只有一个平均表达向量，没有独立生物学重复；因此不计算limma t值、P值或FDR。",
  "评分差值为groupA减groupB，不等于表达logFC，也不能作为显著性或因果结论。",
  "输入RNA counts统一做每细胞1万counts归一化，组内取线性均值后log1p；热图显示原始GSVA分数。",
  paste("GSVA版本:", packageVersion("GSVA"), "msigdbr版本:", packageVersion("msigdbr")),
  paste("MSigDB版本:", paste(unique(m_df$db_version), collapse = ",")),
  "小鼠使用人类MSigDB集合的同源基因映射，与现有H/C2/C5/C7/C8分类一致。")
writeLines(interpretation, file.path(opt$outdir, "interpretation.txt"))
cat(paste(interpretation, collapse = "\n"), "\n")

# Keep the full score table; cap the display to readable high-variance pathways.
variance <- apply(scores, 1, var)
shown <- head(order(variance, decreasing = TRUE), 50)
plot_matrix <- scores[shown, , drop = FALSE]
heatmap <- pheatmap(plot_matrix, scale = "none", cluster_rows = nrow(plot_matrix) > 1,
                    cluster_cols = ncol(plot_matrix) > 1, silent = TRUE,
                    fontsize_row = 8, main = "GSVA scores (up to 50 variable pathways)")
ggsave(file.path(opt$outdir, "gsva_heatmap.png"), heatmap$gtable, width = 8, height = 10, dpi = 300)
ggsave(file.path(opt$outdir, "gsva_heatmap.pdf"), heatmap$gtable, width = 8, height = 10)
plot_data <- head(differences, 30)
plot_data$pathway <- factor(plot_data$pathway, levels = rev(plot_data$pathway))
p <- ggplot(plot_data, aes(x = score_difference, y = pathway, fill = score_difference > 0)) +
  geom_col() + theme_bw() + theme(legend.position = "none") +
  labs(x = paste0("GSVA score difference: ", opt$groupA, " - ", opt$groupB), y = NULL,
       title = "Descriptive pathway score differences (no significance test)")
ggsave(file.path(opt$outdir, "gsva_score_difference.png"), p, width = 10, height = 8, dpi = 300)
write_run_info(opt)
