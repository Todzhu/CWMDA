library(tidyverse)
library(gmodels)
library(ggpubr)
library(ggplot2)
library(readxl)
library(data.table)
library(optparse)

option_list <- list(
  make_option("--data_input", type = "character", help = "定量结果文件路径"),
  make_option("--group", type = "character", help = "分组文件路径"),
  make_option("--palette", type = "character", default = "lancet", help = "配色关键字：[npg, lancet]"),
  make_option("--ellipse", type = "character", default = "TRUE", help = "是否画圈"),
  make_option("--ellipse_type", type = "character", default = "convex", help = "圈形状"),
  make_option("--ellipse_alpha", type = "numeric", default = 0.1, help = "圈透明度"),
  make_option("--pointSize", type = "numeric", default = 4, help = "点的大小"),
  make_option("--axis_title_size", type = "numeric", default = 14, help = "坐标轴标题字体大小"),
  make_option("--axis_text_size", type = "numeric", default = 14, help = "坐标轴字体大小"),
  make_option("--legend_pos", type = "character", default = "top", help = "图例位置"),
  make_option("--fig_width", type = "numeric", default = 6, help = "图宽度"),
  make_option("--fig_height", type = "numeric", default = 5, help = "图高度"),
  make_option("--outdir", type = "character", default = "./", help = "输出目录")
)

opt <- parse_args(OptionParser(option_list = option_list))

## 读入数据 ------------------------------------------------------------------
inFile <- opt$data_input
ext <- tolower(tools::file_ext(inFile))
if (ext == "xlsx") {
  data <- as.data.frame(read_xlsx(inFile))
} else {
  data <- as.data.frame(fread(inFile))
}

groupFile <- opt$group
ext <- tolower(tools::file_ext(groupFile))
if (ext == "xlsx") {
  group <- as.data.frame(read_xlsx(groupFile))
} else {
  group <- as.data.frame(fread(groupFile))
}

## 参数设置 ------------------------------------------------------------------
palette <- opt$palette
ellipse <- opt$ellipse
ellipse_type <- opt$ellipse_type
ellipse_alpha <- opt$ellipse_alpha
size <- opt$pointSize
axis_title_size <- opt$axis_title_size
axis_text_size <- opt$axis_text_size
legend_pos <- opt$legend_pos
fig_width <- opt$fig_width
fig_height <- opt$fig_height
outdir <- opt$outdir

## PCA计算 ------------------------------------------------------------------
# 移除第一列（ID列），只保留数值列
data_matrix <- data %>%
  select(-1) %>%
  na.omit()

# 过滤掉超过一半值为0的行
n_cols <- ncol(data_matrix)
zero_counts <- rowSums(data_matrix == 0, na.rm = TRUE)
data_matrix <- data_matrix[zero_counts < n_cols / 2, ]

# 转置并进行PCA
data.pca <- data_matrix %>%
  t() %>%
  fast.prcomp(retx = TRUE, scale = TRUE, center = TRUE) %>%
  summary()

# 将成分矩阵转换为数据框
pc <- as.data.frame(data.pca$x) %>%
  mutate(sample = rownames(.)) %>%
  left_join(group, by = "sample")

pro1 <- as.numeric(sprintf("%.3f", data.pca[4]$importance[2, 1])) * 100
pro2 <- as.numeric(sprintf("%.3f", data.pca[4]$importance[2, 2])) * 100
xlab <- paste("PC1(", pro1, "%)", sep = "")
ylab <- paste("PC2(", pro2, "%)", sep = "")

## 绘图 ------------------------------------------------------------------
# 将ellipse字符串转换为逻辑值
ellipse_bool <- as.logical(ellipse)

# 使用ggscatter原生功能绑制PCA图
p <- ggscatter(
  pc,
  x = "PC1",
  y = "PC2",
  color = "group",
  palette = palette,
  ellipse = ellipse_bool,
  ellipse.type = ellipse_type,
  ellipse.alpha = ellipse_alpha,
  size = size,
  repel = TRUE
) +
  xlab(xlab) +
  ylab(ylab) +
  theme_classic() +
  theme(
    axis.title = element_text(face = "bold", size = axis_title_size),
    axis.text = element_text(face = "bold", size = axis_text_size),
    axis.line = element_line(linewidth = 0.75),
    legend.text = element_text(face = "bold", size = 10),
    legend.position = legend_pos
  )

ggsave(
  file.path(outdir, "PCA_plot.png"),
  plot = p,
  width = fig_width,
  height = fig_height
)

ggsave(
  file.path(outdir, "PCA_plot.pdf"),
  plot = p,
  width = fig_width,
  height = fig_height
)

## 统一结束标识符
done_file <- file.path(outdir, "done")
file.create(done_file)
