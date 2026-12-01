suppressPackageStartupMessages({
    library(optparse)
    library(Seurat)
    library(tidyverse)
    library(spacexr)
    library(schard)
    library(arrow)
    set.seed(1234)
})

# =============================================================================
# 命令行参数
# =============================================================================
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])))
source(file.path(script_dir, "../../../common/scripts/analysis_utils.R"))

option_list <- list(
    # 输入文件
    make_option(c("-r", "--ref_input"), type = "character", default = NULL, help = "单细胞参考RDS文件 [必需]"),
    make_option(c("-s", "--sp_input"), type = "character", default = NULL, help = "空间转录组H5AD文件 [必需]"),
    make_option(c("-o", "--outdir"), type = "character", default = "./rctd_output", help = "输出目录"),

    # 单细胞参考数据参数
    make_option(c("--celltype_col"), type = "character", default = "celltype", help = "单细胞细胞类型列名"),
    make_option(c("--exclude_celltypes"), type = "character", default = NULL, help = "排除的细胞类型(逗号分隔)"),

    # 空间数据参数
    make_option(c("--sample_col"), type = "character", default = "sample", help = "空间数据样本列名"),
    make_option(c("--group_col"), type = "character", default = "group", help = "空间数据分组列名(用于统计)"),
    make_option(c("--coord_reduction"), type = "character", default = "Xspatial_", help = "空间坐标存储的reduction名称"),

    # RCTD参数
    make_option(c("--max_cores"), type = "integer", default = 4, help = "RCTD最大核心数(1-8)"),
    make_option(c("--umi_min"), type = "integer", default = 30, help = "RCTD UMI最小阈值"),
    make_option(c("--doublet_mode"), type = "character", default = "doublet", help = "RCTD模式(当前支持doublet)"),

    # 可视化参数
    make_option(c("--width"), type = "numeric", default = 8, help = "图宽 (inch)"),
    make_option(c("--height"), type = "numeric", default = 6, help = "图高 (inch)"),
    make_option(c("--dpi"), type = "numeric", default = 300, help = "图片分辨率")
)

opt_parser <- OptionParser(option_list = option_list, usage = "%prog -r <scRNA.rds> -s <spatial.h5ad> -o <output_dir> [options]")
opt <- parse_args(opt_parser)

# 参数检查
if (is.null(opt$ref_input)) {
    print_help(opt_parser)
    stop("错误: 必须指定 --ref_input (单细胞参考文件)", call. = FALSE)
}
if (is.null(opt$sp_input)) {
    print_help(opt_parser)
    stop("错误: 必须指定 --sp_input (空间转录组文件)", call. = FALSE)
}
if (!file.exists(opt$ref_input)) stop(paste("错误: 文件不存在:", opt$ref_input), call. = FALSE)
if (!file.exists(opt$sp_input)) stop(paste("错误: 文件不存在:", opt$sp_input), call. = FALSE)

if (opt$doublet_mode != "doublet") stop("当前结果导出支持 doublet 模式；full/multi 尚未接入，不能套用 doublet 注释")
check_number(opt$max_cores, "max_cores", 1, 8, TRUE)
check_number(opt$umi_min, "umi_min", 1, 1000, TRUE)
if (!dir.exists(opt$outdir)) dir.create(opt$outdir, recursive = TRUE)

cat("=== RCTD 空间转录组反卷积 ===\n")
cat("单细胞参考:", opt$ref_input, "\n")
cat("空间数据:", opt$sp_input, "\n")
cat("输出目录:", opt$outdir, "\n")

# =============================================================================
# Step 1: 加载单细胞参考数据
# =============================================================================
cat("\n[Step 1] 加载单细胞参考数据...\n")
scRef <- prepare_rna(readRDS(opt$ref_input))
invisible(validate_labels(scRef@meta.data[[opt$celltype_col]], opt$celltype_col))
cat("细胞数:", ncol(scRef), "\n")

# 排除指定细胞类型
if (!is.null(opt$exclude_celltypes)) {
    exclude_types <- strsplit(opt$exclude_celltypes, ",")[[1]] %>% trimws()
    cat("排除细胞类型:", paste(exclude_types, collapse = ", "), "\n")
    scRef <- subset(scRef, cells = colnames(scRef)[!scRef@meta.data[[opt$celltype_col]] %in% exclude_types])
    cat("过滤后细胞数:", ncol(scRef), "\n")
}

CountRef <- GetAssayData(scRef, assay = "RNA", layer = "counts")

# 处理细胞类型标签 (spacexr不允许特殊字符)
CTRef <- scRef@meta.data[[opt$celltype_col]]
CTRef <- gsub("/", "_", CTRef)
CTRef <- gsub(" ", "_", CTRef)
label_map <- unique(data.frame(original = scRef@meta.data[[opt$celltype_col]], normalized = CTRef))
if (anyDuplicated(label_map$normalized)) stop("细胞类型名称规范化后发生冲突，请先重命名")
write.csv(label_map, file.path(opt$outdir, "celltype_labels.csv"), row.names = FALSE)
CTRef <- as.factor(CTRef)
names(CTRef) <- rownames(scRef@meta.data)

cat("细胞类型分布:\n")
print(table(CTRef))

# =============================================================================
# Step 2: 构建RCTD参考对象
# =============================================================================
cat("\n[Step 2] 构建RCTD参考对象...\n")
reference <- Reference(CountRef[, names(CTRef)], CTRef, colSums(CountRef))

# =============================================================================
# Step 3: 加载空间转录组数据
# =============================================================================
cat("\n[Step 3] 加载空间转录组数据...\n")
spdata <- prepare_rna(schard::h5ad2seurat(opt$sp_input))
cat("空间数据细胞数:", ncol(spdata), "\n")

# 按样本分割
if (!opt$sample_col %in% colnames(spdata@meta.data)) {
    stop(paste("样本列", opt$sample_col, "不存在；请提供样本列，单样本也需明确标记"))
}
invisible(validate_labels(spdata@meta.data[[opt$sample_col]], opt$sample_col))
visim_ls <- spdata %>% SplitObject(split.by = opt$sample_col)
cat("样本数:", length(visim_ls), "\n")

# =============================================================================
# Step 4: 创建RCTD查询对象
# =============================================================================
cat("\n[Step 4] 创建RCTD查询对象...\n")
rctd_query_ls <- visim_ls %>%
    imap(function(visium, name) {
        counts_hd <- GetAssayData(visium, assay = "RNA", layer = "counts")
        # 获取空间坐标
        if (opt$coord_reduction %in% names(spdata@reductions)) {
            coords <- as.data.frame(spdata@reductions[[opt$coord_reduction]]@cell.embeddings)
            coords <- coords[colnames(visium), , drop = FALSE]
        } else {
            # 尝试从meta.data获取x_pixel, y_pixel
            if (!all(c("x_pixel", "y_pixel") %in% colnames(visium@meta.data))) stop(paste("空间坐标不存在；可用 reduction:", paste(names(spdata@reductions), collapse = ", ")))
            coords <- visium[[c("x_pixel", "y_pixel")]]
        }
        if (ncol(coords) != 2 || !identical(rownames(coords), colnames(counts_hd)) || any(!is.finite(as.matrix(coords)))) stop("空间坐标必须为2列有限数值，并与 counts 细胞顺序一致")
        colnames(coords) <- c("x", "y")
        query <- SpatialRNA(coords, counts_hd, colSums(counts_hd))
        cat("  样本", name, "- 细胞数:", ncol(counts_hd), "\n")
        query
    })

# =============================================================================
# Step 5: 运行RCTD
# =============================================================================
cat("\n[Step 5] 运行RCTD (mode:", opt$doublet_mode, ")...\n")
rctd_result_ls <- rctd_query_ls %>%
    imap(function(query, name) {
        cat("  处理样本:", name, "...\n")
        RCTD <- create.RCTD(
            query, reference,
            max_cores = opt$max_cores,
            UMI_min = opt$umi_min
        )
        RCTD <- run.RCTD(RCTD, doublet_mode = opt$doublet_mode)
        RCTD
    })

saveRDS(rctd_result_ls, file = file.path(opt$outdir, "rctd_result_ls.rds"))
cat("RCTD结果已保存\n")

# =============================================================================
# Step 6: 添加注释到空间数据
# =============================================================================
cat("\n[Step 6] 添加注释到空间数据...\n")
meta_parts <- lapply(rctd_result_ls, function(rctd) rctd@results$results_df)
meta_rctd_result <- do.call(rbind, unname(meta_parts))
if (anyDuplicated(rownames(meta_rctd_result)) || !all(rownames(meta_rctd_result) %in% colnames(spdata))) stop("RCTD输出细胞ID不唯一或与输入不匹配")
meta_rctd_result <- meta_rctd_result[match(colnames(spdata), rownames(meta_rctd_result)), , drop = FALSE]
rownames(meta_rctd_result) <- colnames(spdata)
meta_rctd_result$first_type <- as.character(meta_rctd_result$first_type)
rejected <- is.na(meta_rctd_result$spot_class) | as.character(meta_rctd_result$spot_class) == "reject"
meta_rctd_result$first_type[rejected] <- NA_character_
all_data_sp_rctd_anno <- AddMetaData(spdata, metadata = meta_rctd_result)

# =============================================================================
# Step 8: 细胞类型比例统计
# =============================================================================
cat("\n[Step 8] 统计细胞类型比例...\n")
group_col <- if (opt$group_col %in% colnames(all_data_sp_rctd_anno@meta.data)) opt$group_col else opt$sample_col

meta <- all_data_sp_rctd_anno@meta.data
labels <- validate_labels(meta[[group_col]], group_col)
plot_data <- data.frame(sample = as.character(meta[[opt$sample_col]]), group = labels,
                        first_type = meta$first_type, accepted = !rejected)
qc <- plot_data %>% group_by(sample, group) %>% summarise(total = n(), accepted = sum(accepted), .groups = "drop")
write.csv(qc, file.path(opt$outdir, "rctd_qc.csv"), row.names = FALSE)
if (anyDuplicated(qc$sample)) stop("同一样本对应多个分组，请修正样本/分组映射")
proportions <- plot_data %>% filter(accepted, !is.na(first_type)) %>%
  count(sample, group, first_type, name = "count") %>%
  group_by(sample, group) %>% mutate(freq = count / sum(count)) %>% ungroup()
write.csv(proportions, file.path(opt$outdir, "celltype_proportion.csv"), row.names = FALSE)
writeLines("比例为各样本通过RCTD分类的spot中第一细胞类型的占比（排除reject和未分类spot），不是混合细胞权重或真实细胞丰度。分母与排除数量见rctd_qc.csv。",
           file.path(opt$outdir, "interpretation.txt"))
if (nrow(proportions)) {
p_col_rctd <- ggplot(proportions, aes(x = sample, y = freq, fill = first_type)) +
    geom_col() + facet_grid(~group, scales = "free_x", space = "free_x") +
    ggsci::scale_fill_igv() + scale_y_continuous(labels = scales::percent, limits = c(0, 1)) +
    theme_bw() + RotatedAxis() + labs(x = NULL, y = "Accepted spots: dominant type fraction", fill = "Cell Type")

ggsave(file.path(opt$outdir, "celltype_proportion.png"), plot = p_col_rctd, width = opt$width, height = opt$height, dpi = opt$dpi)
ggsave(file.path(opt$outdir, "celltype_proportion.pdf"), plot = p_col_rctd, width = opt$width, height = opt$height)
} else {
    warning("所有spot均未通过分类，保留空比例表和完整质控记录，跳过比例图")
}

# =============================================================================
# Step 9: 保存结果
# =============================================================================
cat("\n[Step 9] 保存结果...\n")
saveRDS(all_data_sp_rctd_anno, file.path(opt$outdir, "rctd_result_all_anno.rds"))

write.table(
    data.frame(cell_id = rownames(all_data_sp_rctd_anno@meta.data), all_data_sp_rctd_anno@meta.data, check.names = FALSE),
    file = file.path(opt$outdir, "rctd_result_all_anno.txt"),
    sep = "\t",
    quote = TRUE,
    row.names = FALSE
)

# 创建完成标识
done_file <- file.path(opt$outdir, "done")
file.create(done_file)

cat("\n=== 完成 ===\n")
cat("输出文件:\n")
cat("  rctd_result_ls.rds - RCTD原始结果\n")
cat("  rctd_result_all_anno.rds - 注释后的空间数据\n")
cat("  rctd_result_all_anno.txt - 元数据表格\n")
cat("  celltype_proportion.png/pdf - 细胞类型比例图\n")

write_run_info(opt)
