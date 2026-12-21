# Adapted from AutoCAD MCP Pro (MIT), see NOTICE-U-C4N.txt
from typing import NamedTuple

Pt = tuple[float, float]
Role = str


class Line(NamedTuple):
    p1: Pt
    p2: Pt
    role: Role = "visible"
    #: The part feature this primitive draws ("" for the body). v1.7.0 (B17):
    #: written onto the entity as an ACADMCP_MECH feature tag.
    feature: str = ""


class Arc(NamedTuple):
    """Counter-clockwise from ``start_deg`` to ``end_deg``, degrees from +X."""

    center: Pt
    radius: float
    start_deg: float
    end_deg: float
    role: Role = "visible"
    feature: str = ""


class HatchArea(NamedTuple):
    """``loops[0]`` is the outer boundary; ``loops[1:]`` are islands.

    It carries no ``role``: a hatch is always on ``ROLE_LAYER["hatch"]`` and its
    pattern comes from ``standards.materials.hatch_for(material)``.
    """

    loops: tuple[tuple[Pt, ...], ...]
    material: str = "steel"
    feature: str = ""


Prim = Arc | Line | HatchArea
