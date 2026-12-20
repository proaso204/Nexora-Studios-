        if success else
        "❌ No se pudo enviar el registro. Revisa LOG_CHANNEL_ID y los permisos."
    )
    await interaction.followup.send(message, ephemeral=True)


# ============================================================
# ERRORES Y ARRANQUE
# ============================================================

@tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        message = "❌ No tienes permisos para utilizar este comando."
    elif isinstance(error, app_commands.BotMissingPermissions):
        message = "❌ A Nexora le faltan permisos para realizar esta acción."
    else:
        logger.exception("Error en comando slash", exc_info=(type(error), error, error.__traceback__))
        message = "❌ Ha ocurrido un error. Revisa la consola de Render."
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        logger.exception("No se pudo responder al error del comando.")


@bot.event
async def on_ready():
    logger.info("Conectado como %s (ID: %s)", bot.user, bot.user.id)
    # Vistas persistentes: permiten que los paneles y botones sigan respondiendo tras reiniciar.
    bot.add_view(TicketPanelView())
    bot.add_view(TicketCloseView())
    try:
        synced = await tree.sync()
        logger.info("Comandos slash sincronizados: %s", len(synced))
    except discord.HTTPException:
        logger.exception("No se pudieron sincronizar los comandos slash.")
    if not LOG_CHANNEL_ID:
        logger.warning("LOG_CHANNEL_ID no está configurado.")


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Falta la variable DISCORD_TOKEN en el entorno de Render.")
    bot.run(TOKEN)

