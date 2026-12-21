"""Read-only discovery. Recipes that edit a drawing compile to reviewable batch data."""

import math

from ..security import clean_text
from .standards import PRESETS

RECIPES = {
    "revision_cloud": "Scalloped revision cloud around bbox [xmin,ymin,xmax,ymax].",
    "batch_titleblock_update": "Update matching title block inserts. Supply attributes such as {REV: R1} and optional name.",
    "sheet_index": "Read sheet numbers, revisions and project names from title blocks in all layouts.",
    "mep_route": "Pipe or cable polyline through points, optional layer.",
    "pid_valve": "Draw a P&ID isolation valve symbol at center with width and optional layer.",
}


def catalog(doc, action, query, params, lang):
    if action == "search":
        return {k: v for k, v in RECIPES.items() if query.casefold() in (k + " " + v).casefold()}
    if query not in RECIPES:
        raise ValueError("Search for a recipe first")
    if action == "describe":
        return {
            "name": query,
            "usage": RECIPES[query],
            "returns": "rows" if query == "sheet_index" else "operations for cad_script_exec",
        }
    if action != "invoke":
        raise ValueError("Use search, describe or invoke")
    layers = PRESETS["TR_INSAAT" if lang == "tr" else "AIA"]
    if query in ("sheet_index", "batch_titleblock_update"):
        rows = []
        for layout in doc.layouts:
            for e in layout.query("INSERT"):
                tags = {clean_text(a.dxf.tag): clean_text(a.dxf.text) for a in e.attribs}
                if (params.get("name") and params["name"] == e.dxf.name) or (
                    not params.get("name")
                    and (
                        "SHEET" in tags or any(w in e.dxf.name.lower() for w in ("title", "antet"))
                    )
                ):
                    rows.append(
                        {
                            "layout": clean_text(layout.name),
                            "handle": e.dxf.handle,
                            "attributes": tags,
                        }
                    )
        if query == "sheet_index":
            return {"rows": rows}
        ops = [
            {"action": "set_attributes", "handle": r["handle"], "attributes": params["attributes"]}
            for r in rows
        ]
    elif query == "revision_cloud":
        x, y, X, Y = params["bbox"]
        if x >= X or y >= Y:
            raise ValueError("Invalid cloud box")
        corners = [(x, y), (X, y), (X, Y), (x, Y)]
        pts = []
        for a, b in zip(corners, corners[1:] + corners[:1]):
            count = max(2, round(16 * math.dist(a, b) / max(X - x, Y - y)))
            pts.extend(
                [
                    [a[0] + (b[0] - a[0]) * i / count, a[1] + (b[1] - a[1]) * i / count, 0.42]
                    for i in range(count)
                ]
            )
        ops = [
            {
                "action": "create_polyline",
                "points": pts,
                "closed": True,
                "bulges": True,
                "layer": layers["revision"],
            }
        ]
    elif query == "mep_route":
        ops = [
            {
                "action": "create_polyline",
                "points": params["points"],
                "layer": params.get("layer", layers["pipe"]),
            }
        ]
    else:
        x, y = params["center"]
        r = params["width"] / 2
        ops = [
            {
                "action": "create_polyline",
                "layer": params.get("layer", layers["pipe"]),
                "points": [[x, y], [x + dx, y - r * 0.6], [x + dx, y + r * 0.6]],
                "closed": True,
            }
            for dx in (-r, r)
        ]
    return {
        "operations": ops,
        "stage": "preview",
        "next": "Review, then pass operations to cad_script_exec",
    }
