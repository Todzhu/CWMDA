#!/usr/bin/env Rscript
suppressPackageStartupMessages({ library(optparse); library(Seurat); library(jsonlite) })
script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])))
source(file.path(script_dir, "analysis_utils.R"))
source(file.path(script_dir, "knockout_input.R"))
options <- list(
  make_option("--input", type = "character"), make_option("--outdir", type = "character"),
  make_option("--ko_gene", type = "character", default = ""),
  make_option("--celltype_col", type = "character", default = ""),
  make_option("--celltype", type = "character", default = ""),
  make_option("--max_cells", type = "integer", default = 5000),
  make_option("--min_cells", type = "integer", default = 10),
  make_option("--nComp", type = "integer", default = 3)
)
opt <- parse_args(OptionParser(option_list = options))
result <- tryCatch({
  check_number(opt$max_cells, "max_cells", 100, 10000, TRUE)
  check_number(opt$min_cells, "min_cells", 1, opt$max_cells, TRUE)
  check_number(opt$nComp, "nComp", 1, 50, TRUE)
  object <- if (tolower(tools::file_ext(opt$input)) == "h5ad") schard::h5ad2seurat(opt$input) else readRDS(opt$input)
  inspect_knockout_input(prepare_rna(object), opt)$result
}, error = function(e) list(passed = FALSE, code = "invalid_input", gene = opt$ko_gene,
  message = conditionMessage(e), suggestions = list("检查文件是否为包含原始非负整数 RNA counts 的 Seurat RDS/H5AD 文件。"), warnings = list()))
write_json(result, file.path(opt$outdir, "preflight.json"), auto_unbox = TRUE, pretty = TRUE, null = "null")
