# Shared by the inexpensive preflight and the actual scTenifoldKnk runner.
# All detection statistics use raw RNA counts after the same filtering/sampling.
inspect_knockout_input <- function(seu, opt) {
  gene <- trimws(opt$ko_gene %||% "")
  column <- trimws(opt$celltype_col %||% "")
  types <- unique(trimws(strsplit(opt$celltype %||% "", ",", fixed = TRUE)[[1]]))
  types <- types[nzchar(types)]
  result <- list(
    passed = FALSE, code = "invalid_input", message = "", gene = gene,
    gene_present = gene %in% rownames(seu), n_cells_original = ncol(seu),
    n_cells_selected = ncol(seu), n_cells = ncol(seu), expressing_cells = 0L,
    expression_percent = 0, total_counts = 0, min_cells = opt$min_cells,
    celltype_col = column, celltypes = as.list(types), by_celltype = list(),
    suggestions = list(), warnings = list(), sampled = FALSE
  )
  fail <- function(code, message, suggestions) {
    result$code <- code; result$message <- message
    result$suggestions <- as.list(suggestions)
    list(object = seu, result = result)
  }
  if (!nzchar(gene)) return(fail("missing_gene", "请填写目标敲除基因", "输入数据中存在的基因名称。"))
  if (nzchar(column)) {
    if (!column %in% colnames(seu@meta.data)) {
      return(fail("unknown_celltype_column", paste0("metadata 中不存在列：", column), "重新选择细胞类型列。"))
    }
    if (!length(types)) return(fail("missing_celltypes", "选择细胞类型列后，请选择目标细胞类型", "选择需要分析的细胞群。"))
    values <- as.character(seu@meta.data[[column]])
    unknown <- setdiff(types, unique(values))
    if (length(unknown)) return(fail("unknown_celltypes", paste0("所选细胞类型不存在：", paste(unknown, collapse = "、")), "重新选择当前文件中的细胞类型。"))
    keep <- !is.na(values) & values %in% types
    result$n_cells_selected <- sum(keep); result$n_cells <- sum(keep)
    if (!any(keep)) return(fail("no_selected_cells", "筛选后没有可分析的细胞", "检查细胞类型列及筛选条件。"))
    seu <- subset(seu, cells = colnames(seu)[keep])
  }
  if (ncol(seu) > opt$max_cells) {
    set.seed(1234)
    seu <- subset(seu, cells = sample(colnames(seu), opt$max_cells))
    result$sampled <- TRUE
  }
  result$n_cells <- ncol(seu)
  if (!result$gene_present) {
    similar <- head(agrep(gene, rownames(seu), max.distance = 0.2, value = TRUE), 5)
    advice <- c("检查基因名称、大小写及 ID 类型，或更换合适的数据。", if (length(similar)) paste0("相近名称：", paste(similar, collapse = "、")))
    return(fail("gene_not_found", paste0("目标基因 ", gene, " 不在表达矩阵中"), advice))
  }
  counts <- SeuratObject::GetAssayData(seu, assay = "RNA", layer = "counts")
  expression <- as.numeric(counts[gene, ])
  result$expressing_cells <- sum(expression > 0)
  result$expression_percent <- round(100 * mean(expression > 0), 2)
  result$total_counts <- sum(expression)
  group_column <- if (nzchar(column)) column else if ("celltype" %in% colnames(seu@meta.data)) "celltype" else ""
  if (nzchar(group_column)) {
    groups <- as.character(seu@meta.data[[group_column]])
    result$by_celltype <- unname(lapply(sort(unique(groups[!is.na(groups)])), function(group) {
      cells <- !is.na(groups) & groups == group
      list(name = group, n_cells = sum(cells), expressing_cells = sum(expression[cells] > 0))
    }))
    if (length(result$by_celltype) > 1) result$warnings <- c(result$warnings, "当前包含多个细胞类型；正式研究建议按同一细胞类型或相对一致的状态分别建网。")
  }
  if (ncol(seu) <= opt$nComp + 1) return(fail("too_few_cells", sprintf("筛选后仅 %d 个细胞，nComp=%d 至少需要 %d 个细胞", ncol(seu), opt$nComp, opt$nComp + 2), "增加合适的细胞，或检查筛选条件。"))
  if (result$expressing_cells < opt$min_cells) {
    return(fail("insufficient_expression", sprintf("目标基因 %s 在 %d 个细胞中仅 %d 个检出（%.2f%%，总 counts=%s），低于 min_cells=%d", gene, ncol(seu), result$expressing_cells, result$expression_percent, result$total_counts, opt$min_cells), c(
      "流程演示可使用示例推荐基因 LYZ；研究该目标基因时，请换用检出量足够的真实数据。",
      "不建议仅为通过检查而降低阈值，也不要只保留目标基因阳性的细胞。"
    )))
  }
  if (ncol(seu) < 500) result$warnings <- c(result$warnings, sprintf("当前仅 %d 个细胞；输入检查通过不代表结果稳定，建议增加同类细胞并验证结果稳定性。", ncol(seu)))
  result$passed <- TRUE; result$code <- "ready"
  result$message <- sprintf("%s：%d/%d 个细胞检出（%.2f%%），达到至少 %d 个细胞的要求", gene, result$expressing_cells, ncol(seu), result$expression_percent, opt$min_cells)
  list(object = seu, result = result)
}

`%||%` <- function(x, fallback) if (is.null(x)) fallback else x
