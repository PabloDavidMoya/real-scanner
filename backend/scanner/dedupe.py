"""Deduplicado entre candidatas de distintas fuentes: mismas coordenadas (~25 m),
mismos dormitorios y precio dentro de +-8%."""
import math

PRIORIDAD_FUENTE = {"century21": 1, "remax": 2}


def _distancia_m(lat1, lon1, lat2, lon2) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (float(lat1), float(lon1), float(lat2), float(lon2)))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12_742_000 * math.asin(math.sqrt(a))


def es_duplicado_coordenadas(a: dict, b: dict, tolerancia_m=25, tolerancia_precio=0.08) -> bool:
    try:
        d = _distancia_m(a["lat"], a["lon"], b["lat"], b["lon"])
    except (TypeError, ValueError, KeyError):
        return False
    if d > tolerancia_m:
        return False
    if a.get("dormitorios") != b.get("dormitorios"):
        return False
    pa, pb = a.get("precio_gs"), b.get("precio_gs")
    if not pa or not pb:
        return False
    return abs(pa - pb) <= tolerancia_precio * max(pa, pb)


def elegir_preferida(a: dict, b: dict) -> dict:
    """Entre dos candidatas duplicadas, prioriza Century21 sobre RE/MAX."""
    pa = PRIORIDAD_FUENTE.get(a.get("fuente"), 9)
    pb = PRIORIDAD_FUENTE.get(b.get("fuente"), 9)
    return a if pa <= pb else b
