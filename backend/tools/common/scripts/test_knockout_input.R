args <- commandArgs(TRUE)
suppressPackageStartupMessages(library(Seurat))
source(file.path(args[1], "common/scripts/analysis_utils.R"))
source(file.path(args[1], "common/scripts/knockout_input.R"))
seu <- prepare_rna(readRDS(file.path(args[1], "scRNA/scTenifoldKnk/data/pbmc3k_counts_demo.rds")))
opt <- list(ko_gene = "MMP17", celltype_col = "celltype",
  celltype = "Memory CD4 T,CD8 T,CD14+ Mono,B,Naive CD4 T,FCGR3A+ Mono,NK,DC",
  min_cells = 10, max_cells = 5000, nComp = 3)
check <- inspect_knockout_input(seu, opt)
stopifnot(!check$result$passed, check$result$code == "insufficient_expression",
          check$result$n_cells == 595, check$result$expressing_cells == 5,
          check$result$total_counts == 5, check$result$expression_percent == 0.84)
opt$ko_gene <- "LYZ"
check <- inspect_knockout_input(seu, opt)
stopifnot(check$result$passed, check$result$expressing_cells == 363)
opt$celltype <- "CD14+ Mono"
check <- inspect_knockout_input(seu, opt)
stopifnot(check$result$passed, check$result$n_cells == 116, check$result$expressing_cells == 116)
opt$max_cells <- 100
a <- inspect_knockout_input(seu, opt); b <- inspect_knockout_input(seu, opt)
stopifnot(a$result$sampled, a$result$n_cells == 100, identical(colnames(a$object), colnames(b$object)))
opt$ko_gene <- "NOT_A_REAL_GENE"
stopifnot(inspect_knockout_input(seu, opt)$result$code == "gene_not_found")
opt$celltype <- "not-a-celltype"
stopifnot(inspect_knockout_input(seu, opt)$result$code == "unknown_celltypes")
opt$celltype_col <- "not-a-column"
stopifnot(inspect_knockout_input(seu, opt)$result$code == "unknown_celltype_column")
cat("KNOCKOUT_PREFLIGHT_PASS\n")
