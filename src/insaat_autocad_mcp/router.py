import sys
from dataclasses import asdict
from pathlib import Path

from .backends import accore_backend, com_backend, lisp_ipc_backend
from .backends.ezdxf_backend import EzdxfBackend, oda_executable
from .security import Workspace, validate_lisp


class Router:
    def __init__(self, config):
        self.ws = Workspace(config)
        self.files = EzdxfBackend(self.ws)

    def choose(self, path=None, requested=None):
        config = self.ws.config
        wanted = requested or config.backend
        if sys.platform == "win32":
            if wanted in ("auto", "com"):
                app = com_backend.connect()
                if app:
                    try:
                        active = self.ws.path(app.ActiveDocument.FullName)
                        if Path(app.ActiveDocument.FullName).is_absolute() and (
                            path is None or path == active
                        ):
                            return com_backend.ComBackend(self.ws, app)
                    except (ValueError, PermissionError, com_backend.com_error):
                        pass
            if wanted in ("auto", "lisp_ipc"):
                worker = lisp_ipc_backend.active(config.queue)
                if (
                    worker
                    and any(worker.is_relative_to(r) for r in config.roots)
                    and (path is None or path == worker)
                ):
                    return lisp_ipc_backend.LispIPCBackend(self.ws)
            if wanted in ("auto", "accore") and (path is None or path.suffix.lower() == ".dwg"):
                exe = accore_backend.executable()
                if exe:
                    return accore_backend.AccoreBackend(self.ws, exe)
        if wanted == "com":
            why = com_backend.explain(self.ws)
            if why.startswith("Connected"):
                why += " It is not the file you named. Use live_path from cad_status."
            raise ValueError(why)
        if wanted not in ("auto", "ezdxf"):
            raise ValueError(f"{wanted} unavailable for this drawing. Check CAD status and path.")
        return self.files

    def status(self):
        config = self.ws.config
        try:
            native = self.choose()
            reason = None
        except ValueError as exc:
            native = None
            reason = str(exc)
        live_path = None
        if isinstance(native, com_backend.ComBackend):
            live_path = str(self.ws.path(native.app.ActiveDocument.FullName))
        elif isinstance(native, lisp_ipc_backend.LispIPCBackend):
            active = lisp_ipc_backend.active(config.queue)
            if active:
                live_path = str(self.ws.path(active))
        return {
            "backend": native.name if native else None,
            "preferred": config.backend,
            "cad_version": str(native.app.Version)
            if isinstance(native, com_backend.ComBackend)
            else None,
            "reason": reason,
            "live_editing": "Ready through the AutoCAD LT worker."
            if isinstance(native, lisp_ipc_backend.LispIPCBackend)
            else com_backend.explain(self.ws),
            "file_backend": "ezdxf",
            "live_path": live_path,
            "routing": "File tools use ezdxf. Set live=true with the matching path for COM. Restricted AutoLISP selects a native adapter automatically.",
            "oda": oda_executable(),
            "workspace": [str(p) for p in config.roots],
            "language": config.lang,
            "drawing": self.files.info(),
        }

    def read(self, path, live=False):
        if live:
            engine, file = self.live(path)
            return engine.snapshot(file)
        return self.files.read(path)

    def live(self, path):
        """The open drawing in AutoCAD, named by its saved path."""
        if not path:
            raise ValueError("Provide the live drawing path")
        file = self.ws.path(path)
        return self.choose(file, "com"), file

    def script(self, path, operations, lisp, live=False):
        if bool(lisp) == bool(operations):
            raise ValueError("Choose either operations or a restricted AutoLISP batch")
        target = self.ws.path(path, write=True) if path else self.files.path
        if live:
            if not path or lisp:
                raise ValueError(
                    "For live COM use an explicit drawing path and structured operations"
                )
            engine = self.choose(target, "com")
        elif lisp:
            operations = validate_lisp(lisp)
            if not target and self.ws.config.backend not in ("auto", "ezdxf"):
                raise ValueError("Native execution requires a saved drawing path")
            engine = self.choose(target) if target else self.files
        else:
            engine = self.files
        result = engine.execute(target, operations)
        return asdict(result)
