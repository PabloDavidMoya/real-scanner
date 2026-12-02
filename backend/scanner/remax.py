"""Scraper de remax.com.py (índice de búsqueda de listados, POST con filtro OData)."""
import json
import re
import time
import urllib.error
import urllib.request

from .precios import convertir_a_gs, aplicar_precio_mayor
from .tipos import es_residencial
from .zonas import zona_label

URL = "https://www.remax.com.py/search/listing-search/docs/search"
TIPOS = {
    194: "Apartamento o piso", 799: "Apartamento o piso",
    202: "Casa", 198: "Casa", 205: "Casa", 3412: "Casa", 2907: "Casa", 5579: "Casa",
    5596: "Casa", 5582: "Casa",
    203: "Casa adosada", 3222: "Casa adosada",
    211: "Terreno", 18: "Terreno",
    13: "Local comercial", 1115: "Local comercial", 5546: "Local comercial",
    20: "Oficina", 3202: "Oficina",
    2901: "Galpón / Depósito",
    3499: "Edificio", 4710: "Edificio", 5575: "Edificio", 5576: "Edificio",
    14: "Campo / Estancia", 3192: "Campo / Estancia", 5573: "Campo / Estancia",
    15: "Cochera / Estacionamiento",
}
TRANSACTION_TYPE = {"alquiler": 260, "venta": 261}  # confirmado 17/10/2026 probando el endpoint en vivo
# Códigos de ListingStatusUID sacados del propio JS de remax.com.py (15/11/2026):
# 160 activa, 161 cancelada, 162 vencida, 164 con opción, 165 parcialmente alquilada,
# 166 prospecto, 167 alquilada, 168 reservada (sale agreed), 169 vendida,
# 170/171 vendida por otro/dueño, 1616 propuesta, 4812 borrador.
ESTADO_ACTIVA = 160
ESTADOS_RE_MAX = {160: "activa", 161: "cancelada", 162: "vencida", 164: "con opción",
                  165: "parcialmente alquilada", 166: "prospecto", 167: "alquilada",
                  168: "reservada", 169: "vendida", 170: "vendida por otro agente",
                  171: "vendida por el dueño", 1616: "propuesta", 4812: "borrador"}
POR_PAGINA = 200
MAX_PAGINAS = 25


class RemaxError(Exception):
    pass


def _post(body: dict, url: str = URL, intentos: int = 3) -> dict:
    """Reintenta: el servidor de RE/MAX corta conexiones de forma intermitente."""
    data = json.dumps(body).encode("utf-8")
    for i in range(intentos):
        req = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError):
            if i == intentos - 1:
                raise
            time.sleep(2 * (i + 1))


def motivo_inactiva(c: dict):
    """None si la ficha está ACTIVA de verdad; si no, el motivo legible."""
    st = c.get("ListingStatusUID")
    if st != ESTADO_ACTIVA:
        return f"estado RE/MAX: {ESTADOS_RE_MAX.get(st, st)}"
    if c.get("OnHoldListing"):
        return "en pausa (OnHold)"
    if c.get("IsViewable") is False:
        return "no visible en remax.com.py"
    sold_date = c.get("SoldDate")
    if sold_date and sold_date <= time.time():
        return "tiene fecha de cierre (alquilada/vendida)"
    exp = c.get("ExpiryDate")
    if exp and exp < time.time():
        return "contrato de captación vencido sin renovar"
    return None


def _normalizar(item: dict, operacion: str, cambio: float, rango_min_mult: float, rango_max_mult: float):
    c = item.get("content", item)
    tipo_uid = c.get("PropertyTypeUID")
    if tipo_uid not in TIPOS:
        return None
    if c.get("HidePricePublic"):
        return None
    if motivo_inactiva(c):
        return None
    descs = c.get("ListingDescriptions")
    desc = re.sub(r"<[^>]+>", " ", (descs or [{}])[0].get("Description", "") if isinstance(descs, list) else (descs or ""))
    precio_original = c.get("ListingPrice")
    moneda = c.get("ListingCurrency") or "USD"
    if not precio_original:
        return None
    precio_gs = convertir_a_gs(precio_original, moneda, cambio)
    precio_gs, nota = aplicar_precio_mayor(desc, precio_gs, moneda, rango_min_mult, rango_max_mult)
    fotos = sorted(c.get("ListingImages") or [], key=lambda x: x.get("Order", 0))
    fotos_urls = [f"https://cdn.gryphtech.com/userimages/114/Large/{f['FileName']}" for f in fotos if f.get("FileName")]
    coords = (c.get("Location") or {}).get("coordinates") or [None, None]
    # El código real de RE/MAX es MLSID (coincide con sus links públicos), no OfficeId-ListingId.
    mls_id = c.get("MLSID") or f"{c.get('OfficeId')}-{c.get('ListingId')}"
    shortlinks = c.get("ShortLinks") or []
    short_link = next((s.get("ShortLink", "") for s in shortlinks if s.get("LanguageCode") == "es-PY"), "")
    if not short_link and shortlinks:
        short_link = shortlinks[0].get("ShortLink", "")
    if short_link and not short_link.startswith("http"):
        short_link = "https://www.remax.com.py/" + short_link.lstrip("/")
    return {
        "fuente": "remax",
        "id_externo": mls_id,
        "operacion": operacion,
        "tipo": TIPOS[tipo_uid],
        "zona": c.get("City") or c.get("Province") or "",
        "estado_depto": c.get("Province"),
        "municipio": c.get("City"),
        "precio_gs": precio_gs,
        "precio_original": precio_original,
        "moneda_original": moneda,
        "nota_precio": nota,
        "dormitorios": c.get("NumberOfBedrooms"),
        "banos": c.get("NumberOfBathrooms"),
        "m2": c.get("BuiltArea") or c.get("TotalArea"),
        "fotos_count": len(fotos_urls),
        "link": short_link,
        "lat": coords[1],
        "lon": coords[0],
        "foto_preview": fotos_urls[0] if fotos_urls else None,
    }


def _iterar_paginas(tt, max_paginas: int = MAX_PAGINAS):
    for pagina in range(max_paginas):
        body = {
            "filter": (f"content/MacroRegionId eq 114 and content/TransactionTypeUID eq {tt}"
                       f" and content/ListingStatusUID eq {ESTADO_ACTIVA} and content/OnHoldListing eq false"),
            "top": POR_PAGINA,
            "skip": pagina * POR_PAGINA,
        }
        try:
            data = _post(body)
        except Exception as e:
            raise RemaxError(
                "No se pudo consultar RE/MAX ni con 3 intentos: el sitio puede estar caído o lento, "
                f"o cambió el endpoint ({e})."
            ) from e
        pagina_items = data.get("value") or data.get("results") or []
        if not isinstance(pagina_items, list):
            raise RemaxError("RE/MAX devolvió un formato inesperado.")
        yield pagina_items
        if len(pagina_items) < POR_PAGINA:
            break


def buscar(operacion: str, zona_ok, cfg: dict, limite=None, filtro_fn=None, max_paginas: int = MAX_PAGINAS):
    """Mismo contrato que century21.buscar(). Lanza RemaxError con un mensaje legible si el
    endpoint cambió o rechaza la request. Devuelve (resultados, total_visto, omitidos)."""
    tt = TRANSACTION_TYPE.get(operacion)
    if tt is None:
        raise RemaxError(f"Operación '{operacion}' no soportada para RE/MAX.")

    resultados, omitidos, total_visto = [], [], 0
    for items in _iterar_paginas(tt, max_paginas):
        for raw in items:
            total_visto += 1
            try:
                item = _normalizar(raw, operacion, float(cfg["cambio"]), float(cfg["rango_min_mult"]), float(cfg["rango_max_mult"]))
            except Exception as e:
                omitidos.append((raw.get("content", {}).get("ListingId", "?"), f"error normalizando: {e}"))
                continue
            if item is None:
                continue
            if not zona_ok(item["estado_depto"], item["municipio"]):
                continue
            if item["fotos_count"] < int(cfg["min_fotos"]):
                continue
            if es_residencial(item["tipo"]) and (item["dormitorios"] in (None, "") or item["banos"] in (None, "")):
                continue
            if item["precio_gs"] > int(cfg["tope_digitos_gs"]) and operacion == "alquiler":
                omitidos.append((item["id_externo"], "precio > 9 dígitos"))
                continue
            if filtro_fn and not filtro_fn(item):
                continue
            resultados.append(item)
            if limite and len(resultados) >= limite:
                return resultados, total_visto, omitidos
    return resultados, total_visto, omitidos
