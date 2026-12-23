
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands
from discord import app_commands

TOKEN = os.getenv("DISCORD_TOKEN")
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0"))
DB = "nexora.db"

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


# BASE DE DATOS
def init_db():
    with sqlite3.connect(DB) as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS blacklist (
            user_id INTEGER PRIMARY KEY,
            reason TEXT,
            moderator INTEGER,
            date TEXT
        )
        """)
        con.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            reason TEXT,
            moderator INTEGER,
            date TEXT
        )
        """)


def save_history(user_id, action, reason, moderator):
    with sqlite3.connect(DB) as con:
        con.execute(
            "INSERT INTO history VALUES (NULL,?,?,?,?,?)",
            (user_id, action, reason, moderator, datetime.now(timezone.utc).isoformat())
        )


def staff(interaction):
    if not isinstance(interaction.user, discord.Member):
        return False
    p = interaction.user.guild_permissions
    return p.administrator or p.manage_guild or p.ban_members or p.kick_members


async def check_staff(interaction):
    if not staff(interaction):
        await interaction.response.send_message(
            "❌ No tienes permisos para utilizar este comando.",
            ephemeral=True
        )
        return False
    return True


# LOGS
async def send_log(guild, title, description, color=discord.Color.blurple()):
    if not LOG_CHANNEL_ID:
        return

    channel = guild.get_channel(LOG_CHANNEL_ID)

    if channel is None:
        try:
            channel = await bot.fetch_channel(LOG_CHANNEL_ID)
        except discord.HTTPException:
            return

    if not isinstance(channel, discord.TextChannel):
        return

    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.now(timezone.utc)
    )
    embed.set_footer(text="NEXORA STUDIOS • Logs")

    try:
        await channel.send(embed=embed)
    except discord.HTTPException:
        pass


# INICIO
@bot.event
async def on_ready():
    init_db()
    try:
        synced = await bot.tree.sync()
        print(f"NEXORA conectado: {bot.user}")
        print(f"Comandos sincronizados: {len(synced)}")
    except Exception as e:
        print("Error sincronizando:", e)


# BLACKLIST
@bot.tree.command(name="anadir_blacklist", description="Añade un usuario a la blacklist")
async def anadir_blacklist(interaction: discord.Interaction, usuario: discord.Member, motivo: str):
    if not await check_staff(interaction):
        return

    with sqlite3.connect(DB) as con:
        con.execute(
            "INSERT OR REPLACE INTO blacklist VALUES (?,?,?,?)",
            (usuario.id, motivo, interaction.user.id, datetime.now(timezone.utc).isoformat())
        )

    save_history(usuario.id, "Blacklist añadida", motivo, interaction.user.id)

    embed = discord.Embed(title="🚫 BLACKLIST AÑADIDA", color=discord.Color.red())
    embed.add_field(name="Usuario", value=usuario.mention)
    embed.add_field(name="Motivo", value=motivo)
    embed.add_field(name="Responsable", value=interaction.user.mention)

    await interaction.response.send_message(embed=embed)
    await send_log(interaction.guild, "Blacklist añadida", f"Usuario: {usuario.mention}\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.red())


@bot.tree.command(name="quitar_blacklist", description="Quita un usuario de la blacklist")
async def quitar_blacklist(interaction: discord.Interaction, usuario: discord.Member, motivo: str = "No especificado"):
    if not await check_staff(interaction):
        return

    with sqlite3.connect(DB) as con:
        cur = con.execute("DELETE FROM blacklist WHERE user_id=?", (usuario.id,))

    if cur.rowcount == 0:
        await interaction.response.send_message("Ese usuario no está en la blacklist.", ephemeral=True)
        return

    save_history(usuario.id, "Blacklist retirada", motivo, interaction.user.id)

    await interaction.response.send_message(f"✅ {usuario.mention} ha sido retirado de la blacklist.")
    await send_log(interaction.guild, "Blacklist retirada", f"Usuario: {usuario.mention}\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.green())


# PERFIL
@bot.tree.command(name="perfil", description="Consulta el perfil de un miembro")
async def perfil(interaction: discord.Interaction, usuario: discord.Member):
    if not await check_staff(interaction):
        return

    with sqlite3.connect(DB) as con:
        rows = con.execute(
            "SELECT action, reason, date FROM history WHERE user_id=? ORDER BY id DESC LIMIT 10",
            (usuario.id,)
        ).fetchall()

    embed = discord.Embed(title=f"👤 PERFIL: {usuario}", color=discord.Color.dark_teal())
    embed.set_thumbnail(url=usuario.display_avatar.url)
    embed.add_field(name="ID", value=str(usuario.id))
    embed.add_field(name="Cuenta creada", value=discord.utils.format_dt(usuario.created_at, "D"))

    history = "\n".join(
        f"• **{r[0]}** — {r[1]} ({r[2][:10]})" for r in rows
    ) or "Sin historial registrado."

    embed.add_field(name="Historial", value=history[:1024], inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)


# ASCENDER Y DESCENDER
async def role_change(interaction, usuario, rol, motivo, add):
    if not await check_staff(interaction):
        return

    me = interaction.guild.me
    actor = interaction.user

    if rol >= me.top_role or usuario.top_role >= me.top_role:
        await interaction.response.send_message("❌ Jerarquía del bot insuficiente.", ephemeral=True)
        return

    if actor.id != interaction.guild.owner_id and rol >= actor.top_role:
        await interaction.response.send_message("❌ No puedes gestionar ese rol.", ephemeral=True)
        return

    if add:
        await usuario.add_roles(rol, reason=motivo)
        action = "Ascenso"
    else:
        await usuario.remove_roles(rol, reason=motivo)
        action = "Descenso"

    save_history(usuario.id, action, f"{rol.name}: {motivo}", actor.id)

    await interaction.response.send_message(f"✅ {action}: {usuario.mention} — {rol.mention}")
    await send_log(interaction.guild, action, f"Usuario: {usuario.mention}\nRol: {rol.mention}\nMotivo: {motivo}\nStaff: {actor.mention}")


@bot.tree.command(name="ascender", description="Asciende a un miembro")
async def ascender(interaction: discord.Interaction, usuario: discord.Member, rol: discord.Role, motivo: str):
    await role_change(interaction, usuario, rol, motivo, True)


@bot.tree.command(name="descender", description="Desciende a un miembro")
async def descender(interaction: discord.Interaction, usuario: discord.Member, rol: discord.Role, motivo: str):
    await role_change(interaction, usuario, rol, motivo, False)


# BAN
@bot.tree.command(name="ban", description="Banea a un miembro")
async def ban(interaction: discord.Interaction, usuario: discord.Member, motivo: str):
    if not await check_staff(interaction):
        return

    me = interaction.guild.me
    if usuario.top_role >= me.top_role:
        await interaction.response.send_message("❌ No puedo gestionar ese usuario por jerarquía.", ephemeral=True)
        return

    await usuario.ban(reason=motivo)
    save_history(usuario.id, "Ban", motivo, interaction.user.id)

    await interaction.response.send_message(f"🔨 {usuario} ha sido baneado.")
    await send_log(interaction.guild, "🔨 BAN", f"Usuario: {usuario}\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.red())


# UNBAN
@bot.tree.command(name="unban", description="Desbanea mediante ID")
async def unban(interaction: discord.Interaction, usuario_id: str, motivo: str):
    if not await check_staff(interaction):
        return

    try:
        user = await bot.fetch_user(int(usuario_id))
        await interaction.guild.unban(user, reason=motivo)
    except ValueError:
        await interaction.response.send_message("ID no válido.", ephemeral=True)
        return
    except discord.NotFound:
        await interaction.response.send_message("Usuario no encontrado en la lista de baneados.", ephemeral=True)
        return

    save_history(user.id, "Unban", motivo, interaction.user.id)
    await interaction.response.send_message(f"✅ {user} ha sido desbaneado.")
    await send_log(interaction.guild, "UNBAN", f"Usuario: {user}\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.green())


# KICK
@bot.tree.command(name="kick", description="Expulsa a un miembro")
async def kick(interaction: discord.Interaction, usuario: discord.Member, motivo: str):
    if not await check_staff(interaction):
        return

    if usuario.top_role >= interaction.guild.me.top_role:
        await interaction.response.send_message("❌ Jerarquía insuficiente.", ephemeral=True)
        return

    await usuario.kick(reason=motivo)
    save_history(usuario.id, "Kick", motivo, interaction.user.id)

    await interaction.response.send_message(f"👢 {usuario} ha sido expulsado.")
    await send_log(interaction.guild, "KICK", f"Usuario: {usuario}\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.orange())


# MUTE
@bot.tree.command(name="mute", description="Aplica timeout a un miembro")
async def mute(interaction: discord.Interaction, usuario: discord.Member, minutos: app_commands.Range[int, 1, 40320], motivo: str):
    if not await check_staff(interaction):
        return

    if usuario.top_role >= interaction.guild.me.top_role:
        await interaction.response.send_message("❌ Jerarquía insuficiente.", ephemeral=True)
        return

    await usuario.timeout(
        datetime.now(timezone.utc) + timedelta(minutes=minutos),
        reason=motivo
    )

    save_history(usuario.id, "Mute", f"{minutos} minutos: {motivo}", interaction.user.id)
    await interaction.response.send_message(f"🔇 {usuario.mention} silenciado durante {minutos} minutos.")
    await send_log(interaction.guild, "MUTE", f"Usuario: {usuario.mention}\nDuración: {minutos} minutos\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.orange())


# UNMUTE
@bot.tree.command(name="unmute", description="Retira el timeout")
async def unmute(interaction: discord.Interaction, usuario: discord.Member, motivo: str = "No especificado"):
    if not await check_staff(interaction):
        return

    await usuario.timeout(None, reason=motivo)
    save_history(usuario.id, "Unmute", motivo, interaction.user.id)

    await interaction.response.send_message(f"🔊 Timeout retirado a {usuario.mention}.")
    await send_log(interaction.guild, "UNMUTE", f"Usuario: {usuario.mention}\nMotivo: {motivo}\nStaff: {interaction.user.mention}", discord.Color.green())


# TEST LOGS
@bot.tree.command(name="test_logs", description="Prueba el sistema de logs")
async def test_logs(interaction: discord.Interaction):
    if not await check_staff(interaction):
        return

    await interaction.response.send_message("📋 Comprobando logs...", ephemeral=True)
    await send_log(interaction.guild, "TEST LOGS", f"Logs funcionando correctamente.\nResponsable: {interaction.user.mention}", discord.Color.green())


# ERRORES
@bot.tree.error
async def command_error(interaction, error):
    print("Error:", error)

    message = "Ha ocurrido un error al ejecutar el comando."

    if isinstance(error, app_commands.MissingPermissions):
        message = "No tienes los permisos necesarios."
    elif isinstance(error, app_commands.BotMissingPermissions):
        message = "Al bot le faltan permisos."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        pass


init_db()

if not TOKEN:
    raise RuntimeError("Configura DISCORD_TOKEN en las variables privadas del hosting.")

bot.run(TOKEN)

