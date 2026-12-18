"""
VICE CITY POLICE — FiveM Roleplay Discord Bot
واجهة عربية | بوت شرطة خيالي لسيرفر GTA V / FiveM

المتطلبات:
  Python 3.10+
  pip install -r requirements.txt

التشغيل:
  ضع متغير BOT_TOKEN ثم شغّل:
  python vice_city_police_bot.py

متغيرات البيئة الاختيارية:
  BOT_TOKEN              توكن البوت
  GUILD_ID               آيدي السيرفر (لمزامنة أوامر أسرع)
  POLICE_ROLE_ID         آيدي رتبة الشرطة
  ADMIN_ROLE_ID          آيدي رتبة إدارة الشرطة
  REPORT_CHANNEL_ID      آيدي قناة التقارير
  ANNOUNCE_CHANNEL_ID    آيدي قناة التعاميم
  DATABASE_PATH          مسار قاعدة البيانات

تنبيه: جميع الأنظمة مخصصة للرول بلاي الخيالي داخل FiveM فقط.
لا تستخدمها لتخزين بيانات شخصية حقيقية أو معلومات حساسة.
"""

import os
import sqlite3
import logging
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

# ============================== الإعدادات ==============================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)
POLICE_ROLE_ID = int(os.getenv("POLICE_ROLE_ID", "0") or 0)
ADMIN_ROLE_ID = int(os.getenv("ADMIN_ROLE_ID", "0") or 0)
REPORT_CHANNEL_ID = int(os.getenv("REPORT_CHANNEL_ID", "0") or 0)
ANNOUNCE_CHANNEL_ID = int(os.getenv("ANNOUNCE_CHANNEL_ID", "0") or 0)
DB_PATH = os.getenv("DATABASE_PATH", "vice_city_police.sqlite3")

BRAND = "إدارة شرطة فايس سيتي"
COLOR = discord.Color.from_rgb(30, 45, 58)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("vice-city-police")


# ============================== قاعدة البيانات ==============================

def connect_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db():
    with connect_db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS duty (
            user_id INTEGER PRIMARY KEY,
            callsign TEXT NOT NULL,
            rank_name TEXT NOT NULL,
            started_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL,
            report_type TEXT NOT NULL,
            subject TEXT NOT NULL,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'مفتوحة',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL,
            citizen TEXT NOT NULL,
            reason TEXT NOT NULL,
            amount INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            details TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'قيد المراجعة',
            created_at TEXT NOT NULL
        );
        """)
        con.commit()


def db_insert(query, values):
    with connect_db() as con:
        cur = con.execute(query, values)
        con.commit()
        return cur.lastrowid


def db_one(query, values=()):
    with connect_db() as con:
        return con.execute(query, values).fetchone()


def db_all(query, values=()):
    with connect_db() as con:
        return con.execute(query, values).fetchall()


# ============================== البوت والصلاحيات ==============================

intents = discord.Intents.default()
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)


def has_role(member: discord.Member, role_id: int) -> bool:
    if role_id == 0:
        return True  # للاختبار فقط؛ اضبط آيديات الرتب قبل الاستخدام العام
    return any(role.id == role_id for role in member.roles)


def police_only():
    async def check(interaction: discord.Interaction):
        if not isinstance(interaction.user, discord.Member):
            raise app_commands.CheckFailure("هذا الأمر متاح داخل السيرفر فقط.")
        if not (
            has_role(interaction.user, POLICE_ROLE_ID)
            or has_role(interaction.user, ADMIN_ROLE_ID)
        ):
            raise app_commands.CheckFailure("عذراً، لا تملك رتبة الشرطة المطلوبة.")
        return True
    return app_commands.check(check)


def admin_only():
    async def check(interaction: discord.Interaction):
        if not isinstance(interaction.user, discord.Member):
            raise app_commands.CheckFailure("هذا الأمر متاح داخل السيرفر فقط.")
        if not has_role(interaction.user, ADMIN_ROLE_ID):
            raise app_commands.CheckFailure("هذا الأمر مخصص لإدارة الشرطة.")
        return True
    return app_commands.check(check)


def embed(title, description=""):
    e = discord.Embed(title=title, description=description, color=COLOR)
    e.set_footer(text=f"{BRAND} • FiveM Roleplay")
    e.timestamp = datetime.now(timezone.utc)
    return e


async def send_log(channel_id, e):
    if not channel_id:
        return
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except discord.HTTPException:
            log.warning("تعذر الوصول إلى القناة %s", channel_id)
            return
    if hasattr(channel, "send"):
        await channel.send(embed=e)


@bot.event
async def on_ready():
    init_db()
    try:
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
        else:
            synced = await bot.tree.sync()
        log.info("تمت مزامنة %s أمر", len(synced))
    except discord.HTTPException:
        log.exception("فشلت مزامنة الأوامر")
    log.info("تم تشغيل البوت: %s", bot.user)


# ============================== أوامر الشرطة ==============================

@bot.tree.command(name="duty", description="تسجيل بداية المناوبة")
@app_commands.describe(callsign="رقمك أو رمزك الوظيفي", rank_name="رتبتك داخل الشرطة")
@police_only()
async def duty(interaction: discord.Interaction, callsign: str, rank_name: str = "فرد"):
    callsign, rank_name = callsign[:25].strip(), rank_name[:40].strip()
    with connect_db() as con:
        con.execute("""
            INSERT INTO duty(user_id, callsign, rank_name, started_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
            callsign=excluded.callsign,
            rank_name=excluded.rank_name,
            started_at=excluded.started_at
        """, (interaction.user.id, callsign, rank_name, now()))
        con.commit()
    e = embed("🟢 تم تسجيل بداية المناوبة", "تم إدراج اسمك في كشف الأفراد المناوبين.")
    e.add_field(name="الضابط", value=interaction.user.mention)
    e.add_field(name="الرقم الوظيفي", value=callsign)
    e.add_field(name="الرتبة", value=rank_name)
    await interaction.response.send_message(embed=e)


@bot.tree.command(name="offduty", description="تسجيل نهاية المناوبة")
@police_only()
async def offduty(interaction: discord.Interaction):
    with connect_db() as con:
        cur = con.execute("DELETE FROM duty WHERE user_id=?", (interaction.user.id,))
        con.commit()
    msg = "تم تسجيل خروجك من المناوبة." if cur.rowcount else "أنت غير مسجل في المناوبة حالياً."
    await interaction.response.send_message(embed=embed("⚫ إنهاء المناوبة", msg))


@bot.tree.command(name="my_status", description="عرض حالة مناوبتك")
@police_only()
async def my_status(interaction: discord.Interaction):
    row = db_one("SELECT * FROM duty WHERE user_id=?", (interaction.user.id,))
    if row:
        e = embed("🟢 حالتك الوظيفية: على رأس العمل")
        e.add_field(name="الرقم الوظيفي", value=row["callsign"])
        e.add_field(name="الرتبة", value=row["rank_name"])
        e.add_field(name="وقت بداية المناوبة", value=row["started_at"])
    else:
        e = embed("⚫ حالتك الوظيفية: خارج المناوبة")
    await interaction.response.send_message(embed=e, ephemeral=True)


@bot.tree.command(name="roster", description="عرض كشف الضباط المناوبين")
@police_only()
async def roster(interaction: discord.Interaction):
    rows = db_all("SELECT * FROM duty ORDER BY callsign COLLATE NOCASE")
    e = embed("📋 كشف المناوبة", f"عدد الأفراد المناوبين: **{len(rows)}**")
    if not rows:
        e.description = "لا يوجد أفراد مسجلون في المناوبة حالياً."
    else:
        lines = []
        for row in rows[:25]:
            member = interaction.guild.get_member(row["user_id"]) if interaction.guild else None
            name = member.mention if member else f"عضو غير متاح ({row['user_id']})"
            lines.append(f"**{row['callsign']}** — {name}\nالرتبة: {row['rank_name']}")
        e.add_field(name="الأفراد", value="\n\n".join(lines), inline=False)
    await interaction.response.send_message(embed=e)


# ============================== التقارير والقضايا ==============================

@bot.tree.command(name="report", description="رفع تقرير واقعة داخل الرول بلاي")
@app_commands.describe(report_type="نوع التقرير", subject="عنوان التقرير", details="تفاصيل الواقعة داخل اللعبة")
@police_only()
async def report(interaction: discord.Interaction, report_type: str, subject: str, details: str):
    rid = db_insert(
        "INSERT INTO reports(author_id,report_type,subject,details,created_at) VALUES(?,?,?,?,?)",
        (interaction.user.id, report_type[:40], subject[:100], details[:1500], now())
    )
    e = embed(f"📝 تقرير رقم VC-{rid:04d}", "تم تسجيل التقرير في أرشيف القسم.")
    e.add_field(name="نوع التقرير", value=report_type[:40])
    e.add_field(name="العنوان", value=subject[:100])
    e.add_field(name="مقدم التقرير", value=interaction.user.mention)
    e.add_field(name="التفاصيل", value=details[:1500], inline=False)
    await interaction.response.send_message(f"تم حفظ التقرير برقم **VC-{rid:04d}**.", ephemeral=True)
    await send_log(REPORT_CHANNEL_ID, e)


@bot.tree.command(name="case", description="فتح ملف قضية رول بلاي")
@app_commands.describe(title="عنوان القضية", summary="ملخص القضية داخل اللعبة")
@police_only()
async def case(interaction: discord.Interaction, title: str, summary: str):
    cid = db_insert(
        "INSERT INTO cases(author_id,title,summary,created_at) VALUES(?,?,?,?)",
        (interaction.user.id, title[:100], summary[:1500], now())
    )
    e = embed(f"📁 ملف قضية VC-{cid:04d}", "تم فتح ملف جديد في سجل القضايا.")
    e.add_field(name="العنوان", value=title[:100])
    e.add_field(name="الملخص", value=summary[:1500], inline=False)
    e.add_field(name="المسؤول", value=interaction.user.mention)
    await interaction.response.send_message(f"تم إنشاء القضية **VC-{cid:04d}**.", ephemeral=True)
    await send_log(REPORT_CHANNEL_ID, e)


@bot.tree.command(name="case_view", description="عرض قضية برقمها")
@app_commands.describe(case_id="رقم القضية دون VC-")
@police_only()
async def case_view(interaction: discord.Interaction, case_id: int):
    row = db_one("SELECT * FROM cases WHERE id=?", (case_id,))
    if not row:
        await interaction.response.send_message("لم يتم العثور على القضية.", ephemeral=True)
        return
    e = embed(f"📁 ملف القضية VC-{case_id:04d}")
    e.add_field(name="العنوان", value=row["title"])
    e.add_field(name="الملخص", value=row["summary"], inline=False)
    e.add_field(name="الحالة", value=row["status"])
    e.add_field(name="تاريخ الإنشاء", value=row["created_at"])
    await interaction.response.send_message(embed=e, ephemeral=True)


@bot.tree.command(name="case_close", description="إغلاق ملف قضية")
@app_commands.describe(case_id="رقم القضية دون VC-")
@admin_only()
async def case_close(interaction: discord.Interaction, case_id: int):
    with connect_db() as con:
        cur = con.execute("UPDATE cases SET status='مغلقة' WHERE id=?", (case_id,))
        con.commit()
    msg = "تم إغلاق القضية." if cur.rowcount else "رقم القضية غير موجود."
    await interaction.response.send_message(embed=embed("📁 تحديث حالة القضية", msg))


# ============================== المخالفات والشكاوى ==============================

@bot.tree.command(name="fine", description="تسجيل مخالفة مرورية خيالية داخل اللعبة")
@app_commands.describe(citizen="اسم الشخصية داخل اللعبة", reason="سبب المخالفة", amount="قيمة المخالفة داخل اللعبة")
@police_only()
async def fine(interaction: discord.Interaction, citizen: str, reason: str, amount: app_commands.Range[int, 1, 1000000]):
    fid = db_insert(
        "INSERT INTO fines(author_id,citizen,reason,amount,created_at) VALUES(?,?,?,?,?)",
        (interaction.user.id, citizen[:80], reason[:300], amount, now())
    )
    e = embed(f"🚦 مخالفة رقم VC-F{fid:04d}", "تم تسجيل المخالفة في نظام الرول بلاي.")
    e.add_field(name="اسم الشخصية", value=citizen[:80])
    e.add_field(name="السبب", value=reason[:300], inline=False)
    e.add_field(name="قيمة المخالفة", value=f"${amount:,}")
    e.add_field(name="محرر المخالفة", value=interaction.user.mention)
    await interaction.response.send_message(embed=e)


@bot.tree.command(name="complaint", description="تقديم شكوى إدارية على القسم")
@app_commands.describe(subject="عنوان الشكوى", details="تفاصيل الشكوى داخل الرول بلاي")
async def complaint(interaction: discord.Interaction, subject: str, details: str):
    cid = db_insert(
        "INSERT INTO complaints(author_id,subject,details,created_at) VALUES(?,?,?,?)",
        (interaction.user.id, subject[:100], details[:1500], now())
    )
    e = embed(f"📨 شكوى جديدة VC-C{cid:04d}", "تم استلام الشكوى وهي بانتظار المراجعة.")
    e.add_field(name="مقدم الشكوى", value=interaction.user.mention)
    e.add_field(name="العنوان", value=subject[:100])
    e.add_field(name="التفاصيل", value=details[:1500], inline=False)
    await interaction.response.send_message(f"تم استلام شكواك برقم **VC-C{cid:04d}**.", ephemeral=True)
    await send_log(REPORT_CHANNEL_ID, e)


# ============================== الإدارة والتعاميم ==============================

@bot.tree.command(name="announce", description="إصدار تعميم رسمي باسم إدارة الشرطة")
@app_commands.describe(title="عنوان التعميم", message="نص التعميم")
@admin_only()
async def announce(interaction: discord.Interaction, title: str, message: str):
    e = embed(f"📢 تعميم رسمي | {title[:200]}", message[:3500])
    e.add_field(name="الجهة المصدرة", value=interaction.user.mention)
    target = ANNOUNCE_CHANNEL_ID or interaction.channel_id
    await interaction.response.send_message("تم إصدار التعميم.", ephemeral=True)
    await send_log(target, e)


@bot.tree.command(name="mdt", description="فتح دليل أوامر نظام الشرطة")
async def mdt(interaction: discord.Interaction):
    e = embed("🖥️ نظام MDT — شرطة فايس سيتي", "دليل الخدمات والأوامر المتاحة:")
    e.add_field(name="المناوبات", value="`/duty` بداية مناوبة\n`/offduty` نهاية مناوبة\n`/my_status` حالتي\n`/roster` كشف المناوبين", inline=False)
    e.add_field(name="السجلات", value="`/report` تقرير\n`/case` فتح قضية\n`/case_view` عرض قضية\n`/case_close` إغلاق قضية", inline=False)
    e.add_field(name="الخدمات", value="`/fine` مخالفة\n`/complaint` شكوى\n`/announce` تعميم إداري", inline=False)
    e.add_field(name="معلومات", value="`/department_info` معلومات القسم", inline=False)
    await interaction.response.send_message(embed=e, ephemeral=True)


@bot.tree.command(name="department_info", description="عرض معلومات إدارة شرطة فايس سيتي")
async def department_info(interaction: discord.Interaction):
    e = embed("🏛️ إدارة شرطة فايس سيتي", "VICE CITY POLICE DEPARTMENT")
    e.add_field(name="الاختصاص", value="تنظيم العمل الشرطي والمهام الإدارية داخل عالم FiveM Roleplay.", inline=False)
    e.add_field(name="الأنظمة", value="المناوبات • التقارير • القضايا • المخالفات • الشكاوى • التعاميم", inline=False)
    e.add_field(name="تنبيه", value="جميع البيانات خيالية ومخصصة لأحداث اللعبة فقط.", inline=False)
    await interaction.response.send_message(embed=e)


# ============================== معالجة الأخطاء ==============================

@bot.tree.error
async def on_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        message = str(error) or "لا تملك الصلاحية لاستخدام هذا الأمر."
    else:
        log.exception("خطأ في أمر", exc_info=error)
        message = "حدث خطأ غير متوقع. يرجى مراجعة إعدادات البوت."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


# ============================== التشغيل ==============================

if __name__ == "__main__":
    init_db()
    if not TOKEN:
        raise SystemExit("يرجى ضبط متغير BOT_TOKEN قبل تشغيل البوت.")
    bot.run(TOKEN)
