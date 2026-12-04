"""Servicio de vacantes: búsquedas filtradas y gestión de favoritos.

Los favoritos se guardan en 'usuarios.favoritos' como una lista de ObjectId
que apuntan a documentos de la colección 'vacantes'.
"""
import re
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId

from config.database import get_collections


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
    - tecnologias: $in en detalles.tecnologias; basta con que la vacante tenga alguna.
    - salario_minimo: $gte sobre detalles.salario.
    - ubicacion: $regex sin distinguir mayúsculas sobre ubicacion.
    Devuelve una lista de dicts con 'id' (str), lista para formatear en el bot.
    """
    vacantes = get_collections()["vacantes"]
    filtro: dict = {}

    palabra_clave = (palabra_clave or "").strip()
    if palabra_clave:
        filtro["$text"] = {"$search": palabra_clave}

    if tecnologias and isinstance(tecnologias, list):
        filtro["detalles.tecnologias"] = {"$in": tecnologias}

    if salario_minimo is not None:
        filtro["detalles.salario"] = {"$gte": float(salario_minimo)}

    if ubicacion:
        ubicacion = ubicacion.strip()
        if ubicacion:
            filtro["ubicacion"] = {"$regex": ubicacion, "$options": "i"}

    resultados = list(
        vacantes.find(filtro)
        .sort("fecha_publicacion", -1)
        .limit(limite)
    )
    return [_limpiar_vacante(doc) for doc in resultados]


def obtener_vacante_por_id(vacante_id: str) -> Optional[dict]:
    """Obtiene una vacante por su ObjectId. Devuelve None si no existe."""
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return None

    vacantes = get_collections()["vacantes"]
    doc = vacantes.find_one({"_id": vacante_id_obj})
    return _limpiar_vacante(doc) if doc else None


def agregar_favorito(telegram_id: int, vacante_id: str) -> bool:
    """Agrega una vacante a los favoritos del usuario.

    Usa $addToSet para evitar duplicados. Retorna True si se modificó el doc.
    """
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return False

    usuarios = get_collections()["usuarios"]
    resultado = usuarios.update_one(
        {"telegram_id": telegram_id},
        {"$addToSet": {"favoritos": vacante_id_obj}},
        upsert=False,
    )
    return resultado.modified_count > 0


def eliminar_favorito(telegram_id: int, vacante_id: str) -> bool:
    """Elimina una vacante de los favoritos del usuario.

    Usa $pull. Retorna True si se modificó el doc.
    """
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return False

    usuarios = get_collections()["usuarios"]
    resultado = usuarios.update_one(
        {"telegram_id": telegram_id},
        {"$pull": {"favoritos": vacante_id_obj}},
        upsert=False,
    )
    return resultado.modified_count > 0


def obtener_favoritos(telegram_id: int) -> list[dict]:
    """Obtiene todas las vacantes favoritas del usuario.

    Lee el arreglo 'favoritos' (ObjectIds) del usuario y busca los documentos
    correspondientes en la colección 'vacantes'.
    Devuelve una lista de dicts limpios con 'id' (str).
    """
    usuarios = get_collections()["usuarios"]
    usuario = usuarios.find_one({"telegram_id": telegram_id})

    if not usuario or not usuario.get("favoritos"):
        return []

    vacante_ids = usuario["favoritos"]
    vacantes = get_collections()["vacantes"]

    resultados = list(vacantes.find({"_id": {"$in": vacante_ids}}))
    return [_limpiar_vacante(doc) for doc in resultados]