# ROE

读取 XLSX/XLS 工作簿或 CSV/TSV/TXT；旧版以 .xls 命名的制表符文本按文件签名识别。细胞类型列和分组列不得相同。缺失标签记录从计算中排除，排除数量写入 input_qc.csv。

ROE = observed / expected，expected = 行总数 × 列总数 / 全部纳入细胞数。observed_counts.csv 保留分母来源，ROE.csv 为结果；ROE.xls 保留历史兼容。一个分组时 ROE 恒为1并提示。

+、++ 等符号是 ROE 数值区间，不是统计显著性。结果为汇总细胞层面的描述，不替代患者级重复检验。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。
