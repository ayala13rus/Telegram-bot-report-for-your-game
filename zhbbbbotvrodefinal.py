import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, ConversationHandler, filters
from datetime import datetime, timedelta
import json
import os

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.WARNING  
)
logger = logging.getLogger(__name__)

NICKNAME, VIOLATION_TYPE, VIDEO, DESCRIPTION = range(4)


ADMIN_ID = id  # админ айди

DATA_FILE = 'complaints_data.json'

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {'users': {}, 'complaints': {}, 'admin_complaints': []}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

data = load_data()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [InlineKeyboardButton("👤 Мой профиль", callback_data='profile')],
        [InlineKeyboardButton("📝 Подать жалобу", callback_data='new_complaint')]
    ]
    
    if update.effective_user.id == ADMIN_ID:
        keyboard.append([InlineKeyboardButton("👨‍💻 Админ панель", callback_data='admin_panel')])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "Добро пожаловать в систему жалоб!\n"
        "Выберите действие:",
        reply_markup=reply_markup
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    if query.data == 'profile':
        await show_profile(update, context)
    elif query.data == 'new_complaint':
        await start_complaint(update, context)
    elif query.data == 'admin_panel':
        await admin_panel(update, context)
    elif query.data == 'back_to_admin':
        await admin_panel(update, context)
    elif query.data == 'back_to_new_complaints':
        await show_new_complaints(update, context)
    elif query.data == 'back_to_archive':
        await show_archive(update, context)
    elif query.data == 'new_complaints':
        await show_new_complaints(update, context)
    elif query.data == 'archive':
        await show_archive(update, context)
    elif query.data.startswith('complaint_'):
        complaint_id = query.data.replace('complaint_', '')
        await show_complaint_details(update, context, complaint_id)
    elif query.data.startswith('approve_'):
        complaint_id = query.data.replace('approve_', '')
        await ask_ban_days(update, context, complaint_id)
    elif query.data.startswith('reject_'):
        complaint_id = query.data.replace('reject_', '')
        await ask_reject_reason(update, context, complaint_id)
    elif query.data == 'back_to_start':
        await back_to_start(update, context)
    elif query.data == 'cancel_complaint':
        await cancel_complaint(update, context)

async def show_profile(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user_id = str(query.from_user.id)
    
    if user_id not in data['users']:
        data['users'][user_id] = {'complaints': []}
        save_data(data)
    
    user_complaints = []
    for complaint_id in data['users'][user_id]['complaints']:
        if complaint_id in data['complaints']:
            complaint = data['complaints'][complaint_id]
            status = "✅ Проверено" if complaint.get('approved') else "❌ Отклонено" if complaint.get('rejected') else "⏳ В обработке"
            user_complaints.append(f"Жалоба #{complaint_id}: {status}")
    
    complaints_text = "\n".join(user_complaints) if user_complaints else "У вас пока нет жалоб"
    
    await query.edit_message_text(
        f"👤 Ваш профиль\n"
        f"ID: {user_id}\n\n"
        f"📋 Ваши жалобы:\n{complaints_text}",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data='back_to_start')]])
    )

async def start_complaint(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    context.user_data['complaint'] = {}
    keyboard = [[InlineKeyboardButton("❌ Отменить", callback_data='cancel_complaint')]]
    await query.edit_message_text(
        "📝 Начинаем процесс подачи жалобы.\n\nВведите ник нарушителя:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return NICKNAME

async def nickname_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['complaint']['nickname'] = update.message.text
    await update.message.reply_text("✅ Ник сохранен.\n\nВыберите тип нарушения:", reply_markup=get_violation_types_keyboard())
    return VIOLATION_TYPE

def get_violation_types_keyboard():
    keyboard = [
        [InlineKeyboardButton("Читы", callback_data='cheats')],
        [InlineKeyboardButton("Оскорбления", callback_data='insults')],
        [InlineKeyboardButton("Нонрп", callback_data='unsportsmanlike')],
        [InlineKeyboardButton("Другое", callback_data='other')],
        [InlineKeyboardButton("❌ Отменить", callback_data='cancel_complaint')]
    ]
    return InlineKeyboardMarkup(keyboard)

async def violation_type_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    violation_types = {
        'cheats': 'Читы',
        'insults': 'Оскорбления', 
        'unsportsmanlike': 'Нонрп',
        'other': 'Другое'
    }
    context.user_data['complaint']['violation_type'] = violation_types[query.data]
    keyboard = [[InlineKeyboardButton("❌ Отменить", callback_data='cancel_complaint')]]
    await query.edit_message_text(
        "✅ Тип нарушения сохранен.\n\nОтправьте видео с нарушением:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return VIDEO

async def video_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.video:
        context.user_data['complaint']['video_file_id'] = update.message.video.file_id
        keyboard = [[InlineKeyboardButton("❌ Отменить", callback_data='cancel_complaint')]]
        await update.message.reply_text(
            "✅ Видео сохранено.\n\nДобавьте описание нарушения:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return DESCRIPTION
    else:
        keyboard = [[InlineKeyboardButton("❌ Отменить", callback_data='cancel_complaint')]]
        await update.message.reply_text(
            "❌ Пожалуйста, отправьте видео файл.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return VIDEO

async def description_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['complaint']['description'] = update.message.text
    context.user_data['complaint']['user_id'] = str(update.message.from_user.id)
    context.user_data['complaint']['timestamp'] = datetime.now().isoformat()
    context.user_data['complaint']['status'] = 'new'
    
    complaint_id = str(len(data['complaints']) + 1)
    data['complaints'][complaint_id] = context.user_data['complaint']
    
    user_id = str(update.message.from_user.id)
    if user_id not in data['users']:
        data['users'][user_id] = {'complaints': []}
    data['users'][user_id]['complaints'].append(complaint_id)
    
    data['admin_complaints'].append(complaint_id)
    
    save_data(data)
    
    await notify_admin(update, context, complaint_id)
    
    await update.message.reply_text(
        "✅ Жалоба успешно отправлена! Ожидайте решения модератора.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_start')]])
    )
    
    return ConversationHandler.END

async def notify_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, complaint_id: str):
    complaint = data['complaints'][complaint_id]
    
    text = (
        f"🚨 Новая жалоба #{complaint_id}\n"
        f"👤 Нарушитель: {complaint['nickname']}\n"
        f"📝 Тип: {complaint['violation_type']}\n"
        f"📄 Описание: {complaint['description']}\n"
        f"🕒 Время: {complaint['timestamp']}"
    )
    
    keyboard = [
        [InlineKeyboardButton("🔍 Посмотреть жалобу", callback_data=f'complaint_{complaint_id}')]
    ]
    
    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Ошибка отправки уведомления админу: {e}")

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_ID:
        if hasattr(update, 'message') and update.message:
            await update.message.reply_text("❌ У вас нет доступа к админ панели.")
        else:
            query = update.callback_query
            await query.answer("❌ У вас нет доступа к админ панели.")
        return
    
    keyboard = [
        [InlineKeyboardButton("📋 Новые жалобы", callback_data='new_complaints')],
        [InlineKeyboardButton("📁 Архив жалоб", callback_data='archive')],
        [InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_start')]
    ]
    
    text = "👨‍💻 Админ панель"
    
    if hasattr(update, 'message') and update.message:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        query = update.callback_query
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def show_new_complaints(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    new_complaints = [cid for cid in data['admin_complaints'] if data['complaints'][cid]['status'] == 'new']
    
    if not new_complaints:
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data='back_to_admin')]]
        await query.edit_message_text("📭 Новых жалоб нет.", reply_markup=InlineKeyboardMarkup(keyboard))
        return
    
    text = "📋 Новые жалобы:\n\n"
    for complaint_id in new_complaints[:10]:  
        complaint = data['complaints'][complaint_id]
        text += f"#{complaint_id} - {complaint['nickname']} - {complaint['violation_type']}\n"
    
    keyboard = []
    for complaint_id in new_complaints[:5]:  
        keyboard.append([InlineKeyboardButton(f"Жалоба #{complaint_id}", callback_data=f'complaint_{complaint_id}')])
    
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data='back_to_admin')])
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def show_complaint_details(update: Update, context: ContextTypes.DEFAULT_TYPE, complaint_id: str):
    query = update.callback_query
    complaint = data['complaints'][complaint_id]
    
    text = (
        f"🔍 Жалоба #{complaint_id}\n"
        f"👤 Нарушитель: {complaint['nickname']}\n"
        f"📝 Тип: {complaint['violation_type']}\n"
        f"📄 Описание: {complaint['description']}\n"
        f"🕒 Время: {complaint['timestamp']}\n"
        f"📊 Статус: {complaint['status']}"
    )
    
    keyboard = []
    if complaint['status'] == 'new':
        keyboard.extend([
            [InlineKeyboardButton("✅ Проверено", callback_data=f'approve_{complaint_id}')],
            [InlineKeyboardButton("❌ Отказано", callback_data=f'reject_{complaint_id}')]
        ])
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data='back_to_new_complaints')])
    
    if 'video_file_id' in complaint:
        await context.bot.send_video(
            chat_id=query.message.chat_id,
            video=complaint['video_file_id'],
            caption=text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def ask_ban_days(update: Update, context: ContextTypes.DEFAULT_TYPE, complaint_id: str):
    query = update.callback_query
    context.user_data['current_complaint'] = complaint_id
    context.user_data['action'] = 'approve'
    
    await context.bot.send_message(chat_id=query.message.chat_id, text="Введите количество дней бана:")

async def ask_reject_reason(update: Update, context: ContextTypes.DEFAULT_TYPE, complaint_id: str):
    query = update.callback_query
    context.user_data['current_complaint'] = complaint_id
    context.user_data['action'] = 'reject'
    
    await context.bot.send_message(chat_id=query.message.chat_id, text="Введите причину отказа:")

async def handle_admin_decision(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    complaint_id = context.user_data.get('current_complaint')
    action = context.user_data.get('action')
    
    if not complaint_id or complaint_id not in data['complaints']:
        await update.message.reply_text("❌ Ошибка: жалоба не найдена")
        return
    
    complaint = data['complaints'][complaint_id]
    user_id = complaint['user_id']
    
    if action == 'approve':
        try:
            ban_days = int(update.message.text)
            complaint['approved'] = True
            complaint['ban_days'] = ban_days
            complaint['status'] = 'approved'
            
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"✅ Ваша жалоба #{complaint_id} проверена. Нарушителю выдан бан на {ban_days} дней."
                )
            except:
                pass
            
            await update.message.reply_text(f"✅ Жалоба #{complaint_id} одобрена. Бан на {ban_days} дней.")
            
        except ValueError:
            await update.message.reply_text("❌ Введите корректное число дней")
            return
    
    elif action == 'reject':
        reason = update.message.text
        complaint['rejected'] = True
        complaint['reject_reason'] = reason
        complaint['status'] = 'rejected'
        
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=f"❌ Ваша жалоба #{complaint_id} отклонена. Причина: {reason}"
            )
        except:
            pass
        
        await update.message.reply_text(f"❌ Жалоба #{complaint_id} отклонена.")
    
    if complaint_id in data['admin_complaints']:
        data['admin_complaints'].remove(complaint_id)
    
    save_data(data)
    
    context.user_data.pop('current_complaint', None)
    context.user_data.pop('action', None)

async def show_archive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    processed_complaints = [cid for cid in data['complaints'] if data['complaints'][cid]['status'] != 'new']
    
    if not processed_complaints:
        await query.edit_message_text("📁 Архив пуст.")
        return
    
    text = "📁 Архив жалоб:\n\n"
    for complaint_id in processed_complaints[-10:]:  
        complaint = data['complaints'][complaint_id]
        status = "✅ Проверено" if complaint.get('approved') else "❌ Отклонено"
        text += f"#{complaint_id} - {complaint['nickname']} - {status}\n"
    
    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data='back_to_admin')]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def back_to_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    keyboard = [
        [InlineKeyboardButton("👤 Мой профиль", callback_data='profile')],
        [InlineKeyboardButton("📝 Подать жалобу", callback_data='new_complaint')]
    ]
    
    if update.effective_user.id == ADMIN_ID:
        keyboard.append([InlineKeyboardButton("👨‍💻 Админ панель", callback_data='admin_panel')])
    
    await query.edit_message_text(
        "Главное меню:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("❌ Создание жалобы отменено.")
    return ConversationHandler.END

async def cancel_complaint(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отменяет создание жалобы и возвращает в главное меню"""
    query = update.callback_query
    await query.answer("❌ Создание жалобы отменено")
    
    context.user_data.pop('complaint', None)
    
    await back_to_start(update, context)

async def set_commands(application):
    """Устанавливает список команд бота"""
    from telegram import BotCommand
    commands = [
        BotCommand("start", "Главное меню")
    ]
    await application.bot.set_my_commands(commands)

def main() -> None:
    # ТОКЕН БОТА НАЙДИ ЧЕРЕЗ CTRL+F
    application = Application.builder().token("твойтокен").build()
    
    application.post_init = set_commands
    
    application.add_handler(CommandHandler("start", start))
    
    application.add_handler(CommandHandler("admin", admin_panel))
    
    complaint_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_complaint, pattern='^new_complaint$')],
        states={
            NICKNAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, nickname_handler), CallbackQueryHandler(cancel_complaint, pattern='^cancel_complaint$')],
            VIOLATION_TYPE: [CallbackQueryHandler(violation_type_handler, pattern='^(cheats|insults|unsportsmanlike|other)$'), CallbackQueryHandler(cancel_complaint, pattern='^cancel_complaint$')],
            VIDEO: [MessageHandler(filters.VIDEO, video_handler), CallbackQueryHandler(cancel_complaint, pattern='^cancel_complaint$')],
            DESCRIPTION: [MessageHandler(filters.TEXT & ~filters.COMMAND, description_handler), CallbackQueryHandler(cancel_complaint, pattern='^cancel_complaint$')],
        },
        fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(cancel_complaint, pattern='^cancel_complaint$')]
    )
    application.add_handler(complaint_conv_handler)
    
    application.add_handler(MessageHandler(filters.TEXT & filters.User(ADMIN_ID), handle_admin_decision))
    
    application.add_handler(CallbackQueryHandler(button_handler, pattern='^(profile|new_complaint|admin_panel|new_complaints|archive|back_to_start|back_to_admin|back_to_new_complaints|back_to_archive|complaint_.*|approve_.*|reject_.*)$'))
    
    application.run_polling()

if __name__ == '__main__':
    main()