"""One spelling per profile / material name.

Tekla, client CSVs and hand-typed stock disagree on case and spacing
("HEA 240", "hea240", " S275jr"). Every grouping / matching key goes
through :func:`canonical_name` so those variants are ONE group. The
result is also the display form: upper case, no whitespace (how Tekla
writes profiles). Dimensional separators such as ``*`` / ``X`` / ``.``
are kept as-is.
"""
from __future__ import annotations


def canonical_name(name: str | None) -> str:
    """Upper-case ``name`` and drop all (unicode) whitespace; ``None`` -> ``""``."""
    return "".join(str(name or "").split()).upper()
