import os
import logging
import discord
from discord import app_commands

# ============================================================
# NEXORA STUDIOS - MAIN.PY
# Requiere: discord.py 2.x
# Variables de entorno en Render:
#   DISCORD_TOKEN   = token del bot
#   LOG_CHANNEL_ID = ID del canal de logs
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger = logging.getLogger("nexora")

TOKEN = os.getenv("DISCORD_TOKEN")
try:
    LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0"))
except ValueError:
    LOG_CHANNEL_ID = 0

intents = discord.Intents.default()
intents.members = True

bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)


# ============================================================
# SISTEMA DE LOGS
# ============================================================

async def send_log(
    guild: discord.Guild,
    title: str,
    description: str = "",
    color: discord.Color | None = None,
    fields: list[tuple[str, str]] | None = None
) -> bool:
    """Envía un registro y devuelve True solo si Discord confirma el envío."""

    if guild is None:
        logger.error("No se recibió un servidor para el registro.")
        return False

    if not LOG_CHANNEL_ID:
        logger.error("LOG_CHANNEL_ID no está configurado en Render.")
        return False

    try:
        channel = guild.get_channel(LOG_CHANNEL_ID)
        if channel is None:
            channel = await bot.fetch_channel(LOG_CHANNEL_ID)

        if not isinstance(channel, discord.TextChannel):
            logger.error("El ID configurado no corresponde a un canal de texto.")
            return False

        if channel.guild.id != guild.id:
            logger.error(
                "El canal de logs configurado no pertenece al servidor %s.",
                guild.id
            )
            return False

        me = guild.me or await guild.fetch_member(bot.user.id)
        permissions = channel.permissions_for(me)

        if not permissions.view_channel or not permissions.send_messages:
            logger.error("Faltan permisos para ver el canal o enviar mensajes.")
            return False

        embed = discord.Embed(
            title=f"📋 {title}",
            description=description or None,
            color=color or discord.Color.blurple(),
            timestamp=discord.utils.utcnow()
        )

        for name, value in (fields or []):
            embed.add_field(
                name=str(name)[:256],
                value=str(value)[:1024] or "—",
                inline=False
            )

        embed.set_footer(text="Nexora Studios | Sistema de registros")

        if permissions.embed_links:
            await channel.send(embed=embed)
        else:
            # Alternativa si el bot no tiene permiso para insertar enlaces.
            lines = [f"**{title}**"]
            if description:
                lines.append(description)
            for name, value in (fields or []):
                lines.append(f"**{name}**\n{value}")
            await channel.send("\n\n".join(lines)[:1900])

        logger.info("Registro enviado: %s | servidor=%s", title, guild.id)
        return True

    except discord.NotFound:
        logger.exception("No se encontró el canal de logs.")
    except discord.Forbidden:
        logger.exception("Discord ha denegado el envío del registro.")
    except discord.HTTPException:
        logger.exception("Discord devolvió un error HTTP al enviar el registro.")
    except Exception:
        logger.exception("Error inesperado enviando un registro.")

    return False


# ============================================================
# COMANDO /ASCENDER
# ============================================================

@tree.command(
    name="ascender",
    description="Asciende a un miembro del equipo de staff."
)
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_roles=True)
@app_commands.describe(
    miembro="Miembro que recibirá el nuevo rango",
    nuevo_rol="Rol que se le asignará",
    motivo="Motivo del ascenso"
)
async def ascender(
    interaction: discord.Interaction,
    miembro: discord.Member,
    nuevo_rol: discord.Role,
    motivo: str
):
    guild = interaction.guild
    me = guild.me or await guild.fetch_member(bot.user.id)

    if nuevo_rol.is_default() or nuevo_rol.managed:
        await interaction.response.send_message(
            "❌ Ese rol no se puede asignar manualmente.",
            ephemeral=True
        )
        return

    if nuevo_rol >= me.top_role:
        await interaction.response.send_message(
            "❌ Mi rol está por debajo del rango que intento asignar. "
            "Sube el rol de Nexora por encima de ese rango.",
            ephemeral=True
        )
        return

    if interaction.user.id != guild.owner_id and nuevo_rol >= interaction.user.top_role:
        await interaction.response.send_message(
            "❌ No puedes asignar un rol igual o superior al tuyo.",
            ephemeral=True
        )
        return

    if nuevo_rol in miembro.roles:
        await interaction.response.send_message(
            "❌ Ese miembro ya tiene ese rol.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    try:
        await miembro.add_roles(
            nuevo_rol,
            reason=f"Ascenso: {motivo} | Responsable: {interaction.user}"
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "❌ Discord ha denegado la asignación. Revisa Gestionar roles "
            "y la jerarquía del bot.",
            ephemeral=True
        )
        return
    except discord.HTTPException as error:
        logger.exception("Error de Discord al ascender.")
        await interaction.followup.send(
            f"❌ No se pudo completar el ascenso. Error de Discord: {error}",
            ephemeral=True
        )
        return

    log_sent = await send_log(
        guild,
        "ASCENSO DE STAFF",
        color=discord.Color.green(),
        fields=[
            ("👤 Miembro", f"{miembro.mention} (`{miembro.id}`)"),
            ("⬆️ Nuevo rango", nuevo_rol.mention),
            ("🛡️ Responsable", interaction.user.mention),
            ("📝 Motivo", motivo)
        ]
    )

    confirmation = f"✅ {miembro.mention} ha recibido el rango {nuevo_rol.mention}."
    if not log_sent:
        confirmation += (
            "\n⚠️ El ascenso se realizó, pero el registro no se pudo enviar. "
            "Revisa la configuración y los permisos del canal de logs."
        )

    await interaction.followup.send(confirmation, ephemeral=True)


# ============================================================
# COMANDO /DESCENDER
# ============================================================

@tree.command(
    name="descender",
    description="Retira un rango a un miembro del equipo de staff."
)
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_roles=True)
@app_commands.describe(
    miembro="Miembro al que se le retirará el rango",
    rol_a_quitar="Rol que se retirará",
    motivo="Motivo del descenso"
)
async def descender(
    interaction: discord.Interaction,
    miembro: discord.Member,
    rol_a_quitar: discord.Role,
    motivo: str
):
    guild = interaction.guild
    me = guild.me or await guild.fetch_member(bot.user.id)

    if rol_a_quitar.is_default() or rol_a_quitar.managed:
        await interaction.response.send_message(
            "❌ Ese rol no se puede retirar manualmente.",
            ephemeral=True
        )
        return

    if rol_a_quitar >= me.top_role:
        await interaction.response.send_message(
            "❌ Mi rol está por debajo del rango que intento retirar. "
            "Sube el rol de Nexora por encima de ese rango.",
            ephemeral=True
        )
        return

    if interaction.user.id != guild.owner_id and rol_a_quitar >= interaction.user.top_role:
        await interaction.response.send_message(
            "❌ No puedes retirar un rol igual o superior al tuyo.",
            ephemeral=True
        )
        return

    if rol_a_quitar not in miembro.roles:
        await interaction.response.send_message(
            "❌ Ese miembro no tiene ese rol.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    try:
        await miembro.remove_roles(
            rol_a_quitar,
            reason=f"Descenso: {motivo} | Responsable: {interaction.user}"
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "❌ Discord ha denegado la retirada. Revisa Gestionar roles "
            "y la jerarquía del bot.",
            ephemeral=True
        )
        return
    except discord.HTTPException as error:
        logger.exception("Error de Discord al descender.")
        await interaction.followup.send(
            f"❌ No se pudo completar el descenso. Error de Discord: {error}",
            ephemeral=True
        )
        return

    log_sent = await send_log(
        guild,
        "DESCENSO DE STAFF",
        color=discord.Color.orange(),
        fields=[
            ("👤 Miembro", f"{miembro.mention} (`{miembro.id}`)"),
            ("⬇️ Rango retirado", rol_a_quitar.mention),
            ("🛡️ Responsable", interaction.user.mention),
            ("📝 Motivo", motivo)
        ]
    )

    confirmation = (
        f"📉 Se ha retirado {rol_a_quitar.mention} a {miembro.mention}."
    )
    if not log_sent:
        confirmation += (
            "\n⚠️ El descenso se realizó, pero el registro no se pudo enviar. "
            "Revisa la configuración y los permisos del canal de logs."
        )

    await interaction.followup.send(confirmation, ephemeral=True)


# ============================================================
# COMANDO /TEST_LOGS
# ============================================================

@tree.command(
    name="test_logs",
    description="Comprueba si Nexora puede enviar registros."
)
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def test_logs(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)

    success = await send_log(
        interaction.guild,
        "PRUEBA DEL SISTEMA",
        color=discord.Color.green(),
        fields=[
            ("👤 Responsable", interaction.user.mention),
            ("✅ Estado", "Nexora ha podido enviar este registro."),
            ("📝 Motivo", "Prueba manual del sistema de logs.")
        ]
    )

    if success:
        await interaction.followup.send(
            "✅ Prueba completada: el registro se ha enviado al canal configurado.",
            ephemeral=True
        )
    else:
        await interaction.followup.send(
            "❌ No se pudo enviar el registro. Revisa los mensajes de Render "
            "y la variable LOG_CHANNEL_ID.",
            ephemeral=True
        )


# ============================================================
# ERRORES DE COMANDOS
# ============================================================

@tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError
):
    if isinstance(error, app_commands.MissingPermissions):
        message = "❌ No tienes permisos para utilizar este comando."
    elif isinstance(error, app_commands.BotMissingPermissions):
        message = "❌ A Nexora le faltan permisos para realizar esta acción."
    elif isinstance(error, app_commands.CommandOnCooldown):
        message = "⏳ Espera un momento antes de volver a intentarlo."
    else:
        logger.exception(
            "Error en comando slash",
            exc_info=(type(error), error, error.__traceback__)
        )
        message = "❌ Ha ocurrido un error. Revisa la consola de Render."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        logger.exception("No se pudo responder al error del comando.")


# ============================================================
# CONEXIÓN Y SINCRONIZACIÓN
# ============================================================

@bot.event
async def on_ready():
    logger.info("Conectado como %s (ID: %s)", bot.user, bot.user.id)

    try:
        synced = await tree.sync()
        logger.info("Comandos slash sincronizados: %s", len(synced))
    except discord.HTTPException:
        logger.exception("No se pudieron sincronizar los comandos slash.")

    if not LOG_CHANNEL_ID:
        logger.warning("LOG_CHANNEL_ID no está configurado.")
    else:
        logger.info("Canal de logs configurado: %s", LOG_CHANNEL_ID)


# ============================================================
# ARRANQUE
# ============================================================

if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError(
            "Falta la variable DISCORD_TOKEN en el entorno de Render."
        )

    bot.run(TOKEN)
