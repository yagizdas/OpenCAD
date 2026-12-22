"""Active, saved Windows CAD documents only. No launching or application switching."""

import io
import math
import re
import sys
import tempfile
import threading
from pathlib import Path
from uuid import uuid4

import ezdxf

from . import message_filter
from .base import Result, step
from .entities import check_params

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


def connect():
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
    for prog in discover():
        try:
            app = win32com.client.GetActiveObject(prog)
            if app.Documents.Count:
                return app
        except (pythoncom.com_error, AttributeError):
            continue
    return None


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

    def _prepare(self, doc, op):
        """Validate all arguments and resolve handles before opening the undo group."""

        def number(value, positive=False):
            v = float(value)
            if not math.isfinite(v) or abs(v) > 1e10 or (positive and v <= 0):
                raise ValueError("Invalid live CAD measurement")
            return v

        def xy(pair):
            x, y = pair
            return [number(x), number(y)]

        def point(pair):
            return self._array([*xy(pair), 0.0])

        action = op["action"]
        check_params(action, op)
        space = doc.ModelSpace
        if action.startswith("create_"):
            layer = op.get("layer")
            if layer and doc.Layers.Item(layer).Lock:
                raise ValueError("Unlock the target layer")
            color = int(op.get("color", 256))
            if not 0 <= color <= 256:
                raise ValueError("Use a CAD index color")
            if action == "create_line":
                start, end = point(op["start"]), point(op["end"])

                def add():
                    return space.AddLine(start, end)
            elif action == "create_circle":
                center, radius = point(op["center"]), number(op["radius"], True)

                def add():
                    return space.AddCircle(center, radius)
            elif action == "create_arc":
                center, radius = point(op["center"]), number(op["radius"], True)
                a, b = (math.radians(number(op[k])) for k in ("start_angle", "end_angle"))

                def add():
                    return space.AddArc(center, radius, a, b)
            elif action == "create_polyline" and not op.get("bulges"):
                points = self._array([v for p in op["points"] for v in xy(p)])

                def add():
                    poly = space.AddLightWeightPolyline(points)
                    poly.Closed = bool(op.get("closed", False))
                    return poly
            elif action == "create_text":
                text, insert, height = (
                    str(op["text"]),
                    point(op["insert"]),
                    number(op.get("height", 100), True),
                )

                def add():
                    return space.AddText(text, insert, height)
            else:
                raise ValueError("Unsupported live primitive. Use a DXF working copy.")

            def create():
                item = add()
                if layer:
                    item.Layer = layer
                if color != 256:
                    item.Color = color

            return create
        handle = str(op.get("handle", ""))
        if not re.fullmatch("[0-9a-fA-F]+", handle):
            raise ValueError("Supply the live entity handle")
        item = doc.HandleToObject(handle)
        if item.OwnerID != space.ObjectID or doc.Layers.Item(item.Layer).Lock:
            raise ValueError("Only unlocked model space entities can be edited live")
        if action == "erase":
            return item.Delete
        if action in ("move", "copy"):
            origin, delta = point([0, 0]), point(op["delta"])

            def move():
                obj = item.Copy() if action == "copy" else item
                obj.Move(origin, delta)

            return move
        if action in ("scale", "rotate"):
            base = point(op.get("base", [0, 0]))
            if action == "scale":
                factor = number(op["factor"], True)
                return lambda: item.ScaleEntity(base, factor)
            angle = math.radians(number(op["angle"]))
            return lambda: item.Rotate(base, angle)
        raise ValueError("Unsupported live edit. Use a DXF working copy.")

    def execute(self, path, operations):
        if not 1 <= len(operations) <= 500:
            raise ValueError("Supply 1 to 500 live operations")
        doc = self.current(path)
        if not doc.Saved or doc.ReadOnly or doc.GetVariable("CMDACTIVE"):
            raise ValueError("Save the writable drawing and finish active CAD commands first")
        tasks = []
        for number, op in enumerate(operations, 1):
            with step(number, op):
                tasks.append(self._prepare(doc, op))
        backup = self.ws.backup(path)
        if not backup:
            raise ValueError("No saved drawing to back up")
        doc.StartUndoMark()
        try:
            for task in tasks:
                task()
            doc.Regen(1)
        except Exception as exc:
            raise RuntimeError(f"Check live drawing and use Undo. Backup {backup}") from exc
        finally:
            doc.EndUndoMark()
        return Result(
            self.name, str(path), len(operations), backup, "CAD Undo", "live, inspect before saving"
        )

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
