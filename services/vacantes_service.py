"""Servicio de vacantes: búsquedas filtradas, paginación cursor-based y favoritos escalables.

"""
import re
from datetime import datetime, timezone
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


# ============================================================================
# FASE 1: PAGINACIÓN CURSOR-BASED + TECNOLOGÍAS DINÁMICAS
# ============================================================================

def obtener_tecnologias_disponibles(limite: int = 100) -> list[str]:
    """Obtiene todas las tecnologías únicas disponibles en vacantes.
    
    Usa aggregation pipeline para evitar cargar todos los documentos.
    Resultado: lista ordenada de tecnologías (sin hardcode).
    
    Args:
        limite: máximo de tecnologías a retornar (default: 100)
        
    Returns:
        Lista de strings con tecnologías únicas ordenadas alfabéticamente
    """
    vacantes = get_collections()["vacantes"]
    
    pipeline = [
        {"$unwind": "$detalles.tecnologias"},
        {"$group": {"_id": "$detalles.tecnologias"}},
        {"$sort": {"_id": 1}},
        {"$limit": limite},
    ]
    
    resultados = list(vacantes.aggregate(pipeline))
    return [doc["_id"] for doc in resultados]


def obtener_tecnologias_frecuentes(limite: int = 15) -> list[tuple[str, int]]:
    """Obtiene las tecnologías más demandadas con su conteo.
    
    Args:
        limite: top N de tecnologías (default: 15)
        
    Returns:
        Lista de tuplas (tecnologia, count) ordenada por frecuencia descendente
    """
    vacantes = get_collections()["vacantes"]
    
    pipeline = [
        {"$unwind": "$detalles.tecnologias"},
        {"$group": {"_id": "$detalles.tecnologias", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limite},
    ]
    
    resultados = list(vacantes.aggregate(pipeline))
    return [(doc["_id"], doc["count"]) for doc in resultados]


def buscar_vacantes(
    palabra_clave: Optional[str] = None,
    tecnologias: Optional[list[str]] = None,
    salario_minimo: Optional[float] = None,
    salario_maximo: Optional[float] = None,
    ubicacion: Optional[str] = None,
    modalidad: Optional[str] = None,
    cursor: Optional[str] = None,
    limite: int = 10,
) -> dict:
    """Busca vacantes combinando filtros opcionales (todos se aplican con AND).
    
    Implementa paginación cursor-based usando _id de MongoDB.
    Soporta búsquedas combinadas con múltiples filtros.
    
    Args:
        palabra_clave: búsqueda con $text (usa índice de texto)
        tecnologias: lista de tecnologías (cualquiera debe coincidir con $in)
        salario_minimo: salario mínimo con $gte
        salario_maximo: salario máximo con $lte
        ubicacion: búsqueda con $regex sin distinguir mayúsculas
        modalidad: modalidad exacta (Remoto, Presencial, Híbrida)
        cursor: ObjectId del último documento de la página anterior (para paginación)
        limite: cantidad de resultados por página (default: 10)
    
    Returns:
        dict con estructura:
        {
            "resultados": [list de vacantes limpias],
            "total_encontrados": int,
            "cursor_siguiente": str (ObjectId del último resultado para próxima página),
            "hay_mas": bool (si existen más resultados)
        }
    """
    vacantes = get_collections()["vacantes"]
    filtro: dict = {}

    # Filtro 1: Búsqueda de texto
    palabra_clave = (palabra_clave or "").strip()
    if palabra_clave:
        filtro["$text"] = {"$search": palabra_clave}

    # Filtro 2: Tecnologías (cualquiera debe coincidir)
    if tecnologias and isinstance(tecnologias, list):
        tecnologias_limpias = [t.strip() for t in tecnologias if t.strip()]
        if tecnologias_limpias:
            filtro["detalles.tecnologias"] = {"$in": tecnologias_limpias}

    # Filtro 3: Rango salarial
    rango_salario = {}
    if salario_minimo is not None:
        rango_salario["$gte"] = float(salario_minimo)
    if salario_maximo is not None:
        rango_salario["$lte"] = float(salario_maximo)
    if rango_salario:
        filtro["detalles.salario"] = rango_salario

    # Filtro 4: Ubicación (regex insensible a mayúsculas)
    if ubicacion:
        ubicacion = ubicacion.strip()
        if ubicacion:
            filtro["ubicacion"] = {"$regex": ubicacion, "$options": "i"}

    # Filtro 5: Modalidad (exacta)
    if modalidad:
        modalidad = modalidad.strip()
        if modalidad:
            filtro["detalles.modalidad"] = modalidad

    # Filtro 6: Cursor-based pagination
    cursor_obj = None
    if cursor:
        cursor_obj = _a_objectid(cursor)
        if cursor_obj:
            filtro["_id"] = {"$gt": cursor_obj}

    # Contar total encontrado (sin límite de cursor)
    filtro_sin_cursor = {k: v for k, v in filtro.items() if k != "_id" or not cursor}
    total_encontrados = vacantes.count_documents(filtro_sin_cursor)

    # Consultar con límite + 1 para saber si hay más resultados
    resultados = list(
        vacantes.find(filtro)
        .sort("_id", 1)
        .limit(limite + 1)
    )

    hay_mas = len(resultados) > limite
    if hay_mas:
        resultados = resultados[:limite]

    # Cursor siguiente (ObjectId del último resultado)
    cursor_siguiente = None
    if resultados:
        cursor_siguiente = str(resultados[-1]["_id"])

    return {
        "resultados": [_limpiar_vacante(doc) for doc in resultados],
        "total_encontrados": total_encontrados,
        "cursor_siguiente": cursor_siguiente,
        "hay_mas": hay_mas,
    }


def obtener_vacante_por_id(vacante_id: str) -> Optional[dict]:
    """Obtiene una vacante por su ObjectId. Devuelve None si no existe."""
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return None

    vacantes = get_collections()["vacantes"]
    doc = vacantes.find_one({"_id": vacante_id_obj})
    return _limpiar_vacante(doc) if doc else None


# ============================================================================
# FAVORITOS ESCALABLES (COLECCIÓN SEPARADA)
# ============================================================================

def agregar_favorito(telegram_id: int, vacante_id: str) -> bool:
    """Agrega una vacante a favoritos del usuario.
    
    FASE 2: Usa colección separada 'usuarios_favoritos' en lugar de array.
    Evita duplicados con índice único (telegram_id, vacante_id).
    
    Args:
        telegram_id: ID del usuario en Telegram
        vacante_id: ID de la vacante
        
    Returns:
        True si se agregó exitosamente, False si ya existía o error
    """
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return False

    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    
    try:
        usuarios_favoritos.insert_one({
            "telegram_id": telegram_id,
            "vacante_id": vacante_id_obj,
            "creado_en": datetime.now(timezone.utc),
        })
        return True
    except Exception:
        # Duplicate key error o error de inserción
        return False


def eliminar_favorito(telegram_id: int, vacante_id: str) -> bool:
    """Elimina una vacante de favoritos del usuario.
    
    Args:
        telegram_id: ID del usuario en Telegram
        vacante_id: ID de la vacante
        
    Returns:
        True si se eliminó exitosamente, False si no existía
    """
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return False

    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    resultado = usuarios_favoritos.delete_one({
        "telegram_id": telegram_id,
        "vacante_id": vacante_id_obj,
    })
    return resultado.deleted_count > 0


def es_favorito(telegram_id: int, vacante_id: str) -> bool:
    """Verifica si una vacante está en favoritos del usuario.
    
    Args:
        telegram_id: ID del usuario en Telegram
        vacante_id: ID de la vacante
        
    Returns:
        True si está en favoritos, False si no
    """
    vacante_id_obj = _a_objectid(vacante_id)
    if not vacante_id_obj:
        return False

    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    return usuarios_favoritos.find_one({
        "telegram_id": telegram_id,
        "vacante_id": vacante_id_obj,
    }) is not None


def obtener_favoritos(telegram_id: int, cursor: Optional[str] = None, limite: int = 10) -> dict:
    """Obtiene favoritos del usuario con paginación cursor-based.
    
    Args:
        telegram_id: ID del usuario en Telegram
        cursor: ObjectId para paginación (desde usuarios_favoritos)
        limite: cantidad de resultados por página
        
    Returns:
        dict con estructura:
        {
            "resultados": [vacantes limpias],
            "total": int (total de favoritos),
            "cursor_siguiente": str,
            "hay_mas": bool
        }
    """
    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    vacantes = get_collections()["vacantes"]

    # Construir filtro de paginación
    filtro_fav = {"telegram_id": telegram_id}
    if cursor:
        cursor_obj = _a_objectid(cursor)
        if cursor_obj:
            filtro_fav["_id"] = {"$gt": cursor_obj}

    # Contar total de favoritos (sin cursor)
    total = usuarios_favoritos.count_documents({"telegram_id": telegram_id})

    # Obtener IDs de favoritos con paginación
    favoritos_docs = list(
        usuarios_favoritos.find(filtro_fav)
        .sort("_id", 1)
        .limit(limite + 1)
    )

    hay_mas = len(favoritos_docs) > limite
    if hay_mas:
        favoritos_docs = favoritos_docs[:limite]

    # Obtener datos de vacantes
    vacante_ids = [doc["vacante_id"] for doc in favoritos_docs]
    vacantes_datos = list(vacantes.find({"_id": {"$in": vacante_ids}}))
    
    # Mapear por ID para mantener orden
    vacantes_por_id = {doc["_id"]: _limpiar_vacante(doc) for doc in vacantes_datos}
    resultados = [vacantes_por_id[vid] for vid in vacante_ids if vid in vacantes_por_id]

    cursor_siguiente = None
    if favoritos_docs:
        cursor_siguiente = str(favoritos_docs[-1]["_id"])

    return {
        "resultados": resultados,
        "total": total,
        "cursor_siguiente": cursor_siguiente,
        "hay_mas": hay_mas,
    }


def contar_favoritos(telegram_id: int) -> int:
    """Retorna el número total de favoritos de un usuario."""
    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    return usuarios_favoritos.count_documents({"telegram_id": telegram_id})


def migrar_favoritos_legacy(telegram_id: int) -> int:
    """Migra favoritos desde array en usuarios a colección usuarios_favoritos.
    
    Función de migración para compatibilidad hacia atrás (Fase 2).
    Se ejecuta una sola vez por usuario.
    
    Args:
        telegram_id: ID del usuario en Telegram
        
    Returns:
        Cantidad de favoritos migrados
    """
    usuarios = get_collections()["usuarios"]
    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    
    usuario = usuarios.find_one({"telegram_id": telegram_id})
    if not usuario:
        return 0
    
    favoritos_legacy = usuario.get("favoritos", [])
    if not favoritos_legacy:
        return 0
    
    migrados = 0
    for vacante_id_obj in favoritos_legacy:
        try:
            usuarios_favoritos.insert_one({
                "telegram_id": telegram_id,
                "vacante_id": vacante_id_obj,
                "creado_en": datetime.now(timezone.utc),
            })
            migrados += 1
        except Exception:
            # Si ya existe, ignorar
            pass
    
    # Limpiar array legacy
    if migrados > 0:
        usuarios.update_one(
            {"telegram_id": telegram_id},
            {"$set": {"favoritos": []}}
        )
    
    return migrados
