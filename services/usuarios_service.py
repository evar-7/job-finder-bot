"""Servicios CRUD para la colección 'usuarios' y estadísticas del mercado laboral.

Funciones:
- obtener_usuario: Lectura de perfil del usuario
- actualizar_preferencias: $set para puesto, tecnologías, salario_minimo
- agregar_alerta: $push/$addToSet para alertas
- eliminar_alerta: $pull para eliminar alertas específicas
- eliminar_cuenta_o_historial: delete_one o limpieza de datos
- obtener_estadisticas: Aggregation pipelines para métricas del mercado
"""
from datetime import datetime
from typing import Any

from config.database import get_collections
from database.indexes_aggregations import pipeline_top_tecnologias, pipeline_vacantes_por_ubicacion_o_modalidad


def obtener_usuario(telegram_id: int) -> dict[str, Any] | None:
    """Consulta y devuelve el perfil de un usuario de la colección 'usuarios'.
    
    Args:
        telegram_id: ID de Telegram del usuario
        
    Returns:
        Documento del usuario o None si no existe
    """
    usuarios = get_collections()["usuarios"]
    return usuarios.find_one({"telegram_id": telegram_id})


def actualizar_preferencias(
    telegram_id: int,
    puesto: str | None = None,
    tecnologias: list[str] | None = None,
    salario_minimo: float | int | None = None,
) -> bool:
    """Actualiza las preferencias de búsqueda del usuario usando $set.
    
    Solo actualiza los campos que se pasan explícitamente (no None).
    Para limpiar un campo, pasa "" (string vacío) o [] (lista vacía).
    
    Args:
        telegram_id: ID de Telegram del usuario
        puesto: Puesto deseado (ej: "Python Junior"), "" para limpiar
        tecnologias: Lista de tecnologías de interés, [] para limpiar
        salario_minimo: Salario mínimo requerido, None para NO cambiar
        
    Returns:
        True si se actualizó correctamente, False si no hay cambios
    """
    usuarios = get_collections()["usuarios"]
    
    campos_actualizar = {}
    
    # Solo actualizar si se pasa explícitamente (no es None por default)
    # Esto permite pasar "" o [] para limpiar, pero no afecta otros campos
    if puesto is not None:
        campos_actualizar["preferencias.puesto"] = puesto
    if tecnologias is not None:
        campos_actualizar["preferencias.tecnologias"] = tecnologias
    if salario_minimo is not None:
        campos_actualizar["preferencias.salario_minimo"] = salario_minimo
    
    campos_actualizar["actualizado_en"] = datetime.utcnow()
    
    # Debe tener al menos 1 campo además de actualizado_en
    if len(campos_actualizar) <= 1:
        return False
    
    resultado = usuarios.update_one(
        {"telegram_id": telegram_id},
        {"$set": campos_actualizar}
    )
    
    return resultado.modified_count > 0


def agregar_alerta(telegram_id: int, alerta: dict[str, Any]) -> bool:
    """Agrega una alerta al arreglo 'alertas' del usuario usando $addToSet.
    
    Args:
        telegram_id: ID de Telegram del usuario
        alerta: Documento de alerta {criterio, tecnologias, salario_minimo, fecha_creada, etc.}
        
    Returns:
        True si se agregó correctamente, False si no existe el usuario
    """
    usuarios = get_collections()["usuarios"]
    
    alerta_completa = {
        **alerta,
        "fecha_creada": datetime.utcnow(),
        "activa": True
    }
    
    resultado = usuarios.update_one(
        {"telegram_id": telegram_id},
        {"$addToSet": {"alertas": alerta_completa}}
    )
    
    return resultado.modified_count > 0


def eliminar_alerta(telegram_id: int, criterio_alerta: Any) -> bool:
    """Elimina una alerta específica del arreglo 'alertas' usando $pull.
    
    Args:
        telegram_id: ID de Telegram del usuario
        criterio_alerta: Criterio para identificar la alerta (ej: {"_id": ObjectId(...)} o {"nombre": "Python Alert"})
        
    Returns:
        True si se eliminó correctamente, False si no existe el usuario
    """
    usuarios = get_collections()["usuarios"]
    
    resultado = usuarios.update_one(
        {"telegram_id": telegram_id},
        {"$pull": {"alertas": criterio_alerta}}
    )
    
    return resultado.modified_count > 0


def eliminar_cuenta_o_historial(telegram_id: int, solo_historial: bool = False) -> bool:
    """Elimina o limpia datos del usuario.
    
    Args:
        telegram_id: ID de Telegram del usuario
        solo_historial: Si True, limpia alertas/favoritos/búsquedas; si False, elimina el usuario completamente
        
    Returns:
        True si se completó correctamente, False si no existe el usuario
    """
    usuarios = get_collections()["usuarios"]
    usuarios_favoritos = get_collections()["usuarios_favoritos"]
    
    if solo_historial:
        resultado = usuarios.update_one(
            {"telegram_id": telegram_id},
            {
                "$set": {
                    "alertas": [],
                    "historial_busquedas": [],
                    "actualizado_en": datetime.utcnow()
                }
            }
        )
        return resultado.modified_count > 0
    else:
        resultado_usuario = usuarios.delete_one({"telegram_id": telegram_id})
        usuarios_favoritos.delete_many({"telegram_id": telegram_id})
        return resultado_usuario.deleted_count > 0


def obtener_estadisticas() -> dict[str, Any]:
    """Ejecuta aggregation pipelines para obtener estadísticas del mercado laboral.
    
    Returns:
        Diccionario con:
        - top_tecnologias: Top 10 tecnologías más demandadas
        - vacantes_por_ubicacion: Distribución de vacantes por ubicación
        - vacantes_por_modalidad: Distribución de vacantes por modalidad
        - resumen_salarios: Estadísticas de salarios
    """
    vacantes = get_collections()["vacantes"]
    
    top_techs = pipeline_top_tecnologias(limite=10)
    
    ubicacion_modalidad = pipeline_vacantes_por_ubicacion_o_modalidad()
    
    salarios_pipeline = [
        {"$group": {
            "_id": None,
            "salario_promedio": {"$avg": "$detalles.salario"},
            "salario_minimo": {"$min": "$detalles.salario"},
            "salario_maximo": {"$max": "$detalles.salario"},
            "total_vacantes": {"$sum": 1}
        }}
    ]
    salarios_resultado = list(vacantes.aggregate(salarios_pipeline))
    salarios = salarios_resultado[0] if salarios_resultado else {}
    
    return {
        "top_tecnologias": top_techs,
        "vacantes_por_ubicacion": ubicacion_modalidad.get("por_ubicacion", []),
        "vacantes_por_modalidad": ubicacion_modalidad.get("por_modalidad", []),
        "resumen_salarios": {
            "promedio": salarios.get("salario_promedio", 0),
            "minimo": salarios.get("salario_minimo", 0),
            "maximo": salarios.get("salario_maximo", 0),
            "total_vacantes": salarios.get("total_vacantes", 0)
        }
    }
