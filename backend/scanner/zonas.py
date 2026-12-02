"""Agrupación de zonas (Asunción, Gran Asunción, aledañas), barrios de Asunción y prioridad de orden."""
import re
import unicodedata

GRUPOS = {
    "asuncion": {"nombre": "Asunción (capital)"},
    "gran_asuncion": {"nombre": "Gran Asunción"},
    "aledanas": {"nombre": "Ciudades aledañas"},
}

MUNICIPIOS_GRAN_ASUNCION_CANON = [
    "Luque", "San Lorenzo", "Lambaré", "Fernando de la Mora",
    "Mariano Roque Alonso", "Villa Elisa", "Ñemby", "Limpio",
]
MUNICIPIOS_ALEDANAS_CANON = [
    "Capiatá", "Areguá", "Itauguá", "Itá", "Ypané", "Guarambaré",
]

MUNICIPIOS_GRAN_ASUNCION = {
    "luque", "san lorenzo", "lambaré", "fernando de la mora",
    "mariano roque alonso", "villa elisa", "ñemby", "nemby", "limpio",
}
MUNICIPIOS_ALEDANAS = {
    "capiatá", "capiata", "areguá", "aregua", "itauguá", "itauguá", "itá", "ita",
    "ypané", "ypane", "guarambaré", "guarambare",
}


def _slug(texto: str) -> str:
    t = (texto or "").strip().lower()
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    return t.replace(" ", "_")


# Zonas específicas seleccionables en el formulario -- una por municipio (más Asunción capital
# como bloque único, porque ahí "municipio" en los datos de origen es el barrio, no un municipio).
ZONAS = (
    [{"clave": "asuncion", "nombre": "Asunción (capital)", "grupo": "asuncion"}]
    + [{"clave": _slug(m), "nombre": m, "grupo": "gran_asuncion"} for m in MUNICIPIOS_GRAN_ASUNCION_CANON]
    + [{"clave": _slug(m), "nombre": m, "grupo": "aledanas"} for m in MUNICIPIOS_ALEDANAS_CANON]
)


# ---------- Barrios ----------
# Barrios tildables dentro de cada zona. Cada entrada: "Nombre canónico" o
# ("Nombre canónico", ["alias", ...]) -- los alias cubren cómo lo escriben los portales
# ("Mcal. López", "Mme. Lynch", "Carmelitas"...). Se comparan sin acentos/mayúsculas/puntos.
# Para habilitar barrios en otra zona basta con llenar su lista. OJO: hoy solo Asunción trae
# el barrio como dato confiable en todas las fuentes (en Central el "municipio" es la ciudad), así que en las otras
# zonas el barrio se busca en el texto de la zona/dirección y puede no matchear siempre.
BARRIOS = {
    "asuncion": [
        "Banco San Miguel", "Bella Vista", "Bernardino Caballero", "Boggiani", "Botánico",
        ("Cañada del Ybyray", ["los mangales"]), "Carlos Antonio López", "Catedral",
        "Ciudad Nueva", ("Dr. Francia", ["doctor francia", "dr gaspar rodriguez de francia"]),
        ("General Caballero", ["gral caballero"]), ("General Díaz", ["gral diaz"]),
        "Herrera", "Hipódromo", "Itá Enramada", "Itá Pytã Punta", ("Jara", ["barrio jara"]),
        "La Encarnación", ("Las Carmelitas", ["carmelitas"]), "Las Lomas", "Las Mercedes",
        "Loma Pytá", "Los Laureles", ("Madame Lynch", ["mme lynch"]), "Manorá",
        ("Mariscal Estigarribia", ["mcal estigarribia"]), ("Mariscal López", ["mcal lopez"]),
        "Mbocayaty", ("Mburicaó", ["barrio mburicao"]), "Mburucuyá", "Nazareth", "Obrero",
        "Panambí Reta", "Panambí Verá", ("Pettirossi", ["silvio pettirossi"]), "Pinozá",
        ("Primer Presidente", ["1er presidente"]), "Recoleta", "Republicano",
        ("Ricardo Brugada", ["chacarita"]), "Roberto L. Pettit", "Sajonia", "Salvador del Mundo",
        "San Antonio", "San Cristóbal", "San Jorge", "San Pablo", "San Roque", "San Vicente",
        "Santa Ana", "Santa Librada", "Santa María", ("Santa Rosa", ["sta rosa"]),
        ("Santísima Trinidad", ["sma trinidad", "trinidad"]), ("Santo Domingo", ["sto domingo"]),
        "Seminario", "Tablada Nueva", "Tacumbú", "Tembetary", "Terminal",
        "Virgen de Fátima", "Virgen de la Asunción", "Virgen del Huerto", "Villa Aurelia",
        "Villa Morra", "Vista Alegre", ("Ycuá Satí", ["ycua sati"]), "Ytay", "Zeballos Cué",
    ],
    # Espacio para los barrios del resto de las zonas (llenar la lista cuando haga falta),
    # ej. "luque": ["Centro", "Cañada San Rafael", ("Laurelty", ["laurelti"])],
    **{_slug(m): [] for m in MUNICIPIOS_GRAN_ASUNCION_CANON + MUNICIPIOS_ALEDANAS_CANON},
}


def _norm(texto: str) -> str:
    """'Mcal. López, Asunción' -> 'mcal lopez asuncion' (para comparar alias por palabra)."""
    t = _slug(texto).replace("_", " ")
    return " ".join(re.sub(r"[^a-z0-9ñ]+", " ", t).split())


def _barrios_de(clave: str) -> list[dict]:
    out = []
    for b in BARRIOS.get(clave, []):
        nombre, alias = (b, []) if isinstance(b, str) else b
        claves_texto = {_norm(nombre)} | {_norm(a) for a in alias}
        out.append({"clave": f"{clave}:{_slug(nombre)}", "nombre": nombre, "alias": claves_texto})
    return out


_BARRIOS_IDX = {clave: _barrios_de(clave) for clave in BARRIOS}


def barrio_en_texto(clave: str, texto: str) -> str | None:
    """Clave 'zona:barrio' del barrio de `clave` mencionado en `texto`, o None. Si el texto
    nombra varios ('Las Lomas (Carmelitas)'), gana el que aparece primero."""
    t = f" {_norm(texto)} "
    mejor = None  # (posición, -largo, clave)
    for b in _BARRIOS_IDX.get(clave, []):
        for a in b["alias"]:
            pos = t.find(f" {a} ")
            if pos >= 0 and (mejor is None or (pos, -len(a)) < mejor[:2]):
                mejor = (pos, -len(a), b["clave"])
    return mejor[2] if mejor else None


def grupos_con_zonas() -> dict:
    """Para el template: cada grupo con su lista de zonas específicas tildables por separado
    (y los barrios de cada zona, si tiene cargados)."""
    out = {}
    for clave, info in GRUPOS.items():
        zs = [{**z, "barrios": [{"clave": b["clave"], "nombre": b["nombre"]} for b in _BARRIOS_IDX.get(z["clave"], [])]}
              for z in ZONAS if z["grupo"] == clave]
        out[clave] = {"nombre": info["nombre"], "zonas": zs}
    return out


def grupo_de(estado: str, municipio: str) -> str | None:
    e = (estado or "").lower()
    m = (municipio or "").lower()
    if e.startswith("asunci"):
        return "asuncion"
    if m in MUNICIPIOS_GRAN_ASUNCION:
        return "gran_asuncion"
    if m in MUNICIPIOS_ALEDANAS:
        return "aledanas"
    return None


def clave_zona(estado: str, municipio: str) -> str | None:
    """Zona específica (no el grupo) a la que pertenece la propiedad -- lo que se compara
    contra la selección del usuario en el formulario."""
    g = grupo_de(estado, municipio)
    if g == "asuncion":
        return "asuncion"
    if g is not None:
        return _slug(municipio)
    return None


def zona_permitida(estado: str, municipio: str, zonas_seleccionadas: list[str],
                   parcial: bool = False, texto_barrio: str | None = None) -> bool:
    """La selección mezcla zonas enteras ('asuncion', 'luque') y barrios ('asuncion:villa_morra').
    parcial=True: todavía no se sabe el barrio (ej. Clasipar antes de abrir la ficha) -> pasa si
    la zona o alguno de sus barrios está tildado; hay que re-chequear después con el barrio.
    texto_barrio: de dónde sacar el barrio cuando no viene en `municipio` (zonas fuera de Asunción)."""
    clave = clave_zona(estado, municipio)
    if clave is None:
        return False
    if clave in zonas_seleccionadas:
        return True
    barrios_sel = [z for z in zonas_seleccionadas if z.startswith(clave + ":")]
    if not barrios_sel:
        return False
    if parcial:
        return True
    texto = municipio if clave == "asuncion" else (texto_barrio or "")
    return barrio_en_texto(clave, texto) in barrios_sel


def zona_prioridad(estado: str, municipio: str) -> int:
    g = grupo_de(estado, municipio)
    return {"asuncion": 1, "gran_asuncion": 2, "aledanas": 3}.get(g, 9)


def zona_label(estado: str, municipio: str) -> str:
    m = municipio or ""
    e = (estado or "").lower()
    return f"{m}, Asunción" if e.startswith("asunci") else m
