"""
Discord Bot — Otorol + Ticket + YouTube Müzik Döngüsü
"""

import asyncio
import os

import discord
import yt_dlp
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

# ── Sabitler ─────────────────────────────────────────────────────────────────

OTOROL_ID      = 1429908206976630885   # Sunucuya katılınca verilecek rol
LOG_KANAL_ID   = 1518714668871450684   # Hoşgeldin / ayrılma mesajları
MUZIK_KANAL_ID = 1431741416882700430   # Müzik çalınacak ses kanalı
YT_URL         = "https://www.youtube.com/watch?v=sghXhSseoJo"

YDL_OPTS = {
    "format": "bestaudio/best",
    "quiet": True,
    "no_warnings": True,
    "extract_flat": False,
}

FFMPEG_OPTS = {
    "before_options": (
        "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
    ),
    "options": "-vn",
}


# ── yt-dlp yardımcısı ────────────────────────────────────────────────────────

def ses_url_al(url: str) -> str:
    """YouTube URL'sinden doğrudan ses stream URL'si çeker (senkron)."""
    with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
        info = ydl.extract_info(url, download=False)
        return info["url"]


# ── Ticket UI ────────────────────────────────────────────────────────────────

class TicketOlusturView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="📩 Destek Talebi Oluştur",
        style=discord.ButtonStyle.primary,
        custom_id="ticket:olustur",
    )
    async def olustur(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        user  = interaction.user
        kanal_adi = f"ticket-{user.name.lower().replace(' ', '-')}"

        mevcut = discord.utils.get(guild.text_channels, name=kanal_adi)
        if mevcut:
            await interaction.response.send_message(
                f"⚠️ Zaten açık bir destek talebin var: {mevcut.mention}",
                ephemeral=True,
            )
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True
            ),
        }
        kategori = discord.utils.get(guild.categories, name="Destek Talepleri")
        kanal = await guild.create_text_channel(
            name=kanal_adi,
            overwrites=overwrites,
            category=kategori,
            reason=f"{user} tarafından açılan destek talebi",
        )
        embed = discord.Embed(
            title="🎫 Destek Talebi Açıldı",
            description=(
                f"Merhaba {user.mention}! 👋\n\n"
                "Sorununuzu buraya yazabilirsiniz.\n"
                "İşiniz bittiğinde aşağıdaki butona basarak kanalı kapatabilirsiniz."
            ),
            color=discord.Color.green(),
        )
        embed.set_footer(text=f"Kullanıcı: {user}  •  ID: {user.id}")
        await kanal.send(content=user.mention, embed=embed, view=TicketKapatView())
        await interaction.response.send_message(
            f"✅ Destek talebin oluşturuldu: {kanal.mention}", ephemeral=True
        )


class TicketKapatView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="🔒 Talebi Kapat",
        style=discord.ButtonStyle.danger,
        custom_id="ticket:kapat",
    )
    async def kapat(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔒 Kanal Kapatılıyor",
            description=(
                f"{interaction.user.mention} bu talebi kapattı.\n"
                "Kanal **5 saniye** içinde silinecek."
            ),
            color=discord.Color.red(),
        )
        await interaction.response.send_message(embed=embed)
        await asyncio.sleep(5)
        await interaction.channel.delete(reason=f"{interaction.user} talebi kapattı")


# ── Bot ───────────────────────────────────────────────────────────────────────

class Bot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        self.add_view(TicketOlusturView())
        self.add_view(TicketKapatView())
        await self.tree.sync()
        print("✅ Slash komutları Discord'a senkronize edildi.")


bot = Bot()


# ── Müzik döngüsü ─────────────────────────────────────────────────────────────

async def muzik_dongu(vc: discord.VoiceClient):
    """Şarkıyı sonsuz döngüde çalar; hata olursa 10 sn bekleyip tekrar dener."""
    loop = asyncio.get_event_loop()
    while vc.is_connected():
        try:
            print("🎵 Ses URL'si alınıyor...")
            audio_url = await loop.run_in_executor(None, ses_url_al, YT_URL)

            done = asyncio.Event()

            def after(err):
                if err:
                    print(f"⚠️ Çalma hatası: {err}")
                done.set()

            vc.play(discord.FFmpegPCMAudio(audio_url, **FFMPEG_OPTS), after=after)
            print("🎵 Şarkı çalıyor — bitince otomatik yeniden başlayacak.")
            await done.wait()   # şarkı bitene kadar bekle
            await asyncio.sleep(1)  # tekrar başlamadan önce kısa bekleme

        except Exception as e:
            print(f"⚠️ Müzik döngüsü hatası: {e} — 10 sn sonra tekrar denenecek.")
            await asyncio.sleep(10)


async def muzik_baslat():
    """Ses kanalına bağlanır ve müzik döngüsünü başlatır."""
    kanal = bot.get_channel(MUZIK_KANAL_ID)
    if not kanal or not isinstance(kanal, discord.VoiceChannel):
        print(f"⚠️ Müzik: {MUZIK_KANAL_ID} ID'li ses kanalı bulunamadı.")
        return

    vc = kanal.guild.voice_client

    # Zaten çalıyorsa dokunma
    if vc and vc.is_connected() and vc.is_playing():
        return

    # Eski bağlantı varsa temizle
    if vc:
        await vc.disconnect(force=True)
        await asyncio.sleep(1)

    try:
        vc = await kanal.connect(timeout=60, reconnect=True, self_deaf=True, cls=discord.VoiceClient)
        asyncio.create_task(muzik_dongu(vc))
        print(f"🎵 Müzik kanalına bağlanıldı → #{kanal.name}")
    except Exception as e:
        print(f"⚠️ Müzik: ses kanalına bağlanılamadı — {e}")


@tasks.loop(seconds=60)
async def muzik_kontrol():
    """Her 60 saniyede bağlantıyı kontrol eder; kopuksa yeniden başlatır."""
    kanal = bot.get_channel(MUZIK_KANAL_ID)
    if not kanal:
        return
    vc = kanal.guild.voice_client
    if not vc or not vc.is_connected():
        await muzik_baslat()


@muzik_kontrol.before_loop
async def muzik_kontrol_bekle():
    await bot.wait_until_ready()


# ── Olaylar ───────────────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    print(f"✅ {bot.user} olarak giriş yapıldı!")
    print(f"   ID        : {bot.user.id}")
    print(f"   Sunucular : {len(bot.guilds)}")
    print("─" * 40)
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="Ekşinin emirlerini dinliyor",
        )
    )
    await muzik_baslat()
    if not muzik_kontrol.is_running():
        muzik_kontrol.start()


@bot.event
async def on_member_join(member: discord.Member):
    # Otorol
    rol = member.guild.get_role(OTOROL_ID)
    if rol:
        await member.add_roles(rol, reason="Otorol sistemi")
        print(f"✅ Otorol: '{rol.name}' → {member}")
    else:
        print(f"⚠️ Otorol: {OTOROL_ID} ID'li rol bulunamadı.")

    # Hoşgeldin mesajı
    kanal = bot.get_channel(LOG_KANAL_ID)
    if kanal:
        embed = discord.Embed(
            title="👋 Yeni Üye!",
            description=(
                f"{member.mention} sunucumuza katıldı!\n"
                f"Artık **{member.guild.member_count}** kişiyiz."
            ),
            color=discord.Color.green(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Hesap oluşturma: {member.created_at.strftime('%d/%m/%Y')}")
        await kanal.send(embed=embed)


@bot.event
async def on_member_remove(member: discord.Member):
    kanal = bot.get_channel(LOG_KANAL_ID)
    if kanal:
        embed = discord.Embed(
            title="👋 Üye Ayrıldı",
            description=f"**{member}** sunucudan ayrıldı.",
            color=discord.Color.red(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"ID: {member.id}")
        await kanal.send(embed=embed)


# ── Hata yönetimi ─────────────────────────────────────────────────────────────

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "🚫 Bu komutu kullanmak için yeterli yetkin yok."
    else:
        print(f"[HATA] {type(error).__name__}: {error}")
        msg = "💥 Beklenmeyen bir hata oluştu."

    if not interaction.response.is_done():
        await interaction.response.send_message(msg, ephemeral=True)
    else:
        await interaction.followup.send(msg, ephemeral=True)


# ── Slash Komutları ───────────────────────────────────────────────────────────

@bot.tree.command(
    name="temizle",
    description="Belirtilen sayıda mesajı siler (maks. 100). Yönetici gerekir.",
)
@app_commands.describe(miktar="Silinecek mesaj sayısı (1–100, varsayılan: 5)")
@app_commands.checks.has_permissions(manage_messages=True)
async def temizle(interaction: discord.Interaction, miktar: int = 5):
    miktar = max(1, min(miktar, 100))
    await interaction.response.defer(ephemeral=True)
    silinen = await interaction.channel.purge(limit=miktar)
    await interaction.followup.send(f"🗑️ {len(silinen)} mesaj silindi.", ephemeral=True)


@bot.tree.command(
    name="ticket-panel",
    description="Ticket oluşturma panelini bu kanala gönderir. (Sunucu Yöneticisi)",
)
@app_commands.checks.has_permissions(manage_guild=True)
async def ticket_panel(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎫 Destek Merkezi",
        description=(
            "Bir sorunuz veya talebiniz mi var?\n\n"
            "Aşağıdaki butona tıklayarak özel bir destek kanalı açılacaktır.\n"
            "Ekibimiz en kısa sürede size yardımcı olacaktır."
        ),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text="Her üye yalnızca bir aktif destek talebi açabilir.")
    await interaction.channel.send(embed=embed, view=TicketOlusturView())
    await interaction.response.send_message(
        "✅ Destek paneli bu kanala gönderildi.", ephemeral=True
    )


# ── Başlatma ──────────────────────────────────────────────────────────────────

bot.run(TOKEN)
