"""Utilidades para formatear vacantes y resultados en mensajes legibles."""


def format_vacante_card(vacante: dict) -> str:
    """Formatea una vacante como tarjeta limpia para mostrar en Telegram.

    Args:
        vacante: dict con estructura de vacante desde MongoDB

    Returns:
        str formateado con markdown
    """
    titulo = vacante.get("titulo", "Sin título")
    empresa = vacante.get("empresa", "Empresa desconocida")
    ubicacion = vacante.get("ubicacion", "No especificada")

    detalles = vacante.get("detalles", {})
    modalidad = detalles.get("modalidad", "No especificada")
    salario = detalles.get("salario", "No especificado")
    moneda = detalles.get("moneda", "$")
    tecnologias = detalles.get("tecnologias", [])
    
    tech_str = ", ".join(tecnologias) if tecnologias else "No especificadas"
    
    # Formato de tarjeta
    card = (
        f"*{titulo}*\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🏢 *Empresa:* {empresa}\n"
        f"📍 *Ubicación:* {ubicacion}\n"
        f"🔄 *Modalidad:* {modalidad}\n"
        f"💰 *Salario:* {moneda} {salario}\n"
        f"🛠️ *Tecnologías:* {tech_str}\n\n"
        f"🆔 `{vacante.get('id', 'unknown')}`"
    )
    
    return card


def format_resultados_summary(total: int, pagina_actual: int, por_pagina: int) -> str:
    """Formatea el resumen de resultados con paginación.
    
    Args:
        total: total de resultados encontrados
        pagina_actual: página actual (0-indexed)
        por_pagina: cantidad de resultados por página
        
    Returns:
        str con el resumen
    """
    inicio = pagina_actual * por_pagina + 1
    fin = min((pagina_actual + 1) * por_pagina, total)
    
    return f"📊 Mostrando {inicio}-{fin} de {total} resultados"


def format_sin_resultados() -> str:
    """Mensaje cuando no hay resultados."""
    return (
        "😔 No encontramos vacantes que coincidan con tus criterios.\n\n"
        "Intenta ajustar tu búsqueda o explora otras opciones."
    )
