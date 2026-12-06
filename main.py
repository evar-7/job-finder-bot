import asyncio
import logging
import os
from dotenv import load_dotenv
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)
from bot.handlers import (
    menu_callback_handler,
    start_handler,
    buscar_por_palabra_handler,
    BUSCAR_TIPO,
    BUSCAR_PALABRA,
    BUSCAR_TECNOLOGIA,
    BUSCAR_SALARIO,
    VER_RESULTADOS,
)
from config.database import get_database

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def main() -> None:
    token = os.getenv("TELEGRAM_TOKEN")
    if not token:
        raise ValueError("Falta configurar TELEGRAM_TOKEN en las variables de entorno.")

    db = get_database()
    db.command("ping")
    logger.info("Conexión exitosa a MongoDB Atlas (%s).", db.name)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = ApplicationBuilder().token(token).build()

    # Máquina conversacional para búsqueda
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start_handler),
            CallbackQueryHandler(menu_callback_handler, pattern="^(menu_|buscar_|resultado_|agregar_fav_|quitar_fav_|tech_|salario_|noop)"),
        ],
        states={
            BUSCAR_TIPO: [
                CallbackQueryHandler(menu_callback_handler, pattern="^(buscar_|menu_|resultado_)"),
            ],
            BUSCAR_PALABRA: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, buscar_por_palabra_handler),
                CallbackQueryHandler(menu_callback_handler, pattern="^menu_volver"),
            ],
            BUSCAR_TECNOLOGIA: [
                CallbackQueryHandler(menu_callback_handler, pattern="^(tech_|buscar_volver|menu_volver)"),
            ],
            BUSCAR_SALARIO: [
                CallbackQueryHandler(menu_callback_handler, pattern="^(salario_|buscar_volver|menu_volver)"),
            ],
            VER_RESULTADOS: [
                CallbackQueryHandler(menu_callback_handler, pattern="^(resultado_|agregar_fav_|quitar_fav_|buscar_|menu_)"),
            ],
        },
        fallbacks=[
            CommandHandler("start", start_handler),
            CallbackQueryHandler(menu_callback_handler, pattern="^menu_volver"),
        ],
        allow_reentry=True,
    )

    app.add_handler(conv_handler)

    logger.info("Bot iniciado. Esperando mensajes...")
    app.run_polling()


if __name__ == "__main__":
    main()
