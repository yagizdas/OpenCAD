import pytest

from insaat_autocad_mcp.config import Config
from insaat_autocad_mcp.router import Router


@pytest.fixture
def router(tmp_path):
    return Router(Config((tmp_path.resolve(),), backend="ezdxf"))


@pytest.fixture
def engine(router):
    backend = router.files
    backend.activate("job.dxf", new=True)
    return backend
