# Monocle2

输入含原始 RNA counts 的 Seurat RDS，兼容 Seurat 5 多层 counts。groupby 用于排序基因检验，需至少两个有效分组。下采样时要求 sample_col 存在。

DDRTree 输出二维轨迹。旧 num_dim 被上游自动参数选择忽略，现从界面隐藏，仅接受旧任务参数兼容。ncores 与 beam_cores 各限制1–8。root_state 必须存在于当前轨迹；根选择仍需生物学依据。

BEAM 使用 cds@auxOrderingData[["DDRTree"]]$branch_points 校验分支点；不再按 State 数估计，也不把非法编号悄悄替换成1。没有分支时记录警告并跳过。热图聚类数不会超过实际基因数。

差异与BEAM TSV导出显式 gene_id，避免行名造成列错位。BEAM关闭或无可画结果时不要求相应图像。轨迹和基因关联不能单独证明细胞转分化方向。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。
