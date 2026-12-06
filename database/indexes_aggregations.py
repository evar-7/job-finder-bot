"""Índices de MongoDB y verificación de su uso con explain("executionStats").

Ejecutar desde la raíz del proyecto:
    python -m database.indexes_aggregations
"""
from pymongo import ASCENDING, DESCENDING, TEXT

from config.database import get_collections


def crear_indices() -> list[str]:
    """Crea (o verifica que existan) los índices de 'vacantes' y 'usuarios_favoritos'.
    
    Índices para vacantes:
    - Índice de texto sobre título, empresa y descripción (para $text).
    - Índice compuesto por tecnologías + salario + ubicación (para búsquedas combinadas).
    - Índice en fecha_publicacion (para ordenamiento y TTL).
    - Índice en modalidad (para filtros por modalidad).
    
    Índices para usuarios_favoritos:
    - Índice compuesto (telegram_id, vacante_id) para evitar duplicados.
    - Índice en telegram_id para búsquedas rápidas.
    
    Devuelve los nombres de los índices creados/verificados.
    """
    vacantes = get_collections()["vacantes"]
    usuarios_favoritos = get_collections()["usuarios_favoritos"]

    # Limpiar índices antiguos
    try:
        vacantes.drop_index("idx_tecnologias_salario_ubicacion")
        print("[+] Indice antiguo 'idx_tecnologias_salario_ubicacion' eliminado")
    except Exception:
        pass  # No existía

    # Índices en colección vacantes
    nombres = [
        vacantes.create_index(
            [("titulo", TEXT), ("empresa", TEXT), ("descripcion", TEXT)],
            weights={"titulo": 5, "empresa": 2, "descripcion": 1},
            default_language="spanish",
            name="idx_texto_vacantes",
        ),
        vacantes.create_index(
            [("detalles.tecnologias", ASCENDING), ("detalles.salario", DESCENDING), ("ubicacion", ASCENDING)],
            name="idx_tecnologias_salario_ubicacion",
        ),
        vacantes.create_index(
            [("fecha_publicacion", DESCENDING)],
            name="idx_fecha_publicacion",
        ),
        vacantes.create_index(
            [("detalles.modalidad", ASCENDING)],
            name="idx_modalidad",
        ),
    ]
    
    # Índices en colección usuarios_favoritos
    nombres.extend([
        usuarios_favoritos.create_index(
            [("telegram_id", ASCENDING), ("vacante_id", ASCENDING)],
            unique=True,
            name="idx_usuario_vacante_unique",
        ),
        usuarios_favoritos.create_index(
            [("telegram_id", ASCENDING)],
            name="idx_telegram_id",
        ),
        usuarios_favoritos.create_index(
            [("creado_en", DESCENDING)],
            name="idx_creado_en",
        ),
    ])
    
    return nombres


def pipeline_top_tecnologias(limite: int = 5) -> list[dict]:
    """Aggregation pipeline: Top N tecnologías más demandadas.
    
    Etapas:
    1. $unwind: Desplegar el array detalles.tecnologias
    2. $group: Agrupar por tecnología y contar ocurrencias
    3. $sort: Ordenar descendente por count
    4. $limit: Limitar a N resultados
    
    Args:
        limite: Número máximo de tecnologías a devolver (default 5)
        
    Returns:
        Lista de dicts con {_id: "tecnologia", count: numero}
    """
    vacantes = get_collections()["vacantes"]
    
    pipeline = [
        {"$unwind": "$detalles.tecnologias"},
        {"$group": {
            "_id": "$detalles.tecnologias",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}},
        {"$limit": limite}
    ]
    
    return list(vacantes.aggregate(pipeline))


def pipeline_vacantes_por_ubicacion_o_modalidad() -> dict:
    """Aggregation pipeline: Distribución de vacantes por ubicación y modalidad.
    
    Calcula:
    - Top ubicaciones con más vacantes
    - Top modalidades de trabajo con más vacantes
    
    Returns:
        Dict con claves:
        - por_ubicacion: Lista de {_id: "ubicacion", count: numero}
        - por_modalidad: Lista de {_id: "modalidad", count: numero}
    """
    vacantes = get_collections()["vacantes"]
    
    pipeline_ubicacion = [
        {"$group": {
            "_id": "$ubicacion",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}},
        {"$limit": 10}
    ]
    
    pipeline_modalidad = [
        {"$group": {
            "_id": "$detalles.modalidad",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}}
    ]
    
    por_ubicacion = list(vacantes.aggregate(pipeline_ubicacion))
    por_modalidad = list(vacantes.aggregate(pipeline_modalidad))
    
    return {
        "por_ubicacion": por_ubicacion,
        "por_modalidad": por_modalidad
    }


def _buscar_etapas(plan: dict, etapas: list[str], indices: list[str]) -> None:
    """Recorre el plan de ejecución y junta los nombres de etapa e índices usados."""
    if not isinstance(plan, dict):
        return
    if "stage" in plan:
        etapas.append(plan["stage"])
    if plan.get("indexName"):
        indices.append(plan["indexName"])
    if "inputStage" in plan:
        _buscar_etapas(plan["inputStage"], etapas, indices)
    for hijo in plan.get("inputStages", []):
        _buscar_etapas(hijo, etapas, indices)


def consultar_uso_indice(filtro: dict) -> dict:
    """Ejecuta explain("executionStats") sobre 'vacantes' con el filtro dado.

    Devuelve un resumen: si usó índice, cuál, etapas, documentos/claves examinados,
    documentos devueltos y tiempo de ejecución.
    """
    vacantes = get_collections()["vacantes"]
    explicacion = vacantes.find(filtro).explain()

    stats = explicacion.get("executionStats", {})
    plan_ganador = explicacion.get("queryPlanner", {}).get("winningPlan", {})

    etapas: list[str] = []
    indices: list[str] = []
    _buscar_etapas(plan_ganador, etapas, indices)

    return {
        "filtro": filtro,
        "usa_indice": bool(indices),
        "indices_usados": sorted(set(indices)),
        "etapas": etapas,
        "docs_examinados": stats.get("totalDocsExamined"),
        "claves_examinadas": stats.get("totalKeysExamined"),
        "docs_devueltos": stats.get("nReturned"),
        "tiempo_ms": stats.get("executionTimeMillis"),
    }


if __name__ == "__main__":
    print("Creando indices MongoDB...")
    indices = crear_indices()
    print(f"[OK] Indices creados: {indices}\n")
    
    print("Probando pipelines de agregacion...")
    
    print("\n1. Top 5 Tecnologias:")
    top_techs = pipeline_top_tecnologias(5)
    for tech in top_techs:
        print(f"   {tech['_id']}: {tech['count']} vacantes")
    
    print("\n2. Vacantes por Ubicacion y Modalidad:")
    dist = pipeline_vacantes_por_ubicacion_o_modalidad()
    print("   Ubicaciones:")
    for loc in dist["por_ubicacion"][:5]:
        print(f"     {loc['_id']}: {loc['count']} vacantes")
    print("   Modalidades:")
    for mod in dist["por_modalidad"]:
        print(f"     {mod['_id']}: {mod['count']} vacantes")
    
    print("\n3. Verificando uso de indices...")
    pruebas = [
        {"$text": {"$search": "python"}},
        {"detalles.tecnologias": "Python", "detalles.salario": {"$gte": 1000}},
        {"ubicacion": {"$regex": "Remoto"}},
    ]
    for prueba in pruebas:
        resultado = consultar_uso_indice(prueba)
        print(f"   Filtro: {prueba}")
        print(f"     Usa indice: {resultado['usa_indice']}")
        print(f"     Indices: {resultado['indices_usados']}")
        print(f"     Docs examinados: {resultado['docs_examinados']}")
        print(f"     Docs devueltos: {resultado['docs_devueltos']}")
        print(f"     Tiempo: {resultado['tiempo_ms']}ms\n")
