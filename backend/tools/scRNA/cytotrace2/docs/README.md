# CytoTRACE2

输入 Seurat RDS 或官方 list(expression_data, annotation)。仅接受原始整数 RNA counts 和 gene symbol，不接受 Seurat log-normalized data 或直接使用 Ensembl ID。Seurat 5 多层 counts 会先合并。

species=auto 按基因符号推断；human/mouse 手动选择始终保留。用户应核对实际物种；选错物种可能导致基因匹配或模型计算失败。celltype_col 为可选可视化参数。并行核心数1–8，默认4。

输出显式 cell_id 的评分表、完整返回对象 cytotrace2_result.rds 和可用图像。安装版本1.0.0的 plotData 重新计算UMAP，并不复用输入对象的UMAP。分数是分化潜能预测，不是谱系或干性机制的实验证据。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。
