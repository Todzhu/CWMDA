prepare_rna <- function(object, require_counts = TRUE) {
  if (!inherits(object, "Seurat") || !"RNA" %in% SeuratObject::Assays(object)) {
    stop("输入必须是包含 RNA assay 的 Seurat 对象", call. = FALSE)
  }
  SeuratObject::DefaultAssay(object) <- "RNA"
  if (inherits(object[["RNA"]], "Assay5")) {
    for (layer in c("counts", "data")) {
      layers <- grep(paste0("^", layer, "($|\\.)"), SeuratObject::Layers(object[["RNA"]], search = NA), value = TRUE)
      if (length(layers) > 1 || (length(layers) == 1 && layers != layer)) {
        object <- SeuratObject::JoinLayers(object, assay = "RNA", layers = layer, new = layer)
      }
    }
  }
  if (!require_counts) return(object)
  counts <- SeuratObject::GetAssayData(object, assay = "RNA", layer = "counts")
  validate_counts(counts)
  if (!identical(colnames(counts), colnames(object))) {
    stop("RNA counts 与细胞 metadata 未完整对齐", call. = FALSE)
  }
  object
}

validate_counts <- function(counts) {
  if (nrow(counts) < 2 || ncol(counts) < 2 || is.null(rownames(counts)) ||
      is.null(colnames(counts)) || anyDuplicated(rownames(counts)) || anyDuplicated(colnames(counts))) {
    stop("counts 至少需要 2 个基因和 2 个细胞，且具有唯一的基因名和细胞名", call. = FALSE)
  }
  values <- if (inherits(counts, "sparseMatrix")) counts@x else as.vector(as.matrix(counts))
  if (any(!is.finite(values)) || any(values < 0) || any(abs(values - round(values)) > 1e-6)) {
    stop("需要非负整数原始 RNA counts；不能使用 log-normalized 表达矩阵", call. = FALSE)
  }
  if (any(Matrix::colSums(counts) == 0)) stop("存在总 counts 为 0 的细胞，请先完成质控", call. = FALSE)
  invisible(TRUE)
}

validate_labels <- function(values, label) {
  if (is.null(values) || anyNA(values) || any(!nzchar(trimws(as.character(values))))) {
    stop(paste0(label, " 不存在或包含缺失/空值"), call. = FALSE)
  }
  as.character(values)
}

check_number <- function(value, label, minimum, maximum, integer = FALSE) {
  if (length(value) != 1 || !is.finite(value) || value < minimum || value > maximum ||
      (integer && value != floor(value))) {
    stop(sprintf("%s 必须在 [%s, %s] 范围内%s", label, minimum, maximum,
                 if (integer) "且为整数" else ""), call. = FALSE)
  }
  invisible(TRUE)
}

write_run_info <- function(options) {
  jsonlite::write_json(options, file.path(options$outdir, "effective_parameters.json"),
                       auto_unbox = TRUE, pretty = TRUE, null = "null")
  writeLines(capture.output(sessionInfo()), file.path(options$outdir, "session_info.txt"))
}
