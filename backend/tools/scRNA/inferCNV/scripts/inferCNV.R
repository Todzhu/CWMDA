#!/usr/bin/env Rscript
# =============================================================================
# InferCNV 拷贝数变异推断分析
# 输入: Seurat RDS 对象 + 参考细胞类型
# 输出: CNV 热图 + 预测区域表
# =============================================================================

suppressPackageStartupMessages({
  library(optparse)
  library(Seurat)
  library(infercnv)
  set.seed(1234)
})

# =============================================================================
# 命令行参数
# =============================================================================
option_list <- list(
  make_option(c("-i", "--input"), type = "character", default = NULL, help = "输入Seurat RDS文件 [必需]"),
  make_option(c("-o", "--outdir"), type = "character", default = "./infercnv_results", help = "输出目录"),
  make_option(c("--celltype_col"), type = "character", default = "celltype", help = "细胞类型列名 [必需]"),
  make_option(c("--ref_groups"), type = "character", default = NULL, help = "参考正常细胞类型,逗号分隔 [必需]"),
  make_option(c("--species"), type = "character", default = "human", help = "物种: human 或 mouse"),
  make_option(c("--gene_order_file"), type = "character", default = NULL, help = "基因位置文件(不指定则自动使用内置)"),
  make_option(c("--denoise"), type = "logical", default = TRUE, help = "是否去噪"),
  make_option(c("--HMM"), type = "logical", default = FALSE, help = "是否使用HMM预测CNV区域(耗时更长)"),
  make_option(c("--cutoff"), type = "double", default = 0.1, help = "基因过滤阈值(10x数据用0.1, Smart-seq2用1)"),
  make_option(c("--cluster_by_groups"), type = "logical", default = TRUE, help = "是否按组聚类"),
  make_option(c("--analysis_mode"), type = "character", default = "subclusters", help = "分析模式: subclusters/samples/cells"),
  make_option(c("--num_threads"), type = "integer", default = 4, help = "并行线程数"),
  make_option(c("--width"), type = "double", default = 12, help = "图片宽度(英寸)"),
  make_option(c("--height"), type = "double", default = 8, help = "图片高度(英寸)"),
  make_option(c("--dpi"), type = "integer", default = 300, help = "图片分辨率")
)

opt_parser <- OptionParser(option_list = option_list, usage = "%prog -i <input.rds> --ref_groups <groups> -o <output_dir>")
opt <- parse_args(opt_parser)

if (is.null(opt$input)) { print_help(opt_parser); stop("错误: 必须指定 --input", call. = FALSE) }
if (is.null(opt$ref_groups)) { print_help(opt_parser); stop("错误: 必须指定 --ref_groups (正常参考细胞类型)", call. = FALSE) }
if (!file.exists(opt$input)) stop(paste("错误: 文件不存在:", opt$input), call. = FALSE)
if (!dir.exists(opt$outdir)) dir.create(opt$outdir, recursive = TRUE)

ref_group_list <- trimws(unlist(strsplit(opt$ref_groups, ",")))

cat("=== InferCNV 拷贝数变异推断 ===\n")
cat("输入:", opt$input, "\n")
cat("参考细胞类型:", paste(ref_group_list, collapse = ", "), "\n")
cat("物种:", opt$species, "\n")
cat("输出目录:", opt$outdir, "\n")

# =============================================================================
# 1. 读取数据
# =============================================================================
cat("\n[1/4] 读取 Seurat 对象...\n")
seu <- readRDS(opt$input)
cat("数据:", ncol(seu), "cells x", nrow(seu), "genes\n")

# 检查细胞类型列
if (!opt$celltype_col %in% colnames(seu@meta.data)) {
  avail_cols <- paste(colnames(seu@meta.data), collapse = ", ")
  stop(paste("错误: metadata中不存在列:", opt$celltype_col, "\n可用列:", avail_cols), call. = FALSE)
}

# 检查参考组是否存在
celltypes <- unique(seu@meta.data[[opt$celltype_col]])
cat("发现细胞类型:", paste(celltypes, collapse = ", "), "\n")
missing_refs <- setdiff(ref_group_list, celltypes)
if (length(missing_refs) > 0) {
  stop(paste("错误: 以下参考细胞类型不存在:", paste(missing_refs, collapse = ", ")), call. = FALSE)
}

# =============================================================================
# 2. 准备 InferCNV 输入文件
# =============================================================================
cat("\n[2/4] 准备 InferCNV 输入...\n")

# 2a. 提取 counts 矩阵
counts_matrix <- GetAssayData(seu, slot = "counts")
cat("Counts 矩阵:", nrow(counts_matrix), "genes x", ncol(counts_matrix), "cells\n")

# 2b. 生成 annotations file
annotations <- data.frame(
  cell = colnames(seu),
  type = seu@meta.data[[opt$celltype_col]],
  stringsAsFactors = FALSE
)
anno_file <- file.path(opt$outdir, "cell_annotations.txt")
write.table(annotations, anno_file, sep = "\t", quote = FALSE, row.names = FALSE, col.names = FALSE)
cat("注释文件:", anno_file, "\n")

# 2c. 获取 gene_order_file
if (!is.null(opt$gene_order_file) && file.exists(opt$gene_order_file)) {
  gene_order_file <- opt$gene_order_file
  cat("使用指定的基因位置文件:", gene_order_file, "\n")
} else {
  # 查找脚本同目录的内置文件
  script_dir <- dirname(sub("--file=", "", commandArgs(trailingOnly = FALSE)[grep("--file=", commandArgs(trailingOnly = FALSE))]))
  data_dir <- file.path(dirname(script_dir), "data")

  if (opt$species == "mouse") {
    gene_order_file <- file.path(data_dir, "gene_order_mm10.txt")
  } else {
    gene_order_file <- file.path(data_dir, "gene_order_hg38.txt")
  }

  if (!file.exists(gene_order_file)) {
    cat("内置基因位置文件不存在，尝试从 TxDb 动态生成...\n")
    gene_order_file <- file.path(opt$outdir, "gene_order.txt")

    if (opt$species == "human") {
      if (!requireNamespace("TxDb.Hsapiens.UCSC.hg38.knownGene", quietly = TRUE))
        BiocManager::install("TxDb.Hsapiens.UCSC.hg38.knownGene", update = FALSE, ask = FALSE)
      if (!requireNamespace("org.Hs.eg.db", quietly = TRUE))
        BiocManager::install("org.Hs.eg.db", update = FALSE, ask = FALSE)
      library(TxDb.Hsapiens.UCSC.hg38.knownGene)
      library(org.Hs.eg.db)
      txdb <- TxDb.Hsapiens.UCSC.hg38.knownGene
      orgdb <- org.Hs.eg.db
      std_chrs <- paste0("chr", c(1:22, "X", "Y"))
    } else {
      if (!requireNamespace("TxDb.Mmusculus.UCSC.mm10.knownGene", quietly = TRUE))
        BiocManager::install("TxDb.Mmusculus.UCSC.mm10.knownGene", update = FALSE, ask = FALSE)
      if (!requireNamespace("org.Mm.eg.db", quietly = TRUE))
        BiocManager::install("org.Mm.eg.db", update = FALSE, ask = FALSE)
      library(TxDb.Mmusculus.UCSC.mm10.knownGene)
      library(org.Mm.eg.db)
      txdb <- TxDb.Mmusculus.UCSC.mm10.knownGene
      orgdb <- org.Mm.eg.db
      std_chrs <- paste0("chr", c(1:19, "X", "Y"))
    }

    genes <- GenomicFeatures::genes(txdb)
    gene_symbols <- AnnotationDbi::mapIds(orgdb,
      keys = genes$gene_id, column = "SYMBOL",
      keytype = "ENTREZID", multiVals = "first"
    )
    gene_order <- data.frame(
      gene = gene_symbols,
      chr = as.character(GenomicRanges::seqnames(genes)),
      start = GenomicRanges::start(genes),
      end = GenomicRanges::end(genes),
      stringsAsFactors = FALSE
    )
    gene_order <- gene_order[!is.na(gene_order$gene) & !duplicated(gene_order$gene), ]
    gene_order <- gene_order[gene_order$chr %in% std_chrs, ]
    chr_order <- factor(gene_order$chr, levels = std_chrs)
    gene_order <- gene_order[order(chr_order, gene_order$start), ]
    write.table(gene_order, gene_order_file, sep = "\t", quote = FALSE, row.names = FALSE, col.names = FALSE)
    cat("动态生成基因位置文件:", nrow(gene_order), "genes\n")
  } else {
    cat("使用内置基因位置文件:", gene_order_file, "\n")
  }
}

# =============================================================================
# 3. 运行 InferCNV
# =============================================================================
cat("\n[3/4] 运行 InferCNV...\n")

infercnv_obj <- CreateInfercnvObject(
  raw_counts_matrix = counts_matrix,
  annotations_file = anno_file,
  gene_order_file = gene_order_file,
  ref_group_names = ref_group_list
)

cat("InferCNV 对象创建成功\n")
cat("观测细胞数:", length(unlist(infercnv_obj@observation_grouped_cell_indices)), "\n")
cat("参考细胞数:", length(unlist(infercnv_obj@reference_grouped_cell_indices)), "\n")

infercnv_obj <- infercnv::run(
  infercnv_obj,
  cutoff = opt$cutoff,
  out_dir = opt$outdir,
  cluster_by_groups = opt$cluster_by_groups,
  denoise = opt$denoise,
  HMM = opt$HMM,
  analysis_mode = opt$analysis_mode,
  num_threads = opt$num_threads,
  no_plot = FALSE,
  output_format = "png",
  plot_steps = FALSE,
  png_res = opt$dpi
)

cat("InferCNV 分析完成!\n")

# =============================================================================
# 4. 整理输出
# =============================================================================
cat("\n[4/4] 整理输出文件...\n")

# 列出所有输出文件
output_files <- list.files(opt$outdir, full.names = FALSE)
cat("\n=== 分析完成 ===\n")
cat("输出文件:\n")
for (f in output_files) {
  fsize <- file.size(file.path(opt$outdir, f))
  cat(sprintf("  %-50s %s\n", f, ifelse(fsize > 1e6, paste0(round(fsize/1e6, 1), " MB"), paste0(round(fsize/1024, 1), " KB"))))
}
