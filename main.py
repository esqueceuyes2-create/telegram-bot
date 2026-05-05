import telebot
from telebot import types
import sqlite3
import time
import random
import string

TOKEN = '8460765890:AAFwytnr5ATlYbGnjtDiy6xXZhoLeOjmq-I'
ADMIN_ID = 8057852774
bot = telebot.TeleBot(TOKEN)

conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER DEFAULT 0,
    last_daily INTEGER DEFAULT 0,
    referred_by INTEGER
)""")

cur.execute("""CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    price INTEGER,
    stock INTEGER,
    delivery_type TEXT,
    content TEXT
)""")

cur.execute("""CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)""")

cur.execute("""CREATE TABLE IF NOT EXISTS links (
    code TEXT PRIMARY KEY,
    points INTEGER,
    max_uses INTEGER,
    used_count INTEGER DEFAULT 0,
    expire_at INTEGER
)""")

conn.commit()

def _init_cfg():
    defaults = {
        "daily_status": "on",
        "daily_points": "10",
        "ref_points": "5"
    }
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    conn.commit()

_init_cfg()

def _cfg(k):
    cur.execute("SELECT value FROM settings WHERE key = ?", (k,))
    r = cur.fetchone()
    return r[0] if r else None

def _set_cfg(k, v):
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
    conn.commit()

def _main_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("🛒 عرض السلع", callback_data="show_products"))
    kb.add(
        types.InlineKeyboardButton("🎁 الجائزة اليومية", callback_data="daily"),
        types.InlineKeyboardButton("👥 الإحالات", callback_data="refs")
    )
    kb.add(types.InlineKeyboardButton("💰 رصيدي", callback_data="balance"))
    return kb

def _back_kb():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="back"))
    return kb

def _admin_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("➕ إضافة سلعة", callback_data="add_product"))
    kb.add(types.InlineKeyboardButton("📦 إدارة السلع", callback_data="manage_products"))
    kb.add(
        types.InlineKeyboardButton("🎁 فتح الجائزة", callback_data="open_daily"),
        types.InlineKeyboardButton("🚫 غلق الجائزة", callback_data="close_daily")
    )
    kb.add(types.InlineKeyboardButton("⚙️ تعديل نقاط الجائزة", callback_data="set_daily_points"))
    kb.add(types.InlineKeyboardButton("⚙️ تعديل نقاط الإحالة", callback_data="set_ref_points"))
    kb.add(types.InlineKeyboardButton("🔗 صنع رابط نقاط", callback_data="make_link"))
    kb.add(types.InlineKeyboardButton("📊 الإحصائيات", callback_data="stats"))
    kb.add(types.InlineKeyboardButton("📢 رسالة جماعية", callback_data="broadcast"))
    return kb

def _ensure_user(uid, ref=None):
    cur.execute("SELECT 1 FROM users WHERE user_id = ?", (uid,))
    if not cur.fetchone():
        cur.execute("INSERT INTO users (user_id, balance, referred_by) VALUES (?, ?, ?)", (uid, 0, ref))
        conn.commit()
        if ref and ref != uid:
            rp = int(_cfg("ref_points"))
            cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (rp, ref))
            conn.commit()
            try:
                bot.send_message(ref, f"👥 شخص دخل من رابطك! +{rp}💎")
            except Exception:
                pass

def _get_balance(uid):
    cur.execute("SELECT balance FROM users WHERE user_id = ?", (uid,))
    row = cur.fetchone()
    return row[0] if row else 0

@bot.message_handler(commands=["start"])
def _cmd_start(msg):
    uid = msg.from_user.id
    parts = msg.text.split()
    ref = None
    if len(parts) > 1:
        param = parts[1]
        cur.execute("SELECT points, max_uses, used_count, expire_at FROM links WHERE code = ?", (param,))
        link = cur.fetchone()
        if link:
            pts, mx, used, exp = link
            now = int(time.time())
            if used >= mx or now > exp:
                _ensure_user(uid)
                bot.send_message(uid, "❌ الرابط منتهي.", reply_markup=_main_kb())
                return
            _ensure_user(uid)
            cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pts, uid))
            cur.execute("UPDATE links SET used_count = used_count + 1 WHERE code = ?", (param,))
            conn.commit()
            bot.send_message(uid, f"🎁 تمت إضافة {pts}💎 لرصيدك من الرابط!\n\n👋 أهلاً بيك!", reply_markup=_main_kb())
            return
        else:
            ref = int(param) if param.isdigit() else None
    _ensure_user(uid, ref)
    bot.send_message(uid, "👋 أهلاً بيك!", reply_markup=_main_kb())

@bot.message_handler(commands=["admin"])
def _cmd_admin(msg):
    if msg.from_user.id == ADMIN_ID:
        bot.send_message(msg.chat.id, "⚙️ لوحة التحكم:", reply_markup=_admin_kb())
    else:
        bot.send_message(msg.chat.id, "❌ مش مسموحلك بالأمر ده.")

@bot.message_handler(regexp=r"^/del\d+$")
def _cmd_del_product(msg):
    if msg.from_user.id != ADMIN_ID:
        bot.send_message(msg.chat.id, "❌ مش مسموحلك.")
        return
    pid = int(msg.text.replace("/del", ""))
    cur.execute("SELECT name FROM products WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        bot.send_message(msg.chat.id, "❌ السلعة مش موجودة.")
        return
    cur.execute("DELETE FROM products WHERE id = ?", (pid,))
    conn.commit()
    bot.send_message(msg.chat.id, f"✅ تم حذف السلعة: {row[0]}", reply_markup=_admin_kb())

@bot.callback_query_handler(func=lambda c: True)
def _cb_handler(call):
    uid = call.from_user.id
    _ensure_user(uid)

    if call.data == "back":
        bot.edit_message_text("🏠 القائمة الرئيسية:", uid, call.message.message_id, reply_markup=_main_kb())

    elif call.data == "balance":
        bal = _get_balance(uid)
        bot.edit_message_text(f"💰 رصيدك: {bal}💎", uid, call.message.message_id, reply_markup=_back_kb())

    elif call.data == "daily":
        st = _cfg("daily_status")
        if st == "off":
            bot.edit_message_text("🚫 الجائزة اليومية مغلقة حالياً.", uid, call.message.message_id, reply_markup=_back_kb())
            return
        cur.execute("SELECT last_daily FROM users WHERE user_id = ?", (uid,))
        row = cur.fetchone()
        last = row[0] if row else 0
        now = int(time.time())
        if now - last < 86400:
            remaining = 86400 - (now - last)
            h = remaining // 3600
            m = (remaining % 3600) // 60
            bot.edit_message_text(
                f"❌ استلمت جائزتك النهاردة، ارجع بعد {h} ساعة و{m} دقيقة.",
                uid, call.message.message_id, reply_markup=_back_kb()
            )
        else:
            pts = int(_cfg("daily_points"))
            cur.execute("UPDATE users SET balance = balance + ?, last_daily = ? WHERE user_id = ?", (pts, now, uid))
            conn.commit()
            bot.edit_message_text(f"✅ استلمت {pts}💎 من الجائزة اليومية.", uid, call.message.message_id, reply_markup=_back_kb())

    elif call.data == "refs":
        link = f"https://t.me/{bot.get_me().username}?start={uid}"
        bot.edit_message_text(f"👥 رابط الإحالة الخاص بيك:\n{link}", uid, call.message.message_id, reply_markup=_back_kb())

    elif call.data == "show_products":
        cur.execute("SELECT id, name, price FROM products WHERE stock > 0")
        prods = cur.fetchall()
        if not prods:
            bot.edit_message_text("🛒 مفيش سلع متاحة حالياً.", uid, call.message.message_id, reply_markup=_back_kb())
            return
        kb = types.InlineKeyboardMarkup(row_width=2)
        for pid, name, price in prods:
            kb.add(types.InlineKeyboardButton(f"{name} - {price}💎", callback_data=f"buy_{pid}"))
        kb.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="back"))
        bot.edit_message_text("🛒 السلع المتاحة:", uid, call.message.message_id, reply_markup=kb)

    elif call.data.startswith("buy_"):
        pid = int(call.data.split("_")[1])
        cur.execute("SELECT name, price, delivery_type, content, stock FROM products WHERE id = ?", (pid,))
        p = cur.fetchone()
        if not p or p[4] <= 0:
            bot.answer_callback_query(call.id, "❌ السلعة غير متاحة")
            return
        name, price, delivery, content, stock = p
        bal = _get_balance(uid)
        if bal < price:
            bot.edit_message_text("❌ رصيدك غير كافي.", uid, call.message.message_id, reply_markup=_back_kb())
            return
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
        cur.execute("UPDATE products SET stock = stock - 1 WHERE id = ?", (pid,))
        conn.commit()
        if delivery == "auto":
            bot.edit_message_text(f"✅ اشتريت {name}\n\n📦 المحتوى:\n{content}", uid, call.message.message_id, reply_markup=_back_kb())
        else:
            bot.edit_message_text(f"✅ تم تسجيل طلبك للسلعة: {name}\nالإدارة هتتواصل معاك قريباً.", uid, call.message.message_id, reply_markup=_back_kb())
        try:
            bot.send_message(ADMIN_ID, f"🔔 عملية شراء:\n👤 {uid}\n📦 {name}\n💰 {price}💎")
        except Exception:
            pass

    elif uid == ADMIN_ID:
        if call.data == "add_product":
            bot.send_message(uid, "📝 ارسل اسم السلعة:")
            bot.register_next_step_handler(call.message, _step_name)
        elif call.data == "manage_products":
            cur.execute("SELECT id, name, price, stock FROM products")
            prods = cur.fetchall()
            if not prods:
                bot.send_message(uid, "❌ مفيش سلع.", reply_markup=_admin_kb())
                return
            txt = "📦 السلع الموجودة:\n\n"
            for pid, name, price, stock in prods:
                txt += f"• {name} | {price}💎 | الكمية: {stock}\nحذف: /del{pid}\n\n"
            bot.send_message(uid, txt, reply_markup=_admin_kb())
        elif call.data == "open_daily":
            _set_cfg("daily_status", "on")
            bot.send_message(uid, "✅ تم فتح الجائزة.", reply_markup=_admin_kb())
        elif call.data == "close_daily":
            _set_cfg("daily_status", "off")
            bot.send_message(uid, "🚫 تم غلق الجائزة.", reply_markup=_admin_kb())
        elif call.data == "set_daily_points":
            bot.send_message(uid, "📝 ارسل عدد النقاط اليومية:")
            bot.register_next_step_handler(call.message, _step_daily_pts)
        elif call.data == "set_ref_points":
            bot.send_message(uid, "📝 ارسل عدد نقاط الإحالة:")
            bot.register_next_step_handler(call.message, _step_ref_pts)
        elif call.data == "make_link":
            bot.send_message(uid, "📝 ارسل: عدد_النقاط عدد_الاستخدامات عدد_الساعات\nمثال: 50 10 24")
            bot.register_next_step_handler(call.message, _step_link)
        elif call.data == "stats":
            cur.execute("SELECT COUNT(*) FROM users")
            u = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM products")
            p = cur.fetchone()[0]
            cur.execute("SELECT COALESCE(SUM(balance), 0) FROM users")
            total_bal = cur.fetchone()[0]
            bot.send_message(uid, f"📊 الإحصائيات:\n👥 المستخدمين: {u}\n📦 السلع: {p}\n💎 إجمالي النقاط: {total_bal}", reply_markup=_admin_kb())
        elif call.data == "broadcast":
            bot.send_message(uid, "📝 ارسل الرسالة للبث:")
            bot.register_next_step_handler(call.message, _step_broadcast)

    else:
        bot.answer_callback_query(call.id)

def _step_name(msg):
    bot.send_message(msg.chat.id, "💰 ارسل سعر السلعة:")
    bot.register_next_step_handler(msg, lambda m: _step_price(m, msg.text))

def _step_price(msg, name):
    try:
        price = int(msg.text)
        bot.send_message(msg.chat.id, "🔢 ارسل الكمية:")
        bot.register_next_step_handler(msg, lambda m: _step_stock(m, name, price))
    except Exception:
        bot.send_message(msg.chat.id, "❌ السعر لازم يكون رقم.")

def _step_stock(msg, name, price):
    try:
        stock = int(msg.text)
        kb = types.ReplyKeyboardMarkup(one_time_keyboard=True, resize_keyboard=True)
        kb.add("📦 تسليم تلقائي", "🛎️ إشعار الإدارة")
        bot.send_message(msg.chat.id, "اختار نوع التسليم:", reply_markup=kb)
        bot.register_next_step_handler(msg, lambda m: _step_delivery(m, name, price, stock))
    except Exception:
        bot.send_message(msg.chat.id, "❌ الكمية لازم تكون رقم.")

def _step_delivery(msg, name, price, stock):
    delivery = "auto" if "تلقائي" in msg.text else "manual"
    if delivery == "auto":
        bot.send_message(msg.chat.id, "📝 ارسل المحتوى (اللي هيتسلم للمشتري):", reply_markup=types.ReplyKeyboardRemove())
        bot.register_next_step_handler(msg, lambda m: _save_prod(m, name, price, stock, delivery, m.text))
    else:
        bot.send_message(msg.chat.id, "✅ السلعة ذات تسليم يدوي.", reply_markup=types.ReplyKeyboardRemove())
        _save_prod(msg, name, price, stock, delivery, "")

def _save_prod(msg, name, price, stock, delivery, content=""):
    cur.execute(
        "INSERT INTO products (name, price, stock, delivery_type, content) VALUES (?, ?, ?, ?, ?)",
        (name, price, stock, delivery, content if delivery == "auto" else None)
    )
    conn.commit()
    bot.send_message(msg.chat.id, "✅ تم إضافة السلعة!", reply_markup=_admin_kb())

def _step_daily_pts(msg):
    try:
        v = int(msg.text)
        _set_cfg("daily_points", v)
        bot.send_message(msg.chat.id, "✅ تم التحديث.", reply_markup=_admin_kb())
    except Exception:
        bot.send_message(msg.chat.id, "❌ لازم رقم.")

def _step_ref_pts(msg):
    try:
        v = int(msg.text)
        _set_cfg("ref_points", v)
        bot.send_message(msg.chat.id, "✅ تم التحديث.", reply_markup=_admin_kb())
    except Exception:
        bot.send_message(msg.chat.id, "❌ لازم رقم.")

def _step_link(msg):
    try:
        pts, uses, hours = map(int, msg.text.split())
        expire = int(time.time()) + hours * 3600
        code = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
        cur.execute("INSERT INTO links (code, points, max_uses, expire_at) VALUES (?, ?, ?, ?)", (code, pts, uses, expire))
        conn.commit()
        bot.send_message(
            msg.chat.id,
            f"✅ تم إنشاء الرابط:\nhttps://t.me/{bot.get_me().username}?start={code}\n\n💎 النقاط: {pts}\n🔁 الاستخدامات: {uses}\n⏰ ينتهي بعد: {hours} ساعة",
            reply_markup=_admin_kb()
        )
    except Exception:
        bot.send_message(msg.chat.id, "❌ الصيغة خطأ. مثال: 50 10 24", reply_markup=_admin_kb())

def _step_broadcast(msg):
    cur.execute("SELECT user_id FROM users")
    users = cur.fetchall()
    success = 0
    fail = 0
    for u in users:
        try:
            bot.send_message(u[0], msg.text)
            success += 1
        except Exception:
            fail += 1
    bot.send_message(msg.chat.id, f"✅ تم الإرسال.\n✅ نجح: {success}\n❌ فشل: {fail}", reply_markup=_admin_kb())

if __name__ == "__main__":
    print("✅ البوت شغال...")
    bot.infinity_polling(timeout=60, long_polling_timeout=60)
