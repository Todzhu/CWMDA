# RCTD

实际入口为 scripts/rctd_deconvolution.R。输入：原始RNA counts参考Seurat RDS、空间H5AD；需要参考细胞类型列、空间样本列、有限二维坐标。H5AD obsm['spatial'] 经当前schard转换后通常为 Xspatial_ reduction，可通过coord_reduction指定。

当前前端及结果导出仅支持 doublet；full/multi的数据结构尚未接入，明确拒绝而不是套用doublet注释。并行核心数1–8，默认4。

结果按唯一barcode与原输入对齐。reject和未分类spot不计入比例分母。celltype_proportion.csv/png/pdf 按样本展示通过分类spot的第一类型占比，同一样本只能对应一个分组；每个非空样本比例和为100%。这不是混合细胞权重或真实细胞丰度。rctd_qc.csv记录总spot及纳入数。

所有spot被拒绝时保留空比例表、原始结果及质控，跳过比例图。导出metadata使用显式cell_id。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。
