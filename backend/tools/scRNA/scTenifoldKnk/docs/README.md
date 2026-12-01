# scTenifoldKnk

输入包含原始非负整数 RNA counts 的 Seurat RDS；兼容 Seurat 5 合并后的 counts 层。默认最多5000细胞、2000高变基因、4核心，上限8核心。过滤在稀疏矩阵上完成，稠密化前限制最多5000基因。目标基因须达到 min_cells。

nComp 对应网络构建的 nc_nComp（PC回归），不是张量分解维度。FDR 阈值同时用于表格筛选和图中参考线。FC 表示网络扰动距离倍数，不是表达量倍数。

完整结果 diff_regulation_all.csv 始终导出；显著结果为空时仍导出带表头的 diff_regulation_significant.csv。没有显著基因或有效边时允许省略排名/网络图。

默认示例为通过 counts 校验的 PBMC3K 600细胞子集。旧 humanSkin_demo.rds 非整数 counts 文件仅保留兼容历史路径，不再作为默认示例。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。


## 输入预检查

选择文件并填写目标基因后，页面会检查原始 RNA counts 中的检出细胞数、比例和总 counts。检查使用与正式脚本相同的细胞筛选和固定种子抽样规则；文件、目标基因或筛选参数改变后需要重新检查。提交接口会再次校验，不满足条件的请求不会创建分析任务。

加载 PBMC3K 示例时，仅在目标基因为空的情况下填入 `LYZ`；已填写的研究基因和阈值会保留。示例用于验证流程，正式研究应考虑细胞类型一致性及结果稳定性。

脚本在归一化与高变基因筛选之前执行相同检查，并保存 `input_check.json`。输入检查失败也会保存有效参数与会话信息，方便诊断。
