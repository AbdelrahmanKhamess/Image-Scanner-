import os
import io
import time
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, 
    filters, ContextTypes, CallbackQueryHandler, ConversationHandler
)
from PIL import Image, ImageEnhance
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

# إعداد السجلات لمتابعة أي أخطاء
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# تعريف مراحل المحادثة
CHOOSING_MODE, COLLECTING_PHOTOS = range(2)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    
    # تصحيح الـ callback_data هنا
    keyboard = [
        [InlineKeyboardButton("صورة واحدة فقط 🖼️", callback_data='single')],
        [InlineKeyboardButton("أكثر من صورة (تجميع) 📚", callback_data='multiple')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text("مرحباً بك في Study Smart! 📚\nاختر نظام التحويل:", reply_markup=reply_markup)
    return CHOOSING_MODE

async def mode_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    mode = query.data
    context.user_data['mode'] = mode
    context.user_data['photos'] = []

    if mode == 'single':
        await query.edit_message_text("تمام، أرسل الصورة الآن وسأحولها فوراً بألوانها الأصلية.")
    else:
        await query.edit_message_text("تمام، أرسل الصور بالترتيب، وعندما تنتهي اضغط على زر الإنهاء.")
    
    return COLLECTING_PHOTOS

async def handle_photos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    mode = context.user_data.get('mode')
    
    # تحميل الصورة
    photo_file = await update.message.photo[-1].get_file()
    # اسم فريد لكل صورة لضمان الترتيب الصحيح
    img_path = f"img_{user_id}_{int(time.time() * 1000)}.jpg"
    await photo_file.download_to_drive(img_path)
    
    context.user_data.setdefault('photos', []).append(img_path)

    if mode == 'single':
        await update.message.reply_text("جاري التحسين والتحويل...")
        return await finalize_pdf(update, context)
    else:
        # زر الإنهاء مع تصحيح callback_data
        keyboard = [[InlineKeyboardButton("✅ إنهاء وإنشاء ملف PDF", callback_data='done')]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            f"استلمت الصورة رقم {len(context.user_data['photos'])}. أرسل المزيد أو اضغط إنهاء.", 
            reply_markup=reply_markup
        )
        return COLLECTING_PHOTOS

async def finalize_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = None
    msg_obj = None

    if update.callback_query:
        query = update.callback_query
        await query.answer()
        user_id = query.from_user.id
        msg_obj = query.message
    else:
        user_id = update.message.from_user.id
        msg_obj = update.message

    photos = context.user_data.get('photos', [])
    if not photos:
        await msg_obj.reply_text("خطأ: لم يتم العثور على صور!")
        return ConversationHandler.END

    pdf_path = f"study_{user_id}_{int(time.time())}.pdf"
    c = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4

    for path in photos:
        try:
            # معالجة الصورة للحفاظ على الألوان وتحسين النص
            img = Image.open(path).convert("RGB")
            img = ImageEnhance.Contrast(img).enhance(1.1) # زيادة التباين قليلاً
            img = ImageEnhance.Sharpness(img).enhance(1.3) # زيادة الحدة للوضوح
            
            # ضبط الأبعاد لتناسب A4
            img_w, img_h = img.size
            aspect = img_h / float(img_w)
            display_w = width
            display_h = width * aspect
            
            if display_h > height:
                display_h = height
                display_w = height / aspect

            c.drawImage(path, 0, height - display_h, width=display_w, height=display_h)
            c.showPage()
        finally:
            # حذف الصورة الأصلية بعد إضافتها للـ PDF لتوفير المساحة
            if os.path.exists(path):
                os.remove(path)

    c.save()

    # إرسال الملف النهائي
    with open(pdf_path, 'rb') as f:
        await context.bot.send_document(
            chat_id=user_id, 
            document=f, 
            filename="your_Document.pdf",
            caption="تفضل، هذا ملفك المحسن! ✅"
        )
    
    # حذف ملف الـ PDF المؤقت
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
        
    await msg_obj.reply_text("تمت العملية بنجاح. أرسل /start للبدء من جديد.")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("تم إلغاء العملية.")
    return ConversationHandler.END

def main():
    # التوكن الخاص بك
    TOKEN = "8637108558:AAGoSaS_tHhhd5eh7ZheQuWR2Cv8440kwvw"
    
    app = Application.builder().token(TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            CHOOSING_MODE: [CallbackQueryHandler(mode_choice, pattern='^(single|multiple)$')],
            COLLECTING_PHOTOS: [
                MessageHandler(filters.PHOTO, handle_photos),
                CallbackQueryHandler(finalize_pdf, pattern='^done$')
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(conv_handler)
    
    print("🚀 البوت يعمل الآن.. نظام الاختيار مفعل والألوان طبيعية!")
    app.run_polling(drop_pending_updates=True)

if __name__ == '__main__':
    main()