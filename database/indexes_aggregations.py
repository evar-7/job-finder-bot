"""Índices de MongoDB y verificación de su uso con explain("executionStats").

Ejecutar desde la raíz del proyecto:
    python -m database.indexes_aggregations
"""
from pymongo import ASCENDING, DESCENDING, TEXT

from config.database import get_collections


def crear_indices() -> list[str]:
    """Crea (o verifica que existan) los índices de 'vacantes'. Es seguro repetirlo.

    - Índice de texto sobre título, empresa y descripción (para $text).
    - Índice compuesto por tecnologías + salario (descendente) + ubicación.
    Devuelve los nombres de los índices creados/verificados.
    """
    vacantes = get_collections()["vacantes"]

    nombres = [
        vacantes.create_index(
            [("titulo", TEXT), ("empresa", TEXT), ("descripcion", TEXT)],
            weights={"titulo": 5, "empresa": 2, "descripcion": 1},
            default_language="spanish",
            name="idx_texto_vacantes",
        ),
        vacantes.create_index(
            [("tecnologias", ASCENDING), ("salario", DESCENDING), ("ubicacion", ASCENDING)],
            name="idx_tecnologias_salario_ubicacion",
        ),
    ]
    return nombres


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
    explicacion = vacantes.find(filtro).explain()  # modo por defecto: executionStats

    stats = explicacion.get("executionStats", {})
    plan_ganador = explicacion.get("queryPlanner", {}).get("winningPlan", {})

    etapas: list[str] = []
    indices: list[str] = []
    _buscar_etapas(plan_ganador, etapas, indices)

    return {
        "filtro": filtro,
        "usa_indice": bool(indices),
        "indices_usados": sorted(set(indices)),
        "etapas": etapas,                      # p. ej. ['FETCH', 'IXSCAN'] o ['COLLSCAN']
        "docs_examinados": stats.get("totalDocsExamined"),
        "claves_examinadas": stats.get("totalKeysExamined"),
        "docs_devueltos": stats.get("nReturned"),
        "tiempo_ms": stats.get("executionTimeMillis"),
    }


if __name__ == "__main__":
    print("Índices:", crear_indices())
    pruebas = [
        {"$text": {"$search": "python"}},
        {"tecnologias": "Python", "salario": {"$gte": 1000}},
    ]
    for prueba in pruebas:
        print(consultar_uso_indice(prueba))