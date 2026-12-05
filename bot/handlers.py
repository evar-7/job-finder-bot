from datetime import datetime, timezone
from telegram import Update
from telegram.ext import ContextTypes
from bot.keyboards import main_menu_keyboard
from config.database import get_collections
from services.vacantes_service import (
    buscar_vacantes,
    agregar_favorito,
    eliminar_favorito,
    obtener_favoritos,
)


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Registra al estudiante si no existe en 'usuarios' y muestra el menú base."""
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
        "Soy tu asistente para explorar vacantes de empleo y tendencias del mercado laboral.\n"
        "Elige una opción del menú para comenzar:"
    )

    await update.message.reply_text(mensaje, reply_markup=main_menu_keyboard())


async def menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja los botones del menú principal."""
    query = update.callback_query
    if not query:
        return

    await query.answer()
    callback_data = query.data

    if callback_data == "menu_buscar":
        await _buscar_vacantes_start(query, context)
    elif callback_data == "menu_preferencias":
        await _preferencias_menu(query, context)
    elif callback_data == "menu_favoritos":
        await _favoritos_menu(query, context, update.effective_user.id)
    elif callback_data == "menu_estadisticas":
        await _estadisticas_menu(query, context)
    else:
        await query.edit_message_text(text="Opción no reconocida.", reply_markup=main_menu_keyboard())


async def _buscar_vacantes_start(query, context) -> None:
    """Inicia el módulo de búsqueda."""
    texto = (
        "🔎 *Módulo de Búsqueda*\n\n"
        "Escribe tu búsqueda con este formato:\n"
        "`/buscar [palabra_clave] [tecnologia1,tecnologia2] [salario_minimo] [ubicacion]`\n\n"
        "Ejemplos:\n"
        "`/buscar python`\n"
        "`/buscar backend Python,FastAPI 1500 Remoto`\n\n"
        "Todos los parámetros son opcionales."
    )
    await query.edit_message_text(text=texto, parse_mode="Markdown", reply_markup=main_menu_keyboard())
    context.user_data["modo"] = "buscar"


async def _preferencias_menu(query, context) -> None:
    """Muestra el menú de preferencias."""
    texto = (
        "⚙️ *Preferencias de Búsqueda*\n\n"
        "Escribe tu preferencia con este formato:\n"
        "`/preferencias [puesto] [tecnologia1,tecnologia2] [salario_minimo]`\n\n"
        "Ejemplos:\n"
        "`/preferencias Backend Python,Django 2000`\n"
        "`/preferencias Frontend React,Vue 1500`\n\n"
        "Esto personalizará tus búsquedas futuras."
    )
    await query.edit_message_text(text=texto, parse_mode="Markdown", reply_markup=main_menu_keyboard())
    context.user_data["modo"] = "preferencias"


async def _favoritos_menu(query, context, telegram_id: int) -> None:
    """Muestra los favoritos del usuario."""
    favoritos = obtener_favoritos(telegram_id)

    if not favoritos:
        texto = "⭐ No tienes vacantes guardadas en favoritos.\n\nBusca una vacante y agrégala a favoritos con /favorita [id]"
        await query.edit_message_text(text=texto, reply_markup=main_menu_keyboard())
        return

    texto = "⭐ *Tus Vacantes Favoritas*\n\n"
    for i, v in enumerate(favoritos, 1):
        texto += (
            f"{i}. *{v['titulo']}*\n"
            f"   Empresa: {v['empresa']}\n"
            f"   Ubicación: {v['ubicacion']}\n"
            f"   Salario: ${v['detalles']['salario']} {v['detalles']['moneda']}\n"
            f"   ID: `{v['id']}`\n\n"
        )

    texto += "Para eliminar de favoritos: `/eliminar_favorito [id]`"
    await query.edit_message_text(text=texto, parse_mode="Markdown", reply_markup=main_menu_keyboard())


async def _estadisticas_menu(query, context) -> None:
    """Muestra estadísticas del mercado laboral."""
    collections = get_collections()
    vacantes_col = collections["vacantes"]

    total_vacantes = vacantes_col.count_documents({})

    pipeline_tecnologias = [
        {"$unwind": "$detalles.tecnologias"},
        {"$group": {"_id": "$detalles.tecnologias", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 5},
    ]
    top_tech = list(vacantes_col.aggregate(pipeline_tecnologias))

    pipeline_modalidad = [
        {"$group": {"_id": "$detalles.modalidad", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    por_modalidad = list(vacantes_col.aggregate(pipeline_modalidad))

    texto = f"📊 *Estadísticas del Mercado Laboral*\n\n"
    texto += f"*Total de Vacantes:* {total_vacantes}\n\n"

    texto += "*Top 5 Tecnologías Más Demandadas:*\n"
    for i, item in enumerate(top_tech, 1):
        texto += f"{i}. {item['_id']}: {item['count']} vacantes\n"

    texto += "\n*Vacantes por Modalidad:*\n"
    for item in por_modalidad:
        if item["_id"]:
            texto += f"• {item['_id']}: {item['count']} vacantes\n"

    await query.edit_message_text(text=texto, parse_mode="Markdown", reply_markup=main_menu_keyboard())


async def buscar_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja el comando /buscar con parámetros opcionales."""
    if not update.message:
        return

    args = update.message.text.split()[1:] if len(update.message.text.split()) > 1 else []

    palabra_clave = None
    tecnologias = None
    salario_minimo = None
    ubicacion = None

    if len(args) > 0:
        palabra_clave = args[0]
    if len(args) > 1:
        tecnologias = [t.strip() for t in args[1].split(",")]
    if len(args) > 2:
        try:
            salario_minimo = float(args[2])
        except ValueError:
            await update.message.reply_text("❌ El salario debe ser un número.")
            return
    if len(args) > 3:
        ubicacion = " ".join(args[3:])

    vacantes = buscar_vacantes(
        palabra_clave=palabra_clave,
        tecnologias=tecnologias,
        salario_minimo=salario_minimo,
        ubicacion=ubicacion,
        limite=10,
    )

    if not vacantes:
        await update.message.reply_text("❌ No se encontraron vacantes con esos criterios.")
        return

    texto = f"🔎 *Búsqueda - {len(vacantes)} resultados encontrados*\n\n"
    for i, v in enumerate(vacantes, 1):
        texto += (
            f"{i}. *{v['titulo']}*\n"
            f"   Empresa: {v['empresa']}\n"
            f"   Ubicación: {v['ubicacion']}\n"
            f"   Modalidad: {v['detalles']['modalidad']}\n"
            f"   Salario: ${v['detalles']['salario']} {v['detalles']['moneda']}\n"
            f"   Tecnologías: {', '.join(v['detalles']['tecnologias'])}\n"
            f"   ID: `{v['id']}`\n\n"
        )

    texto += "Para agregar a favoritos: `/favorita [id]`\nPara más detalles: `/vacante [id]`"
    await update.message.reply_text(texto, parse_mode="Markdown")


async def favorita_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja el comando /favorita para agregar a favoritos."""
    if not update.message:
        return

    args = update.message.text.split()[1:] if len(update.message.text.split()) > 1 else []

    if not args:
        await update.message.reply_text("❌ Uso: `/favorita [id_vacante]`", parse_mode="Markdown")
        return

    vacante_id = args[0]
    telegram_id = update.effective_user.id

    if agregar_favorito(telegram_id, vacante_id):
        await update.message.reply_text(f"⭐ Vacante agregada a favoritos.")
    else:
        await update.message.reply_text(f"❌ Error al agregar a favoritos. ID inválido.")


async def eliminar_favorita_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja el comando /eliminar_favorito para remover de favoritos."""
    if not update.message:
        return

    args = update.message.text.split()[1:] if len(update.message.text.split()) > 1 else []

    if not args:
        await update.message.reply_text("❌ Uso: `/eliminar_favorito [id_vacante]`", parse_mode="Markdown")
        return

    vacante_id = args[0]
    telegram_id = update.effective_user.id

    if eliminar_favorito(telegram_id, vacante_id):
        await update.message.reply_text(f"✅ Vacante removida de favoritos.")
    else:
        await update.message.reply_text(f"❌ No se pudo remover. Verifica el ID.")


async def preferencias_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja el comando /preferencias para actualizar preferencias del usuario."""
    if not update.message:
        return

    args = update.message.text.split()[1:] if len(update.message.text.split()) > 1 else []

    puesto = args[0] if len(args) > 0 else ""
    tecnologias = [t.strip() for t in args[1].split(",")] if len(args) > 1 else []
    salario_minimo = None
    if len(args) > 2:
        try:
            salario_minimo = float(args[2])
        except ValueError:
            await update.message.reply_text("❌ El salario debe ser un número.")
            return

    telegram_id = update.effective_user.id
    collections = get_collections()
    usuarios_col = collections["usuarios"]

    usuarios_col.update_one(
        {"telegram_id": telegram_id},
        {
            "$set": {
                "preferencias.puesto": puesto,
                "preferencias.tecnologias": tecnologias,
                "preferencias.salario_minimo": salario_minimo,
            }
        },
    )

    texto = "✅ *Preferencias actualizadas*\n\n"
    texto += f"Puesto: {puesto or '(sin especificar)'}\n"
    texto += f"Tecnologías: {', '.join(tecnologias) or '(ninguna)'}\n"
    texto += f"Salario mínimo: ${salario_minimo or '(sin especificar)'}"

    await update.message.reply_text(texto, parse_mode="Markdown")
