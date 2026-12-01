#!/usr/bin/env Rscript
# preview_rds.R - 读取 Seurat RDS 文件，提取 metadata 摘要并输出 JSON
# 用法: Rscript preview_rds.R --input input.rds --output summary.json

suppressPackageStartupMessages({
  library(jsonlite)
})

args <- commandArgs(trailingOnly = TRUE)

# 解析参数
input_file <- NULL
output_file <- NULL
i <- 1
while (i <= length(args)) {
  if (args[i] == "--input") {
    input_file <- args[i + 1]; i <- i + 2
  } else if (args[i] == "--output") {
    output_file <- args[i + 1]; i <- i + 2
  } else {
    i <- i + 1
  }
}

if (is.null(input_file) || is.null(output_file)) {
  stop("Usage: Rscript preview_rds.R --input <rds_file> --output <json_file>")
}

# 读取 RDS / RDA / RData
ext <- tolower(tools::file_ext(input_file))
if (ext %in% c("rda", "rdata")) {
  loaded_env <- new.env(parent = emptyenv())
  loaded_names <- load(input_file, envir = loaded_env)
  if (length(loaded_names) == 0) {
    stop("RData/RDA 文件不包含任何对象")
  }
  obj <- NULL
  for (nm in loaded_names) {
    candidate <- loaded_env[[nm]]
    if (inherits(candidate, "Seurat") || is.data.frame(candidate) || is.matrix(candidate)) {
      obj <- candidate
      break
    }
  }
  if (is.null(obj)) {
    obj <- loaded_env[[loaded_names[1]]]
  }
} else {
  obj <- readRDS(input_file)
}

# 提取基本信息
if (inherits(obj, "Seurat")) {
  n_cells <- ncol(obj)
  n_genes <- nrow(obj)
  meta <- obj@meta.data
  assays <- names(obj@assays)
} else if (is.data.frame(obj)) {
  n_cells <- nrow(obj)
  n_genes <- 0
  meta <- obj
  assays <- character(0)
} else if (is.list(obj)) {
  # 处理 list 类型（如 CytoTRACE2 输入: list(expression_data, annotation)）
  expr <- NULL
  meta <- data.frame()
  # 尝试找到表达矩阵
  for (nm in c("expression_data", "counts", "data", "matrix", "expr")) {
    if (nm %in% names(obj)) {
      expr <- obj[[nm]]
      break
    }
  }
  # 尝试找到 annotation/metadata
  for (nm in c("annotation", "metadata", "meta.data", "meta", "phenotype", "cell_info")) {
    if (nm %in% names(obj)) {
      candidate <- obj[[nm]]
      if (is.data.frame(candidate)) {
        meta <- candidate
        break
      }
    }
  }
  if (!is.null(expr) && (is.matrix(expr) || is.data.frame(expr))) {
    n_genes <- nrow(expr)
    n_cells <- ncol(expr)
  } else {
    n_genes <- 0
    n_cells <- 0
  }
  assays <- character(0)
} else if (is.matrix(obj)) {
  # 纯矩阵
  n_cells <- ncol(obj)
  n_genes <- nrow(obj)
  meta <- data.frame()
  assays <- character(0)
} else {
  n_cells <- 0
  n_genes <- 0
  meta <- data.frame()
  assays <- character(0)
}

# 提取列摘要
columns <- lapply(names(meta), function(col_name) {
  col <- meta[[col_name]]
  col_type <- class(col)[1]
  uniq <- unique(col[!is.na(col)])
  n_unique <- length(uniq)
  values <- NULL

  # 根据类型生成示例
  if (is.numeric(col)) {
    examples <- paste0("range: [", round(min(col, na.rm=TRUE), 2), ", ", round(max(col, na.rm=TRUE), 2), "]")
    display_type <- "numeric"
  } else if (is.factor(col) || is.character(col) || n_unique <= 50) {
    examples <- head(as.character(uniq), 8)
    display_type <- "category"
    if (n_unique <= 200) {
      values <- as.character(uniq)
    }
  } else {
    examples <- head(as.character(uniq), 5)
    display_type <- col_type
  }

  list(
    name = col_name,
    type = display_type,
    n_unique = n_unique,
    examples = if (display_type == "numeric") examples else I(examples),
    values = if (is.null(values)) NULL else I(values)
  )
})

result <- list(
  n_cells = n_cells,
  n_genes = n_genes,
  assays = I(assays),
  n_columns = length(names(meta)),
  columns = columns
)

write_json(result, output_file, auto_unbox = TRUE, pretty = TRUE)
cat("Preview generated:", output_file, "\n")
