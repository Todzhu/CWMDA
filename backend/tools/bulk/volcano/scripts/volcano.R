library(tidyverse)
library(readxl)
library(data.table)
library(ggrepel)
library(optparse)

option_list <- list(
  make_option("--data_input", type = "character", default = "data_input.xls", help = "输入文件路径"),
  make_option("--gene_col", type = "character", default = "gene", help = "基因名列名"),
  make_option("--log2fc_col", type = "character", default = "log2FC", help = "log2FC列名"),
  make_option("--pvalue_column", type = "character", default = "pvalue", help = "pvalue列名（如pvalue/padj/adj.P.Val）"),
  make_option("--fc", type = "numeric", default = 1.2, help = "显著差异倍数阈值"),
  make_option("--pvals", type = "numeric", default = 0.05, help = "显著性差异P值阈值"),
  make_option("--n_top", type = "numeric", default = 5, help = "自动标注上下调基因数(0则不自动标注)"),
  make_option("--custom_genes", type = "character", default = "", help = "自定义标注基因名，用逗号分隔"),
  make_option("--pointSize", type = "numeric", default = 1.5, help = "点的大小"),
  make_option("--up_color", type = "character", default = "#E64B35", help = "上调颜色"),
  make_option("--down_color", type = "character", default = "#4DBBD5", help = "下调颜色"),
  make_option("--none_color", type = "character", default = "#999999", help = "不显著颜色"),
  make_option("--fig_width", type = "numeric", default = 6, help = "图宽度"),
  make_option("--fig_height", type = "numeric", default = 5, help = "图高度"),
  make_option("--legend_position", type = "character", default = "right", help = "图例位置(top/bottom/left/right/none)"),
  make_option("--outdir", type = "character", default = "./", help = "输出目录")
)
opt <- parse_args(OptionParser(option_list = option_list))

## 读入数据 ------------------------------------------------------------------
inFile <- opt$data_input
ext <- tolower(tools::file_ext(inFile))
if (ext == "xlsx") {
  all_diff <- as.data.frame(read_xlsx(inFile))
} else {
  all_diff <- as.data.frame(fread(inFile))
}

print(all_diff)

## 参数设置 ------------------------------------------------------------------
gene_col <- opt$gene_col
log2fc_col <- opt$log2fc_col
pvalue_col <- opt$pvalue_column
log2FC_cut <- log2(opt$fc)
pvals <- opt$pvals
n_top <- opt$n_top
pointSize <- opt$pointSize
up_color <- opt$up_color
down_color <- opt$down_color
none_color <- opt$none_color
fig_width <- opt$fig_width
fig_height <- opt$fig_height
legend_position <- opt$legend_position
outdir <- opt$outdir
dir.create(outdir, showWarnings = FALSE, recursive = TRUE)

## 解析自定义基因列表 --------------------------------------------------------
custom_genes <- if (nchar(opt$custom_genes) > 0) {
  trimws(unlist(strsplit(opt$custom_genes, ",")))
} else {
  character(0)
}

## 数据预处理 - 检查列名是否存在 ---------------------------------------------
available_cols <- colnames(all_diff)
if (!(gene_col %in% available_cols)) {
  stop(paste0("错误：基因列 '", gene_col, "' 在输入文件中不存在。可用列名为: ", paste(available_cols, collapse = ", ")))
}
if (!(log2fc_col %in% available_cols)) {
  stop(paste0("错误：log2FC列 '", log2fc_col, "' 在输入文件中不存在。可用列名为: ", paste(available_cols, collapse = ", ")))
}
if (!(pvalue_col %in% available_cols)) {
  stop(paste0("错误：P值列 '", pvalue_col, "' 在输入文件中不存在。可用列名为: ", paste(available_cols, collapse = ", ")))
}

data <- all_diff %>%
  rename(
    GeneName = !!sym(gene_col),
    log2FC = !!sym(log2fc_col),
    pval = !!sym(pvalue_col)
  ) %>%
  mutate(
    log2FC = as.numeric(log2FC),
    pval = as.numeric(pval),
    # 处理 p-value 为 0 的情况，避免 -log10(0) = Inf 拉伸坐标轴
    pval = ifelse(pval == 0, .Machine$double.xmin, pval),
    Regulation = case_when(
      log2FC >= log2FC_cut & pval < pvals ~ "up-regulated",
      log2FC <= -log2FC_cut & pval < pvals ~ "down-regulated",
      TRUE ~ "unchanged"
    )
  )

## 构建标注基因列表 ----------------------------------------------------------
top_genes <- character(0)
if (n_top > 0) {
  top_genes <- c(
    data %>% filter(Regulation == "up-regulated") %>% slice_min(pval, n = n_top) %>% pull(GeneName),
    data %>% filter(Regulation == "down-regulated") %>% slice_min(pval, n = n_top) %>% pull(GeneName)
  )
}
label_genes <- unique(c(top_genes, custom_genes))
data$label <- ifelse(data$GeneName %in% label_genes, data$GeneName, NA)

## 统计各组数量 --------------------------------------------------------------
reg_stats <- data %>%
  count(Regulation) %>%
  mutate(display_label = paste0(Regulation, ": ", n))
color_map <- c("up-regulated" = up_color, "unchanged" = none_color, "down-regulated" = down_color)
label_map <- setNames(reg_stats$display_label, reg_stats$Regulation)

## 画图 ----------------------------------------------------------------------
max_fc <- max(abs(data$log2FC), na.rm = TRUE) * 1.1
max_pval <- max(-log10(data$pval), na.rm = TRUE) * 1.1

p <- ggplot(data, aes(x = log2FC, y = -log10(pval), color = Regulation)) +
  geom_point(size = pointSize, alpha = 0.8) +
  theme_classic(base_size = 14) +
  xlim(-max_fc, max_fc) +
  ylim(0, max_pval) +
  scale_color_manual(values = color_map, labels = label_map) +
  geom_hline(yintercept = -log10(pvals), linetype = 2, color = "grey40") +
  geom_vline(xintercept = c(-log2FC_cut, log2FC_cut), linetype = 2, color = "grey40") +
  geom_text_repel(aes(label = label), max.overlaps = 50, show.legend = FALSE, size = 3) +
  labs(x = "log2(Fold Change)", y = paste0("-log10(", pvalue_col, ")")) +
  theme(legend.position = legend_position)

ggsave("volcano_plot.png", plot = p, width = fig_width, height = fig_height, dpi = 300)
ggsave("volcano_plot.pdf", plot = p, width = fig_width, height = fig_height)

## 统一结束标识符
file.create(file.path(outdir, "done"))
