from matplotlib import colormaps
from matplotlib.figure import Figure
from io import BytesIO
from maskhub.wafermap.form import COLORMAPS


def render_boxplot(values):
    """Render an SVG boxplot"""
    fig = Figure(figsize=(3, 60))
    ax = fig.subplots(1)
    try:
        ax.boxplot(values)
    except TypeError:
        pass
    ax.set_xticks([])
    buffer = BytesIO()
    fig.savefig(buffer, format="svg")
    buffer.seek(0)
    return buffer.read().decode("utf-8")


def render_colorbar(vmin, vmax, colormap_name, values):
    """Render a colorbar as SVG"""
    if (vmin is None or vmax is None) or isinstance(vmin, (list, str, dict)) or isinstance(vmax, (list, str, dict)):
        return None

    cmap = colormaps[colormap_name or COLORMAPS[0]]
    fig = Figure(figsize=(15, 0.5))
    ax = fig.subplots(1)
    data = [[vmin, vmax], [vmin, vmax]]
    buffer = (vmax - vmin) * 0.02
    ax.imshow(
        data,
        cmap=cmap,
        extent=[vmin, vmax, 0, 2],
        interpolation="bicubic",
        alpha=0.6,
        aspect="auto",
    )
    mp = dict(linestyle="-", linewidth=2, color="black")
    ax.boxplot(values, vert=False, widths=0.8, medianprops=mp, patch_artist=False)
    # bplot["boxes"][0].set_color("white")
    ax.scatter(values, [1 for i in range(len(values))], s=3, color="black")
    ax.set_xlim(vmax + buffer, vmin - buffer)
    ax.set_yticks([])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)

    fig.tight_layout(pad=0)
    buffer = BytesIO()
    fig.savefig(buffer, format="svg", transparent=True)
    buffer.seek(0)
    return buffer.read().decode("utf-8")
