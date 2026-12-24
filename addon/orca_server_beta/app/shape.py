"""Antworten von Druckern auf den erwarteten Aufbau bringen. Ein Drucker (oder ein anderes Gerät unter seiner Adresse), der etwas
Unerwartetes schickt, darf die Statusanzeige nicht lahmlegen: Unpassende Teile fallen weg, der Rest gilt."""
from __future__ import annotations

import math

VALUE = object()   # einfacher Wert (Text, Zahl, Ja/Nein)


def fit(v, spec):
    """spec: {} = Objekt (mit genannten Unterteilen), [spec] = Liste davon, VALUE = einfacher Wert."""
    if spec is VALUE:
        return v if isinstance(v, (str, int, float)) else None
    if isinstance(spec, list):
        return [fit(x, spec[0]) for x in v if isinstance(x, dict)] if isinstance(v, list) else []
    if not isinstance(v, dict):
        return {}
    return {k: fit(x, spec[k]) if k in spec and x is not None else x for k, x in v.items()}


def no_nan(v):
    """NaN und unendlich gibt es in JSON nicht – als „unbekannt“ (leer) weitergeben."""
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {k: no_nan(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [no_nan(x) for x in v]
    return v
