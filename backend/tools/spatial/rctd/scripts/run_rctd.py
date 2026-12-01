#!/usr/bin/env python3
"""
RCTD-py 空间转录组解卷积 — BioCloud 包装脚本

接收 r_script_runner.py 的 --key value 参数，调用 rctd-py API，
输出 H5AD/CSV/PNG 到 --outdir。
"""

import argparse
import os
import sys
import warnings

warnings.filterwarnings("ignore")


def parse_args():
    parser = argparse.ArgumentParser(description="RCTD 空间转录组解卷积")
    # 输入文件（由 input_schema 的 key 决定）
    parser.add_argument("--spatial", required=True, help="空间转录组 H5AD 文件路径")
    parser.add_argument("--reference", required=True, help="参考 scRNA-seq H5AD 文件路径")
    # 核心参数
    parser.add_argument("--mode", default="doublet", choices=["full", "doublet", "multi"],
                        help="解卷积模式")
    parser.add_argument("--cell_type_col", default="cell_type",
                        help="参考数据中细胞类型注释列名")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"],
                        help="计算设备")
    # 高级参数
    parser.add_argument("--batch_size", type=int, default=10000, help="GPU batch size")
    parser.add_argument("--umi_min", type=int, default=100, help="最小 UMI 阈值")
    parser.add_argument("--umi_max", type=int, default=20000000, help="最大 UMI 阈值")
    parser.add_argument("--cell_min", type=int, default=25, help="每种细胞类型最少细胞数")
    parser.add_argument("--n_max_cells", type=int, default=10000, help="每种细胞类型最大采样数")
    parser.add_argument("--gene_cutoff", type=float, default=0.000125, help="基因表达阈值")
    parser.add_argument("--fc_cutoff", type=float, default=0.5, help="Fold-change 阈值")
    parser.add_argument("--max_multi_types", type=int, default=4, help="multi 模式最大细胞类型数")
    # 可视化参数
    parser.add_argument("--dpi", type=int, default=300, help="图片分辨率")
    parser.add_argument("--fig_width", type=float, default=12, help="图片宽度（英寸）")
    parser.add_argument("--fig_height", type=float, default=8, help="图片高度（英寸）")
    # 输出
    parser.add_argument("--outdir", required=True, help="输出目录")
    return parser.parse_args()


def run_deconvolution(args):
    """执行 RCTD 解卷积"""
    import anndata
    import numpy as np
    import pandas as pd
    from rctd import Reference, RCTDConfig, run_rctd

    print(f"[RCTD] 加载空间数据: {args.spatial}")
    spatial = anndata.read_h5ad(args.spatial)
    print(f"  => {spatial.n_obs} spots × {spatial.n_vars} genes")

    print(f"[RCTD] 加载参考数据: {args.reference}")
    ref_adata = anndata.read_h5ad(args.reference)
    print(f"  => {ref_adata.n_obs} cells × {ref_adata.n_vars} genes")

    # 检查 cell_type_col 是否存在
    if args.cell_type_col not in ref_adata.obs.columns:
        available = ", ".join(ref_adata.obs.columns[:20].tolist())
        raise ValueError(
            f"列 '{args.cell_type_col}' 不存在于参考数据 .obs 中。可用列: {available}"
        )

    n_types = ref_adata.obs[args.cell_type_col].nunique()
    print(f"  => {n_types} 种细胞类型 (列: {args.cell_type_col})")

    # 构建 Reference
    print("[RCTD] 构建参考 Reference 对象...")
    reference = Reference(
        ref_adata,
        cell_type_col=args.cell_type_col,
        cell_min=args.cell_min,
        n_max_cells=args.n_max_cells,
    )

    # 构建 Config
    config = RCTDConfig(
        UMI_min=args.umi_min,
        gene_cutoff=args.gene_cutoff,
        fc_cutoff=args.fc_cutoff,
        MAX_MULTI_TYPES=args.max_multi_types,
    )

    # 执行解卷积
    print(f"[RCTD] 开始解卷积 (mode={args.mode}, device={args.device}, batch_size={args.batch_size})...")
    result = run_rctd(
        spatial,
        reference,
        mode=args.mode,
        config=config,
        batch_size=args.batch_size,
    )
    print("[RCTD] 解卷积完成！")

    return spatial, reference, result


def save_results(args, spatial, reference, result):
    """保存结果文件"""
    import anndata
    import numpy as np
    import pandas as pd

    outdir = args.outdir
    os.makedirs(outdir, exist_ok=True)

    # 1. 权重矩阵 CSV
    weights = result.weights  # numpy array (N × K)
    cell_type_names = result.cell_type_names
    weights_df = pd.DataFrame(
        weights,
        index=spatial.obs_names,
        columns=cell_type_names,
    )
    weights_csv_path = os.path.join(outdir, "weights.csv")
    weights_df.to_csv(weights_csv_path)
    print(f"[RCTD] 权重矩阵已保存: {weights_csv_path}")

    # 2. spot 分类信息
    spot_info = pd.DataFrame(index=spatial.obs_names)
    spot_info["dominant_type"] = weights_df.idxmax(axis=1)
    spot_info["max_weight"] = weights_df.max(axis=1)
    spot_info["converged"] = result.converged

    # doublet 模式额外信息
    if args.mode == "doublet" and hasattr(result, "spot_class"):
        spot_info["spot_class"] = result.spot_class
        spot_info["first_type"] = result.first_type
        spot_info["second_type"] = result.second_type

    # multi 模式额外信息
    if args.mode == "multi" and hasattr(result, "n_types"):
        spot_info["n_types"] = result.n_types

    spot_csv_path = os.path.join(outdir, "spot_class.csv")
    spot_info.to_csv(spot_csv_path)
    print(f"[RCTD] Spot 分类信息已保存: {spot_csv_path}")

    # 3. 将结果写入 AnnData 并保存
    spatial.obsm["rctd_weights"] = weights
    spatial.obs["rctd_dominant_type"] = spot_info["dominant_type"].values
    spatial.uns["rctd_mode"] = args.mode
    spatial.uns["rctd_cell_type_names"] = list(cell_type_names)

    h5ad_path = os.path.join(outdir, "rctd_result.h5ad")
    spatial.write_h5ad(h5ad_path)
    print(f"[RCTD] 结果 H5AD 已保存: {h5ad_path}")

    return weights_df, spot_info


def generate_plots(args, weights_df, spot_info, spatial):
    """生成可视化图片"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    outdir = args.outdir
    dpi = args.dpi
    fw, fh = args.fig_width, args.fig_height

    # ---- 1. 各细胞类型总体比例柱状图 ----
    print("[RCTD] 生成细胞类型比例柱状图...")
    mean_weights = weights_df.mean(axis=0).sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(fw, fh))
    colors = plt.cm.Set3(np.linspace(0, 1, len(mean_weights)))
    bars = ax.bar(range(len(mean_weights)), mean_weights.values, color=colors)
    ax.set_xticks(range(len(mean_weights)))
    ax.set_xticklabels(mean_weights.index, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Mean Weight")
    ax.set_title("Cell Type Proportions (RCTD)")
    plt.tight_layout()
    fig.savefig(os.path.join(outdir, "cell_type_proportions.png"), dpi=dpi)
    plt.close(fig)

    # ---- 2. 权重热图 ----
    print("[RCTD] 生成权重热图...")
    fig, ax = plt.subplots(figsize=(fw, fh))
    # 限制展示 spot 数量，避免热图过大
    n_show = min(500, len(weights_df))
    sample_idx = np.random.RandomState(42).choice(len(weights_df), n_show, replace=False)
    sample_idx.sort()
    heatmap_data = weights_df.iloc[sample_idx]
    im = ax.imshow(heatmap_data.values.T, aspect="auto", cmap="YlOrRd", interpolation="nearest")
    ax.set_yticks(range(len(heatmap_data.columns)))
    ax.set_yticklabels(heatmap_data.columns, fontsize=8)
    ax.set_xlabel(f"Spots (sampled {n_show}/{len(weights_df)})")
    ax.set_title("RCTD Weights Heatmap")
    plt.colorbar(im, ax=ax, label="Weight")
    plt.tight_layout()
    fig.savefig(os.path.join(outdir, "weights_heatmap.png"), dpi=dpi)
    plt.close(fig)

    # ---- 3. 主导细胞类型空间分布图 ----
    print("[RCTD] 生成空间分布图...")
    has_spatial = "spatial" in spatial.obsm
    if has_spatial:
        coords = spatial.obsm["spatial"]
        unique_types = spot_info["dominant_type"].unique()
        type_to_color = {t: plt.cm.tab20(i % 20) for i, t in enumerate(sorted(unique_types))}

        fig, ax = plt.subplots(figsize=(fw, fh))
        for ct in sorted(unique_types):
            mask = spot_info["dominant_type"] == ct
            ax.scatter(
                coords[mask, 0], coords[mask, 1],
                c=[type_to_color[ct]], label=ct, s=3, alpha=0.7
            )
        ax.set_title("Dominant Cell Type (Spatial)")
        ax.set_aspect("equal")
        ax.legend(bbox_to_anchor=(1.05, 1), loc="upper left", fontsize=6, markerscale=3)
        plt.tight_layout()
        fig.savefig(os.path.join(outdir, "dominant_type_spatial.png"), dpi=dpi)
        plt.close(fig)

        # ---- 4. 空间饼图（每个 spot 显示细胞类型比例）----
        # 对大数据集只绘制采样版本
        print("[RCTD] 生成空间饼图...")
        n_pie = min(300, len(weights_df))
        pie_idx = np.random.RandomState(42).choice(len(weights_df), n_pie, replace=False)

        fig, ax = plt.subplots(figsize=(fw, fh))
        ax.set_aspect("equal")

        # 确定饼图大小
        x_range = coords[:, 0].max() - coords[:, 0].min()
        y_range = coords[:, 1].max() - coords[:, 1].min()
        pie_size = min(x_range, y_range) / np.sqrt(n_pie) * 0.8

        for idx in pie_idx:
            w = weights_df.iloc[idx].values
            w_pos = np.maximum(w, 0)
            if w_pos.sum() == 0:
                continue
            w_norm = w_pos / w_pos.sum()
            # 只画比例 > 5% 的
            significant = w_norm > 0.05
            if not significant.any():
                continue

            cx, cy = coords[idx, 0], coords[idx, 1]
            colors_pie = [type_to_color.get(c, "gray") for c in weights_df.columns]

            wedges, _ = ax.pie(
                w_norm,
                colors=colors_pie,
                center=(cx, cy),
                radius=pie_size / 2,
                wedgeprops={"linewidth": 0.2, "edgecolor": "white"},
            )

        ax.set_title(f"Spatial Pie Chart (sampled {n_pie} spots)")
        ax.set_xlim(coords[:, 0].min() - pie_size, coords[:, 0].max() + pie_size)
        ax.set_ylim(coords[:, 1].min() - pie_size, coords[:, 1].max() + pie_size)
        plt.tight_layout()
        fig.savefig(os.path.join(outdir, "spatial_pie.png"), dpi=dpi)
        plt.close(fig)
    else:
        print("[RCTD] 警告: 空间数据中未找到 .obsm['spatial'] 坐标，跳过空间图。")
        # 创建占位图
        for name in ["dominant_type_spatial.png", "spatial_pie.png"]:
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.text(0.5, 0.5, "No spatial coordinates available",
                    ha="center", va="center", fontsize=14, color="gray")
            ax.set_axis_off()
            fig.savefig(os.path.join(outdir, name), dpi=dpi)
            plt.close(fig)

    print("[RCTD] 所有可视化已生成。")


def main():
    args = parse_args()

    print("=" * 60)
    print("RCTD-py 空间转录组解卷积")
    print("=" * 60)
    print(f"  空间数据:   {args.spatial}")
    print(f"  参考数据:   {args.reference}")
    print(f"  解卷积模式: {args.mode}")
    print(f"  设备:       {args.device}")
    print(f"  输出目录:   {args.outdir}")
    print("=" * 60)

    # 执行解卷积
    spatial, reference, result = run_deconvolution(args)

    # 保存结果
    weights_df, spot_info = save_results(args, spatial, reference, result)

    # 生成可视化
    generate_plots(args, weights_df, spot_info, spatial)

    print("\n[RCTD] 全部完成！")
    print(f"  输出文件: {os.listdir(args.outdir)}")


if __name__ == "__main__":
    main()
