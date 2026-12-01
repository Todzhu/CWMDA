#!/usr/bin/env Rscript
# Install only into this tool directory; do not upgrade the shared R library.

script_dir <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(), value=TRUE)[1])))
lib <- file.path(script_dir, ".R-library")
dir.create(lib, showWarnings=FALSE, recursive=TRUE)
.libPaths(c(lib, .libPaths()))
options(timeout=600, repos=c(CRAN="https://cloud.r-project.org"))
install_url <- function(name, version, url) {
 if (requireNamespace(name, quietly=TRUE) && as.character(packageVersion(name)) == version) return(invisible(NULL))
 install.packages(url, repos=NULL, type="source", lib=lib)
 stopifnot(requireNamespace(name, quietly=TRUE), as.character(packageVersion(name)) == version)
}
install_url("annotate", "1.80.0", "https://bioconductor.uib.no/packages/3.18/bioc/src/contrib/annotate_1.80.0.tar.gz")
install_url("GSEABase", "1.64.0", "https://bioconductor.uib.no/packages/3.18/bioc/src/contrib/GSEABase_1.64.0.tar.gz")
install_url("GSVA", "1.50.5", "https://bioconductor.uib.no/packages/3.18/bioc/src/contrib/GSVA_1.50.5.tar.gz")
install_url("babelgene", "22.9", "https://cran.r-project.org/src/contrib/babelgene_22.9.tar.gz")
install_url("msigdbr", "26.1.1", "https://cran.r-project.org/src/contrib/msigdbr_26.1.1.tar.gz")
print(installed.packages(lib.loc=lib)[,c("Package","Version")])
cache <- file.path(dirname(lib), "data"); dir.create(cache, showWarnings=FALSE)
for (species in c("Homo sapiens", "Mus musculus")) for (category in c("H", "C2", "C5", "C7", "C8")) {
 path <- file.path(cache, paste0(gsub(" ", "_", species), "_", category, ".rds"))
 if (!file.exists(path)) {
   df <- msigdbr::msigdbr(species=species, collection=category)
   saveRDS(df[,c("gene_symbol", "gs_name", "db_version")], path)
 }
 cat("CACHE", basename(path), file.info(path)$size, "\n")
}
