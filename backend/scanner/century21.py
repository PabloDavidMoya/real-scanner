"""Scraper de century21.com.py (JSON que devuelve la búsqueda al agregar ?json=true)."""
import json
import re
import time
import urllib.error
import urllib.request

from .precios import convertir_a_gs, aplicar_precio_mayor
from .tipos import es_residencial
from .zonas import zona_label
from .verificacion import c21_vivo, motivo_por_titulo

TIPOS = {
    "casa": "Casa",
    "casa-duplex": "Casa adosada",
    "casa-en-condominio": "Casa adosada",
    "departamento": "Apartamento o piso",
    "departamento-en-pozo": "Apartamento o piso",
    "terreno": "Terreno",
    "local": "Local comercial",
    "oficinas": "Oficina",
    "nave": "Galpón / Depósito",
    "fabrica": "Galpón / Depósito",
    "inmueble-productivo": "Galpón / Depósito",
    "edificio": "Edificio",
    "estancia": "Campo / Estancia",
    "propiedad-agricola": "Campo / Estancia",
    "quinta": "Campo / Estancia",
    "estacionamiento": "Cochera / Estacionamiento",
}
OPERACION_API = {"alquiler": "renta", "venta": "venta"}
MAX_PAGINAS = 300


class _FinDePaginas(Exception):
    """Century21 se pasó de la última página: redirige a otra página o a una URL rota (404)."""


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            # Pasada la última página, Century21 redirige en vez de devolver una lista vacía.
            if resp.geturl().split("?")[0] != url.split("?")[0]:
                raise _FinDePaginas(resp.geturl())
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise _FinDePaginas(url) from e
        raise


def _get_json_con_reintentos(url: str, intentos: int = 3) -> dict:
    ultimo_error = None
    for i in range(intentos):
        try:
            return _get_json(url)
        except _FinDePaginas:
            raise
        except Exception as e:
            ultimo_error = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Century21 no respondió después de {intentos} intentos: {ultimo_error}")


def _iterar_propiedades(operacion_api: str, max_paginas: int = MAX_PAGINAS):
    n = 1
    ids_vistos = set()
    while n <= max_paginas:
        url = f"https://century21.com.py/busqueda/operacion_{operacion_api}/pagina_{n}?json=true"
        try:
            data = _get_json_con_reintentos(url)
        except _FinDePaginas:
            if n == 1:
                raise RuntimeError("Century21 no devolvió la primera página de búsqueda; puede que la web haya cambiado.")
            break
        props = data.get("propiedades") or []
        nuevas = [p for p in props if str(p.get("id")) not in ids_vistos]
        if not nuevas:
            break
        for p in nuevas:
            ids_vistos.add(str(p.get("id")))
            yield p
        n += 1


def _normalizar(p: dict, operacion: str, cambio: float, rango_min_mult: float, rango_max_mult: float) -> dict:
    desc = re.sub(r"\s+", " ", p.get("descripcion") or "").replace("⁠", "")
    precio_original = float(p["precio"])
    moneda = p["moneda"]
    precio_gs = convertir_a_gs(precio_original, moneda, cambio)
    precio_gs, nota = aplicar_precio_mayor(desc, precio_gs, moneda, rango_min_mult, rango_max_mult)
    fotos_urls = [f["large"] for f in (p.get("fotosArray") or [])]
    dorm = p.get("recamaras")
    banos = p.get("banios")
    return {
        "fuente": "century21",
        "id_externo": str(p["id"]),
        "operacion": operacion,
        "tipo": TIPOS.get(p.get("subTipoPropiedad"), p.get("subTipoPropiedad")),
        "zona": zona_label(p.get("estado"), p.get("municipio")),
        "estado_depto": p.get("estado"),
        "municipio": p.get("municipio"),
        "precio_gs": precio_gs,
        "precio_original": precio_original,
        "moneda_original": moneda,
        "nota_precio": nota,
        "dormitorios": int(float(dorm)) if dorm not in (None, "") else None,
        "banos": int(float(banos)) if banos not in (None, "") else None,
        "m2": p.get("m2C") or p.get("m2T"),
        "fotos_count": len(fotos_urls),
        "link": f"https://century21.com.py/p/{p['id']}",
        "lat": p.get("lat"),
        "lon": p.get("lon"),
        "foto_preview": fotos_urls[0] if fotos_urls else None,
    }


def buscar(operacion: str, zona_ok, cfg: dict, limite=None, filtro_fn=None,
           max_paginas: int = MAX_PAGINAS, verificar_activas: bool = True):
    """operacion: 'alquiler' | 'venta'. zona_ok(estado, municipio) -> bool.
    cfg: dict con cambio, min_fotos, rango_min_mult, rango_max_mult, tope_digitos_gs.
    filtro_fn(item) -> bool: filtro extra aplicado antes de contar el límite.
    max_paginas: tope de páginas a recorrer (cada una tarda ~2,5 s).
    verificar_activas: abre la ficha de cada candidata para descartar avisos terminados
    (2 requests por candidata; más lento pero más fiel).
    Devuelve (resultados, total_visto, omitidos); omitidos = [(id, motivo)]."""
    op_api = OPERACION_API[operacion]
    resultados = []
    omitidos = []
    total_visto = 0
    vistos_desc = set()
    for p in _iterar_propiedades(op_api, max_paginas):
        total_visto += 1
        if p.get("subTipoPropiedad") not in TIPOS:
            continue
        if not zona_ok(p.get("estado"), p.get("municipio")):
            continue
        nf = len(p.get("fotosArray") or [])
        if p.get("ocultarPrecioInternet") or not p.get("precio") or nf < int(cfg["min_fotos"]):
            continue
        tipo_label = TIPOS.get(p.get("subTipoPropiedad"))
        if es_residencial(tipo_label) and (p.get("recamaras") in (None, "") or p.get("banios") in (None, "")):
            continue
        # Misma descripción + mismo precio/dormitorios/baños/m2 = aviso repetido. Con solo la
        # descripción se descartaban unidades distintas del mismo edificio.
        desc_key = (re.sub(r"\s+", " ", (p.get("descripcion") or "")).strip().lower()[:200],
                    p.get("precio"), p.get("recamaras"), p.get("banios"), p.get("m2C") or p.get("m2T"))
        if desc_key in vistos_desc:
            omitidos.append((p["id"], "repetida"))
            continue
        vistos_desc.add(desc_key)
        item = _normalizar(p, operacion, float(cfg["cambio"]), float(cfg["rango_min_mult"]), float(cfg["rango_max_mult"]))
        if item["precio_gs"] > int(cfg["tope_digitos_gs"]) and operacion == "alquiler":
            omitidos.append((p["id"], "precio > 9 dígitos"))
            continue
        if filtro_fn and not filtro_fn(item):
            continue
        motivo = motivo_por_titulo(p.get("encabezado"), operacion)
        if not motivo and verificar_activas:
            try:
                motivo, _ = c21_vivo(p["id"])
            except Exception as e:
                motivo = f"no se pudo verificar la ficha ({e})"
        if motivo:
            omitidos.append((p["id"], motivo))
            continue
        resultados.append(item)
        if limite and len(resultados) >= limite:
            break
    return resultados, total_visto, omitidos
