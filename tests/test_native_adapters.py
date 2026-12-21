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
        assert args[1::2] == ["/i", "/s"] and kw["check"]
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
    doc.Saved = False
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
    with pytest.raises(ValueError, match="unavailable"):
        router.choose(target, "com")
