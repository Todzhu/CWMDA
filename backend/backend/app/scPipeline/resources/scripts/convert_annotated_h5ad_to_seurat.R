#!/usr/bin/env Rscript
# Keep the legacy entry point on the same conversion contract.
script_arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
script_dir <- dirname(normalizePath(sub("^--file=", "", script_arg[[1]])))
source(file.path(script_dir, "convert_h5ad_to_seurat.R"))
