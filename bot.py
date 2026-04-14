import json
import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── Конфиг ───────────────────────────────────────────────────────────────────
BOT_TOKEN    = os.getenv("BOT_TOKEN", "8412346929:AAGikH1ICAQpuEHLd45WUGfm7sexJtKb1GU")
CHANNEL_ID   = os.getenv("CHANNEL_ID", "@maxmanson1")   # username или -100xxxxx
ADMIN_IDS    = list(map(int, os.getenv("ADMIN_IDS", "527799151").split(",") if os.getenv("ADMIN_IDS") else []))
PRESETS_FILE = "presets.json"

# ─── Хранилище пресетов ────────────────────────────────────────────────────────
def load_presets() -> dict:
    if not os.path.exists(PRESETS_FILE):
        return {}
    with open(PRESETS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_presets(data: dict):
    with open(PRESETS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ─── Проверка подписки ─────────────────────────────────────────────────────────
async def is_subscribed(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as e:
        logger.warning(f"Ошибка проверки подписки: {e}")
        return False

# ─── Клавиатуры ───────────────────────────────────────────────────────────────
def subscribe_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Подписаться на канал", url=f"https://t.me/{CHANNEL_ID.lstrip('@')}")],
        [InlineKeyboardButton("✅ Я подписался — проверить", callback_data="check_sub")],
    ])

def presets_keyboard(presets: dict) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(f"🎛 {name}", callback_data=f"preset:{name}")]
        for name in presets
    ]
    return InlineKeyboardMarkup(buttons)

# ─── Команды ──────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"о бро, ты за пресетом\n\n"
        "красавчик, выбрал идти дальше чем все, тогда пиши /presets\n"
        "чтобы его получить."
    )

async def cmd_presets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if not await is_subscribed(user_id, context):
        await update.message.reply_text(
            "🔒 Чтобы получить пресеты, нужно подписаться на наш канал:",
            reply_markup=subscribe_keyboard()
        )
        return

    presets = load_presets()
    if not presets:
        await update.message.reply_text("😕 Пресетов пока нет. Загляни позже!")
        return

    await update.message.reply_text(
        "🎛 Выбери пресет:",
        reply_markup=presets_keyboard(presets)
    )

# ─── Callback-обработчики ─────────────────────────────────────────────────────
async def callback_check_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if not await is_subscribed(user_id, context):
        try:
            await query.edit_message_text(
                "❌ Ты ещё не подписался. Подпишись и нажми кнопку снова.",
                reply_markup=subscribe_keyboard()
            )
        except Exception:
            pass
        return

    presets = load_presets()
    if not presets:
        await query.edit_message_text("✅ Подписка подтверждена!\n\n😕 Пресетов пока нет.")
        return

    await query.edit_message_text(
        "✅ Подписка подтверждена!\n\n🎛 Выбери пресет:",
        reply_markup=presets_keyboard(presets)
    )

async def callback_preset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    # Повторная проверка подписки (защита от обхода)
    if not await is_subscribed(user_id, context):
        await query.edit_message_text(
            "🔒 Доступ закрыт. Подпишись на канал:",
            reply_markup=subscribe_keyboard()
        )
        return

    preset_name = query.data.split(":", 1)[1]
    presets = load_presets()

    if preset_name not in presets:
        await query.answer("Пресет не найден", show_alert=True)
        return

    preset = presets[preset_name]
    link = preset.get("link", "—")
    desc = preset.get("description", "")

    text = f"🎛 *{preset_name}*"
    if desc:
        text += f"\n\n{desc}"
    text += f"\n\n🔗 [Скачать пресет]({link})"

    back_kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="back_to_list")]])

    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=back_kb)

async def callback_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    presets = load_presets()
    await query.edit_message_text(
        "🎛 Выбери пресет:",
        reply_markup=presets_keyboard(presets)
    )

# ─── Админ-команды ────────────────────────────────────────────────────────────
async def cmd_addpreset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Использование: /addpreset Название | Ссылка | Описание"""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🚫 Нет доступа.")
        return

    if not context.args:
        await update.message.reply_text(
            "Формат: /addpreset Название | Ссылка | Описание (опционально)\n\n"
            "Пример:\n/addpreset Lo-Fi Pack | https://bandlab.com/... | Уютные lo-fi пресеты"
        )
        return

    raw = " ".join(context.args)
    parts = [p.strip() for p in raw.split("|")]

    if len(parts) < 2:
        await update.message.reply_text("❌ Нужно минимум: Название | Ссылка")
        return

    name = parts[0]
    link = parts[1]
    description = parts[2] if len(parts) > 2 else ""

    presets = load_presets()
    presets[name] = {"link": link, "description": description}
    save_presets(presets)

    await update.message.reply_text(f"✅ Пресет *{name}* добавлен!", parse_mode="Markdown")

async def cmd_listpresets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🚫 Нет доступа.")
        return

    presets = load_presets()
    if not presets:
        await update.message.reply_text("Список пусто.")
        return

    lines = [f"*{name}*: {p['link']}" for name, p in presets.items()]
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

async def cmd_deletepreset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Использование: /deletepreset Название"""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🚫 Нет доступа.")
        return

    if not context.args:
        await update.message.reply_text("Формат: /deletepreset Название")
        return

    name = " ".join(context.args)
    presets = load_presets()

    if name not in presets:
        await update.message.reply_text(f"❌ Пресет «{name}» не найден.")
        return

    del presets[name]
    save_presets(presets)
    await update.message.reply_text(f"🗑 Пресет *{name}* удалён.", parse_mode="Markdown")

# ─── Запуск ───────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("presets", cmd_presets))
    app.add_handler(CommandHandler("addpreset", cmd_addpreset))
    app.add_handler(CommandHandler("listpresets", cmd_listpresets))
    app.add_handler(CommandHandler("deletepreset", cmd_deletepreset))

    app.add_handler(CallbackQueryHandler(callback_check_sub, pattern="^check_sub$"))
    app.add_handler(CallbackQueryHandler(callback_preset, pattern="^preset:"))
    app.add_handler(CallbackQueryHandler(callback_back, pattern="^back_to_list$"))

    logger.info("Бот запущен...")
    app.run_polling()

if __name__ == "__main__":
    main()
