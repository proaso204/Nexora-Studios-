

@bot.tree.command(
    name="anadir_blacklist",
    description="Añade un usuario a la blacklist de NEXORA"
)
@app_commands.describe(
    usuario_id="ID de Discord del usuario",
    motivo="Motivo de la blacklist",
    duracion="Ejemplo: 2 días, 1h, 7 días o Permanente",
    pruebas="Enlace a las pruebas (opcional)"
)
async def anadir_blacklist(
    interaction: discord.Interaction,
    usuario_id: str,
    motivo: str,
    duracion: str,
    pruebas: str = "No se han adjuntado pruebas"
):
    if not await check_staff(interaction):
        return

    try:
        uid = int(usuario_id)
        if uid <= 0:
            raise ValueError
    except ValueError:
        await interaction.response.send_message(
            "❌ Introduce un ID de Discord válido.",
            ephemeral=True
        )
        return

    try:
        usuario = await bot.fetch_user(uid)
    except discord.NotFound:
        await interaction.response.send_message(
            "❌ No se ha encontrado ningún usuario con ese ID.",
            ephemeral=True
        )
        return
    except discord.HTTPException:
        await interaction.response.send_message(
            "❌ No se ha podido consultar ese usuario. Inténtalo de nuevo.",
            ephemeral=True
        )
        return

    fecha = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")

    with sqlite3.connect(DB) as con:
        con.execute(
            "INSERT OR REPLACE INTO blacklist VALUES (?,?,?,?)",
            (usuario.id, motivo, interaction.user.id, fecha)
        )

    save_history(
        usuario.id,
        "Blacklist añadida",
        f"{motivo} | Duración: {duracion} | Pruebas: {pruebas}",
        interaction.user.id
    )

    embed = discord.Embed(
        title="⛔ NEXORA STUDIOS | BLACKLIST",
        description=(
            "Se ha registrado una sanción de **BLACKLIST**.\n\n"
            "La blacklist es una medida administrativa que restringe "
            "el acceso o participación del usuario en la comunidad.\n\n"
            "Si consideras que esta sanción es incorrecta, puedes "
            "presentar una apelación en nuestro servidor oficial "
            "de soporte mediante el botón inferior."
        ),
        color=discord.Color.from_rgb(170, 20, 35),
        timestamp=datetime.now(timezone.utc)
    )

    # FOTO DE PERFIL Y NOMBRE ARRIBA
    embed.set_author(
        name=f"{usuario.name} • {usuario.display_name}",
        icon_url=usuario.display_avatar.url
    )

    embed.set_thumbnail(url=usuario.display_avatar.url)

    embed.add_field(
        name="👤 Usuario sancionado",
        value=f"**{usuario}**\n`{usuario.id}`",
        inline=True
    )

    embed.add_field(
        name="⏳ Duración",
        value=f"**{duracion}**",
        inline=True
    )

    embed.add_field(
        name="📋 Motivo",
        value=motivo,
        inline=False
    )

    embed.add_field(
        name="📎 Pruebas",
        value=pruebas,
        inline=False
    )

    embed.add_field(
        name="🛡️ Responsable",
        value=interaction.user.mention,
        inline=True
    )

    embed.add_field(
        name="📅 Fecha",
        value=fecha,
        inline=True
    )

    embed.set_footer(
        text="NEXORA STUDIOS • Sistema de administración",
        icon_url=bot.user.display_avatar.url if bot.user else None
    )

    view = discord.ui.View(timeout=None)

    view.add_item(
        discord.ui.Button(
            label="APELAR SANCIÓN",
            emoji="📩",
            style=discord.ButtonStyle.link,
            url="https://discord.gg/bExNqBdv4u"
        )
    )

    await interaction.response.send_message(
        embed=embed,
        view=view
    )

    await send_log(
        interaction.guild,
        "⛔ NUEVA BLACKLIST",
        f"**Usuario:** {usuario} (`{usuario.id}`)\n"
        f"**Motivo:** {motivo}\n"
        f"**Duración:** {duracion}\n"
        f"**Pruebas:** {pruebas}\n"
        f"**Responsable:** {interaction.user.mention}",
        discord.Color.red()
    )
