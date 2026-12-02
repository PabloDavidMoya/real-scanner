"""Verificación de que un aviso de Century21 sigue activo.

El buscador de Century21 marca todo como 'enPromocion', incluso avisos cuya ficha responde
404 'AVISO TERMINADO': la única señal confiable es abrir la ficha.
"""
import json
import re
import urllib.error
import urllib.request

_RESERVADO_RE = re.compile(r"\b(reservad[oa]s?|se[ñn]ad[oa]s?|no\s+disponible)\b", re.I)
_CERRADO_RE = {
    "alquiler": re.compile(r"\b(ya\s+)?alquilad[oa]s?\b", re.I),
    "venta": re.compile(r"\b(ya\s+)?vendid[oa]s?\b", re.I),
}


def motivo_por_titulo(titulo: str, operacion: str):
    """Solo el TÍTULO: en la descripción 'se vende alquilado' (inversión) es normal."""
    t = titulo or ""
    m = _RESERVADO_RE.search(t)
    if m:
        return f"el título dice '{m.group(0)}'"
    rx = _CERRADO_RE.get(operacion)
    m = rx.search(t) if rx else None
    if m:
        return f"el título dice '{m.group(0)}'"
    return None


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def c21_vivo(id_externo):
    """(motivo_inactiva | None, entity | None). Lanza excepción solo si no se pudo determinar."""
    try:
        req = urllib.request.Request(f"https://century21.com.py/p/{id_externo}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp.read(1)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return f"aviso terminado en Century21 ({e.code} {e.reason})", None
        raise
    try:
        d = _get_json(f"https://century21.com.py/p/{id_externo}?json=true")
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return f"aviso terminado en Century21 ({e.code} {e.reason})", None
        raise
    ent = d.get("entity") or {}
    if not ent:
        return "Century21 no devolvió la ficha", None
    if ent.get("status") and ent.get("status") != "enPromocion":
        return f"estado Century21: {ent.get('status')}", ent
    return None, ent
