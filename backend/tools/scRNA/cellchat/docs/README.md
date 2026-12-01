# CellChat

输入 Seurat 的 RNA 归一化 data 层，兼容多层合并；缺少 data 时从经过校验的原始 counts 做 LogNormalize。细胞类型和分组标签不得缺失。workers 限制1–8。

单组模式导出配受体、通路表和CellChat对象。ComplexHeatmap返回值显式 draw，确保热图真正写入文件。

指定 group_col 时要求恰好两组。按组名字典序固定顺序，差异为第二组减第一组，映射保存在 comparison_groups.csv。不同细胞组成先 liftCellChat 再合并。组文件用group1/group2命名，避免标签中的斜杠改变路径。

比较为汇总表达推断；信息流排名不执行将通讯对当生物学重复的组间显著性检验。CellChat候选通讯不能作为已验证的因果机制。按实际模式显示/下载存在的产物，必要对象缺失时任务失败。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。
