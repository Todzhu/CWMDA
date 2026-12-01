from __future__ import annotations

import re
from pathlib import Path
from typing import Any


class ScanpyArtifactMixin:
    plot_palette = [
        '#3B82F6', '#EF4444', '#22C55E', '#F97316', '#8B5CF6', '#14B8A6',
        '#EAB308', '#EC4899', '#64748B', '#06B6D4', '#84CC16', '#F43F5E',
        '#A855F7', '#10B981', '#F59E0B', '#6366F1', '#D946EF', '#0EA5E9',
        '#65A30D', '#B91C1C', '#7C3AED', '#0F766E', '#B45309', '#BE185D',
        '#475569', '#0891B2', '#4D7C0F', '#C2410C', '#6D28D9', '#047857',
    ]

    def _apply_plot_style(self, plt) -> None:
        plt.rcParams.update({
            'axes.edgecolor': '#D7DEE8',
            'axes.labelcolor': '#263445',
            'axes.linewidth': 0.8,
            'axes.titlecolor': '#111827',
            'axes.titlesize': 11,
            'axes.titleweight': 'semibold',
            'figure.facecolor': '#FFFFFF',
            'font.family': 'DejaVu Sans',
            'font.size': 10,
            'legend.fontsize': 8,
            'savefig.facecolor': '#FFFFFF',
            'xtick.color': '#64748B',
            'ytick.color': '#64748B',
        })

    @staticmethod
    def _natural_sort_key(value: Any) -> list[Any]:
        return [int(part) if part.isdigit() else part.lower() for part in re.split(r'(\d+)', str(value))]
    def _category_palette(self, categories: list[Any]) -> dict[Any, str]:
        return {
            category: self.plot_palette[index % len(self.plot_palette)]
            for index, category in enumerate(categories)
        }

    @staticmethod
    def _embedding_point_size(cell_count: int) -> float:
        if cell_count <= 0:
            return 6
        return max(1.2, min(10, 90000 / cell_count))

    @staticmethod
    def _embedding_key(basis: str) -> str:
        return f'X_{basis.lower()}'

    @staticmethod
    def _embedding_axis_label(basis: str, index: int) -> str:
        label = 't-SNE' if basis.lower() == 'tsne' else basis.upper()
        return f'{label} {index}'

    def _style_embedding_axis(self, ax, basis: str, title: str | None) -> None:
        ax.set_title(title or '', loc='left', pad=8)
        ax.set_xlabel(self._embedding_axis_label(basis, 1), labelpad=4)
        ax.set_ylabel(self._embedding_axis_label(basis, 2), labelpad=4)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_aspect('equal', adjustable='datalim')

    @staticmethod
    def _is_categorical_series(values) -> bool:
        """Treat category, object, StringDtype, and boolean columns as categorical."""
        import pandas as pd

        return not (pd.api.types.is_numeric_dtype(values) and not pd.api.types.is_bool_dtype(values))

    def _plot_category_embedding(
        self,
        ax,
        coords,
        values,
        basis: str,
        title: str | None,
        on_data: bool = False,
        legend: bool = True,
        *,
        categories: list[Any] | None = None,
        palette: dict[Any, str] | None = None,
        xlim: tuple[float, float] | None = None,
        ylim: tuple[float, float] | None = None,
        point_size: float | None = None,
    ) -> None:
        np = self._numpy()
        if categories is None:
            categories = sorted([value for value in values.dropna().unique().tolist()], key=self._natural_sort_key)
        if palette is None:
            palette = self._category_palette(categories)
        effective_size = self._embedding_point_size(len(values)) if point_size is None else point_size
        for category in categories:
            mask = (values == category).to_numpy(dtype=bool, na_value=False) if hasattr(values, 'to_numpy') else (values == category)
            if not mask.any():
                continue
            ax.scatter(
                coords[mask, 0],
                coords[mask, 1],
                s=effective_size,
                c=palette[category],
                alpha=0.86,
                linewidths=0,
                label=str(category),
                rasterized=True,
            )
        if on_data:
            try:
                import matplotlib.patheffects as path_effects
                for category in categories:
                    mask = (values == category).to_numpy(dtype=bool, na_value=False) if hasattr(values, 'to_numpy') else (values == category)
                    if not mask.any():
                        continue
                    xy = coords[mask, :]
                    text = ax.text(
                        float(np.median(xy[:, 0])),
                        float(np.median(xy[:, 1])),
                        str(category),
                        ha='center',
                        va='center',
                        fontsize=9,
                        fontweight='bold',
                        color='#111827',
                    )
                    text.set_path_effects([path_effects.Stroke(linewidth=3, foreground='white'), path_effects.Normal()])
            except Exception:
                pass
        elif legend and len(categories) <= 30:
            ax.legend(
                title=title if title and len(title) < 24 else None,
                bbox_to_anchor=(1.02, 1),
                borderaxespad=0,
                frameon=False,
                loc='upper left',
                markerscale=3,
                ncol=1 if len(categories) <= 18 else 2,
            )
        self._style_embedding_axis(ax, basis, title)
        if xlim is not None:
            ax.set_xlim(xlim)
        if ylim is not None:
            ax.set_ylim(ylim)

    def _plot_continuous_embedding(self, ax, coords, values, basis: str, title: str | None, cmap: str = 'viridis') -> None:
        np = self._numpy()
        value_array = np.asarray(values, dtype=float)
        order = np.argsort(value_array)
        scatter = ax.scatter(
            coords[order, 0],
            coords[order, 1],
            s=self._embedding_point_size(len(value_array)),
            c=value_array[order],
            cmap=cmap,
            alpha=0.9,
            linewidths=0,
            rasterized=True,
        )
        cbar = ax.figure.colorbar(scatter, ax=ax, fraction=0.046, pad=0.02)
        cbar.outline.set_visible(False)
        cbar.ax.tick_params(labelsize=8, length=0)
        self._style_embedding_axis(ax, basis, title)

    def _plot_embedding(
        self,
        adata,
        basis: str,
        color: str,
        path_without_suffix: Path,
        title: str | None = None,
        on_data: bool = False,
        width: float = 6,
        height: float = 5,
    ) -> None:
        plt = self._pyplot()
        self._apply_plot_style(plt)
        embedding_key = self._embedding_key(basis)
        if embedding_key not in adata.obsm or color not in adata.obs:
            return
        fig, ax = plt.subplots(figsize=(width, height))
        coords = adata.obsm[embedding_key]
        values = adata.obs[color]
        if self._is_categorical_series(values):
            self._plot_category_embedding(ax, coords, values, basis, title or color, on_data=on_data)
        else:
            self._plot_continuous_embedding(ax, coords, values, basis, title or color)
        self._save_fig(plt, path_without_suffix, width=width, height=height)

    def _plot_embedding_grid(
        self,
        adata,
        basis: str,
        colors: list[str],
        path_without_suffix: Path,
        titles: list[str] | None = None,
        on_data: set[str] | None = None,
        width: float = 10,
        height: float = 5,
        ncols: int = 2,
    ) -> None:
        plt = self._pyplot()
        self._apply_plot_style(plt)
        embedding_key = self._embedding_key(basis)
        colors = [color for color in colors if color in adata.obs and embedding_key in adata.obsm]
        if not colors:
            return
        np = self._numpy()
        ncols = min(ncols, len(colors))
        nrows = int(np.ceil(len(colors) / ncols))
        fig, axes = plt.subplots(nrows=nrows, ncols=ncols, figsize=(width, height), squeeze=False)
        coords = adata.obsm[embedding_key]
        title_map = {color: (titles[index] if titles and index < len(titles) else color) for index, color in enumerate(colors)}
        for index, color in enumerate(colors):
            ax = axes[index // ncols][index % ncols]
            values = adata.obs[color]
            if self._is_categorical_series(values):
                self._plot_category_embedding(
                    ax,
                    coords,
                    values,
                    basis,
                    title_map[color],
                    on_data=bool(on_data and color in on_data),
                    legend=False,
                )
            else:
                self._plot_continuous_embedding(ax, coords, values, basis, title_map[color])
        for index in range(len(colors), nrows * ncols):
            axes[index // ncols][index % ncols].set_axis_off()
        fig.subplots_adjust(wspace=0.15, hspace=0.25)
        self._save_fig(plt, path_without_suffix, width=width, height=height)

    def _plot_split_embedding(
        self,
        adata,
        basis: str,
        color: str,
        split_by: str,
        path_without_suffix: Path,
        on_data: bool = False,
    ) -> None:
        embedding_key = self._embedding_key(basis)
        if embedding_key not in adata.obsm or split_by not in adata.obs or color not in adata.obs:
            return
        groups = sorted(
            adata.obs[split_by].dropna().drop_duplicates().tolist(),
            key=self._natural_sort_key,
        )
        if len(groups) <= 1:
            return
        plt = self._pyplot()
        np = self._numpy()
        self._apply_plot_style(plt)

        # Compute global categories, palette, and coordinate bounds so every panel is directly comparable.
        all_categories = sorted(
            [value for value in adata.obs[color].dropna().unique().tolist()],
            key=self._natural_sort_key,
        )
        global_palette = self._category_palette(all_categories)
        all_coords = np.asarray(adata.obsm[embedding_key], dtype=float)
        x_min, x_max = float(np.nanmin(all_coords[:, 0])), float(np.nanmax(all_coords[:, 0]))
        y_min, y_max = float(np.nanmin(all_coords[:, 1])), float(np.nanmax(all_coords[:, 1]))
        x_pad = max((x_max - x_min) * 0.05, 0.5)
        y_pad = max((y_max - y_min) * 0.05, 0.5)
        xlim = (x_min - x_pad, x_max + x_pad)
        ylim = (y_min - y_pad, y_max + y_pad)
        point_size = self._embedding_point_size(int(adata.n_obs))

        fig, axes = plt.subplots(nrows=1, ncols=len(groups), figsize=(len(groups) * 5, 5), squeeze=False)
        row_axes = axes[0]
        for index, group in enumerate(groups):
            subset = adata[adata.obs[split_by] == group]
            self._plot_category_embedding(
                row_axes[index],
                subset.obsm[embedding_key],
                subset.obs[color],
                basis,
                str(group),
                on_data=on_data,
                legend=False,
                categories=all_categories,
                palette=global_palette,
                xlim=xlim,
                ylim=ylim,
                point_size=point_size,
            )
        if not on_data and all_categories and len(all_categories) <= 30:
            from matplotlib.lines import Line2D

            handles = [
                Line2D(
                    [0],
                    [0],
                    marker='o',
                    color='none',
                    markerfacecolor=global_palette[category],
                    markersize=6,
                    label=str(category),
                )
                for category in all_categories
            ]
            row_axes[-1].legend(
                handles=handles,
                title=color if len(color) < 24 else None,
                bbox_to_anchor=(1.02, 1),
                borderaxespad=0,
                frameon=False,
                loc='upper left',
                ncol=1 if len(all_categories) <= 18 else 2,
            )
        self._save_fig(plt, path_without_suffix, width=len(groups) * 5, height=5)

    def _save_fig(self, plt, path_without_suffix: Path, width: float = 5, height: float = 5) -> None:
        path_without_suffix.parent.mkdir(parents=True, exist_ok=True)
        plt.tight_layout()
        try:
            plt.gcf().set_size_inches(width, height)
        except Exception:
            pass
        plt.savefig(path_without_suffix.with_suffix('.png'), bbox_inches='tight', pad_inches=0.1, dpi=300)
        plt.savefig(path_without_suffix.with_suffix('.pdf'), bbox_inches='tight', pad_inches=0.1)
        plt.close(plt.gcf())
