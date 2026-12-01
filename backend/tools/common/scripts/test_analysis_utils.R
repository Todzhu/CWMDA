args <- commandArgs(TRUE)
source(file.path(args[1], "common/scripts/analysis_utils.R"))
suppressPackageStartupMessages(library(Seurat))
fails <- function(expr) inherits(tryCatch(force(expr), error = identity), "error")
set.seed(1234)
counts <- matrix(rpois(300, 3), 30, dimnames = list(paste0("g", 1:30), paste0("c", 1:10)))
a <- CreateSeuratObject(counts[, 1:5]); b <- CreateSeuratObject(counts[, 6:10])
merged <- merge(a, b)
joined <- prepare_rna(merged)
stopifnot(isTRUE(all.equal(as.matrix(GetAssayData(joined, layer = "counts")), counts)))
stopifnot(fails(validate_counts(log1p(counts))), fails(validate_labels(c("A", NA), "group")))
stopifnot(fails(check_number(9, "ncores", 1, 8, TRUE)))

# Source only functions to exercise species selection without running a prediction.
code <- parse(file.path(args[1], "scRNA/cytotrace2/scripts/cytotrace2.R"))
for (expression in code) {
  if (is.call(expression) && identical(expression[[1]], as.name("<-")) && is.symbol(expression[[2]]) &&
      as.character(expression[[2]]) %in% c("%||%", "infer_species", "normalize_species")) eval(expression)
}
stopifnot(normalize_species("mouse", c("TP53", "GAPDH")) == "mouse")
stopifnot(normalize_species("human", c("Trp53", "Gapdh")) == "human")
stopifnot(normalize_species("auto", c("Trp53", "Gapdh")) == "mouse")

# Run the actual scTenifold result-export expressions with no significant genes.
code <- parse(file.path(args[1], "scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R"))
opt <- list(outdir = tempfile("knk-empty-"), fdr_threshold = 0.05)
dir.create(opt$outdir)
knk_result <- list(diffRegulation = data.frame(gene = c("A", "B"), p.adj = c(0.8, 1), distance = c(1, 0)))
for (expression in code) {
  if (!is.call(expression)) next
  assignment <- identical(expression[[1]], as.name("<-")) && is.symbol(expression[[2]]) &&
    as.character(expression[[2]]) %in% c("diff_reg", "sig_genes")
  export <- identical(expression[[1]], as.name("write.csv")) && is.symbol(expression[[2]]) &&
    as.character(expression[[2]]) %in% c("diff_reg", "sig_genes")
  if (assignment || export) eval(expression)
}
empty <- read.csv(file.path(opt$outdir, "diff_regulation_significant.csv"))
stopifnot(nrow(empty) == 0, identical(names(empty), c("gene", "p.adj", "distance")))

suppressPackageStartupMessages(library(CellChat))
for (expression in parse(file.path(args[1], "scRNA/cellchat/scripts/cellchat.R"))) {
  if (is.call(expression) && identical(expression[[1]], as.name("<-")) && is.symbol(expression[[2]]) &&
      as.character(expression[[2]]) == "role_heatmap") eval(expression)
}
object <- new("CellChat")
object@idents <- factor(c("A", "B", "C"))
object@netP$centr <- list(pathway = list(indeg = c(0, 1, 0), outdeg = c(1, 0, 0)))
plot_file <- tempfile(fileext = ".png")
png(plot_file, width = 800, height = 600)
ComplexHeatmap::draw(role_heatmap(object, pattern = "incoming"))
dev.off()
stopifnot(file.info(plot_file)$size > 1000)
cat("ANALYSIS_UTILS_PASS\n")
