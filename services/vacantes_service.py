"""Servicio de vacantes: búsquedas filtradas y gestión de favoritos.

Los favoritos se guardan en 'usuarios.favoritos' como una lista de ObjectId
que apuntan a documentos de la colección 'vacantes'.
"""
import re
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId

from config.database import get_collections

# Nombres de campo de la colección 'vacantes'.
# Si el esquema del seed (issue #6) usa otros nombres, solo hay que cambiarlos aquí.
CAMPO_TECNOLOGIAS = "tecnologias"   # lista de strings
CAMPO_SALARIO = "salario"           # número
CAMPO_UBICACION = "ubicacion"       # string


def _a_objectid(valor) -> Optional[ObjectId]:
    """Convierte un str/ObjectId a ObjectId. Devuelve None si no es válido."""
    if isinstance(valor, ObjectId):
        return valor
    try:
        return ObjectId(str(valor))
    except (InvalidId, TypeError):
        return None


def _limpiar_vacante(doc: dict) -> dict:
    """Prepara una vacante para el bot: _id como str y sin campos internos."""
    limpio = dict(doc)
    limpio["id"] = str(limpio.pop("_id"))
    limpio.pop("score", None)
    return limpio


def buscar_vacantes(
    palabra_clave: Optional[str] = None,
    tecnologias: Optional[list[str]] = None,
    salario_minimo: Optional[float] = None,
    ubicacion: Optional[str] = None,
    limite: int = 10,
) -> list[dict]:
    """Busca vacantes combinando filtros opcionales (todos se aplican con AND).

    - palabra_clave: búsqueda con $text (usa el índice de texto).
    - tecnologias: $in; basta con que la vacante tenga alguna de ellas.
    - salario_minimo: $gte sobre el salario.
    - ubicacion: $regex sin distinguir mayúsculas.
    Devuelve una lista de dicts con 'id' (str), lista para formatear en el bot.
    """
    vacantes = get_collections()["vacantes"]
    filtro: dict = {}

    palabra_clave = (palabra_clave or "").strip()
    if palabra_clave:
        filtro["$text"] = {"$search": palabra_clave}