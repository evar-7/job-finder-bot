from datetime import datetime, timezone
import json
import sys
from typing import Any
from pathlib import Path       

from pymongo import ASCENDING, UpdateOne
from pymongo.errors import BulkWriteError

from config.database import get_collections

RUTA_DEFAULT = Path(__file__).resolve().parent.parent / "data" / "sample_vacantes.json"
#---------------------------------------------------------------------

def normalizar_vacante(raw_item: dict[str, Any]) -> dict[str, Any]:
    """Transforma un registro crudo al esquema estándar de 'vacantes'.

    Lanza ValueError si falta un campo obligatorio o un valor es inválido.
    """
    if not isinstance(raw_item, dict):
        raise ValueError("el registro debe ser un objeto JSON")

    # Textos: quitar espacios sobrantes; si queda vacío -> None
    titulo = " ".join(str(raw_item.get("titulo") or "").split()) or None
    empresa = " ".join(str(raw_item.get("empresa") or "").split()) or None
    url = " ".join(str(raw_item.get("url_oferta") or "").split()) or None
    ubicacion = " ".join(str(raw_item.get("ubicacion") or "").split()) or None

    if not titulo or not empresa or not url:
        raise ValueError("faltan campos obligatorios: titulo, empresa o url_oferta")

    # Fecha: string ISO 8601 -> datetime en UTC
    fecha = None
    valor_fecha = raw_item.get("fecha_publicacion")
    if valor_fecha:
        try:
            fecha = datetime.fromisoformat(str(valor_fecha).strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"fecha_publicacion inválida: {valor_fecha!r}") from exc
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        else:
            fecha = fecha.astimezone(timezone.utc)

    detalles_raw = raw_item.get("detalles") or {}
    if not isinstance(detalles_raw, dict):
        raise ValueError("'detalles' debe ser un objeto")

    # Salario: número no negativo (o None)
    salario = detalles_raw.get("salario")
    if salario in (None, ""):
        salario = None
    else:
        try:
            salario = float(str(salario).replace(",", "").strip())
        except ValueError as exc:
            raise ValueError(f"salario inválido: {salario!r}") from exc
        if salario < 0:
            raise ValueError(f"salario no puede ser negativo: {salario!r}")
        if salario.is_integer():
            salario = int(salario)

    # Tecnologías: limpiar y quitar duplicados sin importar mayúsculas
    tecnologias = []
    vistas = set()
    for item in detalles_raw.get("tecnologias") or []:
        tec = " ".join(str(item).split())
        if tec and tec.lower() not in vistas:
            vistas.add(tec.lower())
            tecnologias.append(tec)

    return {
        "titulo": titulo,
        "empresa": empresa,
        "ubicacion": ubicacion,
        "fecha_publicacion": fecha,
        "url_oferta": url,
        "detalles": {
            "salario": salario,
            "moneda": (str(detalles_raw.get("moneda") or "USD")).strip().upper(),
            "modalidad": " ".join(str(detalles_raw.get("modalidad") or "").split()) or None,
            "nivel": " ".join(str(detalles_raw.get("nivel") or "").split()) or None,
            "tecnologias": tecnologias,
        },
        "fecha_ingesta": datetime.now(timezone.utc),
    }


def cargar_vacantes_desde_json(ruta_archivo: str) -> list[dict[str, Any]]:
    """Lee el JSON y devuelve los documentos normalizados.

    Los registros inválidos se omiten con un aviso (no detienen la carga).
    """
    with Path(ruta_archivo).open(encoding="utf-8") as f:
        datos = json.load(f)
    if not isinstance(datos, list):
        raise ValueError("el JSON debe contener una lista de vacantes")

    vacantes = []
    for i, raw in enumerate(datos):
        try:
            vacantes.append(normalizar_vacante(raw))
        except ValueError as exc:
            print(f"[AVISO] registro #{i} omitido: {exc}")
    return vacantes


def insertar_vacantes(vacantes: list[dict[str, Any]], evitar_duplicados: bool = True) -> int:
    """Inserta los documentos en 'vacantes'. Devuelve la cantidad realmente insertada.

    Con evitar_duplicados=True buscamos duplicado a una vacante con el mismo
    'url_oferta' O la misma combinación 'titulo' + 'empresa'. Lo ya existente no se
    modifica entonces se puede repetir la carga sin ningun problema
    """
    if not vacantes:
        return 0
    coleccion = get_collections()["vacantes"]

    if not evitar_duplicados:
        return len(coleccion.insert_many(vacantes).inserted_ids)

    # Respaldo a nivel de base de datos para el criterio principal.
    coleccion.create_index(
        [("url_oferta", ASCENDING)],
        unique=True,
        partialFilterExpression={"url_oferta": {"$type": "string"}},
        name="uniq_url_oferta",
    )

    operaciones = [
        UpdateOne(
            {"$or": [
                {"url_oferta": v["url_oferta"]},
                {"titulo": v["titulo"], "empresa": v["empresa"]},
            ]},
            {"$setOnInsert": v},
            upsert=True,
        )
        for v in vacantes
    ]
    try:
        resultado = coleccion.bulk_write(operaciones, ordered=False)
    except BulkWriteError as exc:
        return exc.details.get("nUpserted", 0)
    return resultado.upserted_count


if __name__ == "__main__":
    ruta = sys.argv[1] if len(sys.argv) > 1 else str(RUTA_DEFAULT)
    docs = cargar_vacantes_desde_json(ruta)
    insertadas = insertar_vacantes(docs)
    print(f"Leídas y validadas: {len(docs)} | Insertadas: {insertadas} | "
          f"Duplicadas omitidas: {len(docs) - insertadas}")
