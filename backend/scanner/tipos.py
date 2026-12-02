"""Categorías de tipo de propiedad unificadas entre fuentes."""
RESIDENCIALES = {"Casa", "Casa adosada", "Apartamento o piso"}

TIPOS_DISPONIBLES = [
    "Casa",
    "Casa adosada",
    "Apartamento o piso",
    "Terreno",
    "Local comercial",
    "Oficina",
    "Edificio",
    "Galpón / Depósito",
    "Campo / Estancia",
    "Cochera / Estacionamiento",
]


def es_residencial(tipo_label: str) -> bool:
    return tipo_label in RESIDENCIALES
