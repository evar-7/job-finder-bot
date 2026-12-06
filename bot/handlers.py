"""Handlers del bot con arquitectura conversacional y estados."""
from datetime import datetime, timezone
from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler
from bot.keyboards import (
    main_menu_keyboard,
    buscar_submenu_keyboard,
    tecnologias_keyboard_dinamico,
    salario_keyboard,
    vacante_card_keyboard,
    cancelar_keyboard,
)
from bot.formatter import format_vacante_card, format_resultados_summary, format_sin_resultados
from config.database import get_collections
from services.vacantes_service import (
    buscar_vacantes,
    agregar_favorito,
    eliminar_favorito,
    obtener_favoritos,
    obtener_vacante_por_id,
    es_favorito,
    contar_favoritos,
    obtener_tecnologias_frecuentes,
    migrar_favoritos_legacy,
)

# Estados de la máquina conversacional
BUSCAR_TIPO = 1
BUSCAR_PALABRA = 2
BUSCAR_TECNOLOGIA = 3
BUSCAR_SALARIO = 4
VER_RESULTADOS = 5
PREF_PUESTO = 6
PREF_TECNOLOGIA = 7
PREF_SALARIO = 8

TECNOLOGIAS_POPULARES = ["python", "java", "javascript", "sql", "mongodb", "docker", "react", "node.js"]
RANGOS_SALARIO = {
    "salario_800": 800,
    "salario_1200": 1200,
    "salario_1800": 1800,
    "salario_2500": 2500,
    "salario_0": None,
}


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Registra al usuario y muestra el menú principal."""
    if not update.effective_user or not update.message:
        return

    telegram_user = update.effective_user
    collections = get_collections()
    usuarios_col = collections["usuarios"]

    usuarios_col.update_one(
        {"telegram_id": telegram_user.id},
        {
            "$setOnInsert": {
                "telegram_id": telegram_user.id,
                "nombre": telegram_user.full_name or "Estudiante",
                "preferencias": {
                    "puesto": "",
                    "tecnologias": [],
                    "salario_minimo": None,
                },
                "alertas": [],
                "favoritos": [],
                "creado_en": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )

    mensaje = (
        f"¡Hola, {telegram_user.first_name}! 👋\n\n"
        "Soy tu asistente para explorar vacantes de empleo y tendencias del mercado.\n"
        "Elige una opción para comenzar:"
    )

    await update.message.reply_text(mensaje, reply_markup=main_menu_keyboard())


async def menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Enrutador principal de callbacks del menú."""
    query = update.callback_query
    if not query:
        return ConversationHandler.END

    await query.answer()
    callback_data = query.data

    # Menú principal
    if callback_data == "menu_buscar":
        return await buscar_submenu_handler(update, context)
    elif callback_data == "menu_perfil":
        return await buscar_por_perfil_handler(update, context)
    elif callback_data == "menu_preferencias":
        return await preferencias_menu_handler(update, context)
    elif callback_data == "menu_favoritos":
        return await favoritos_menu_handler(update, context)
    elif callback_data == "menu_estadisticas":
        return await estadisticas_handler(update, context)
    elif callback_data == "menu_volver":
        await query.edit_message_text(
            text="¿Qué quieres hacer?",
            reply_markup=main_menu_keyboard()
        )
        return ConversationHandler.END
    
    # Búsqueda: opciones
    elif callback_data == "buscar_palabra":
        await query.edit_message_text(
            text="📝 Escribe una palabra clave o frase para buscar:\n(ej: Python, Backend, React)",
            reply_markup=cancelar_keyboard()
        )
        context.user_data["buscar_tipo"] = "palabra"
        return BUSCAR_PALABRA
    
    elif callback_data == "buscar_tecnologia":
        await query.edit_message_text(
            text="🛠️ Selecciona una tecnología o escribe la tuya:",
            reply_markup=tecnologias_keyboard_dinamico()
        )
        context.user_data["buscar_tipo"] = "tecnologia"
        return BUSCAR_TECNOLOGIA
    
    elif callback_data == "buscar_salario":
        await query.edit_message_text(
            text="💰 Selecciona un rango de salario mínimo:",
            reply_markup=salario_keyboard()
        )
        context.user_data["buscar_tipo"] = "salario"
        return BUSCAR_SALARIO
    
    # Resultados: navegación
    elif callback_data == "resultado_siguiente":
        pagina = context.user_data.get("pagina_actual", 0)
        context.user_data["pagina_actual"] = pagina + 1
        return await mostrar_resultado_actual(update, context)
    
    elif callback_data == "resultado_anterior":
        pagina = context.user_data.get("pagina_actual", 1)
        context.user_data["pagina_actual"] = max(0, pagina - 1)
        return await mostrar_resultado_actual(update, context)
    
    elif callback_data == "buscar_volver":
        await query.edit_message_text(
            text="🔎 ¿Cómo quieres buscar?",
            reply_markup=buscar_submenu_keyboard()
        )
        return BUSCAR_TIPO
    
    # Favoritos
    elif callback_data.startswith("agregar_fav_"):
        vacante_id = callback_data.replace("agregar_fav_", "")
        exito = agregar_favorito(update.effective_user.id, vacante_id)
        if exito:
            await query.answer("❤️ ¡Agregado a favoritos!", show_alert=True)
        else:
            await query.answer("⚠️ Error al agregar favorito", show_alert=True)
        return await mostrar_resultado_actual(update, context)
    
    elif callback_data.startswith("quitar_fav_"):
        vacante_id = callback_data.replace("quitar_fav_", "")
        exito = eliminar_favorito(update.effective_user.id, vacante_id)
        if exito:
            await query.answer("🗑️ ¡Eliminado de favoritos!", show_alert=True)
        else:
            await query.answer("⚠️ Error al eliminar", show_alert=True)
        # Recargar favoritos
        favoritos_modo = context.user_data.get("favoritos_modo", False)
        if favoritos_modo:
            resultado = obtener_favoritos(update.effective_user.id, limite=5)
            context.user_data["resultados"] = resultado.get("resultados", [])
            if context.user_data["resultados"]:
                context.user_data["pagina_actual"] = 0
                return await mostrar_resultado_actual(update, context)
            else:
                await query.edit_message_text(
                    text="No hay más favoritos.",
                    reply_markup=main_menu_keyboard()
                )
                return ConversationHandler.END
        else:
            return await mostrar_resultado_actual(update, context)
    
    # Tecnologías
    elif callback_data.startswith("tech_"):
        tech = callback_data.replace("tech_", "").capitalize()
        context.user_data["tecnologias_filtro"] = [tech]
        # Usar API con cursor-based pagination
        resultado = buscar_vacantes(tecnologias=[tech], limite=5)
        return await mostrar_resultados(update, context, resultado)
    
    # Salarios
    elif callback_data in RANGOS_SALARIO:
        salario_minimo = RANGOS_SALARIO[callback_data]
        context.user_data["salario_filtro"] = salario_minimo
        # Usar API con cursor-based pagination
        resultado = buscar_vacantes(salario_minimo=salario_minimo, limite=5)
        return await mostrar_resultados(update, context, resultado)
    
    elif callback_data == "noop":
        await query.answer()
        return VER_RESULTADOS
    
    return ConversationHandler.END


async def buscar_submenu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Muestra el submenú de opciones de búsqueda."""
    query = update.callback_query
    if query:
        await query.edit_message_text(
            text="🔍 ¿Cómo quieres buscar?",
            reply_markup=buscar_submenu_keyboard()
        )
    return BUSCAR_TIPO


async def buscar_por_palabra_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Procesa búsqueda por palabra clave de texto libre."""
    if update.message and update.message.text:
        palabra = update.message.text.strip()
        context.user_data["palabra_filtro"] = palabra
        
        # Usar API con cursor-based pagination
        resultado = buscar_vacantes(palabra_clave=palabra, limite=5)
        return await mostrar_resultados(update, context, resultado)
    
    return BUSCAR_PALABRA


async def buscar_por_perfil_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Busca usando preferencias guardadas del usuario."""
    query = update.callback_query
    telegram_id = update.effective_user.id
    
    usuarios = get_collections()["usuarios"]
    usuario = usuarios.find_one({"telegram_id": telegram_id})
    
    if not usuario or not usuario.get("preferencias"):
        if query:
            await query.edit_message_text(
                text="⚠️ No tienes preferencias guardadas.\nConfigúralas en 'Mis Preferencias' primero.",
                reply_markup=main_menu_keyboard()
            )
        return ConversationHandler.END
    
    prefs = usuario["preferencias"]
    pref_puesto = prefs.get("puesto")
    pref_techs = prefs.get("tecnologias", [])
    pref_salario = prefs.get("salario_minimo")
    
    # Usar API con cursor-based pagination
    resultado = buscar_vacantes(
        palabra_clave=pref_puesto if pref_puesto else None,
        tecnologias=pref_techs if pref_techs else None,
        salario_minimo=pref_salario if pref_salario else None,
        limite=5
    )
    
    if query:
        context.user_data["modo_busqueda"] = "perfil"
        return await mostrar_resultados(update, context, resultado)
    
    return ConversationHandler.END


async def mostrar_resultados(update: Update, context: ContextTypes.DEFAULT_TYPE, resultado: dict) -> int:
    """Muestra los resultados en modo paginado con cursor-based pagination"""
    query = update.callback_query
    
    if not resultado.get("resultados"):
        mensaje = format_sin_resultados()
        if query:
            await query.edit_message_text(
                text=mensaje,
                reply_markup=buscar_submenu_keyboard()
            )
        else:
            await update.message.reply_text(
                text=mensaje,
                reply_markup=buscar_submenu_keyboard()
            )
        return BUSCAR_TIPO
    
    # Almacenar metadata de búsqueda en contexto
    context.user_data["busqueda"] = {
        "total_encontrados": resultado.get("total_encontrados", 0),
        "cursor_siguiente": resultado.get("cursor_siguiente"),
        "hay_mas": resultado.get("hay_mas", False),
    }
    context.user_data["resultados"] = resultado.get("resultados", [])
    context.user_data["pagina_actual"] = 0
    
    return await mostrar_resultado_actual(update, context)


async def mostrar_resultado_actual(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Muestra la vacante en la página actual."""
    query = update.callback_query
    resultados = context.user_data.get("resultados", [])
    favoritos_modo = context.user_data.get("favoritos_modo", False)
    pagina = context.user_data.get("pagina_actual", 0)
    
    if not resultados or pagina >= len(resultados):
        pagina = 0
        context.user_data["pagina_actual"] = 0
    
    if not resultados:
        return await mostrar_resultados(update, context, {})
    
    vacante = resultados[pagina]
    es_fav = es_favorito(update.effective_user.id, vacante["id"])
    
    card = format_vacante_card(vacante)
    busqueda = context.user_data.get("busqueda", {})
    total = busqueda.get("total_encontrados", len(resultados))
    summary = format_resultados_summary(total, pagina, 1)
    
    texto = f"{summary}\n\n{card}"
    
    if query:
        await query.edit_message_text(
            text=texto,
            parse_mode="Markdown",
            reply_markup=vacante_card_keyboard(vacante["id"], es_fav)
        )
    else:
        await update.message.reply_text(
            text=texto,
            parse_mode="Markdown",
            reply_markup=vacante_card_keyboard(vacante["id"], es_fav)
        )
    
    return VER_RESULTADOS


async def preferencias_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Muestra el menú de preferencias."""
    query = update.callback_query
    telegram_id = update.effective_user.id
    
    usuarios = get_collections()["usuarios"]
    usuario = usuarios.find_one({"telegram_id": telegram_id})
    prefs = usuario.get("preferencias", {}) if usuario else {}
    
    texto = (
        "⚙️ *Mis Preferencias*\n\n"
        f"🎯 Puesto: {prefs.get('puesto') or 'No definido'}\n"
        f"🛠️ Tecnologías: {', '.join(prefs.get('tecnologias', [])) or 'Ninguna'}\n"
        f"💰 Salario Mínimo: ${prefs.get('salario_minimo') or 'Sin límite'}\n\n"
        "Escribe tu nueva preferencia o presiona Volver:"
    )
    
    if query:
        await query.edit_message_text(
            text=texto,
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard()
        )
    else:
        await update.message.reply_text(
            text=texto,
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard()
        )
    
    return ConversationHandler.END


async def favoritos_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Muestra los favoritos del usuario con paginación cursor-based"""
    query = update.callback_query
    telegram_id = update.effective_user.id
    
    # Migrar favoritos legacy si existen
    migrar_favoritos_legacy(telegram_id)
    
    # Usar API con cursor-based pagination
    resultado = obtener_favoritos(telegram_id, limite=5)
    
    if not resultado.get("resultados"):
        texto = "❤️ No tienes vacantes guardadas en favoritos.\n\nBusca una vacante y agrégala a tu lista."
        if query:
            await query.edit_message_text(
                text=texto,
                reply_markup=main_menu_keyboard()
            )
        else:
            await update.message.reply_text(
                text=texto,
                reply_markup=main_menu_keyboard()
            )
        return ConversationHandler.END
    
    # Almacenar metadata de favoritos
    context.user_data["favoritos_modo"] = True
    context.user_data["favoritos_data"] = {
        "total": resultado.get("total", 0),
        "cursor_siguiente": resultado.get("cursor_siguiente"),
        "hay_mas": resultado.get("hay_mas", False),
    }
    context.user_data["resultados"] = resultado.get("resultados", [])
    context.user_data["pagina_actual"] = 0
    
    # Mostrar primer favorito
    vacante = context.user_data["resultados"][0]
    card = format_vacante_card(vacante)
    summary = f"⭐ Favorito 1/{resultado.get('total', 1)}"
    
    if query:
        await query.edit_message_text(
            text=f"{summary}\n\n{card}",
            parse_mode="Markdown",
            reply_markup=vacante_card_keyboard(vacante["id"], es_favorito=True)
        )
    else:
        await update.message.reply_text(
            text=f"{summary}\n\n{card}",
            parse_mode="Markdown",
            reply_markup=vacante_card_keyboard(vacante["id"], es_favorito=True)
        )
    
    return VER_RESULTADOS


async def estadisticas_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Muestra estadísticas del mercado laboral usando el servicio optimizado."""
    from services.usuarios_service import obtener_estadisticas
    
    query = update.callback_query

    stats = obtener_estadisticas()

    # Top tecnologías
    texto = "📊 *Estadísticas del Mercado Laboral*\n\n"
    
    salarios = stats.get("resumen_salarios", {})
    texto += f"*Resumen General:*\n"
    texto += f"• Total vacantes: {salarios.get('total_vacantes', 0)}\n"
    texto += f"• Salario promedio: ${salarios.get('promedio', 0):.0f}\n"
    texto += f"• Rango: ${salarios.get('minimo', 0)} - ${salarios.get('maximo', 0)}\n\n"

    top_techs = stats.get("top_tecnologias", [])
    texto += "*Top Tecnologías Más Demandadas:*\n"
    for i, tech in enumerate(top_techs[:5], 1):
        texto += f"{i}. {tech['_id']}: {tech['count']} vacantes\n"

    # Modalidades
    texto += "\n*Vacantes por Modalidad:*\n"
    por_modalidad = stats.get("vacantes_por_modalidad", [])
    for item in por_modalidad:
        if item.get("_id"):
            texto += f"• {item['_id']}: {item['count']} vacantes\n"

    # Ubicaciones
    texto += "\n*Top Ubicaciones:*\n"
    por_ubicacion = stats.get("vacantes_por_ubicacion", [])[:5]
    for item in por_ubicacion:
        if item.get("_id"):
            texto += f"• {item['_id']}: {item['count']} vacantes\n"

    if query:
        await query.edit_message_text(
            text=texto,
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard()
        )
    else:
        await update.message.reply_text(
            text=texto,
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard()
        )
    
    return ConversationHandler.END


def _es_favorito(telegram_id: int, vacante_id: str) -> bool:
    """Verifica si una vacante está en favoritos del usuario"""
    return es_favorito(telegram_id, vacante_id)
