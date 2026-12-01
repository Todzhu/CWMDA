# Monocle3 拟时序分析

基于 [Monocle3](https://cole-trapnell-lab.github.io/monocle3/) 的单细胞轨迹推断工具，支持继承 Seurat UMAP 嵌入、自动分区、graph_test 和共表达模块分析。

## 与 Monocle2 的区别

| 特性 | Monocle2 | Monocle3 |
|------|----------|----------|
| 降维方法 | DDRTree（内部） | **继承 Seurat UMAP**（支持 Harmony） |
| 分区 | 无 | 自动 partition |
| 轨迹基因 | differentialGeneTest (~Pseudotime) | **graph_test (Moran's I)** |
| 分支分析 | BEAM | - |
| 共表达模块 | - | **find_gene_modules** |
| 适用场景 | 小数据集、需要 BEAM 分支分析 | 大数据集、批次校正后的分析 |

## 功能

- 继承 Seurat 的 UMAP/Harmony 嵌入，轨迹与聚类结果一致
- 自动检测不连通细胞群并独立构建轨迹（partition）
- 基于 Moran's I 空间自相关发现沿轨迹变化的基因
- 自动聚类轨迹基因为共表达模块
- 支持按细胞类型自动选择轨迹起点

## 输入

Seurat RDS 对象，需包含：
- `@assays$RNA` 的 counts 层
- `@meta.data` 中的细胞类型注释列
- UMAP 降维结果（`@reductions$umap`）

## 用法

```bash
# 基础分析
Rscript monocle3.R -i seurat_immune.rds -o ./results --celltype_col celltype

# 指定起始细胞类型和分组
Rscript monocle3.R -i seurat_immune.rds -o ./results \
  --celltype_col celltype \
  --group_col condition \
  --root_type "Naive T"

# 大数据集下采样
Rscript monocle3.R -i seurat_immune.rds -o ./results \
  --celltype_col celltype \
  --subsample_prop 0.2 \
  --sample_col orig.ident

# 查看帮助
Rscript monocle3.R --help
```

## 核心参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--input` | **必需** | Seurat RDS 文件 |
| `--outdir` | `./monocle3_results` | 输出目录 |
| `--celltype_col` | `celltype` | 细胞类型列名 |
| `--group_col` | | 分组列名（留空跳过分组可视化） |
| `--umap_key` | `umap` | UMAP reduction 名称 |
| `--root_type` | | 起始细胞类型（留空=自动） |
| `--close_loop` | `false` | 闭合环路 |
| `--subsample_prop` | `1.0` | 下采样比例 |
| `--qval_cutoff` | `0.05` | graph_test q-value 阈值 |
| `--morans_i_cutoff` | `0.05` | Moran's I 筛选阈值 |
| `--resolution` | `0.01` | 模块聚类分辨率 |
| `--workers` | `4` | 并行核心数 |

## 输出文件

### 轨迹可视化

| 文件 | 说明 |
|------|------|
| `trajectory_celltype.png` | 按细胞类型着色 |
| `trajectory_pseudotime.png` | Pseudotime 着色 |
| `trajectory_partition.png` | Partition 着色 |
| `trajectory_group.png` | 按分组着色（需 `--group_col`） |
| `trajectory_combined.png` | 组合图 |

### Pseudotime 分布

| 文件 | 说明 |
|------|------|
| `pseudotime_ridge.png` | 各细胞类型山脊图 |
| `pseudotime_density.png` | 分组密度图（需 `--group_col`） |
| `pseudotime_density_facet.png` | 细胞类型×分组分面密度图 |

### 基因分析

| 文件 | 说明 |
|------|------|
| `graph_test_all.csv` | graph_test 全部结果 |
| `graph_test_significant.csv` | 显著轨迹基因（筛选后） |
| `top_genes_umap.png` | Top6 基因 UMAP 表达 |
| `genes_in_pseudotime.png` | Top10 基因沿 Pseudotime 趋势 |
| `gene_modules.csv` | 共表达模块分配表 |
| `gene_modules_heatmap.png` | 模块×细胞类型 热图 |
| `gene_modules_heatmap_by_group.png` | 模块×(细胞类型\|分组) 热图 |
| `monocle3_cds.rds` | Monocle3 CDS 对象 |

## 分析流程

```
加载 Seurat RDS → 下采样(可选) → 构建 CDS → preprocess_cds (PCA)
→ 转移 Seurat UMAP → cluster_cells → learn_graph
→ 自动选择 root → order_cells → 轨迹可视化
→ graph_test (Moran's I) → find_gene_modules → 保存结果
```

## 常见问题

**Q: 如何确定 root_type？**
先不指定运行一次，查看 `trajectory_celltype.png` 确定合适的起始细胞类型后重新运行。

**Q: graph_test 显著基因过少？**
放宽 `--qval_cutoff`（如 0.1）或降低 `--morans_i_cutoff`（如 0.01）。

**Q: 运行时间太长？**
使用 `--subsample_prop 0.2` 下采样，或减少 `--workers`。`graph_test` 是最耗时的步骤。

**Q: 所有细胞的 Pseudotime 都是 Inf？**
说明 root 节点所在的 partition 不包含其他 partition 的细胞。检查 `trajectory_partition.png`，确保 root 细胞类型与目标轨迹在同一 partition 中。

## 环境要求

```r
# CRAN
install.packages(c("optparse", "ggplot2", "patchwork", "dplyr", "tidyr",
                    "ggridges", "viridis", "pheatmap", "Seurat"))

# Bioconductor
BiocManager::install("monocle3")
```

## 参考文献

- Cao et al., The single-cell transcriptional landscape of mammalian organogenesis, *Nature*, 2019
- Trapnell et al., The dynamics and regulators of cell fate decisions are revealed by pseudotemporal ordering of single cells, *Nature Biotechnology*, 2014
