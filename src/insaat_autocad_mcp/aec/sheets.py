"""Sheets at a real paper size and scale, shared by the file and live engines."""

import math
from contextlib import suppress

from ezdxf import units
from ezdxf.math import BoundingBox2d

from ..fields import check_fields
from .renderer import extents

PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}
SCALES = (1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 200, 250, 500, 1000, 2000, 5000)
MARGIN = 10
FIELDS = ("name", "paper", "portrait", "scale", "center", "plot_style", "title_block", "attributes")


def resolve(spec, code, box):
    """Return page size, scale and the model point at the middle of the page, or say what fits."""
    check_fields(spec, "sheet", optional=FIELDS)
    paper = str(spec.get("paper", "A3")).upper()
    if paper not in PAPER:
        raise ValueError(f"sheet: unknown paper {paper!r}. Use {', '.join(PAPER)}")
    if not code:
        raise ValueError("The drawing does not state its unit, so it has no true scale")
    if not all(map(math.isfinite, box)) or box[0] > box[2] or max(map(abs, box)) > 1e15:
        raise ValueError("The drawing has nothing to put on a sheet")
    width, height = PAPER[paper][::-1] if spec.get("portrait", False) else PAPER[paper]
    mm = units.conversion_factor(code, units.MM)
    need = [(box[i + 2] - box[i]) * mm for i in (0, 1)]
    room = (width - 2 * MARGIN, height - 2 * MARGIN)
    fits = next((s for s in SCALES if all(n / s <= r for n, r in zip(need, room))), None)
    scale = spec.get("scale", fits)
    if scale is None:
        raise ValueError(f"The drawing does not fit {paper}. Give a center and scale for one part")
    scale = float(scale)
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("sheet: scale is the number after 1:, such as 100")
    if "center" not in spec and any(n / scale > r + 0.5 for n, r in zip(need, room)):
        raise ValueError(
            f"At 1:{scale:g} the drawing needs {need[0] / scale:.0f} x {need[1] / scale:.0f} mm and "
            f"{paper} leaves {room[0]} x {room[1]}. "
            + (f"1:{fits} fits. " if fits else "")
            + "Or use larger paper, or give a center to show one part"
        )
    x, y = spec.get("center", ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
    return {
        "paper": paper,
        "size": (width, height),
        "scale": scale,
        "center": (float(x), float(y)),
        "mm": mm,
        "view": room,
    }


def sheet_name(spec, existing):
    name = str(spec.get("name", "")).strip()
    if not name or len(name) > 80 or any(c in '<>/\\":;?*|,=`' for c in name):
        raise ValueError("sheet: give a name such as A-101, without special characters")
    if name.casefold() in {n.casefold() for n in existing}:
        raise ValueError(f"A sheet named {name} already exists. Choose a new name")
    return name


def summary(name, page):
    return {
        "sheet": name,
        "paper": page["paper"],
        "size_mm": list(page["size"]),
        "scale": f"1:{page['scale']:g}",
        "center": list(page["center"]),
    }


def create_sheet(doc, spec):
    page = resolve(spec, doc.units, extents(doc.modelspace()))
    name = sheet_name(spec, doc.layout_names())
    block = spec.get("title_block")
    if block and block not in doc.blocks:
        raise ValueError(f"Unknown title block {block!r}")
    if spec.get("attributes") and not block:
        raise ValueError("sheet: attributes need a title_block")
    layout = doc.layouts.new(name)
    layout.page_setup(size=page["size"], margins=(0, 0, 0, 0), units="mm")
    if spec.get("plot_style"):
        layout.dxf_layout.dxf.current_style_sheet = spec["plot_style"]
    if "CADAIF-VIEWPORT" not in doc.layers:
        doc.layers.add("CADAIF-VIEWPORT").dxf.plot = 0
    view = layout.add_viewport(
        center=(page["size"][0] / 2, page["size"][1] / 2),
        size=page["view"],
        view_center_point=page["center"],
        view_height=page["view"][1] * page["scale"] / page["mm"],
        status=2,
        dxfattribs={"layer": "CADAIF-VIEWPORT"},
    )
    view.dxf.flags |= 0x4000  # Locked, so that zooming cannot change the scale.
    if block:
        insert_block(layout, block, (0, 0), spec.get("attributes", {}))
    return summary(name, page)


def insert_block(layout, name, at, attributes, **attribs):
    known = {a.dxf.tag for a in layout.doc.blocks.get(name).attdefs()}
    unknown = set(attributes) - known
    if unknown:
        raise ValueError(
            f"Block {name} has no attribute {', '.join(sorted(unknown))}. "
            f"It has {', '.join(sorted(known)) or 'none'}"
        )
    return layout.add_blockref(name, at, dxfattribs=attribs).add_auto_attribs(
        {k: str(v) for k, v in attributes.items()}
    )


def pdf(doc, layout=None, spec=None):
    """Plot a sheet at its paper size, or model space at a chosen scale."""
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing import layout as pages
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.addons.drawing.pymupdf import PyMuPdfBackend

    if layout is not None:
        names = [n for n in doc.layout_names() if n != "Model"]
        name = next((n for n in names if n.casefold() == layout.casefold()), None)
        if not name:
            raise ValueError(f"No sheet named {layout}. Sheets: {', '.join(names) or 'none'}")
        space = doc.layouts.get(name)
        paper = pages.Page.from_dxf_layout(space)
        size = (paper.width_in_mm, paper.height_in_mm)
        unit = 25.4 if space.dxf_layout.dxf.get("plot_paper_units", 1) == 0 else 1
        low, high = space.get_paper_limits()
        box = BoundingBox2d([low, high])
        style = space.dxf_layout.dxf.get("current_style_sheet", "")
        meta = {"sheet": name, "size_mm": [round(v, 1) for v in size]}
    else:
        space = doc.modelspace()
        page = resolve(spec, doc.units, extents(space))
        used = {"name", "title_block", "attributes"} & spec.keys()
        if used:
            raise ValueError(f"sheet: use create_sheet first for {', '.join(sorted(used))}")
        size, unit = page["size"], page["mm"] / page["scale"]
        (x, y), half = page["center"], [v / unit / 2 for v in size]
        box = BoundingBox2d([(x - half[0], y - half[1]), (x + half[0], y + half[1])])
        style = spec.get("plot_style") or ""
        meta = summary("Model", page)
    config = Configuration(
        background_policy=BackgroundPolicy.WHITE,
        color_policy=ColorPolicy.BLACK if "monochrome" in style.lower() else ColorPolicy.COLOR,
    )
    backend = PyMuPdfBackend()
    Frontend(RenderContext(doc), backend, config=config).draw_layout(space)
    data = backend.get_pdf_bytes(
        pages.Page(*size, pages.Units.mm, pages.Margins.all(0)),
        settings=pages.Settings(fit_page=False, scale=unit),
        render_box=box,
    )
    if style and "monochrome" not in style.lower():
        meta["note"] = f"{style} is an AutoCAD plot style. Plot live to apply it."
    return data, meta


def page_size(data):
    """Width and height in millimetres of the first page."""
    import pymupdf

    with suppress(RuntimeError, ValueError), pymupdf.open(stream=data) as file:
        return [round(v * 25.4 / 72, 1) for v in (file[0].rect.width, file[0].rect.height)]
    return None
