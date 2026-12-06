from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from services.vacantes_service import obtener_tecnologias_frecuentes


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Teclado base con las acciones principales del bot."""
    keyboard = [
        [
            InlineKeyboardButton("🔍 Buscar Empleos", callback_data="menu_buscar"),
            InlineKeyboardButton("⭐ Mi Perfil", callback_data="menu_perfil"),
        ],
        [
            InlineKeyboardButton("⚙️ Mis Preferencias", callback_data="menu_preferencias"),
            InlineKeyboardButton("❤️ Mis Favoritos", callback_data="menu_favoritos"),
        ],
        [
            InlineKeyboardButton("📊 Estadísticas", callback_data="menu_estadisticas"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def buscar_submenu_keyboard() -> InlineKeyboardMarkup:
    """Opciones para elegir cómo buscar sin errores de formato."""
    keyboard = [
        [InlineKeyboardButton("📝 Por Palabra Clave", callback_data="buscar_palabra")],
        [InlineKeyboardButton("🛠️ Por Tecnología", callback_data="buscar_tecnologia")],
        [InlineKeyboardButton("💰 Por Salario Mínimo", callback_data="buscar_salario")],
        [InlineKeyboardButton("🔙 Volver al Menú", callback_data="menu_volver")],
    ]
    return InlineKeyboardMarkup(keyboard)


def tecnologias_keyboard_dinamico() -> InlineKeyboardMarkup:
    """Botones dinámicos con tecnologías más demandadas
    
    Se genera en tiempo real desde MongoDB.
    """
    try:
        techs_frecuentes = obtener_tecnologias_frecuentes(limite=8)
        keyboard = []
        
        # Mostrar top 8 tecnologías en botones
        for tech, count in techs_frecuentes:
            keyboard.append([
                InlineKeyboardButton(
                    f"{tech} ({count})",
                    callback_data=f"tech_{tech.lower()}"
                )
            ])
        
        # Botones de navegación
        keyboard.append([InlineKeyboardButton("🔙 Atrás", callback_data="buscar_volver")])
        keyboard.append([InlineKeyboardButton("🏠 Menú Principal", callback_data="menu_volver")])
        
        return InlineKeyboardMarkup(keyboard)
    except Exception:
        # Fallback si hay error
        return tecnologias_keyboard_fallback()


def tecnologias_keyboard_fallback() -> InlineKeyboardMarkup:
    """Fallback con tecnologías predefinidas si la DB falla."""
    techs = ["Python", "Java", "JavaScript", "SQL", "MongoDB", "Docker", "React", "Node.js"]
    keyboard = [[InlineKeyboardButton(tech, callback_data=f"tech_{tech.lower()}")] for tech in techs]
    keyboard.append([InlineKeyboardButton("🔙 Atrás", callback_data="buscar_volver")])
    keyboard.append([InlineKeyboardButton("🏠 Menú Principal", callback_data="menu_volver")])
    return InlineKeyboardMarkup(keyboard)


def salario_keyboard() -> InlineKeyboardMarkup:
    """Botones con rangos de salario predefinidos."""
    keyboard = [
        [InlineKeyboardButton("💲 $800+", callback_data="salario_800")],
        [InlineKeyboardButton("💲 $1,200+", callback_data="salario_1200")],
        [InlineKeyboardButton("💲 $1,800+", callback_data="salario_1800")],
        [InlineKeyboardButton("💲 $2,500+", callback_data="salario_2500")],
        [InlineKeyboardButton("Sin Límite", callback_data="salario_0")],
        [InlineKeyboardButton("🔙 Atrás", callback_data="buscar_volver")],
        [InlineKeyboardButton("🏠 Menú Principal", callback_data="menu_volver")],
    ]
    return InlineKeyboardMarkup(keyboard)


def vacante_card_keyboard(vacante_id: str, es_favorito: bool = False) -> InlineKeyboardMarkup:
    """Botones para interactuar con una vacante individual."""
    if es_favorito:
        boton_favorito = InlineKeyboardButton("🗑️ Quitar de Favoritos", callback_data=f"quitar_fav_{vacante_id}")
    else:
        boton_favorito = InlineKeyboardButton("❤️ Guardar en Favoritos", callback_data=f"agregar_fav_{vacante_id}")
    
    keyboard = [
        [boton_favorito],
        [InlineKeyboardButton("➡️ Siguiente", callback_data="resultado_siguiente")],
        [InlineKeyboardButton("🔙 Ver más filtros", callback_data="buscar_volver")],
        [InlineKeyboardButton("🏠 Menú Principal", callback_data="menu_volver")],
    ]
    return InlineKeyboardMarkup(keyboard)


def cancelar_keyboard() -> InlineKeyboardMarkup:
    """Botón de cancelar/volver."""
    keyboard = [
        [InlineKeyboardButton("❌ Cancelar", callback_data="menu_volver")],
    ]
    return InlineKeyboardMarkup(keyboard)
