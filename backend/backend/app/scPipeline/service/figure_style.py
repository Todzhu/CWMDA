from __future__ import annotations


def apply_figure_style(*, frame: str = 'open', font: str | None = None, sizes: tuple[int, int, int] = (9, 8, 7)) -> None:
    """Apply the shared mechanics used by scPipeline scientific figures."""
    import matplotlib as mpl

    if frame not in {'open', 'boxed', 'none'}:
        raise ValueError(f'Unsupported figure frame: {frame}')

    base, secondary, tick = sizes
    boxed = frame == 'boxed'
    rc = {
        'font.family': 'sans-serif',
        'font.size': base,
        'axes.labelsize': base,
        'axes.titlesize': base,
        'legend.fontsize': secondary,
        'xtick.labelsize': tick,
        'ytick.labelsize': tick,
        'axes.linewidth': 0.6,
        'xtick.direction': 'out',
        'ytick.direction': 'out',
        'xtick.major.size': 3,
        'ytick.major.size': 3,
        'xtick.major.width': 0.6,
        'ytick.major.width': 0.6,
        'axes.spines.top': boxed,
        'axes.spines.right': boxed,
        'axes.spines.left': frame != 'none',
        'axes.spines.bottom': frame != 'none',
        'axes.grid': False,
        'legend.frameon': False,
        'figure.dpi': 200,
        'savefig.dpi': 300,
        'savefig.bbox': 'tight',
        'axes.titleweight': 'normal',
        'axes.titlelocation': 'left',
        'axes.labelweight': 'normal',
        'lines.linewidth': 1.2,
        'patch.linewidth': 0.6,
        'pdf.fonttype': 42,
        'ps.fonttype': 42,
    }
    if font:
        rc['font.sans-serif'] = [font, 'DejaVu Sans']
    mpl.rcParams.update(rc)
