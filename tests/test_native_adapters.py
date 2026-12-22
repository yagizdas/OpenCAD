from pathlib import Path
from types import SimpleNamespace

import pytest

from insaat_autocad_mcp.backends.accore_backend import AccoreBackend, script
from insaat_autocad_mcp.backends.lisp_ipc_backend import LispIPCBackend
from insaat_autocad_mcp.security import validate_lisp

OPS = validate_lisp('(command "_.LINE" (list 0 0) (list 1 1) "") (command "_.CIRCLE" (list 0 0) 4)')


def test_staged_core_console(router, tmp_path, monkeypatch):
    path = tmp_path / "project.dwg"
    path.write_bytes(b"AC1032-original")
    assert "entmake" in script(OPS)

    def run(args, **kw):
        assert args[1::2] == ["/i", "/s"] and "timeout" in kw
        assert Path(args[2]) != path and path.name not in Path(args[4]).read_text()
        Path(args[2]).write_bytes(b"AC1032-changed")
        (kw["cwd"] / "complete.ok").touch()
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("subprocess.run", run)
    result = AccoreBackend(router.ws, "fake-console").execute(path, OPS)
    assert (
        Path(result.backup).read_bytes() == b"AC1032-original"
        and path.read_bytes() == b"AC1032-changed"
    )


def test_ipc_atomic_claim_and_cancellation(tmp_path, router, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    path = tmp_path / "project.dwg"
    path.write_bytes(b"AC1032-original")
    backend = LispIPCBackend(router.ws, timeout=0)
    q = backend.queue
    q.mkdir(parents=True)
    (q / "active.txt").write_text(str(path) + "\ns123")
    with pytest.raises(TimeoutError):
        backend.execute(path, OPS)
    assert len(list(q.glob("*.cancelled"))) == 1 and not list(q.glob("*.ready"))

    def worker(_):
        job = next(q.glob("*.ready"))
        assert job.name.startswith("s123-")
        job = job.rename(job.with_suffix(".claimed"))
        body = job.read_text().splitlines()
        assert body[:3] == [str(path), "2", "L"] and "C" in body
        job.with_suffix(".done").write_text("OK")

    backend.timeout = 2
    monkeypatch.setattr("time.sleep", worker)
    result = backend.execute(path, OPS)
    assert result.changed == 2 and result.checkpoint == "CAD Undo"


def test_com_document_guard_export_and_grouping(tmp_path, router, monkeypatch):
    from unittest.mock import MagicMock

    import ezdxf

    from insaat_autocad_mcp.backends.com_backend import ComBackend

    path = tmp_path / "active.dwg"
    path.write_bytes(b"native")
    app = MagicMock()
    doc = app.ActiveDocument
    doc.FullName = str(path)
    doc.Saved = True
    doc.ReadOnly = False
    doc.GetVariable.return_value = 0
    adapter = ComBackend(router.ws, app)
    monkeypatch.setattr(adapter, "_array", tuple)
    with pytest.raises(ValueError, match="active"):
        adapter.execute(tmp_path / "different.dwg", OPS)
    with pytest.raises(ValueError):
        adapter.execute(path, [*OPS, {"action": "create_circle", "radius": -1, "center": [0, 0]}])
    doc.StartUndoMark.assert_not_called()
    report = adapter.execute(path, OPS)
    assert Path(report.backup).read_bytes() == b"native"
    doc.StartUndoMark.assert_called_once()
    doc.ModelSpace.AddLine.assert_called_once_with((0.0, 0.0, 0.0), (1.0, 1.0, 0.0))
    doc.EndUndoMark.assert_called_once()

    def export(dest, extension, selection):
        assert extension == "DXF"
        drawing = ezdxf.new()
        drawing.modelspace().add_circle((0, 0), 10)
        drawing.saveas(dest + ".dxf")

    doc.Export.side_effect = export
    assert adapter.snapshot(path).modelspace()[0].dxf.radius == 10
    doc.SelectionSets.Add.return_value.Delete.assert_called_once()
    # Our own unsaved step may be followed by another. Unsaved work over a newer file may not.
    doc.Saved = False
    assert adapter.execute(path, OPS).backup == report.backup
    path.write_bytes(b"saved again")
    with pytest.raises(ValueError, match="Save"):
        adapter.execute(path, OPS)


def test_router_priority(router, monkeypatch, tmp_path):
    import insaat_autocad_mcp.router as module
    from insaat_autocad_mcp.config import Config

    target = tmp_path / "file.dwg"
    target.write_bytes(b"dwg")
    router = module.Router(Config((tmp_path.resolve(),)))
    monkeypatch.setattr(module, "sys", SimpleNamespace(platform="win32"))
    app = SimpleNamespace(ActiveDocument=SimpleNamespace(FullName=str(target)))
    monkeypatch.setattr(module.com_backend, "connect", lambda: app)
    monkeypatch.setattr(module.lisp_ipc_backend, "active", lambda q: target)
    monkeypatch.setattr(module.accore_backend, "executable", lambda: "console.exe")
    assert router.choose(target).name == "com"
    monkeypatch.setattr(module.com_backend, "connect", lambda: None)
    assert router.choose(target).name == "lisp_ipc"
    monkeypatch.setattr(module.lisp_ipc_backend, "active", lambda q: None)
    assert router.choose(target).name == "accore"
    monkeypatch.setattr(module.accore_backend, "executable", lambda: None)
    assert router.choose(target).name == "ezdxf"
    with pytest.raises(ValueError, match="another system|not running"):
        router.choose(target, "com")


def test_status_says_why_autocad_is_not_ready(tmp_path, monkeypatch):
    import insaat_autocad_mcp.backends.com_backend as com
    import insaat_autocad_mcp.router as module
    from insaat_autocad_mcp.config import Config

    (tmp_path / "project").mkdir()
    router = module.Router(Config(((tmp_path / "project").resolve(),)))
    assert "Windows" in router.status()["live_editing"] or com.sys.platform == "win32"
    for name in (module, com):
        monkeypatch.setattr(name, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(module.lisp_ipc_backend, "active", lambda q: None)

    def said(app, programs=()):
        monkeypatch.setattr(com, "_running", lambda: app)
        monkeypatch.setattr(com, "_programs", lambda: list(programs))
        status = router.status()
        assert (status["live_path"] is not None) == status["live_editing"].startswith("Connected")
        return status["live_editing"]

    def cad(file, count=1):
        name = Path(file).name or "Drawing1.dwg"
        active = SimpleNamespace(FullName=str(file), Name=name)
        documents = SimpleNamespace(Count=count)
        return SimpleNamespace(ActiveDocument=active, Documents=documents, Version="25.1")

    class Busy:
        Documents = SimpleNamespace(Count=1)

        @property
        def ActiveDocument(self):
            raise com.com_error

    assert "not running" in said(None)
    assert "Run as administrator" in said(None, ["acad.exe"])
    assert "plug-in" in said(None, ["acadlt.exe"])
    assert "no drawing open" in said(cad("", 0))
    assert "never been saved" in said(cad(""))
    assert "busy" in said(Busy())
    outside = said(cad(tmp_path / "other/client.dwg"))
    assert "client.dwg is not in the CADAIF project folder" in outside and "Save As" in outside
    assert str(router.ws.config.root) in outside
    drawing = router.ws.config.root / "plan.dwg"
    drawing.write_bytes(b"dwg")
    assert "plan.dwg is the active drawing" in said(cad(drawing))
    with pytest.raises(ValueError, match="not the file you named"):
        router.choose(router.ws.config.root / "else.dwg", "com")


def test_dwg_reads_through_installed_autocad(tmp_path, monkeypatch):
    import subprocess

    import ezdxf
    import pytest

    from insaat_autocad_mcp.backends import accore_backend, ezdxf_backend
    from insaat_autocad_mcp.backends.ezdxf_backend import EzdxfBackend
    from insaat_autocad_mcp.config import Config
    from insaat_autocad_mcp.security import Workspace

    drawing = tmp_path / "plan.dwg"
    drawing.write_bytes(b"AC1032 original")
    monkeypatch.setattr(ezdxf_backend, "oda_executable", lambda: None)
    monkeypatch.setattr(accore_backend, "executable", lambda: "console.exe")
    works = True

    def console(args, cwd, **kwargs):
        assert args[0] == "console.exe" and kwargs["stdin"] == subprocess.DEVNULL
        assert (cwd / "job.dwg").read_bytes() == b"AC1032 original"
        assert "DXFOUT" in (cwd / "job.scr").read_text()
        if works:
            doc = ezdxf.new("R2018")
            doc.modelspace().add_line((0, 0), (5, 0))
            doc.saveas(cwd / "converted.dxf")

    monkeypatch.setattr("subprocess.run", console)
    engine = EzdxfBackend(Workspace(Config((tmp_path.resolve(),))))
    assert len(engine.load("plan.dwg").modelspace()) == 1
    assert drawing.read_bytes() == b"AC1032 original"
    works = False
    engine.converted = None
    with pytest.raises(RuntimeError, match="save the drawing as DXF"):
        engine.load("plan.dwg")


def test_dwg_edits_continue_in_a_dxf_copy(tmp_path, monkeypatch):
    import ezdxf

    from insaat_autocad_mcp.backends import ezdxf_backend
    from insaat_autocad_mcp.backends.ezdxf_backend import EzdxfBackend
    from insaat_autocad_mcp.config import Config
    from insaat_autocad_mcp.security import Workspace

    drawing = tmp_path / "plan.dwg"
    drawing.write_bytes(b"AC1032 original")
    calls = []

    def convert(data, source):
        calls.append(source)
        return ezdxf.new("R2018", units=4)

    monkeypatch.setattr(ezdxf_backend, "oda_executable", lambda: None)
    monkeypatch.setattr(ezdxf_backend, "convert", convert)
    engine = EzdxfBackend(Workspace(Config((tmp_path.resolve(),))))
    engine.load("plan.dwg")
    info = engine.activate("plan.dwg")
    assert info["path"].endswith("plan-cadaif.dxf") and info["original"].endswith("plan.dwg")
    engine.execute("plan.dwg", OPS)
    engine.execute("plan.dwg", OPS)
    # Naming the DWG again shows the edits, and does not start over.
    assert len(engine.read("plan.dwg").modelspace()) == 4
    assert engine.activate("plan.dwg")["entities"] == 4 and calls == ["dwg"]
    assert len(ezdxf.readfile(tmp_path / "plan-cadaif.dxf").modelspace()) == 4
    assert drawing.read_bytes() == b"AC1032 original"
    assert len(list(tmp_path.glob("*.dxf"))) == 1


def test_missing_windows_variables_do_not_hide_cad_programs(monkeypatch):
    from insaat_autocad_mcp.backends import desktop

    for name in ("PROGRAMFILES", "ProgramFiles", "PROGRAMW6432", "PROGRAMFILES(X86)"):
        monkeypatch.delenv(name, raising=False)
    assert desktop.program_folders()[0] == Path(r"C:\Program Files")


def test_slightly_damaged_dxf_opens(tmp_path):
    import ezdxf

    from insaat_autocad_mcp.backends.ezdxf_backend import read_dxf

    doc = ezdxf.new()
    doc.modelspace().add_line((0, 0), (1, 0))
    file = tmp_path / "damaged.dxf"
    doc.saveas(file)
    text = file.read_text()
    file.write_text(text.replace("  0\nEOF\n", ""))
    assert len(read_dxf(file).modelspace()) == 1
