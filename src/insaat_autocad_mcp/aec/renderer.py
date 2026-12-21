import io
import math

from ezdxf import bbox as boxes

from ..config import configure_plotting


def extents(layout):
    box = boxes.extents(layout, fast=True)
    return (
        [box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y]
        if box.has_data
        else [0.0, 0.0, 1.0, 1.0]
    )


def render(doc, bbox=None, theme="light", layout="Model", fmt="png", dpi=180):
    configure_plotting()
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration, ImagePolicy
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    if theme not in ("dark", "light"):
        raise ValueError("Choose light or dark")
    space = doc.layouts.get(layout)
    limits = extents(space)
    x, y, X, Y = map(float, bbox if bbox is not None else limits)
    if not all(map(math.isfinite, (x, y, X, Y))) or (bbox is not None and (x >= X or y >= Y)):
        raise ValueError("Expected finite [xmin,ymin,xmax,ymax] with positive size")
    margin = 0 if bbox is not None else max(X - x, Y - y, 1) * 0.045
    paper = "#10263b" if theme == "dark" else "#ffffff"
    fig = Figure(figsize=(10, 7.5), dpi=dpi, facecolor=paper)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    config = Configuration(
        background_policy=BackgroundPolicy.CUSTOM,
        custom_bg_color=paper,
        image_policy=ImagePolicy.IGNORE,
        min_lineweight=0.38,
        lineweight_scaling=2.3,
    )
    Frontend(
        RenderContext(doc), MatplotlibBackend(ax, adjust_figure=False), config=config
    ).draw_layout(space)
    ax.set_xlim(x - margin, X + margin)
    ax.set_ylim(y - margin, Y + margin)
    ax.set_aspect("equal", adjustable="box")
    stream = io.BytesIO()
    fig.savefig(stream, format=fmt, dpi=dpi, facecolor=paper)
    fig.clear()
    return stream.getvalue(), {
        "extents": limits,
        "bbox": bbox,
        "layout": layout,
        "entity_count": len(space),
    }
