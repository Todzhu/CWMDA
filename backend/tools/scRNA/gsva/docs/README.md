# GSVA

输入 .rds/.qs Seurat，要求原始RNA counts及至少两个有效分组。每细胞进行1万counts归一化，组内取线性均值后log1p，再用Gaussian GSVA。保留原始组标签，不通过Seurat自动改名。groupA/groupB必须是两个实际存在且不同的分组。

每组只有一个平均表达向量，没有独立生物学重复，因此仅输出描述性GSVA分数及 groupA-groupB 评分差值；不计算limma t值、P值或FDR。差值不是表达logFC。将来增加样本级推断时需显式设计生物学重复及配对关系。

热图显示最多50个高方差通路的原始分数，全部分数和基因集匹配数保存在CSV。新版差值图为 gsva_score_difference.png，历史任务产物不改写。

## 固定依赖

在R4.3环境执行 `Rscript install_dependencies.R`。依赖仅安装到本工具 .R-library，禁止更新共享环境；固定GSVA 1.50.5、msigdbr 26.1.1、GSEABase 1.64.0、annotate 1.80.0、babelgene 22.9。

初始化预缓存人/鼠 H、C2、C5、C7、C8 集合到data/，分析运行无需联网。MSigDB为2026.1.Hs；小鼠沿用人类集合的同源基因映射，并非鼠原生集合。输出interpretation.txt记录数据库版本及限制。

所有工具保存 effective_parameters.json、session_info.txt，任务执行器另外保存 run_manifest.json。
