args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) {
  stop("Usage: convert_h5ad_to_seurat.R <input.h5ad> <output.rds>")
}
input_h5ad <- normalizePath(args[[1]], mustWork = TRUE)
output_rds <- normalizePath(args[[2]], mustWork = FALSE)
dir.create(dirname(output_rds), showWarnings = FALSE, recursive = TRUE)

normalize_reduction_name <- function(name) {
  cleaned <- sub("^X_?", "", name)
  cleaned <- sub("_+$", "", cleaned)
  lowered <- tolower(cleaned)
  if (lowered %in% c("pca", "umap", "tsne")) {
    return(lowered)
  }
  if (lowered %in% c("t_sne", "t-sne")) {
    return("tsne")
  }
  lowered
}

reduction_key <- function(name) {
  if (identical(name, "pca")) {
    return("PC_")
  }
  if (identical(name, "umap")) {
    return("UMAP_")
  }
  if (identical(name, "tsne")) {
    return("tSNE_")
  }
  key <- gsub("[^[:alnum:]]", "", toupper(name))
  if (!nzchar(key)) {
    key <- "REDUCTION"
  }
  paste0(key, "_")
}

normalize_seurat_metadata <- function(obj) {
  if (is.null(obj@meta.data) || !ncol(obj@meta.data)) {
    return(obj)
  }

  factor_with_natural_levels <- function(values) {
    labels <- as.character(values)
    non_na_levels <- unique(labels[!is.na(labels)])
    numeric_levels <- suppressWarnings(as.numeric(non_na_levels))
    if (length(non_na_levels) && all(!is.na(numeric_levels))) {
      ordered_levels <- non_na_levels[order(numeric_levels, non_na_levels)]
    } else {
      ordered_levels <- sort(non_na_levels)
    }
    factor(labels, levels = ordered_levels)
  }

  meta <- obj@meta.data
  resolution_cols <- grep("^resolution\\.", names(meta), value = TRUE)
  if (length(resolution_cols)) {
    normalized_names <- names(meta)
    for (col in resolution_cols) {
      suffix <- sub("^resolution\\.", "", col)
      numeric_suffix <- suppressWarnings(as.numeric(suffix))
      if (!is.na(numeric_suffix) && numeric_suffix == floor(numeric_suffix)) {
        normalized_names[normalized_names == col] <- paste0("resolution.", sprintf("%.1f", numeric_suffix))
      }
    }
    names(meta) <- make.unique(normalized_names, sep = "_")
    resolution_cols <- grep("^resolution\\.", names(meta), value = TRUE)
  }
  for (col in resolution_cols) {
    meta[[col]] <- factor_with_natural_levels(meta[[col]])
  }

  if ("cell_type" %in% names(meta)) {
    meta[["Celltype"]] <- meta[["cell_type"]]
    meta[["cell_type"]] <- NULL
  }

  if ("_index" %in% names(meta)) {
    meta[["_index"]] <- NULL
  }

  obj@meta.data <- meta
  obj
}

# Read the two expression layers explicitly. Converter defaults may silently
# treat the normalized X matrix as counts, which changes downstream analyses.
if (!requireNamespace("schard", quietly = TRUE) ||
    !requireNamespace("SeuratObject", quietly = TRUE)) {
  stop("Seurat export requires schard and SeuratObject in the configured R environment")
}
h5_structure <- rhdf5::h5ls(input_h5ad)
if (!any(h5_structure$group == "/layers" & h5_structure$name == "counts")) {
  stop("Missing layers/counts: raw counts are required for Seurat export")
}
adata <- schard::h5ad2list(input_h5ad, use.raw = FALSE, load.obsm = TRUE)
counts <- schard::h5ad2Matrix(input_h5ad, "layers/counts")
if (!identical(dim(counts), dim(adata$X))) {
  stop("layers/counts and X have different dimensions")
}
count_values <- if (inherits(counts, "sparseMatrix")) counts@x else as.vector(counts)
if (any(!is.finite(count_values)) || any(count_values < 0) ||
    any(abs(count_values - round(count_values)) > 1e-6)) {
  stop("layers/counts must contain finite, non-negative integer counts")
}

# Seurat replaces underscores and pipes in feature names. Preserve the original
# names in feature metadata and use the same unique mapping for both matrices.
adata$var$original_feature <- rownames(adata$var)
feature_names <- make.unique(gsub("[_|]", "-", rownames(adata$var)))
rownames(adata$var) <- feature_names
dimnames(counts) <- list(feature_names, rownames(adata$obs))
dimnames(adata$X) <- dimnames(counts)
obj <- SeuratObject::CreateSeuratObject(counts = counts, assay = "RNA", meta.data = adata$obs)
obj <- SeuratObject::SetAssayData(obj, assay = "RNA", layer = "data", new.data = adata$X)
obj[["RNA"]] <- SeuratObject::AddMetaData(obj[["RNA"]], adata$var)

for (name in names(adata$obsm)) {
  embedding <- adata$obsm[[name]]
  if (!ncol(embedding)) next
  name <- normalize_reduction_name(name)
  key <- reduction_key(name)
  colnames(embedding) <- paste0(key, seq_len(ncol(embedding)))
  rownames(embedding) <- colnames(obj)
  obj[[name]] <- SeuratObject::CreateDimReducObject(embeddings = embedding, key = key, assay = "RNA")
}
preferred <- c("pca", "umap", "tsne")
obj@reductions <- obj@reductions[c(intersect(preferred, names(obj@reductions)), setdiff(names(obj@reductions), preferred))]
obj <- normalize_seurat_metadata(obj)
obj@misc$scpipeline_export <- list(
  contract = "layers-counts-x-data-v1", counts_source = "layers/counts", data_source = "X"
)
temporary_rds <- tempfile(pattern = ".result-", tmpdir = dirname(output_rds), fileext = ".rds")
saveRDS(obj, temporary_rds)
if (!file.rename(temporary_rds, output_rds)) {
  unlink(temporary_rds)
  stop("Unable to publish Seurat RDS: ", output_rds)
}
message("Exported raw counts and normalized data to: ", output_rds)
