import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

BACKENDS = ("auto", "com", "lisp_ipc", "accore", "ezdxf")


@dataclass(frozen=True)
class Config:
    roots: tuple[Path, ...]
    lang: str = "en"
    backend: str = "auto"

    @classmethod
    def load(cls, user_config=None):
        data = user_config or {}
        workspace = data.get("workspace_dir") or os.getenv("INSAAT_WORKSPACE")
        paths = os.getenv("ALLOWED_PATHS", "")
        roots = tuple(Path(p).expanduser().resolve() for p in paths.split(os.pathsep) if p)
        if workspace:
            base = Path(workspace).expanduser().resolve()
            if roots and not any(base.is_relative_to(r) for r in roots):
                raise ValueError("Selected folder is outside ALLOWED_PATHS")
            roots = (base, *[r for r in roots if r != base])
        lang = data.get("language") or os.getenv("INSAAT_LANG") or "en"
        backend = data.get("preferred_backend") or os.getenv("INSAAT_BACKEND") or "auto"
        if lang not in ("en", "tr") or backend not in BACKENDS:
            raise ValueError("Use en or tr and a backend from " + ", ".join(BACKENDS))
        return cls(roots or (Path.cwd().resolve(),), lang, backend)

    @property
    def root(self):
        return self.roots[0]

    @property
    def queue(self):
        return Path(os.getenv("LOCALAPPDATA", tempfile.gettempdir())) / "InsaatCAD" / "queue"


def configure_plotting():
    if not os.environ.get("MPLCONFIGDIR"):
        uid = getattr(os, "getuid", lambda: "user")()
        cache = Path(tempfile.gettempdir()) / f"insaat-mpl-{uid}"
        cache.mkdir(exist_ok=True, mode=0o700)
        if cache.is_symlink() or (
            os.name == "posix" and (cache.stat().st_uid != uid or cache.stat().st_mode & 0o077)
        ):
            cache = Path(tempfile.mkdtemp(prefix="insaat-plot-"))
        os.environ.setdefault("MPLCONFIGDIR", str(cache))
    os.environ.setdefault("MPLBACKEND", "Agg")
