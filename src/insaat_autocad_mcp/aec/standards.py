"""Office presets, with a compact ISO 13567-inspired field mapping."""

from collections import Counter

_ROLES = [
    "wall",
    "column",
    "door",
    "window",
    "hvac",
    "power",
    "room",
    "grid",
    "text",
    "title",
    "revision",
    "pipe",
]
PRESETS = {
    key: dict(zip(_ROLES, names.split(), strict=True))
    for key, names in {
        "AIA": "A-WALL S-COL A-DOOR A-GLAZ M-HVAC E-POWR A-AREA S-GRID A-ANNO-TEXT A-ANNO-TTLB A-ANNO-REVS P-PIPE",
        "TR_INSAAT": "A-DUVAR S-KOLON A-KAPI A-PENCERE M-TESISAT E-ELEKTRIK A-ODA S-AKS A-YAZI A-ANTET A-REVIZYON M-BORU",
        "ISO13567": "A-21----E- S-22----E- A-32----E- A-31----E- M-57----E- E-63----E- A-81----E- S-29----G- A-------T- A-------B- A-------R- P-53----E-",
    }.items()
}
ALIASES = {k: k for k in _ROLES}
ALIASES.update(
    {
        "walls": "wall",
        "doors": "door",
        "windows": "window",
        "a-window": "window",
        "a-wind": "window",
        "col": "column",
        "s-cols": "column",
        "rooms": "room",
        "a-room": "room",
        "duvar": "wall",
        "kapi": "door",
        "elektrik": "power",
        "pencere": "window",
        "kolon": "column",
        "oda": "room",
        "tesisat": "hvac",
    }
)
for preset in PRESETS.values():
    ALIASES.update({v.lower(): k for k, v in preset.items()})


def ensure_layer(doc, name, color=7):
    if name not in doc.layers:
        doc.layers.add(name, color=color)
    return doc.layers.get(name)


def standardize(doc, preset="AIA", action="remap", dry_run=True, mapping=None, layer=None):
    names = PRESETS[preset.upper()]
    if action in ("create", "lock", "unlock"):
        if not layer:
            raise ValueError("Provide a layer name")
        if not dry_run:
            if action == "create":
                ensure_layer(doc, layer)
            else:
                getattr(doc.layers.get(layer), action)()
        return {"layer": layer, "action": action, "dry_run": dry_run}
    if action not in ("audit", "remap"):
        raise ValueError("Use audit, remap, lock, unlock or create")
    counts = Counter(e.dxf.layer.casefold() for b in doc.blocks for e in b)
    changes = {}
    unknown = []
    if mapping is not None:
        for old in mapping:
            if old not in doc.layers or old.casefold() in ("0", "defpoints"):
                raise ValueError(f"Unknown or reserved source layer {old}")
        normalized = {key.casefold(): value for key, value in mapping.items()}
        if len(normalized) != len(mapping):
            raise ValueError("A layer can have only one destination")
    for item in doc.layers:
        old = item.dxf.name
        if old.casefold() in ("0", "defpoints"):
            continue
        target = (
            normalized.get(old.casefold())
            if mapping is not None
            else names.get(ALIASES.get(old.lower()))
        )
        if not target:
            unknown.append(old)
        elif old.casefold() != target.casefold():
            changes[old] = target
    sources = {x.casefold() for x in changes}
    if any(v.casefold() in sources | {"0", "defpoints"} for v in changes.values()):
        raise ValueError("Separate chained mappings and avoid reserved layers")
    dry_run = dry_run or action == "audit"
    if not dry_run:
        for old, new in changes.items():
            src = doc.layers.get(old)
            if src.is_locked() or (new in doc.layers and doc.layers.get(new).is_locked()):
                raise ValueError("Unlock the affected layers first")
            if new not in doc.layers:
                src.rename(new)
            else:
                for ent in doc.entitydb.values():
                    if (
                        ent.is_alive
                        and ent.dxf.is_supported("layer")
                        and ent.dxf.layer.casefold() == old.casefold()
                    ):
                        ent.dxf.layer = new
                if doc.header["$CLAYER"].casefold() == old.casefold():
                    doc.header["$CLAYER"] = new
                doc.layers.remove(old)
    return {
        "mapping": changes,
        "unmapped": unknown,
        "dry_run": dry_run,
        "affected": sum(counts[k.casefold()] for k in changes),
    }
