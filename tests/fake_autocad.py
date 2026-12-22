"""A strict stand-in for AutoCAD's ActiveX model. Unknown members fail, as in the real program.

It cannot prove that AutoCAD behaves this way. docs/ACCEPTANCE.md lists what to check on Windows.
"""

import pymupdf

from insaat_autocad_mcp.backends.com_backend import com_error

COMMON = {"Layer", "Color", "Linetype"}
KINDS = {
    "Line": {"StartPoint", "EndPoint"},
    "Circle": {"Center", "Radius"},
    "Arc": {"Center", "Radius"},
    "Polyline": {"Closed"},
    "Text": {"TextString", "Height", "InsertionPoint", "Rotation"},
    "MText": {"TextString", "Height", "InsertionPoint", "Rotation"},
    "Block": {"InsertionPoint", "Rotation"},
    "Hatch": set(),
    "Attribute": {"TagString", "TextString"},
    "Viewport": {"Target", "CustomScale", "DisplayLocked"},
    "Dimension": {
        "StyleName",
        "ScaleFactor",
        "TextHeight",
        "ArrowheadSize",
        "ExtensionLineOffset",
        "ExtensionLineExtend",
        "TextGap",
        "VerticalTextPosition",
        "LinearScaleFactor",
        "PrimaryUnitsPrecision",
    },
}


class Entity:
    def __init__(self, space, kind, **values):
        d = self.__dict__
        d["space"], d["kind"], d["calls"] = space, kind, []
        d["values"] = {"Layer": "0", "Color": 256, "Linetype": "ByLayer", **values}
        d["Handle"] = f"{next(space.doc.handles):X}"
        d["OwnerID"] = space.ObjectID
        space.items.append(self)

    def __getattr__(self, name):
        if name in COMMON | KINDS[self.kind]:
            return self.values.get(name)
        raise AttributeError(f"{self.kind}.{name}")

    def __setattr__(self, name, value):
        if name not in COMMON | KINDS[self.kind]:
            raise AttributeError(f"{self.kind}.{name}")
        if name == "Layer" and value.casefold() not in self.space.doc.Layers.rows:
            raise com_error(f"Key not found: {value}")
        self.values[name] = value

    def Delete(self):
        if self not in self.space.items:
            raise com_error("Object was erased")
        self.space.items.remove(self)

    def Copy(self):
        return Entity(self.space, self.kind, **self.values)

    def Mirror(self, a, b):
        new = self.Copy()
        new.calls.append(("Mirror", a, b))
        return new

    def _log(name):
        def call(self, *args):
            self.calls.append((name, *args))

        return call

    Move, Rotate, ScaleEntity = _log("Move"), _log("Rotate"), _log("ScaleEntity")
    SetBulge, Display, Evaluate = _log("SetBulge"), _log("Display"), _log("Evaluate")
    AppendOuterLoop, AppendInnerLoop = _log("AppendOuterLoop"), _log("AppendInnerLoop")

    def GetAttributes(self):
        return self.values.get("attributes", ())


class Space:
    def __init__(self, doc, object_id):
        self.doc, self.ObjectID, self.items = doc, object_id, []

    @property
    def Count(self):
        return len(self.items)

    def AddLine(self, a, b):
        return Entity(self, "Line", StartPoint=a, EndPoint=b)

    def AddCircle(self, center, radius):
        if radius == 13:
            raise com_error("AutoCAD refused radius 13")
        return Entity(self, "Circle", Center=center, Radius=radius)

    def AddArc(self, center, radius, a, b):
        return Entity(self, "Arc", Center=center, Radius=radius)

    def AddLightWeightPolyline(self, flat):
        return Entity(self, "Polyline", points=flat)

    def AddText(self, text, at, height):
        return Entity(self, "Text", TextString=text, InsertionPoint=at, Height=height)

    def AddMText(self, at, width, text):
        return Entity(self, "MText", TextString=text, InsertionPoint=at)

    def AddHatch(self, kind, pattern, associative):
        assert (kind, pattern, associative) == (0, "SOLID", False)
        return Entity(self, "Hatch")

    def AddDimRotated(self, a, b, base, angle):
        return Entity(self, "Dimension", points=(a, b, base), angle=angle)

    def AddPViewport(self, center, width, height):
        return Entity(self, "Viewport", center=center, size=(width, height))

    def InsertBlock(self, at, name, x, y, z, angle):
        item = Entity(self, "Block", InsertionPoint=at, name=name)
        side = Space(self.doc, "attributes")
        item.values["attributes"] = tuple(
            Entity(side, "Attribute", TagString=t, TextString="")
            for t in self.doc.Blocks.rows[name.casefold()].tags
        )
        return item


class Row:
    def __init__(self, table, Name, **values):
        self.table, self.Name = table, Name
        self.__dict__.update(values)

    def Delete(self):
        self.table.rows.pop(self.Name.casefold())


class Table:
    def __init__(self, make, *names):
        self.make, self.rows = make, {}
        for n in names:
            self.Add(n)

    @property
    def Count(self):
        return len(self.rows)

    def Add(self, name):
        return self.rows.setdefault(name.casefold(), self.make(self, name))

    def Item(self, key):
        if isinstance(key, int):
            return list(self.rows.values())[key]
        if key.casefold() not in self.rows:
            raise com_error("Key not found")
        return self.rows[key.casefold()]


class Layout(Row):
    MEDIA = ("ISO_full_bleed_A3_(420.00_x_297.00_MM)", "ISO_A4_(297.00_x_210.00_MM)")

    def __init__(self, table, name):
        super().__init__(table, name, ConfigName="None", PlotType=5, StyleSheet="")
        self.CanonicalMediaName, self.custom = "", None

    def RefreshPlotDeviceInfo(self):
        pass

    def GetCanonicalMediaNames(self):
        return self.MEDIA

    def SetCustomScale(self, a, b):
        self.custom = (a, b)

    def GetPaperSize(self):
        return (420.0, 297.0) if "A3" in self.CanonicalMediaName else (297.0, 210.0)


class Plot:
    def __init__(self, doc):
        self.doc, self.page = doc, None

    def PlotToFile(self, file, device):
        assert device == "DWG To PDF.pc3"
        if self.doc.variables["BACKGROUNDPLOT"]:
            return True  # Queued, and nothing is on disk yet.
        width, height = self.page or self.doc.ActiveLayout.GetPaperSize()
        with pymupdf.open() as pdf:
            pdf.new_page(width=width * 72 / 25.4, height=height * 72 / 25.4)
            pdf.save(file)
        return True


class Document:
    def __init__(self, path):
        self.handles = iter(range(0x100, 0x10000))
        self.FullName, self.Saved, self.ReadOnly = str(path), True, False
        self.ModelSpace, self.PaperSpace = Space(self, "model"), Space(self, "paper")
        self.Layers = Table(lambda t, n: Row(t, n, Lock=False), "0", "A-WALL")
        self.Blocks = Table(lambda t, n: Row(t, n, tags=("SHEET", "REV")), "TITLE")
        self.DimStyles = Table(Row, "Standard", "OFIS")
        self.Linetypes = Table(Row, "ByLayer", "CENTER")
        self.Layouts = Table(Layout, "Model", "Old sheet")
        self.ActiveLayout = self.Layouts.Item("Model")
        self.Plot = Plot(self)
        self.undo = []
        self.variables = {
            "CMDACTIVE": 0,
            "INSUNITS": 4,
            "DIMTXT": 2.5,
            "DIMSCALE": 1.0,
            "DIMLFAC": 1.0,
            "BACKGROUNDPLOT": 2,
            "LAYOUTCREATEVIEWPORT": 1,
            "EXTMIN": (0.0, 0.0, 0.0),
            "EXTMAX": (12000.0, 9000.0, 0.0),
        }

    def GetVariable(self, name):
        return self.variables[name]

    def SetVariable(self, name, value):
        assert name in self.variables
        self.variables[name] = value

    def HandleToObject(self, handle):
        for item in self.ModelSpace.items:
            if item.Handle == handle.upper():
                return item
        raise com_error("Unknown handle")

    def StartUndoMark(self):
        self.undo.append("start")

    def EndUndoMark(self):
        self.undo.append("end")
        self.Saved = False

    def Regen(self, which):
        pass


class Application:
    Version = "25.0"

    def __init__(self, path):
        self.ActiveDocument = Document(path)
