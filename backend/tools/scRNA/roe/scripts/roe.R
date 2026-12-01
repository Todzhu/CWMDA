library(tidyverse)
library(optparse)
library(readxl)
library(data.table)
library(RColorBrewer)

script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])))
source(file.path(script_dir, "../../../common/scripts/analysis_utils.R"))

option_list <- list(
  # 输入文件
  make_option("--data_input", type="character", default="all_cells_features.xls", help="输入文件路径"),
  
  # 核心参数
  make_option("--celltype", type="character", default="celltype", help="细胞类型列名"),
  make_option("--group", type="character", default="group", help="分组列名"),
  
  # 可视化设置
  make_option("--palette", type="character", default="pal2", help="调色板"),
  make_option("--text_size", type="numeric", default=3, help="单元格内文字大小"),
  make_option("--show_value", type="logical", default=TRUE, help="是否显示 ROE 数值"),
  make_option("--show_symbol", type="logical", default=TRUE, help="是否显示富集符号"),
  make_option("--value_digits", type="integer", default=2, help="数值保留小数位数"),
  make_option("--text_color", type="character", default="#000000", help="单元格文字颜色"),
  
  # 坐标轴设置
  make_option("--axis_text_size", type="numeric", default=10, help="坐标轴标签文字大小"),
  make_option("--x_angle", type="numeric", default=45, help="X轴标签旋转角度"),
  make_option("--x_hjust", type="numeric", default=1, help="X轴标签水平对齐"),
  
  # 边框和间距
  make_option("--tile_border_color", type="character", default="white", help="单元格边框颜色"),
  make_option("--tile_border_width", type="numeric", default=0.5, help="单元格边框宽度"),
  
  # 图例设置
  make_option("--legend_title", type="character", default="Roe", help="图例标题"),
  make_option("--legend_position", type="character", default="right", help="图例位置"),
  
  # 图片输出
  make_option("--width", type="numeric", default=4, help="图宽 (inch)"),
  make_option("--height", type="numeric", default=5, help="图高 (inch)"),
  make_option("--dpi", type="numeric", default=300, help="图片分辨率"),
  make_option("--outdir", type="character", default="./", help="输出目录")
)

opt <- parse_args(OptionParser(option_list = option_list))

ROIE <- function(crosstab) {
  if (sum(crosstab) == 0) stop("没有可用于计算 ROE 的细胞")
  observed <- as.matrix(unclass(crosstab))
  observed / (outer(rowSums(observed), colSums(observed)) / sum(observed))
}

## 读入数据 ------------------------------------------------------------------
inFile <- opt$data_input
if (opt$celltype == opt$group) stop("细胞类型列和分组列不能相同")
# Historical .xls examples are TSV; inspect the file signature before reading Excel.
signature <- readBin(inFile, what = "raw", n = 8)
is_excel <- identical(signature[1:4], as.raw(c(0x50, 0x4b, 0x03, 0x04))) ||
  identical(signature, as.raw(c(0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1)))
if (is_excel) {
  df <- as.data.frame(read_excel(inFile, col_types = "text", trim_ws = FALSE))
} else {
  df <- as.data.frame(fread(inFile, select = c(opt$celltype, opt$group), colClasses = "character", strip.white = FALSE))
}

if (!dir.exists(opt$outdir)) dir.create(opt$outdir, recursive = TRUE)
if (!all(c(opt$celltype, opt$group) %in% colnames(df))) stop("输入表中缺少指定的细胞类型列或分组列")
celltypes <- as.character(df[[opt$celltype]])
groups <- as.character(df[[opt$group]])
valid <- !is.na(celltypes) & !is.na(groups) & nzchar(trimws(celltypes)) & nzchar(trimws(groups))
write.csv(data.frame(total_rows = nrow(df), included_cells = sum(valid), excluded_missing = sum(!valid)),
          file.path(opt$outdir, "input_qc.csv"), row.names = FALSE)
if (any(!valid)) warning(sprintf("排除 %s 行缺失细胞类型/分组的记录，详见 input_qc.csv", sum(!valid)))
if (!any(valid)) stop("没有完整的细胞类型与分组记录")
summary <- table(celltype = celltypes[valid], group = groups[valid])
observed_counts <- as.data.frame(summary)
write.csv(observed_counts, file.path(opt$outdir, "observed_counts.csv"), row.names = FALSE)
if (ncol(summary) < 2) warning("只有一个分组，ROE恒为1，仅供描述")
writeLines("ROE 为汇总细胞计数的 observed/expected 比值。+/- 等符号表示比值区间，不表示统计显著性；不能替代患者层面的重复检验。",
           file.path(opt$outdir, "interpretation.txt"))
# table() and the ROE matrix share column-major order. Reuse the table's categorical labels
# so numeric-looking names such as "01" and "1" stay distinct on each axis and in exports.
plot_data <- observed_counts[c("celltype", "group")]
plot_data$Roe <- as.vector(ROIE(summary))
cuts <- c(0, 0.2, 0.8, 1, 1.5)
symbols <- c("-", "+/-", "+", "++", "+++")
plot_data$bin <- factor(symbols[findInterval(plot_data$Roe, cuts)], levels = symbols)

# 根据参数生成标签文本
if (opt$show_symbol && opt$show_value) {
  plot_data$label <- str_c(plot_data$bin, '\n', round(plot_data$Roe, opt$value_digits))
} else if (opt$show_symbol) {
  plot_data$label <- as.character(plot_data$bin)
} else if (opt$show_value) {
  plot_data$label <- as.character(round(plot_data$Roe, opt$value_digits))
} else {
  plot_data$label <- ""
}

## 定义颜色表 ---------------------------------------------------------
pal_table <- list(
  pal1 = c("#ffffff", "#fde6ce", "#fcc08b", "#f5904a", "#e6540d"),
  pal2 = c("#ffffff", "#fee5d9", "#fcbba1", "#fc9272", "#de2d26"),
  pal3 = c("#ffffff", "#fff7bc", "#fee391", "#fec44f", "#d95f0e"),
  pal4 = c("#ffffff", "#ffddd8", "#ffb3a3", "#ff7f7f", "#e41a1c"),
  pal5 = c("#ffffff", "#fde0dd", "#fa9fb5", "#f768a1", "#c51b8a")
)

pal <- pal_table[[ opt$palette ]] %||% pal_table[["pal1"]]

## 绑制热图 ------------------------------------------------------------------
p <- ggplot(data = plot_data, aes(x = group, y = celltype)) +
  geom_tile(
    aes(fill = Roe),
    color = opt$tile_border_color,
    linewidth = opt$tile_border_width
  ) +
  scale_fill_gradientn(
    colours = pal,
    name = opt$legend_title
  ) +
  geom_text(
    aes(label = label),
    color = opt$text_color,
    size = opt$text_size,
    show.legend = FALSE
  ) +
  theme_minimal() +
  scale_x_discrete(expand = c(0.0, 0.0)) +
  scale_y_discrete(expand = c(0.0, 0.0)) +
  labs(x = NULL, y = NULL) +
  theme(
    axis.text = element_text(size = opt$axis_text_size, color = 'black'),
    axis.text.x = element_text(angle = opt$x_angle, hjust = opt$x_hjust),
    legend.position = opt$legend_position,
    panel.grid = element_blank()
  )

## 保存输出 ------------------------------------------------------------------
ggsave(file.path(opt$outdir, "ROE.png"), plot=p, bg='white', width=opt$width, height=opt$height, dpi=opt$dpi)
ggsave(file.path(opt$outdir, "ROE.pdf"), plot=p, width=opt$width, height=opt$height)

# 导出数据表
plot_data_export <- plot_data %>% 
  select(-label)

write.table(plot_data_export, file.path(opt$outdir, "ROE.xls"), sep='\t', quote = TRUE, row.names = FALSE)
write.csv(plot_data_export, file.path(opt$outdir, "ROE.csv"), row.names = FALSE)

## 统一结束标识符
done_file <- file.path(opt$outdir, "done")
file.create(done_file)
write_run_info(opt)
