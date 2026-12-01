#!/usr/bin/env python3
# preview_h5ad.py - 读取 H5AD 文件，提取 metadata 摘要并输出 JSON
# 用法: python preview_h5ad.py --input input.h5ad --output summary.json
# 输出格式与 preview_rds.R 完全一致

import argparse
import json
import sys

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()

    import anndata
    import numpy as np

    adata = anndata.read_h5ad(args.input)

    n_cells = adata.n_obs
    n_genes = adata.n_vars

    # 提取 layers/assays 信息
    assays = list(adata.layers.keys()) if adata.layers else []
    if hasattr(adata, 'X') and adata.X is not None:
        assays = ['X'] + assays

    # 提取 obs (metadata) 列摘要
    meta = adata.obs
    columns = []
    for col_name in meta.columns:
        col = meta[col_name]
        n_unique = col.nunique()
        values = None

        if col.dtype.name == 'category' or col.dtype == object:
            display_type = 'category'
            uniq = col.dropna().unique()
            examples = [str(x) for x in uniq[:8]]
            if n_unique <= 200:
                values = [str(x) for x in uniq]
        elif np.issubdtype(col.dtype, np.number):
            display_type = 'numeric'
            examples = f"range: [{col.min():.2f}, {col.max():.2f}]"
        elif np.issubdtype(col.dtype, np.bool_):
            display_type = 'category'
            uniq = col.dropna().unique()
            examples = [str(x) for x in uniq[:8]]
            if n_unique <= 200:
                values = [str(x) for x in uniq]
        else:
            display_type = str(col.dtype)
            examples = [str(x) for x in col.unique()[:5]]

        columns.append({
            'name': col_name,
            'type': display_type,
            'n_unique': int(n_unique),
            'examples': examples,
            'values': values,
        })

    result = {
        'n_cells': int(n_cells),
        'n_genes': int(n_genes),
        'assays': assays,
        'n_columns': len(columns),
        'columns': columns,
    }

    with open(args.output, 'w') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"Preview generated: {args.output}")

if __name__ == '__main__':
    main()
