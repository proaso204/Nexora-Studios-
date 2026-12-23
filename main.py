

import os
import re
import json
import sqlite3
import discord

from discord import app_commands
from discord.ext import commands
from datetime import datetime, timedelta, timezone

# ==================================================
# NEXORA STUDIOS - CONFIGURACION
# ==================================================

TOKEN = os.getenv("DISCORD_TOKEN")

DB_FILE = "nexora.db"

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

db = sqlite3.connect(DB_FILE)
db.row_factory = sqlite3.Row

# ==================================================
# BASE DE DATOS
# ==================================================

def init_db():
    db.executescript("""
    CREATE TABLE IF NOT EXISTS config (
        key TEXT PRIMARY KEY,
        value TEXT
    );

    CREATE TABLE IF NOT EXISTS blacklist (
        user_id TEXT PRIMARY KEY,
        reason TEXT,
        moderator TEXT,
        date TEXT
    );

    CREATE TABLE IF NOT EXISTS cases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        action TEXT,
        reason TEXT,
        moderator TEXT,
        date TEXT
    );

    CREATE TABLE IF NOT EXISTS staff_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        action TEXT,
        role TEXT,
        reason TEXT,
        moderator TEXT,
        date TEXT
    );

    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        channel_id TEXT UNIQUE,
        user_id TEXT,
        status TEXT,
        category_name TEXT,
        date TEXT
    );

    CREATE TABLE IF NOT EXISTS ratings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_id INTEGER,
        user_id TEXT,
        stars INTEGER,
        date TEXT
    );
    """)
    db.commit()


def set_config(key, value):
    db.execute(
        "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
        (key, str(value))
    )
    db.commit()


def get_config(key, default=None):
    result = db.execute(
        "SELECT value FROM config WHERE key = ?", (key,)
    ).fetchone()

    return result["value"] if result else default


def save_case(user_id, action, reason, moderator):
    db.execute("""
        INSERT INTO cases (user_id, action, reason, moderator, date)
        VALUES (?, ?, ?, ?, ?)
    """, (
        str(user_id),
        action,
        reason,
        str(moderator),
        datetime.now(timezone.utc).isoformat()
    ))
    db.commit()


def is_staff(member):
    if member.guild_permissions.administrator:
        return True

    if member.guild_permissions.manage_guild:
        return True

    role_id = get_config("staff_role")

    if role_id:
        role = member.guild.get_role(int(role_id))
        if role and role in member.roles:
            return True

    return False


async def staff_check(interaction):
    if not interaction.guild or not is_staff(interaction.user):
        await interaction.response.send_message(
            "No tienes permisos para utilizar este comando.",
            ephemeral=True
        )
        return False

    return True


# ==================================================
# LOGS
# ==================================================

async def send_log(guild, title, description, color=discord.Color.blurple()):
    channel_id = get_config("logs_channel")

    if not channel_id:
        return

    channel = guild.get_channel(int(channel_id))

    if not channel:
        return

    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.now(timezone.utc)
    )

    embed.set_footer(text="NEXORA STUDIOS")
    await channel.send(embed=embed)


# ==================================================
# BLACKLIST
# ==================================================

@bot.tree.command(
    name="anadir_blacklist",
    description="Añade un usuario a la blacklist"
)
@app_commands.describe(
    usuario_id="ID del usuario",
    motivo="Motivo de la blacklist"
)
async def anadir_blacklist(interaction: discord.Interaction,
                           usuario_id: str,
                           motivo: str):

    if not await staff_check(interaction):
        return

    if not usuario_id.isdigit():
        await interaction.response.send_message(
            "El ID debe contener solamente números.",
            ephemeral=True
        )
        return

    usuario_id = str(usuario_id)

    db.execute("""
        INSERT OR REPLACE INTO blacklist
        (user_id, reason, moderator, date)
        VALUES (?, ?, ?, ?)
    """, (
        usuario_id,
        motivo,
        str(interaction.user.id),
        datetime.now(timezone.utc).isoformat()
    ))

    db.commit()

    save_case(usuario_id, "Blacklist", motivo, interaction.user.id)

    try:
        user = await bot.fetch_user(int(usuario_id))
        nombre = user.name
    except discord.NotFound:
        nombre = "Usuario desconocido"

    embed = discord.Embed(
        title="🚫 Usuario añadido a Blacklist",
        color=discord.Color.red()
    )

    embed.add_field(name="Usuario", value=nombre, inline=True)
    embed.add_field(name="ID", value=usuario_id, inline=True)
    embed.add_field(name="Motivo", value=motivo, inline=False)
    embed.add_field(
        name="Responsable",
        value=interaction.user.mention,
        inline=False
    )

    await interaction.response.send_message(embed=embed)

    await send_log(
        interaction.guild,
        "🚫 Nueva Blacklist",
        f"Usuario: {usuario_id}\nMotivo: {motivo}\nStaff: {interaction.user.mention}",
        discord.Color.red()
    )


@bot.tree.command(
    name="quitar_blacklist",
    description="Elimina un usuario de la blacklist"
)
async def quitar_blacklist(interaction: discord.Interaction,
                           usuario_id: str):

    if not await staff_check(interaction):
        return

    result = db.execute(
        "DELETE FROM blacklist WHERE user_id = ?",
        (usuario_id,)
    )

    db.commit()

    if result.rowcount == 0:
        await interaction.response.send_message(
            "Ese usuario no está en la blacklist.",
            ephemeral=True
        )
        return

    save_case(usuario_id, "Blacklist eliminada", "Sin motivo", interaction.user.id)

    await interaction.response.send_message(
        f"✅ El usuario `{usuario_id}` ha sido eliminado de la blacklist."
    )

    await send_log(
        interaction.guild,
        "✅ Blacklist eliminada",
        f"ID: {usuario_id}\nStaff: {interaction.user.mention}"
    )


# ==================================================
# PERFIL
# ==================================================

@bot.tree.command(
    name="perfil",
    description="Consulta el historial de un usuario"
)
async def perfil(interaction: discord.Interaction, usuario_id: str):

    if not await staff_check(interaction):
        return

    if not usuario_id.isdigit():
        await interaction.response.send_message(
            "Introduce un ID válido.",
            ephemeral=True
        )
        return

    blacklist = db.execute(
        "SELECT * FROM blacklist WHERE user_id = ?",
        (usuario_id,)
    ).fetchone()

    cases = db.execute(
        "SELECT * FROM cases WHERE user_id = ? ORDER BY id DESC LIMIT 10",
        (usuario_id,)
    ).fetchall()

    embed = discord.Embed(
        title="👤 Perfil NEXORA",
        color=discord.Color.blurple()
    )

    embed.add_field(name="ID", value=usuario_id, inline=False)

    embed.add_field(
        name="Blacklist",
        value="🚫 Sí" if blacklist else "✅ No",
        inline=True
    )

    if blacklist:
        embed.add_field(
            name="Motivo Blacklist",
            value=blacklist["reason"],
            inline=False
        )

    historial = ""

    for case in cases:
        historial += (
            f"• **{case['action']}** — {case['reason']}\n"
        )

    embed.add_field(
        name="Últimas acciones",
        value=historial or "Sin historial.",
        inline=False
    )

    await interaction.response.send_message(embed=embed)


# ==================================================
# MODERACION
# ==================================================

@bot.tree.command(name="ban", description="Expulsa permanentemente a un usuario")
async def ban(interaction: discord.Interaction,
              usuario: discord.Member,
              motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    if usuario.top_role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
        await interaction.response.send_message(
            "No puedes sancionar a un miembro con tu mismo rango o superior.",
            ephemeral=True
        )
        return

    try:
        await usuario.ban(reason=motivo)
    except discord.Forbidden:
        await interaction.response.send_message(
            "No tengo permisos para banear a ese usuario.",
            ephemeral=True
        )
        return

    save_case(usuario.id, "Ban", motivo, interaction.user.id)

    await interaction.response.send_message(
        f"🔨 {usuario} ha sido baneado. Motivo: {motivo}"
    )

    await send_log(
        interaction.guild,
        "🔨 Ban",
        f"Usuario: {usuario.mention}\nMotivo: {motivo}\nStaff: {interaction.user.mention}",
        discord.Color.red()
    )


@bot.tree.command(name="unban", description="Desbanea a un usuario")
async def unban(interaction: discord.Interaction,
                usuario_id: str,
                motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    try:
        user = await bot.fetch_user(int(usuario_id))
        await interaction.guild.unban(user, reason=motivo)
    except (ValueError, discord.NotFound):
        await interaction.response.send_message(
            "No se encontró ese usuario baneado.",
            ephemeral=True
        )
        return
    except discord.Forbidden:
        await interaction.response.send_message(
            "No tengo permisos para desbanear.",
            ephemeral=True
        )
        return

    save_case(usuario_id, "Unban", motivo, interaction.user.id)

    await interaction.response.send_message(
        f"✅ {user} ha sido desbaneado."
    )

    await send_log(
        interaction.guild,
        "✅ Unban",
        f"Usuario: {user}\nMotivo: {motivo}\nStaff: {interaction.user.mention}"
    )


@bot.tree.command(name="kick", description="Expulsa a un usuario")
async def kick(interaction: discord.Interaction,
               usuario: discord.Member,
               motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    if usuario.top_role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
        await interaction.response.send_message(
            "No puedes expulsar a ese miembro por jerarquía.",
            ephemeral=True
        )
        return

    try:
        await usuario.kick(reason=motivo)
    except discord.Forbidden:
        await interaction.response.send_message(
            "No tengo permisos para expulsar a ese usuario.",
            ephemeral=True
        )
        return

    save_case(usuario.id, "Kick", motivo, interaction.user.id)

    await interaction.response.send_message(
        f"👢 {usuario} ha sido expulsado."
    )

    await send_log(
        interaction.guild,
        "👢 Kick",
        f"Usuario: {usuario}\nMotivo: {motivo}\nStaff: {interaction.user.mention}"
    )


@bot.tree.command(name="mute", description="Silencia temporalmente a un usuario")
@app_commands.describe(minutos="Duración en minutos, máximo 40320")
async def mute(interaction: discord.Interaction,
               usuario: discord.Member,
               minutos: app_commands.Range[int, 1, 40320],
               motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    if usuario.top_role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
        await interaction.response.send_message(
            "No puedes silenciar a ese miembro por jerarquía.",
            ephemeral=True
        )
        return

    try:
        await usuario.timeout(
            timedelta(minutes=minutos),
            reason=motivo
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "No tengo permisos para silenciar a ese usuario.",
            ephemeral=True
        )
        return

    save_case(usuario.id, "Mute", motivo, interaction.user.id)

    await interaction.response.send_message(
        f"🔇 {usuario.mention} ha sido silenciado durante {minutos} minutos."
    )

    await send_log(
        interaction.guild,
        "🔇 Mute",
        f"Usuario: {usuario.mention}\nDuración: {minutos} minutos\nMotivo: {motivo}"
    )


@bot.tree.command(name="unmute", description="Quita el silencio a un usuario")
async def unmute(interaction: discord.Interaction,
                 usuario: discord.Member,
                 motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    try:
        await usuario.timeout(None, reason=motivo)
    except discord.Forbidden:
        await interaction.response.send_message(
            "No tengo permisos para quitar el silencio.",
            ephemeral=True
        )
        return

    save_case(usuario.id, "Unmute", motivo, interaction.user.id)

    await interaction.response.send_message(
        f"🔊 Se ha quitado el silencio a {usuario.mention}."
    )

    await send_log(
        interaction.guild,
        "🔊 Unmute",
        f"Usuario: {usuario.mention}\nStaff: {interaction.user.mention}"
    )


# ==================================================
# ASCENSOS Y DESCENSOS
# ==================================================

@bot.tree.command(name="ascender", description="Asciende a un miembro")
async def ascender(interaction: discord.Interaction,
                   usuario: discord.Member,
                   rol: discord.Role,
                   motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    if rol >= interaction.guild.me.top_role:
        await interaction.response.send_message(
            "El rol está por encima del rol del bot.",
            ephemeral=True
        )
        return

    try:
        await usuario.add_roles(rol, reason=motivo)
    except discord.Forbidden:
        await interaction.response.send_message(
            "No puedo asignar ese rol.",
            ephemeral=True
        )
        return

    db.execute("""
        INSERT INTO staff_history
        (user_id, action, role, reason, moderator, date)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        str(usuario.id),
        "Ascenso",
        str(rol.id),
        motivo,
        str(interaction.user.id),
        datetime.now(timezone.utc).isoformat()
    ))
    db.commit()

    await interaction.response.send_message(
        f"⬆️ {usuario.mention} ha recibido el rol {rol.mention}."
    )

    await send_log(
        interaction.guild,
        "⬆️ Ascenso",
        f"Usuario: {usuario.mention}\nRol: {rol.mention}\nMotivo: {motivo}"
    )


@bot.tree.command(name="descender", description="Retira un rango a un miembro")
async def descender(interaction: discord.Interaction,
                    usuario: discord.Member,
                    rol: discord.Role,
                    motivo: str = "Sin motivo"):

    if not await staff_check(interaction):
        return

    if rol >= interaction.guild.me.top_role:
        await interaction.response.send_message(
            "El rol está por encima del rol del bot.",
            ephemeral=True
        )
        return

    try:
        await usuario.remove_roles(rol, reason=motivo)
    except discord.Forbidden:
        await interaction.response.send_message(
            "No puedo retirar ese rol.",
            ephemeral=True
        )
        return

    db.execute("""
        INSERT INTO staff_history
        (user_id, action, role, reason, moderator, date)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        str(usuario.id),
        "Descenso",
        str(rol.id),
        motivo,
        str(interaction.user.id),
        datetime.now(timezone.utc).isoformat()
    ))
    db.commit()

    await interaction.response.send_message(
        f"⬇️ Se ha retirado {rol.mention} a {usuario.mention}."
    )

    await send_log(
        interaction.guild,
        "⬇️ Descenso",
        f"Usuario: {usuario.mention}\nRol: {rol.mention}\nMotivo: {motivo}"
    )


@bot.tree.command(name="test_logs", description="Comprueba el sistema de logs")
async def test_logs(interaction: discord.Interaction):

    if not await staff_check(interaction):
        return

    await send_log(
        interaction.guild,
        "🧪 Prueba de logs",
        f"Prueba realizada por {interaction.user.mention}."
    )

    await interaction.response.send_message(
        "✅ Prueba enviada. Comprueba el canal de logs.",
        ephemeral=True
    )


# ==================================================
# SISTEMA DE TICKETS
# ==================================================

def ticket_embed(title=None, description=None):
    return discord.Embed(
        title=title or get_config("ticket_title", "🎫 Centro de soporte"),
        description=description or get_config(
            "ticket_description",
            "Selecciona un botón para abrir un ticket."
        ),
        color=discord.Color.blurple()
    )


class CloseTicketView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Cerrar ticket",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="nexora:close"
    )
    async def close_ticket(self, interaction, button):

        row = db.execute(
            "SELECT * FROM tickets WHERE channel_id = ? AND status = 'open'",
            (str(interaction.channel.id),)
        ).fetchone()

        if not row:
            await interaction.response.send_message(
                "Este ticket ya está cerrado.",
                ephemeral=True
            )
            return

        owner_id = int(row["user_id"])

        if interaction.user.id != owner_id and not is_staff(interaction.user):
            await interaction.response.send_message(
                "No tienes permiso para cerrar este ticket.",
                ephemeral=True
            )
            return

        db.execute(
            "UPDATE tickets SET status = 'closed' WHERE channel_id = ?",
            (str(interaction.channel.id),)
        )
        db.commit()

        await interaction.channel.set_permissions(
            interaction.guild.get_member(owner_id),
            view_channel=True,
            send_messages=False
        )

        await interaction.response.send_message(
            "🔒 Ticket cerrado. ¡Gracias por contactar con NEXORA!"
        )

        rating_view = RatingView(row["id"])

        await interaction.channel.send(
            "⭐ **Valora la atención recibida:**",
            view=rating_view
        )

        await send_log(
            interaction.guild,
            "🔒 Ticket cerrado",
            f"Canal: {interaction.channel.mention}\nUsuario: <@{owner_id}>\nCerrado por: {interaction.user.mention}"
        )


class RatingView(discord.ui.View):

    def __init__(self, ticket_id):
        super().__init__(timeout=None)
        self.ticket_id = ticket_id

        for stars in range(1, 6):
            button = discord.ui.Button(
                label=f"{stars} ⭐",
                style=discord.ButtonStyle.secondary,
                custom_id=f"nexora:rate:{ticket_id}:{stars}"
            )

            async def callback(interaction, value=stars):
                await self.rate(interaction, value)

            button.callback = callback
            self.add_item(button)

    async def rate(self, interaction, stars):

        ticket = db.execute(
            "SELECT * FROM tickets WHERE id = ?",
            (self.ticket_id,)
        ).fetchone()

        if not ticket or str(interaction.user.id) != ticket["user_id"]:
            await interaction.response.send_message(
                "Solo quien abrió el ticket puede valorarlo.",
                ephemeral=True
            )
            return

        existing = db.execute(
            "SELECT id FROM ratings WHERE ticket_id = ?",
            (self.ticket_id,)
        ).fetchone()

        if existing:
            await interaction.response.send_message(
                "Este ticket ya tiene una valoración.",
                ephemeral=True
            )
            return

        db.execute("""
            INSERT INTO ratings (ticket_id, user_id, stars, date)
            VALUES (?, ?, ?, ?)
        """, (
            self.ticket_id,
            str(interaction.user.id),
            stars,
            datetime.now(timezone.utc).isoformat()
        ))
        db.commit()

        await interaction.response.send_message(
            f"¡Gracias! Has valorado el servicio con {stars}/5 estrellas.",
            ephemeral=True
        )

        await send_log(
            interaction.guild,
            "⭐ Nueva valoración",
            f"Ticket: #{self.ticket_id}\nUsuario: {interaction.user.mention}\nValoración: {stars}/5"
        )


class TicketPanelView(discord.ui.View):

    def __init__(self, buttons=None):
        super().__init__(timeout=None)

        buttons = buttons or [
            {"label": "Abrir ticket", "emoji": "🎫", "key": "general"}
        ]

        for item in buttons:
            key = item["key"]

            button = discord.ui.Button(
                label=item["label"],
                emoji=item.get("emoji") or None,
                style=discord.ButtonStyle.primary,
                custom_id=f"nexora:open:{key}"
            )

            async def callback(interaction, selected=item):
                await create_ticket(interaction, selected)

            button.callback = callback
            self.add_item(button)


async def create_ticket(interaction, selected):

    guild = interaction.guild

    existing = db.execute(
        "SELECT channel_id FROM tickets WHERE user_id = ? AND status = 'open'",
        (str(interaction.user.id),)
    ).fetchone()

    if existing:
        channel = guild.get_channel(int(existing["channel_id"]))

        if channel:
            await interaction.response.send_message(
                f"Ya tienes un ticket abierto: {channel.mention}",
                ephemeral=True
            )
            return

    category_id = get_config("ticket_category")
    staff_id = get_config("staff_role")

    category = guild.get_channel(int(category_id)) if category_id else None
    staff_role = guild.get_role(int(staff_id)) if staff_id else None

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True
        )
    }

    if staff_role:
        overwrites[staff_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True
        )

    name = re.sub(
        r"[^a-z0-9-]",
        "-",
        interaction.user.name.lower()
    )[:40]

    channel = await guild.create_text_channel(
        name=f"ticket-{name}",
        category=category,
        overwrites=overwrites,
        topic=f"NEXORA_TICKET_OWNER:{interaction.user.id}"
    )

    db.execute("""
        INSERT INTO tickets
        (channel_id, user_id, status, category_name, date)
        VALUES (?, ?, 'open', ?, ?)
    """, (
        str(channel.id),
        str(interaction.user.id),
        selected["label"],
        datetime.now(timezone.utc).isoformat()
    ))
    db.commit()

    embed = discord.Embed(
        title=f"🎫 {selected['label']}",
        description=(
            f"Bienvenido {interaction.user.mention}.\n"
            "Explica tu consulta y un miembro del equipo te atenderá.\n\n"
            "Pulsa el botón para cerrar el ticket."
        ),
        color=discord.Color.blurple()
    )

    await channel.send(
        content=interaction.user.mention,
        embed=embed,
        view=CloseTicketView()
    )

    await interaction.response.send_message(
        f"✅ Tu ticket se ha creado: {channel.mention}",
        ephemeral=True
    )

    await send_log(
        guild,
        "🎫 Ticket abierto",
        f"Usuario: {interaction.user.mention}\nCanal: {channel.mention}\nTipo: {selected['label']}"
    )


# ==================================================
# CONFIGURACION DE TICKETS
# ==================================================

@bot.tree.command(
    name="ticket_config",
    description="Configura el sistema de tickets"
)
@app_commands.describe(
    canal_logs="Canal donde se enviarán los logs",
    categoria="Categoría donde se crearán los tickets",
    rol_staff="Rol que podrá ver los tickets"
)
async def ticket_config(
    interaction: discord.Interaction,
    canal_logs: discord.TextChannel = None,
    categoria: discord.CategoryChannel = None,
    rol_staff: discord.Role = None
):

    if not await staff_check(interaction):
        return

    changes = []

    if canal_logs:
        set_config("logs_channel", canal_logs.id)
        changes.append(f"Canal de logs: {canal_logs.mention}")

    if categoria:
        set_config("ticket_category", categoria.id)
        changes.append(f"Categoría: {categoria.name}")

    if rol_staff:
        set_config("staff_role", rol_staff.id)
        changes.append(f"Rol staff: {rol_staff.mention}")

    if not changes:
        await interaction.response.send_message(
            "Indica al menos una opción para configurar.",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        "⚙️ **Configuración actualizada**\n" + "\n".join(changes)
    )


@bot.tree.command(
    name="ticket_editar",
    description="Edita el título y descripción del panel"
)
async def ticket_editar(
    interaction: discord.Interaction,
    titulo: str,
    descripcion: str
):

    if not await staff_check(interaction):
        return

    set_config("ticket_title", titulo)
    set_config("ticket_description", descripcion)

    await interaction.response.send_message(
        "✅ Título y descripción actualizados."
    )


@bot.tree.command(
    name="ticket_boton",
    description="Añade o elimina botones opcionales"
)
@app_commands.choices(
    accion=[
        app_commands.Choice(name="Añadir", value="add"),
        app_commands.Choice(name="Eliminar", value="remove")
    ]
)
async def ticket_boton(
    interaction: discord.Interaction,
    accion: app_commands.Choice[str],
    nombre: str,
    emoji: str = "🎫"
):

    if not await staff_check(interaction):
        return

    buttons = json.loads(get_config("ticket_buttons", "[]"))

    if accion.value == "add":

        if len(buttons) >= 24:
            await interaction.response.send_message(
                "Has alcanzado el límite de botones opcionales.",
                ephemeral=True
            )
            return

        key = re.sub(
            r"[^a-z0-9]",
            "",
            nombre.lower()
        )[:20]

        if not key:
            await interaction.response.send_message(
                "El nombre del botón no es válido.",
                ephemeral=True
            )
            return

        if key == "general" or any(b["key"] == key for b in buttons):
            await interaction.response.send_message(
                "Ese botón ya existe o utiliza un nombre reservado.",
                ephemeral=True
            )
            return

        buttons.append({
            "key": key,
            "label": nombre[:80],
            "emoji": emoji[:20]
        })

    else:

        match = next(
            (b for b in buttons if b["key"] == nombre.lower()),
            None
        )

        if not match:
            await interaction.response.send_message(
                "No se encontró ese botón. Usa su identificador.",
                ephemeral=True
            )
            return

        buttons.remove(match)

    set_config("ticket_buttons", json.dumps(buttons))

    await interaction.response.send_message(
        "✅ Botones actualizados. Vuelve a publicar el panel para aplicar los cambios."
    )


@bot.tree.command(
    name="ticket_publicar",
    description="Publica el panel de tickets"
)
async def ticket_publicar(interaction: discord.Interaction):

    if not await staff_check(interaction):
        return

    buttons = [
        {"key": "general", "label": "Abrir ticket", "emoji": "🎫"}
    ]

    buttons.extend(
        json.loads(get_config("ticket_buttons", "[]"))
    )

    embed = ticket_embed()

    await interaction.channel.send(
        embed=embed,
        view=TicketPanelView(buttons)
    )

    await interaction.response.send_message(
        "✅ Panel de tickets publicado.",
        ephemeral=True
    )


# ==================================================
# ESTADISTICAS DE VALORACIONES
# ==================================================

@bot.tree.command(
    name="ticket_valoracion",
    description="Consulta las valoraciones de los tickets"
)
async def ticket_valoracion(interaction: discord.Interaction):

    if not await staff_check(interaction):
        return

    result = db.execute("""
        SELECT COUNT(*) AS total, AVG(stars) AS average
        FROM ratings
    """).fetchone()

    total = result["total"]
    average = result["average"]

    embed = discord.Embed(
        title="⭐ Valoraciones NEXORA",
        color=discord.Color.gold()
    )

    embed.add_field(
        name="Valoraciones recibidas",
        value=str(total)
    )

    embed.add_field(
        name="Media",
        value=f"{average:.2f}/5 ⭐" if average else "Sin valoraciones"
    )

    await interaction.response.send_message(embed=embed)


# ==================================================
# ARRANQUE
# ==================================================

@bot.event
async def on_ready():

    if not getattr(bot, "synced", False):
        try:
            synced = await bot.tree.sync()
            print(f"Comandos sincronizados: {len(synced)}")
            bot.synced = True
        except Exception as error:
            print(f"Error sincronizando comandos: {error}")

        bot.add_view(TicketPanelView([
            {"key": "general", "label": "Abrir ticket", "emoji": "🎫"}
        ]))
        bot.add_view(CloseTicketView())

        # Restaurar los botones opcionales del panel
        buttons = [
            {"key": "general", "label": "Abrir ticket", "emoji": "🎫"}
        ]
        buttons.extend(json.loads(get_config("ticket_buttons", "[]")))
        bot.add_view(TicketPanelView(buttons))

        # Restaurar las valoraciones pendientes
        rows = db.execute("""
            SELECT id FROM tickets WHERE status = 'closed'
        """).fetchall()

        for row in rows:
            ticket_id = row["id"]
            bot.add_view(RatingView(ticket_id))

    print(f"NEXORA STUDIOS conectado como {bot.user}")


if not TOKEN:
    raise RuntimeError("Falta configurar la variable DISCORD_TOKEN.")

init_db()
bot.run(TOKEN)
