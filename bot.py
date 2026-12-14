# -*- coding: utf-8 -*-
"""
ربات تلگرام رزرو وقت - نسخه Supabase
راه‌اندازی: README.md را ببینید. تمام تنظیمات از متغیرهای محیطی (یا فایل .env) خوانده می‌شود.
"""
import datetime as dt
import logging
import os
from zoneinfo import ZoneInfo

import jdatetime
from dotenv import load_dotenv
from supabase import create_client
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

load_dotenv()

# ====================== تنظیمات ======================
BOT_TOKEN = os.environ["BOT_TOKEN"]
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

ADMIN_ID = int(os.environ["ADMIN_ID"])                       # آیدی عددی ادمین
INFO_USERNAME = os.environ.get("INFO_USERNAME", "@your_id")  # آیدی برای اطلاعات بیشتر
CARD_NUMBER = os.environ["CARD_NUMBER"]                      # شماره کارت
CARD_OWNER = os.environ.get("CARD_OWNER", "")                # نام صاحب کارت
PRICES = {
    "مشاوره تحصیلی": os.environ.get("PRICE_CONSULT", "۲۰۰,۰۰۰ تومان"),
    "تدریس آنلاین عربی": os.environ.get("PRICE_ARABIC", "۲۵۰,۰۰۰ تومان"),
}
TZ = ZoneInfo("Asia/Tehran")
WINDOW_DAYS = int(os.environ.get("WINDOW_DAYS", "60"))        # چند روز آینده همیشه نمایش داده شود
HOUR_FROM = int(os.environ.get("SLOT_HOUR_FROM", "8"))        # اولین تایم روز (ساعت شروع)
HOUR_TO = int(os.environ.get("SLOT_HOUR_TO", "19"))           # آخرین تایم روز (ساعت شروع)
PLATFORMS = ["میت", "بله", "ایتا", "تلگرام"]
# ======================================================

TYPE_CONSULT = "مشاوره تحصیلی"
TYPE_ARABIC = "تدریس آنلاین عربی"

logging.basicConfig(level=logging.INFO)
sb = create_client(SUPABASE_URL, SUPABASE_KEY)


def slot_text(s):
    return f"{s['year']}/{s['month']:02d}/{s['day']:02d} - {s['time']}"


def get_reservation(code):
    rows = sb.table("reservations").select("*").eq("id", code).execute().data
    return rows[0] if rows else None


# -------------------- منوها --------------------
def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📚 رزرو وقت برای مشاوره تحصیلی", callback_data="book:" + TYPE_CONSULT)],
        [InlineKeyboardButton("🕌 رزرو وقت برای تدریس آنلاین خصوصی عربی", callback_data="book:" + TYPE_ARABIC)],
        [InlineKeyboardButton("🎓 دوره‌ها", callback_data="courses")],
        [InlineKeyboardButton("ℹ️ اطلاعات بیشتر", callback_data="info")],
    ])


BACK = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="home")]])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text("سلام 👋\nیکی از گزینه‌های زیر را انتخاب کنید:",
                                              reply_markup=main_menu())


# -------------------- مدیریت (ادمین) --------------------
async def addslot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/addslot 1405 3 15 18:00"""
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        y, m, d, t = context.args
        sb.table("slots").insert({"year": int(y), "month": int(m), "day": int(d), "time": t}).execute()
        await update.message.reply_text("✅ تایم اضافه شد.")
    except Exception:
        await update.message.reply_text("فرمت: /addslot سال ماه روز ساعت\nمثال: /addslot 1405 3 15 18:00")


async def delslot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/delslot ID  (فقط تایم خالی)"""
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        sid = int(context.args[0])
        sb.table("slots").delete().eq("id", sid).eq("reservation_id", 0).execute()
        await update.message.reply_text("حذف شد (اگر خالی بود).")
    except Exception:
        await update.message.reply_text("فرمت: /delslot ID")


async def listslots(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    rows = (sb.table("slots").select("*").order("year").order("month")
            .order("day").order("time").execute().data)
    if not rows:
        await update.message.reply_text("تایمی ثبت نشده.")
        return
    await update.message.reply_text("\n".join(
        f"#{r['id']} {slot_text(r)} - "
        f"{'پر (کد %d)' % r['reservation_id'] if r['reservation_id'] else 'خالی'}" for r in rows))


# -------------------- جریان رزرو --------------------
async def show_slots(update: Update, context: ContextTypes.DEFAULT_TYPE, rtype: str):
    q = update.callback_query
    rows = (sb.table("slots").select("*").eq("reservation_id", 0).order("year").order("month")
            .order("day").order("time").limit(50).execute().data)
    if not rows:
        await q.edit_message_text("در حال حاضر تایم خالی وجود ندارد. لطفاً بعداً مراجعه کنید.",
                                  reply_markup=BACK)
        return
    context.user_data["type"] = rtype
    kb = [[InlineKeyboardButton(slot_text(r), callback_data=f"slot:{r['id']}")] for r in rows]
    kb.append([InlineKeyboardButton("🔙 بازگشت", callback_data="home")])
    await q.edit_message_text(f"⏰ تایم مورد نظر برای «{rtype}» را انتخاب کنید:",
                              reply_markup=InlineKeyboardMarkup(kb))


async def choose_slot(update: Update, context: ContextTypes.DEFAULT_TYPE, slot_id: int):
    q = update.callback_query
    rtype = context.user_data.get("type")
    if not rtype:
        await q.edit_message_text("لطفاً از /start شروع کنید.")
        return
    rows = sb.table("slots").select("*").eq("id", slot_id).eq("reservation_id", 0).execute().data
    if not rows:
        await q.answer("این تایم دیگر خالی نیست.", show_alert=True)
        return
    s = rows[0]
    # ساخت کد (پرایمری کی) و ذخیره نوع و زمان
    res = sb.table("reservations").insert({
        "type": rtype, "reserved_at": slot_text(s), "paid": False,
        "chat_id": update.effective_chat.id, "slot_id": slot_id,
    }).execute().data[0]
    code = res["id"]
    context.user_data["code"] = code
    kb = [[InlineKeyboardButton(p, callback_data=f"plat:{p}")] for p in PLATFORMS]
    await q.edit_message_text(f"کد رزرو شما: {code}\n🕒 {slot_text(s)}\n\n📱 پلتفرم مورد نظر را انتخاب کنید:",
                              reply_markup=InlineKeyboardMarkup(kb))


async def choose_platform(update: Update, context: ContextTypes.DEFAULT_TYPE, platform: str):
    q = update.callback_query
    code = context.user_data.get("code")
    if not code:
        await q.edit_message_text("لطفاً از /start شروع کنید.")
        return
    sb.table("reservations").update({"platform": platform}).eq("id", code).execute()
    r = get_reservation(code)
    context.user_data["awaiting_receipt"] = True
    await q.edit_message_text(
        f"✅ پلتفرم: {platform}\n\n"
        f"💳 لطفاً مبلغ {PRICES.get(r['type'], '')} را کارت‌به‌کارت کنید:\n\n"
        f"`{CARD_NUMBER}`\nبه نام: {CARD_OWNER}\n\n"
        f"📸 سپس عکس رسید پرداخت را همینجا ارسال کنید.\n"
        f"(کد رزرو: {code})",
        parse_mode="Markdown")


async def receive_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    code = context.user_data.get("code")
    if not code or not context.user_data.get("awaiting_receipt"):
        await update.message.reply_text("برای شروع /start را بزنید.")
        return
    r = get_reservation(code)
    if not r or r["paid"]:
        await update.message.reply_text("این رزرو قبلاً ثبت شده است.")
        return
    user = update.effective_user
    caption = (f"🧾 رسید جدید\nکد رزرو: {code}\nنوع: {r['type']}\nزمان: {r['reserved_at']}\n"
               f"پلتفرم: {r['platform']}\nکاربر: {user.full_name} "
               f"(@{user.username or '-'}) | {user.id}")
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ تایید", callback_data=f"ok:{code}"),
        InlineKeyboardButton("❌ رد", callback_data=f"no:{code}"),
    ]])
    await context.bot.copy_message(chat_id=ADMIN_ID, from_chat_id=update.effective_chat.id,
                                   message_id=update.message.message_id,
                                   caption=caption, reply_markup=kb)
    context.user_data["awaiting_receipt"] = False
    await update.message.reply_text("✅ رسید دریافت شد و برای بررسی ارسال شد. نتیجه به شما اطلاع داده می‌شود.")


async def admin_decision(update: Update, context: ContextTypes.DEFAULT_TYPE, ok: bool, code: int):
    q = update.callback_query
    if update.effective_user.id != ADMIN_ID:
        await q.answer("اجازه ندارید.", show_alert=True)
        return
    r = get_reservation(code)
    if not r:
        await q.answer("رزرو پیدا نشد.", show_alert=True)
        return
    if r["paid"]:
        await q.answer("قبلاً تایید شده.", show_alert=True)
        return
    if ok:
        # پر کردن اتمیک تایم: فقط اگر هنوز خالی باشد
        claimed = (sb.table("slots").update({"reservation_id": code})
                   .eq("id", r["slot_id"]).eq("reservation_id", 0).execute().data)
        if not claimed:
            await q.answer("این تایم قبلاً برای شخص دیگری پر شده است!", show_alert=True)
            return
        sb.table("reservations").update({"paid": True}).eq("id", code).execute()
    cap = (q.message.caption or "") + ("\n\n✅ تایید شد" if ok else "\n\n❌ رد شد")
    await q.edit_message_caption(caption=cap)
    if ok:
        await context.bot.send_message(
            r["chat_id"],
            f"🎉 پرداخت شما تایید و رزرو ثبت شد.\nکد رزرو: {code}\nنوع: {r['type']}\n"
            f"زمان: {r['reserved_at']}\nپلتفرم: {r['platform']}")
    else:
        await context.bot.send_message(
            r["chat_id"], f"❌ رسید شما (کد {code}) تایید نشد. لطفاً با پشتیبانی تماس بگیرید: {INFO_USERNAME}")


# -------------------- روتر دکمه‌ها --------------------
async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data == "home":
        context.user_data.clear()
        await q.edit_message_text("یکی از گزینه‌های زیر را انتخاب کنید:", reply_markup=main_menu())
    elif data.startswith("book:"):
        await show_slots(update, context, data.split(":", 1)[1])
    elif data.startswith("slot:"):
        await choose_slot(update, context, int(data.split(":")[1]))
    elif data.startswith("plat:"):
        await choose_platform(update, context, data.split(":", 1)[1])
    elif data == "courses":
        await q.edit_message_text("فعلاً دوره آماده‌ای وجود ندارد.", reply_markup=BACK)
    elif data == "info":
        await q.edit_message_text(f"برای اطلاعات بیشتر پیام دهید:\n{INFO_USERNAME}", reply_markup=BACK)
    elif data.startswith("ok:") or data.startswith("no:"):
        await admin_decision(update, context, data.startswith("ok:"), int(data.split(":")[1]))


# -------------------- نگهداری خودکار تایم‌ها --------------------
def jalali_days(start: dt.date, n: int):
    """لیست (سال، ماه، روز) شمسی برای n روز از start (شامل امروز)"""
    out = []
    for i in range(n + 1):
        j = jdatetime.date.fromgregorian(date=start + dt.timedelta(days=i))
        out.append((j.year, j.month, j.day))
    return out


async def maintenance(context: ContextTypes.DEFAULT_TYPE):
    """۱) تایم‌های روزهای گذشته را حذف می‌کند  ۲) تا WINDOW_DAYS روز آینده را همیشه پر نگه می‌دارد"""
    try:
        today = dt.datetime.now(TZ).date()
        y, m, d = jalali_days(today, 0)[0]

        # حذف همه تایم‌های قبل از امروز (رزروها در جدول reservations می‌مانند)
        sb.table("slots").delete().or_(
            f"year.lt.{y},and(year.eq.{y},month.lt.{m}),and(year.eq.{y},month.eq.{m},day.lt.{d})"
        ).execute()

        # روزهایی از بازه که هیچ تایمی ندارند را بساز
        days = jalali_days(today, WINDOW_DAYS)
        existing = set()
        rows = (sb.table("slots").select("year,month,day").gte("year", y)
                .limit(5000).execute().data)
        for r in rows:
            existing.add((r["year"], r["month"], r["day"]))
        new_rows = [
            {"year": yy, "month": mm, "day": dd, "time": f"{h:02d}:00"}
            for (yy, mm, dd) in days if (yy, mm, dd) not in existing
            for h in range(HOUR_FROM, HOUR_TO + 1)
        ]
        if new_rows:
            sb.table("slots").insert(new_rows).execute()
        logging.info("maintenance done: %d new slots", len(new_rows))
    except Exception:
        logging.exception("maintenance failed")


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addslot", addslot))
    app.add_handler(CommandHandler("delslot", delslot))
    app.add_handler(CommandHandler("slots", listslots))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.PHOTO, receive_receipt))
    # هر شب ساعت ۰۰:۰۱ به وقت تهران + یک بار هنگام شروع ربات
    app.job_queue.run_daily(maintenance, time=dt.time(0, 1, tzinfo=TZ))
    app.job_queue.run_once(maintenance, when=5)
    app.run_polling()


if __name__ == "__main__":
    main()
