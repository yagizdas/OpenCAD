"""Active, saved Windows CAD documents only. No launching or application switching."""

import io
import math
import re
import subprocess
import sys
import tempfile
import threading
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

import ezdxf
from ezdxf import units
from ezdxf.math import Vec2, is_point_in_polygon_2d

from ..aec.sheets import page_size, resolve, sheet_name, summary
from . import message_filter
from .base import Result, earlier, step
from .entities import check_params, dimension_angle, dimension_readable, makes

try:
    from pythoncom import com_error
except ImportError:

    class com_error(Exception):
        """Stands in for the Windows error type elsewhere."""


PROGIDS = ("AutoCAD.Application", "ZWCAD.Application", "Gcad.Application", "GstarCAD.Application")
_sta = threading.local()


def discover():
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    for base in PROGIDS:
        for i in range(35, 19, -1):
            for suffix in ("", ".1", ".0", ".2"):
                name = f"{base}.{i}{suffix}"
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, name):
                        found.append(name)
                except OSError:
                    pass
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, base):
                found.append(base)
        except OSError:
            pass
    return found


def _running():
    """A CAD program that answers us. One with a drawing open comes first."""
    if sys.platform != "win32":
        return None
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return None
    if not getattr(_sta, "ready", False):
        pythoncom.CoInitialize()
        message_filter.install()
        _sta.ready = True
    empty = None
    for prog in discover():
        try:
            app = win32com.client.GetActiveObject(prog)
            if app.Documents.Count:
                return app
            empty = empty or app
        except (pythoncom.com_error, AttributeError):
            continue
    return empty


def connect():
    app = _running()
    try:
        return app if app and app.Documents.Count else None
    except (com_error, AttributeError):
        return None


def _programs():
    """Names of the CAD programs Windows is running, also those we may not talk to."""
    try:
        listed = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            check=False,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    names = [line.split(",")[0].strip('"').lower() for line in listed.splitlines()]
    return [n for n in names if n in ("acad.exe", "acadlt.exe", "zwcad.exe", "gcad.exe")]


def explain(ws):
    """Why live editing works or not right now, in words the user can act on."""
    if sys.platform != "win32":
        return "Live editing needs AutoCAD on Windows. CADAIF is running on another system."
    app = _running()
    if app is None:
        programs = _programs()
        if "acadlt.exe" in programs:
            return (
                "AutoCAD LT is running. It has no live connection without the optional plug-in: "
                "Setup help, then AutoCAD LT, in the CADAIF app."
            )
        if programs:
            return (
                "AutoCAD is running, but Windows does not let CADAIF reach it. Close any dialog in "
                "AutoCAD. If that does not help, close AutoCAD and open it normally, not with "
                "Run as administrator. The AI app must run as the same Windows user."
            )
        return "AutoCAD is not running on this computer. Open the drawing in AutoCAD first."
    folder = ws.config.root
    try:
        if not app.Documents.Count:
            return "AutoCAD is running with no drawing open. Its Start tab does not count."
        full = str(app.ActiveDocument.FullName)
        name = str(app.ActiveDocument.Name)
    except (com_error, AttributeError):
        return "AutoCAD is busy. Finish the current command or close its dialog, then try again."
    if not full or not Path(full).is_absolute():
        return f"The active drawing {name} has never been saved. Save it in {folder} first."
    try:
        ws.path(full)
    except (ValueError, PermissionError):
        return (
            f"The active drawing {name} is not in the CADAIF project folder, so it is left alone. "
            f"In AutoCAD, use Save As to put a copy in {folder} and keep that copy active."
        )
    return f"Connected. {name} is the active drawing and can be edited live."


PLOTTER = "DWG To PDF.pc3"
PROPERTIES = {
    "color": "Color",
    "layer": "Layer",
    "text": "TextString",
    "height": "Height",
    "linetype": "Linetype",
    "rotation": "Rotation",
    "radius": "Radius",
    "start": "StartPoint",
    "end": "EndPoint",
    "insert": "InsertionPoint",
    "center": "Center",
}
# The saved version we last copied for each drawing: file -> (stamp, backup path).
_backups = {}


@dataclass
class _Job:
    """What one live batch has done so far, for step references and clean-up."""

    makers: set = field(default_factory=set)
    made: dict = field(default_factory=dict)
    trail: list = field(default_factory=list)
    layers: dict = field(default_factory=dict)
    touched: bool = False


def _find(collection, name):
    try:
        return collection.Item(name)
    except com_error:
        return None


def _stamp(file):
    s = file.stat()
    return s.st_size, s.st_mtime_ns


def _number(value, positive=False):
    v = float(value)
    if not math.isfinite(v) or abs(v) > 1e10 or (positive and v <= 0):
        raise ValueError("Invalid live CAD measurement")
    return v


def _xy(pair):
    x, y = pair
    return [_number(x), _number(y)]


def _color(value):
    color = int(value)
    if not 0 <= color <= 256:
        raise ValueError("Use a CAD index color")
    return color


def _ring(points):
    return [Vec2(p) for p in points]


def _write_attributes(item, values, check_only=False):
    if not values:
        return
    found = {str(a.TagString).upper(): a for a in item.GetAttributes()}
    unknown = [k for k in values if k.upper() not in found]
    if unknown:
        raise ValueError(
            f"Unknown attribute {', '.join(unknown)}. This block has {', '.join(found) or 'none'}"
        )
    if not check_only:
        for key, value in values.items():
            found[key.upper()].TextString = str(value)


def _page_setup(layout, page, plot_style):
    layout.ConfigName = PLOTTER
    layout.RefreshPlotDeviceInfo()
    width, height = page["size"]
    tail = f"{page['paper']}_({width:.2f}_x_{height:.2f}_MM)"
    media = [str(n) for n in layout.GetCanonicalMediaNames()]
    choice = next((n for n in (f"ISO_full_bleed_{tail}", f"ISO_{tail}") if n in media), None)
    if not choice:
        raise ValueError(f"{PLOTTER} has no {page['paper']} paper on this computer")
    layout.CanonicalMediaName = choice
    layout.PaperUnits = 1  # acMillimeters
    layout.PlotRotation = 0
    if plot_style:
        try:
            layout.StyleSheet = plot_style
        except Exception as exc:
            raise ValueError(f"AutoCAD has no plot style {plot_style}") from exc
        layout.PlotWithPlotStyles = True
    with suppress(Exception):
        layout.CenterPlot = False  # Not allowed together with a layout plot.
    layout.PlotType = 5  # acLayout
    layout.UseStandardScale = False
    layout.SetCustomScale(1.0, 1.0)


class ComBackend:
    name = "com"

    def __init__(self, ws, app):
        self.ws = ws
        self.app = app

    def current(self, path):
        doc = self.app.ActiveDocument
        if (
            not path
            or not Path(doc.FullName).is_absolute()
            or self.ws.path(doc.FullName) != self.ws.path(path)
        ):
            raise ValueError("Provide the path of the active saved CAD drawing")
        return doc

    def snapshot(self, path):
        """Export the active drawing without changing the user selection or current filename."""
        doc = self.current(path)
        if doc.GetVariable("CMDACTIVE"):
            raise ValueError("Finish the current CAD command before inspection")
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "snapshot"
            selection = doc.SelectionSets.Add("insaat_" + uuid4().hex[:12])
            try:
                selection.Select(5)  # acSelectionSetAll
                doc.Export(str(dest), "DXF", selection)
            finally:
                selection.Delete()
            return ezdxf.readfile(dest.with_suffix(".dxf"))

    @staticmethod
    def _array(values):
        import pythoncom
        import win32com.client

        return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, values)

    def _point(self, pair):
        return self._array([*_xy(pair), 0.0])

    @staticmethod
    def _objects(items):
        import pythoncom
        import win32com.client

        return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, items)

    def _layer(self, doc, name, job):
        """An unlocked layer. A missing one is made inside the undo group, as in file mode."""
        layer = _find(doc.Layers, name)
        if layer is None:
            if not name or any(c in '<>/\\":;?*|,=`' for c in name):
                raise ValueError(f"Invalid layer name {name!r}")
            job.layers.setdefault(name.casefold(), name)
        elif layer.Lock:
            raise ValueError(f"Unlock layer {name} first")
        return name

    def _prepare(self, doc, op, job):
        """Check everything and resolve handles before opening the undo group."""
        action = op["action"]
        check_params(action, op)
        if action.startswith("create_"):
            layer = self._layer(doc, op["layer"], job) if op.get("layer") else None
            color = _color(op.get("color", 256))
            add = self._creator(doc, op, job)

            def create():
                item = add()
                if layer:
                    item.Layer = layer
                if color != 256:
                    item.Color = color
                return item

            return create
        step_number = earlier(op.get("handle"), job.makers)
        if step_number:

            def target():
                return job.made[step_number]

            item = None
        else:
            item = self._existing(doc, op["handle"])

            def target():
                job.touched = True
                return item

        return self._editor(doc, op, target, item, job)

    @staticmethod
    def _existing(doc, handle):
        handle = str(handle)
        if not re.fullmatch("[0-9a-fA-F]+", handle):
            raise ValueError("Supply the live entity handle")
        try:
            item = doc.HandleToObject(handle)
        except Exception as exc:
            raise ValueError(f"No object {handle} in the open drawing") from exc
        if item.OwnerID != doc.ModelSpace.ObjectID or doc.Layers.Item(item.Layer).Lock:
            raise ValueError("Only unlocked model space entities can be edited live")
        return item

    def _creator(self, doc, op, job):
        """Return a function that adds one object and records it for clean-up."""
        action = op["action"]
        space = doc.ModelSpace

        def keep(item):
            job.trail.append(item)
            return item

        if action == "create_line":
            start, end = self._point(op["start"]), self._point(op["end"])
            return lambda: keep(space.AddLine(start, end))
        if action == "create_circle":
            center, radius = self._point(op["center"]), _number(op["radius"], True)
            return lambda: keep(space.AddCircle(center, radius))
        if action == "create_arc":
            center, radius = self._point(op["center"]), _number(op["radius"], True)
            a, b = (math.radians(_number(op[k])) for k in ("start_angle", "end_angle"))
            return lambda: keep(space.AddArc(center, radius, a, b))
        if action in ("create_polyline", "create_lwpolyline", "create_rectangle"):
            bulges = []
            if action == "create_rectangle":
                (x, y), (X, Y) = _xy(op["start"]), _xy(op["end"])
                points, closed = [[x, y], [X, y], [X, Y], [x, Y]], True
            else:
                points, closed = [_xy(p[:2]) for p in op["points"]], bool(op.get("closed", False))
                if op.get("bulges"):
                    bulges = [_number(p[2]) if len(p) > 2 else 0.0 for p in op["points"]]
            if len(points) < 2:
                raise ValueError("Give at least two vertices")
            return lambda: self._polyline(space, points, closed, bulges, keep)
        if action in ("create_text", "create_mtext"):
            text, insert = str(op["text"]), self._point(op["insert"])
            height = _number(op.get("height", 100), True)
            if action == "create_text":
                return lambda: keep(space.AddText(text, insert, height))

            def paragraph():
                item = keep(space.AddMText(insert, 0.0, text))
                item.Height = height
                return item

            return paragraph
        if action == "create_blockref":
            name, insert = str(op["name"]), self._point(op["insert"])
            if _find(doc.Blocks, name) is None:
                raise ValueError(f"Unknown block {name!r}")
            values = op.get("attributes") or {}

            def block():
                item = keep(space.InsertBlock(insert, name, 1.0, 1.0, 1.0, 0.0))
                _write_attributes(item, values)
                return item

            return block
        if action == "create_hatch":
            loops = [[_xy(p[:2]) for p in loop] for loop in op["loops"]]
            if not loops or any(len(loop) < 3 for loop in loops):
                raise ValueError("Each hatch loop needs at least three points")
            return lambda: self._hatch(space, loops, keep)
        if action == "create_dimension":
            return self._dimension(doc, op, keep)
        raise ValueError(f"{action} is not available live. Use a DXF working copy.")

    def _polyline(self, space, points, closed, bulges, keep):
        item = keep(space.AddLightWeightPolyline(self._array([v for p in points for v in p])))
        item.Closed = closed
        for i, bulge in enumerate(bulges):
            if bulge:
                item.SetBulge(i, bulge)
        return item

    def _hatch(self, space, loops, keep):
        hatch = keep(space.AddHatch(0, "SOLID", False))  # acHatchPatternTypePreDefined
        edges = []  # Drawn only to define the hatch.

        def add(item):
            edges.append(item)
            return item

        try:
            for i, loop in enumerate(loops):
                self._polyline(space, loop, True, [], add)
                edge = edges[-1]
                nested = i and all(
                    is_point_in_polygon_2d(Vec2(p), _ring(loops[0])) >= 0 for p in loop
                )
                append = hatch.AppendInnerLoop if nested else hatch.AppendOuterLoop
                append(self._objects([edge]))
            hatch.Evaluate()
        finally:
            for edge in edges:
                edge.Delete()
        return hatch

    def _dimension(self, doc, op, keep):
        start, end, base = (self._point(op[k]) for k in ("start", "end", "base"))
        angle = math.radians(dimension_angle(op))
        style = op.get("style")
        if style and _find(doc.DimStyles, style) is None:
            raise ValueError(f"Unknown dimension style {style!r}")
        own = {}
        if not style:
            code = op.get("drawing_units") or int(doc.GetVariable("INSUNITS"))
            if not code:
                raise ValueError(
                    "The drawing does not state its unit. Confirm it, then pass drawing_units"
                )
            mm = units.conversion_factor(code, units.MM)
            text, size, factor = (
                float(doc.GetVariable(v)) for v in ("DIMTXT", "DIMSCALE", "DIMLFAC")
            )
            if "scale" in op or not dimension_readable(mm, text * size, factor):
                own = {
                    "ScaleFactor": _number(op.get("scale", 100), True) / mm,
                    "TextHeight": 2.5,
                    "ArrowheadSize": 1.5,
                    "ExtensionLineOffset": 2.0,
                    "ExtensionLineExtend": 1.5,
                    "TextGap": 1.0,
                    "VerticalTextPosition": 1,  # acAbove
                    "LinearScaleFactor": 1.0,
                    "PrimaryUnitsPrecision": {4: 0, 5: 1}.get(code, 2),
                }

        def dimension():
            item = keep(doc.ModelSpace.AddDimRotated(start, end, base, angle))
            if style:
                item.StyleName = style
            for key, value in own.items():
                setattr(item, key, value)
            return item

        return dimension

    def _editor(self, doc, op, target, item, job):
        """Return a function that changes one object. ``item`` is None for one this batch makes."""
        action = op["action"]
        if action == "erase":
            return lambda: target().Delete()
        if action in ("move", "copy"):
            origin, delta = self._point([0, 0]), self._point(op["delta"][:2])

            def move():
                obj = target()
                if action == "copy":
                    obj = obj.Copy()
                    job.trail.append(obj)
                obj.Move(origin, delta)
                return obj

            return move
        x, y = _xy(op.get("base", [0, 0]))
        base = self._point([x, y])
        if action == "scale":
            factor = _number(op["factor"], True)
            return lambda: target().ScaleEntity(base, factor)
        if action == "rotate":
            angle = math.radians(_number(op["angle"]))
            return lambda: target().Rotate(base, angle)
        if action == "mirror":
            axis = op.get("axis", "x")
            if axis not in ("x", "y"):
                raise ValueError("Use axis x or y")
            along = self._point([x + 1, y] if axis == "x" else [x, y + 1])

            def mirror():
                old = target()
                new = old.Mirror(base, along)
                job.trail.append(new)
                old.Delete()
                for number, made in job.made.items():
                    if made is old:
                        job.made[number] = new
                return new

            return mirror
        if action == "set_attributes":
            values = op["attributes"]
            if not values:
                raise ValueError("Specify block attributes")
            if item is not None:
                _write_attributes(item, values, check_only=True)
            return lambda: _write_attributes(target(), values)
        if action in ("update", "modify"):
            changes = self._changes(doc, op["changes"], item, job)

            def update():
                obj = target()
                for key, value in changes.items():
                    setattr(obj, key, value)

            return update
        raise ValueError(f"{action} is not available live. Use a DXF working copy.")

    def _changes(self, doc, changes, item, job):
        if not changes or set(changes) - set(PROPERTIES):
            raise ValueError(f"Change one of {', '.join(PROPERTIES)}")
        result = {}
        for key, value in changes.items():
            name = PROPERTIES[key]
            if key in ("start", "end", "insert", "center"):
                value = self._point(value[:2])
            elif key in ("height", "radius"):
                value = _number(value, True)
            elif key == "rotation":
                value = math.radians(_number(value))
            elif key == "color":
                value = _color(value)
            elif key == "layer":
                value = self._layer(doc, value, job)
            elif key == "linetype" and _find(doc.Linetypes, value) is None:
                raise ValueError(f"Load linetype {value} in the drawing first")
            if item is not None:
                try:
                    getattr(item, name)
                except Exception as exc:
                    raise ValueError(f"This object has no {key} to change") from exc
            result[name] = value
        return result

    def _ready(self, path):
        """The open drawing, with a copy of its last saved version kept first."""
        doc = self.current(path)
        if doc.ReadOnly:
            raise ValueError("The drawing is read-only. A colleague may have it open.")
        if doc.GetVariable("CMDACTIVE"):
            raise ValueError("Finish the active CAD command first")
        file = self.ws.path(path, write=True)
        stamp = _stamp(file)
        previous = _backups.get(file)
        if previous and previous[0] == stamp and Path(previous[1]).exists():
            # Our own earlier step left the drawing unsaved. Its saved version is already kept.
            return doc, previous[1]
        if not doc.Saved:
            raise ValueError("Save the drawing first, so that there is a version to go back to")
        backup = self.ws.backup(file)
        if not backup:
            raise ValueError("No saved drawing to back up")
        _backups[file] = (stamp, backup)
        return doc, backup

    def execute(self, path, operations):
        if not 1 <= len(operations) <= 500:
            raise ValueError("Supply 1 to 500 live operations")
        self.current(path)
        job = _Job()
        tasks = []
        doc = self.app.ActiveDocument
        for number, op in enumerate(operations, 1):
            with step(number, op):
                tasks.append(self._prepare(doc, op, job))
                if makes(op["action"]) or op["action"] == "mirror":
                    job.makers.add(number)
        doc, backup = self._ready(path)
        number, new_layers = 0, []
        doc.StartUndoMark()
        try:
            for name in job.layers.values():
                new_layers.append(doc.Layers.Add(name))
            for number, task in enumerate(tasks, 1):
                made = task()
                if number in job.makers:
                    job.made[number] = made
            created = {n: str(item.Handle) for n, item in job.made.items()}
            doc.Regen(1)
        except Exception as exc:
            left = 0
            for item in [*reversed(job.trail), *new_layers]:
                try:
                    item.Delete()
                except com_error:  # Already deleted by the batch, or AutoCAD is busy.
                    left += 1
            clean = not job.touched and not left
            raise RuntimeError(
                f"Step {number} failed in AutoCAD: {exc}. "
                + (
                    "Everything it had added was removed."
                    if clean
                    else "Some changes may remain. Ask the user to press Undo once in AutoCAD."
                )
                + f" Backup {backup}"
            ) from exc
        finally:
            doc.EndUndoMark()
        return Result(
            self.name,
            str(path),
            len(operations),
            backup,
            "CAD Undo",
            "live and unsaved, the user can Undo once or save",
            created,
            list(job.layers.values()),
        )

    def verify(self, path, rows):
        """Refuse handles that name different objects in AutoCAD than in the exported copy."""
        doc = self.current(path)
        for row in rows:
            try:
                same = str(doc.HandleToObject(row["handle"]).Layer).casefold()
            except com_error:
                same = None
            if same != row["layer"].casefold():
                raise RuntimeError(
                    "AutoCAD numbered these objects differently, so live edits by handle are unsafe. "
                    "Use a DXF working copy."
                )

    def create_sheet(self, path, spec):
        """Add a layout at a true scale. Existing layouts are not touched."""
        self.current(path)
        doc = self.app.ActiveDocument
        names = [str(doc.Layouts.Item(i).Name) for i in range(doc.Layouts.Count)]
        name = sheet_name(spec, names)
        block, values = spec.get("title_block"), spec.get("attributes") or {}
        if block and _find(doc.Blocks, block) is None:
            raise ValueError(f"Unknown title block {block!r}")
        if values and not block:
            raise ValueError("sheet: attributes need a title_block")
        doc, backup = self._ready(path)
        previous = doc.ActiveLayout
        automatic = doc.GetVariable("LAYOUTCREATEVIEWPORT")
        layout = None
        doc.StartUndoMark()
        try:
            doc.ActiveLayout = doc.Layouts.Item("Model")
            low, high = doc.GetVariable("EXTMIN"), doc.GetVariable("EXTMAX")
            page = resolve(spec, int(doc.GetVariable("INSUNITS")), [*low[:2], *high[:2]])
            doc.SetVariable("LAYOUTCREATEVIEWPORT", 0)
            layout = doc.Layouts.Add(name)
            _page_setup(layout, page, spec.get("plot_style"))
            doc.ActiveLayout = layout
            width, height = page["size"]
            view = doc.PaperSpace.AddPViewport(
                self._point([width / 2, height / 2]), *map(float, page["view"])
            )
            view.Display(True)
            view.Target = self._point(page["center"])
            view.CustomScale = page["mm"] / page["scale"]
            view.DisplayLocked = True
            if block:
                insert = doc.PaperSpace.InsertBlock(self._point([0, 0]), block, 1.0, 1.0, 1.0, 0.0)
                _write_attributes(insert, values)
        except Exception:
            doc.ActiveLayout = previous
            if layout is not None:
                layout.Delete()
            raise
        finally:
            doc.SetVariable("LAYOUTCREATEVIEWPORT", automatic)
            doc.ActiveLayout = previous
            doc.EndUndoMark()
        return dict(summary(name, page), backup=backup, status="live and unsaved")

    def plot(self, path, name):
        """Plot one existing layout with its own page setup and return the PDF bytes."""
        doc = self.current(path)
        if doc.GetVariable("CMDACTIVE"):
            raise ValueError("Finish the active CAD command first")
        names = [str(doc.Layouts.Item(i).Name) for i in range(doc.Layouts.Count)]
        sheets = [n for n in names if n.casefold() != "model"]
        match = next((n for n in sheets if n.casefold() == str(name or "").casefold()), None)
        if not match:
            raise ValueError(
                f"Choose a sheet to plot: {', '.join(sheets) or 'none'}. Or use create_sheet first"
            )
        layout = doc.Layouts.Item(match)
        previous = doc.ActiveLayout
        background = doc.GetVariable("BACKGROUNDPLOT")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            file = Path(folder) / "sheet.pdf"
            try:
                # A background plot reports success before the file exists.
                doc.SetVariable("BACKGROUNDPLOT", 0)
                doc.ActiveLayout = layout
                done = doc.Plot.PlotToFile(str(file), PLOTTER)
            finally:
                doc.SetVariable("BACKGROUNDPLOT", background)
                doc.ActiveLayout = previous
            if not done or not file.is_file() or not file.stat().st_size:
                raise RuntimeError(f"AutoCAD did not plot {match}. Check its page setup")
            data = file.read_bytes()
        meta = {"sheet": match, "size_mm": page_size(data), "plot_style": str(layout.StyleSheet)}
        paper = sorted(float(v) for v in layout.GetPaperSize())
        if meta["size_mm"] and any(abs(a - b) > 3 for a, b in zip(sorted(meta["size_mm"]), paper)):
            meta["warning"] = (
                f"The PDF is not the sheet's {paper[1]:.0f} x {paper[0]:.0f} mm, so its scale may "
                "be wrong. Check the sheet's paper in Page Setup."
            )
        return data, meta

    def capture(self, path):
        import ctypes

        import win32gui
        import win32ui
        from PIL import Image

        doc = self.current(path)
        hwnd = int(doc.HWND)
        left, top, right, bottom = win32gui.GetClientRect(hwnd)
        w, h = right - left, bottom - top
        if w <= 0 or h <= 0 or w * h > 50000000:
            raise ValueError("Make the drawing window visible")
        dc = win32gui.GetDC(hwnd)
        source = win32ui.CreateDCFromHandle(dc)
        memory = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(source, w, h)
        old = memory.SelectObject(bitmap)
        try:
            if not ctypes.windll.user32.PrintWindow(
                ctypes.c_void_p(hwnd), ctypes.c_void_p(memory.GetSafeHdc()), 3
            ):
                raise RuntimeError("CAD window capture failed")
            img = Image.frombytes("RGB", (w, h), bitmap.GetBitmapBits(True), "raw", "BGRX")
            if all(a == b for a, b in img.getextrema()):
                raise RuntimeError("CAD returned a blank viewport")
            stream = io.BytesIO()
            img.save(stream, "PNG")
            return stream.getvalue(), {
                "entity_count": doc.ModelSpace.Count,
                "extents": [*doc.GetVariable("EXTMIN")[:2], *doc.GetVariable("EXTMAX")[:2]],
                "layout": doc.ActiveLayout.Name,
            }
        finally:
            memory.SelectObject(old)
            win32gui.DeleteObject(bitmap.GetHandle())
            memory.DeleteDC()
            source.DeleteDC()
            win32gui.ReleaseDC(hwnd, dc)
