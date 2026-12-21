"""Use Hatchling in isolated builds, with a cached setuptools fallback for offline dev."""
from importlib.util import find_spec

if find_spec("hatchling"):
    from hatchling import build as backend
else:
    from setuptools import build_meta as backend


def __getattr__(name):
    return getattr(backend, name)
