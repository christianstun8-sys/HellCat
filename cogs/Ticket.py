import discord
import discord.app_commands
from discord.ext import commands
import aiomysql
import asyncio
import io
from setup_config_db import get_role_config, get_channel_config, get_category_config

async def get_ticket_data(db: aiomysql.Pool, channel_id: int):
    async with db.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT user_id, status, claimed_by FROM tickets WHERE channel_id = %s", (channel_id,))
            return await cursor.fetchone()

async def create_transcript(channel: discord.TextChannel):
    transcript_text = "-" * 30 + "\n\n"
    transcript_text += f"Transkript für Ticket: {channel.name}\n"
    transcript_text += f"ID: {channel.id}\n\n"

    async for message in channel.history(limit=None, oldest_first=True):
        timestamp = message.created_at.strftime('%Y-%m-%d %H:%M:%S')
        content = message.content

        if message.embeds:
            for embed in message.embeds:
                embed_info = f"[Embed: {embed.title if embed.title else ''} - {embed.description if embed.description else ''}]"
                content += f"\n{embed_info}"

        transcript_text += f"[{timestamp}] {message.author}: {content}\n"

    return io.BytesIO(transcript_text.encode('utf-8'))

async def log_to_channel(bot, guild, embed, file=None):
    async with bot.db_pool.acquire() as conn:
        config = await get_channel_config(conn, guild.id)
    if not config:
        return
    log_channel_id = config["ticket_log_channel_id"]
    if not log_channel_id:
        return
    log_channel = bot.get_channel(log_channel_id)
    if log_channel:
        await log_channel.send(embed=embed, file=file)

async def move_ticket_category(bot, channel: discord.TextChannel, status: str, claimed_by_id: int = None):
    async with bot.db_pool.acquire() as conn:
        config = await get_category_config(conn, channel.guild.id)
    if not config:
        return
    category_id = None
    if status == 'geschlossen':
        category_id = config["closed_tickets_cat_id"]
    elif status == 'offen':
        if claimed_by_id:
            category_id = config["claimed_tickets_cat_id"]
        else:
            category_id = config["open_tickets_cat_id"]

    if category_id:
        category = channel.guild.get_channel(category_id)
        if category and isinstance(category, discord.CategoryChannel):
            await channel.edit(category=category)

class TicketReasonSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=f"Allgemeiner Support", description="Allgemeines Anliegen", value="support", emoji="<:supporter:1491055169998291137>"),
            discord.SelectOption(label=f"Bug-Report", description="Fehler melden", value="bug", emoji="<:iconmodhqalert:1491055091715805355>"),
            discord.SelectOption(label=f"Team-Bewerbung", description="Bewerbung für das Team", value="teambewerbung", emoji="🗂️"),
            discord.SelectOption(label=f"User Melden", description="Jemanden melden", value="report",emoji="<:report:1491055052750717010>"),
            discord.SelectOption(label=f"Admin Tickets", description="Sonstiges", value="adminticket", emoji="<:support_helper:1491055023004848359>"),
        ]
        super().__init__(placeholder="Wähle den Grund für dein Ticket...", min_values=1, max_values=1, options=options, custom_id="reason_dropdown")

    async def callback(self, interaction: discord.Interaction):
        selected = self.values[0]

        await interaction.response.defer(ephemeral=True)

        try:
            await interaction.edit_original_response(view=TicketLayout())
        except Exception as e:
            print(e)

        try:
            view = TicketCreateView(interaction.client.db_pool)
            await view.create_ticket_callback(interaction, selected)
        except Exception as e:
            print(e)

class TicketReasonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketReasonSelect())

class ConfirmDeleteView(discord.ui.View):
    def __init__(self, db: aiomysql.Pool):
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="✅ Ja, löschen", style=discord.ButtonStyle.red, custom_id="confirm_delete_button")
    async def confirm_delete_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message("⚠️ Du hast nicht die Berechtigung, dieses Ticket zu löschen!", ephemeral=True)

        ticket_data = await get_ticket_data(self.db, interaction.channel_id)
        if not ticket_data:
            return await interaction.response.send_message("❌ Dieses Ticket existiert nicht mehr in der Datenbank.", ephemeral=True)
        if ticket_data["status"] != 'geschlossen':
            return await interaction.response.send_message("⚠️ Nur geschlossene Tickets können gelöscht werden.", ephemeral=True)

        await interaction.response.send_message("Ticket wird in 5 Sekunden gelöscht...", ephemeral=True)
        channel = interaction.channel
        transcript_file = await create_transcript(channel)
        file = discord.File(transcript_file, filename=f"transcript-{channel.name}.txt")

        log_embed = discord.Embed(
            title="Ticket Gelöscht",
            description=f"Ticket **{channel.name}** wurde von {interaction.user.mention} gelöscht.",
            color=discord.Color.dark_red()
        )

        await asyncio.sleep(5)
        async with self.db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("DELETE FROM tickets WHERE channel_id = %s", (channel.id,))

        await log_to_channel(interaction.client, interaction.guild, log_embed, file=file)
        await channel.delete()

    @discord.ui.button(label="❌ Abbrechen", style=discord.ButtonStyle.green, custom_id="cancel_delete_button")
    async def cancel_delete_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(title="✅ Löschvorgang abgebrochen", color=discord.Color.green())
        await interaction.response.edit_message(embed=embed, view=None)

class ClosedTicketView(discord.ui.View):
    def __init__(self, db: aiomysql.Pool):
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="🔓 Wieder öffnen", style=discord.ButtonStyle.green, custom_id="ticket_open_button")
    async def open_ticket_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message("⚠️ Du hast nicht die Berechtigung, dieses Ticket zu öffnen!", ephemeral=True)

        channel = interaction.channel
        ticket_data = await get_ticket_data(self.db, channel.id)

        if not ticket_data:
            return await interaction.response.send_message("❌ Fehler: Ticket nicht in der Datenbank gefunden.", ephemeral=True)
        if ticket_data["status"] != 'geschlossen':
            return await interaction.response.send_message("⚠️ Nur geschlossene Tickets können wieder geöffnet werden.", ephemeral=True)

        overwrites_to_update = {}
        for target, permissions in channel.overwrites.items():
            if isinstance(target, (discord.Member, discord.User, discord.Role)) and permissions.read_messages:
                overwrites_to_update[target] = discord.PermissionOverwrite(
                    send_messages=True,
                    read_messages=True,
                    read_message_history=True
                )

        for target, overwrite in overwrites_to_update.items():
            await channel.set_permissions(target, overwrite=overwrite)

        async with self.db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("UPDATE tickets SET status = %s WHERE channel_id = %s", ('offen', channel.id))

        await move_ticket_category(interaction.client, channel, 'offen')

        log_embed = discord.Embed(
            title="Ticket Wiedereröffnet",
            description=f"Ticket {channel.mention} wurde von {interaction.user.mention} wieder geöffnet.",
            color=discord.Color.green()
        )
        await log_to_channel(interaction.client, interaction.guild, log_embed)

        embed = discord.Embed(title="🔓 Ticket wieder geöffnet", description=f"{interaction.user.mention} hat das Ticket geöffnet!", color=discord.Color.dark_red())
        await interaction.response.send_message(embed=embed, view=OpenTicketView(self.db))

    @discord.ui.button(label="⛔ Löschen", style=discord.ButtonStyle.red, custom_id="delete_ticket_button")
    async def delete_ticket_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message("⚠️ Du hast nicht die Berechtigung, dieses Ticket zu löschen!", ephemeral=True)

        ticket_data = await get_ticket_data(self.db, interaction.channel.id)
        if not ticket_data:
            return await interaction.response.send_message("❌ Fehler: Ticket nicht in der Datenbank gefunden.", ephemeral=True)
        if ticket_data["status"] != 'geschlossen':
            return await interaction.response.send_message("⚠️ Nur geschlossene Tickets können gelöscht werden.", ephemeral=True)

        embed = discord.Embed(
            title="❗ Bist du sicher?",
            description="Diese Aktion kann **nicht** rückgängig gemacht werden. Der Channel wird permanent gelöscht.",
            color=discord.Color.dark_red()
        )
        await interaction.response.send_message(embed=embed, view=ConfirmDeleteView(self.db), ephemeral=True)

class OpenTicketView(discord.ui.View):
    def __init__(self, db: aiomysql.Pool):
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="🔒 Schließen", style=discord.ButtonStyle.red, custom_id="ticket_close_button")
    async def close_ticket_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.followup.send("⚠️ Du hast nicht die Berechtigung, dieses Ticket zu schließen.", ephemeral=True)

        channel = interaction.channel
        ticket_data = await get_ticket_data(self.db, channel.id)

        if not ticket_data:
            return await interaction.followup.send("❌ Fehler: Ticket nicht in der Datenbank gefunden.", ephemeral=True)
        if ticket_data["status"] != 'offen':
            return await interaction.followup.send("⚠️ Nur offene Tickets können geschlossen werden.", ephemeral=True)

        async with interaction.client.db_pool.acquire() as conn:
            config = await get_role_config(conn, interaction.guild_id)
        if not config:
            return await interaction.followup.send("❌ Fehler: Konfiguration für diesen Server nicht gefunden.", ephemeral=True)

        reason = None
        async with self.db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT reason FROM tickets WHERE channel_id = %s", (channel.id,))
                row = await cursor.fetchone()
                if row:
                    reason = row["reason"]

        role_mapping = {
            "support": [config["supporter_id"], config["moderator_id"]],
            "bug": [config["developer_id"], config["administrator_id"], config["moderator_id"]],
            "teambewerbung": [config["administrator_id"]],
            "report": [config["supporter_id"], config["moderator_id"]],
            "adminticket": [config["administrator_id"]]
        }

        allowed_roles = role_mapping.get(reason, [])

        overwrites_to_update = {}
        for target, permissions in channel.overwrites.items():
            is_allowed_role = isinstance(target, discord.Role) and target.id in allowed_roles
            bot_member = interaction.guild.get_member(interaction.client.user.id)
            is_bot = bot_member is not None and target.id == bot_member.id

            if not is_allowed_role and not is_bot and permissions.send_messages:
                overwrites_to_update[target] = discord.PermissionOverwrite(
                    send_messages=False,
                    read_messages=True,
                    read_message_history=True
                )
        user_id = ticket_data["user_id"]
        member = interaction.guild.get_member(user_id)
        if member and member not in overwrites_to_update:
            overwrites_to_update[member] = discord.PermissionOverwrite(
                send_messages=False,
                read_messages=True,
                read_message_history=True
            )

        for target, overwrite in overwrites_to_update.items():
            await channel.set_permissions(target, overwrite=overwrite)

        async with self.db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("UPDATE tickets SET status = %s, claimed_by = NULL WHERE channel_id = %s", ('geschlossen', channel.id))

        await move_ticket_category(interaction.client, channel, 'geschlossen')

        log_embed = discord.Embed(
            title="Ticket Geschlossen",
            description=f"Ticket {channel.mention} wurde von {interaction.user.mention} geschlossen.",
            color=discord.Color.orange()
        )
        await log_to_channel(interaction.client, interaction.guild, log_embed)

        embed = discord.Embed(
            title="🔒 Ticket geschlossen",
            description=f"{interaction.user.mention} hat das Ticket geschlossen.",
            color=discord.Color.dark_red()
        )
        await interaction.followup.send(embed=embed, view=ClosedTicketView(self.db))

class TicketClaimView(discord.ui.View):
    def __init__(self, db: aiomysql.Pool):
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="👍 Claim", style=discord.ButtonStyle.secondary, custom_id="ticket_claim_button")
    async def claim_ticket_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message("⚠️ Du hast nicht die Berechtigung, dieses Ticket zu claimen.", ephemeral=True)

        ticket_data = await get_ticket_data(self.db, interaction.channel.id)
        if not ticket_data:
            return await interaction.response.send_message("❌ Fehler: Ticket nicht in der Datenbank gefunden.", ephemeral=True)

        if ticket_data["status"] != 'offen':
            return await interaction.response.send_message("⚠️ Nur offene Tickets können geclaimt werden.", ephemeral=True)
        try:

            claimed_by_id = ticket_data["claimed_by"]
            new_claimed_by_id = None

            if claimed_by_id is None:
                new_claimed_by_id = interaction.user.id
                async with self.db.acquire() as conn:
                    async with conn.cursor() as cursor:
                        await cursor.execute("UPDATE tickets SET claimed_by = %s WHERE channel_id = %s", (new_claimed_by_id, interaction.channel.id))
                embed = discord.Embed(description=f"{interaction.user.mention} hat dieses Ticket geclaimt.", color=discord.Color.dark_red())
                await move_ticket_category(interaction.client, interaction.channel, 'offen', claimed_by_id=new_claimed_by_id)

                log_embed = discord.Embed(
                    title="Ticket Geclaimt",
                    description=f"Ticket {interaction.channel.mention} wurde von {interaction.user.mention} geclaimt.",
                    color=discord.Color.blue()
                )
                await log_to_channel(interaction.client, interaction.guild, log_embed)

            elif claimed_by_id == interaction.user.id:
                async with self.db.acquire() as conn:
                    async with conn.cursor() as cursor:
                        await cursor.execute("UPDATE tickets SET claimed_by = NULL WHERE channel_id = %s", (interaction.channel.id,))
                embed = discord.Embed(description=f"{interaction.user.mention} hat den Claim für dieses Ticket entfernt.", color=discord.Color.dark_red())
                await move_ticket_category(interaction.client, interaction.channel, 'offen', claimed_by_id=None)

                log_embed = discord.Embed(
                    title="Ticket Unclaimed",
                    description=f"{interaction.user.mention} hat den Claim für {interaction.channel.mention} aufgehoben.",
                    color=discord.Color.light_grey()
                )
                await log_to_channel(interaction.client, interaction.guild, log_embed)

            else:
                claimer = interaction.guild.get_member(claimed_by_id)
                return await interaction.response.send_message(f"Dieses Ticket ist bereits von {claimer.mention if claimer else 'einem Teammitglied'} geclaimt.", ephemeral=True)

            await interaction.response.send_message(embed=embed)
        except Exception as e:
            print(e)

class TicketCreateView(discord.ui.View):
    def __init__(self, db: aiomysql.Pool):
        super().__init__(timeout=None)
        self.db = db

    async def create_ticket_callback(self, interaction: discord.Interaction, reason: str):

        async with self.db.acquire() as conn:
            config = await get_role_config(conn, interaction.guild.id)
            cat_config = await get_category_config(conn, interaction.guild.id)
        if not config or not cat_config:
            return await interaction.followup.send("Fehler: Konfiguration für diesen Server nicht gefunden.", ephemeral=True)

        async with self.db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT channel_id FROM tickets WHERE user_id = %s AND status = %s", (interaction.user.id, 'offen'))
                existing_ticket = await cursor.fetchone()

        if existing_ticket:
            return await interaction.followup.send(f"Du hast bereits ein offenes Ticket: <#{existing_ticket['channel_id']}>", ephemeral=True)

        guild = interaction.guild
        category = guild.get_channel(cat_config["open_tickets_cat_id"])
        if not category:
            return await interaction.followup.send("Fehler: Die Kategorie für offene Tickets wurde nicht gefunden.", ephemeral=True)

        op = interaction.user
        role_mapping = {
            "support": [config["supporter_id"], config["moderator_id"]],
            "bug": [config["developer_id"], config["administrator_id"], config["moderator_id"]],
            "teambewerbung": [config["administrator_id"]],
            "report": [config["supporter_id"], config["moderator_id"]],
            "adminticket": [config["administrator_id"]]
        }

        allowed_roles = role_mapping.get(reason, [])

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            op: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.get_member(interaction.client.user.id) or guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }

        for role_id in allowed_roles:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    read_messages=True,
                    send_messages=True,
                    view_channel=True
                )

        safe_name = interaction.user.name.lower().replace(" ", "-")[:20]
        channel_name = f"{reason}-{safe_name}"
        new_channel = await guild.create_text_channel(name=channel_name, overwrites=overwrites, category=category)

        async with self.db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    "INSERT INTO tickets (channel_id, user_id, status, reason) VALUES (%s, %s, %s, %s)",
                    (new_channel.id, interaction.user.id, 'offen', reason)
                )

        reason_title_mapping = {
            "support": "<:supporter:1491055169998291137> Allgemeiner Support",
            "bug": "<:iconmodhqalert:1491055091715805355> Bug-Report",
            "teambewerbung": "🗂️ Team-Bewerbungen",
            "report": "<:report:1491055052750717010> Report-Support",
            "adminticket": "<:support_helper:1491055023004848359> Admin Ticket"
        }

        reason_description_mapping = {
            "support": "Willkommen im **Allgemeinen Support**! Bitte beschreibe uns dein Anliegen oder deine Frage so genau wie möglich.\n\n"
                       "**Wichtige Hinweise:**\n"
                       "- ⚠️ **Trolling:** Jeglicher Missbrauch des Support-Systems oder Trolling kann im schlimmsten Fall zu einem direkten Bann führen!\n"
                       "- ⏳ **Geduld:** Bitte habe Verständnis dafür, dass die **Moderatoren** etwas Zeit für eine Antwort benötigen.\n"
                       "- 🚫 **Pings:** Wir bitten dich höflich, das Pingen von Teammitgliedern zu unterlassen.\n\n"
                       "Liebe Grüße,\n"
                       "Dein Florian1447-Team",

            "bug": "Willkommen im **Bug-Report Ticket**! Bitte beschreibe uns deinen Bug oder deine Fehlermeldung so genau wie möglich. Wir empfehlen dir, direkt Videos oder Bilder anzufügen.\n\n"
                   "**Wichtige Hinweise:**\n"
                   "- ⚠️ **Trolling:** Jeglicher Missbrauch des Support-Systems oder Trolling kann im schlimmsten Fall zu einem direkten Bann führen!\n"
                   "- ⏳ **Geduld:** Bitte habe Verständnis dafür, dass die **Moderatoren** etwas Zeit für eine Antwort benötigen.\n"
                   "- 🚫 **Pings:** Wir bitten dich höflich, das Pingen von Teammitgliedern zu unterlassen.\n\n"
                   "Liebe Grüße,\n"
                   "Dein Florian1447-Team",

            "teambewerbung": "Willkommen bei den **Team-Bewerbungen**! Bitte gib uns als ersten Schritt ein paar Eck-Informationen zu deiner Person:\n\n"
                             "- **Name & Alter:** Wer bist du und wie alt bist du?\n"
                             "- **Position:** Für welchen Bereich bewirbst du dich? (Discord Mod, Ingame Mod, Dev, etc.)\n"
                             "- **Erfahrung:** Welche Vorerfahrungen bringst du mit und wo hast du diese gesammelt?\n"
                             "- **Motivation:** Warum sollten wir genau dich nehmen? (Was zeichnet dich aus?)\n\n"
                             "**Wichtige Hinweise:**\n"
                             "- ⚠️ **Trolling:** Jeglicher Missbrauch des Support-Systems oder Trolling kann im schlimmsten Fall zu einem direkten Bann führen!\n"
                             "- ⏳ **Geduld:** Bitte habe Verständnis dafür, dass die **Teammitglieder** etwas Zeit für eine Antwort benötigen.\n"
                             "- 🚫 **Pings:** Wir bitten dich höflich, das Pingen von Teammitgliedern zu unterlassen.\n\n"
                             "Liebe Grüße,\n"
                             "Dein Florian1447-Team",

            "report": "Willkommen im **Report-Support**! Wenn du einen Spieler Ingame oder eine Person auf diesem Discord-Server melden möchtest, beschreibe uns das Problem bitte so genau wie möglich. Wir empfehlen dir, direkt Videos oder Bilder als Beweis anzufügen.\n\n"
                      "**Wichtige Hinweise:**\n"
                      "- ⚠️ **Trolling:** Jeglicher Missbrauch des Support-Systems oder Trolling kann im schlimmsten Fall zu einem direkten Bann führen!\n"
                      "- ⏳ **Geduld:** Bitte habe Verständnis dafür, dass die **Teammitglieder** etwas Zeit für eine Antwort benötigen.\n"
                      "- 🚫 **Pings:** Wir bitten dich höflich, das Pingen von Teammitgliedern zu unterlassen.\n\n"
                      "Liebe Grüße,\n"
                      "Dein Florian1447-Team",

            "adminticket": "Hallo! Hast du ein spezielles Anliegen, mit dem du dich an die Administration wenden willst? Dann bist du hier genau richtig! Bitte beschreibe uns deinen Grund für die Ticketeröffnung so genau wie möglich.\n\n"
                           "**Wichtige Hinweise:**\n"
                           "- ⚠️ **Trolling:** Jeglicher Missbrauch des Support-Systems oder Trolling kann zu einem direkten Bann führen!\n"
                           "- ⏳ **Geduld:** Bitte habe Verständnis dafür, dass die **Administration** etwas Zeit für eine Antwort benötigt.\n"
                           "- 🚫 **Pings:** Wir bitten dich höflich, das Pingen von Teammitgliedern oder der Administration zu unterlassen.\n\n"
                           "Liebe Grüße,\n"
                           "Dein Florian1447-Team"
        }

        title=reason_title_mapping[reason]
        desc=reason_description_mapping[reason]

        embed = discord.Embed(
            title=title,
            description=desc,
            color=discord.Color.dark_red()
        )

        log_embed = discord.Embed(
            title="Neues Ticket!",
            description=f"{interaction.user.mention} ({interaction.user.id}) hat ein neues Ticket erstellt: {new_channel.mention}",
            color=discord.Color.dark_red()
        )

        await new_channel.send(embed=embed, view=OpenTicketView(self.db), content=f"{interaction.user.mention}")
        await new_channel.send(view=TicketClaimView(self.db))
        await interaction.followup.send(f"Dein Ticket wurde erstellt: {new_channel.mention}", ephemeral=True)
        await log_to_channel(interaction.client, interaction.guild, log_embed)

class TicketCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = bot.db_pool

    async def cog_load(self):
        self.bot.add_view(TicketCreateView(self.db))
        self.bot.add_view(OpenTicketView(self.db))
        self.bot.add_view(ClosedTicketView(self.db))
        self.bot.add_view(ConfirmDeleteView(self.db))
        self.bot.add_view(TicketClaimView(self.db))
        self.bot.add_view(TicketLayout())

class AddMember(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = bot.db_pool

    @discord.app_commands.command(name="ticket-addmember", description="Fügt einen Benutzer zum aktuellen Ticket hinzu.")
    @discord.app_commands.checks.has_permissions(manage_messages=True)
    async def ticket_add_member(self, interaction: discord.Interaction, member: discord.Member):
        channel = interaction.channel
        ticket_data = await get_ticket_data(self.db, channel.id)
        if not ticket_data:
            return await interaction.response.send_message("❌ Dieser Befehl kann nur in einem registrierten Ticket-Kanal verwendet werden.", ephemeral=True)
        if ticket_data["status"] != 'offen':
            return await interaction.response.send_message("⚠️ Mitglieder können nur in offenen Tickets hinzugefügt werden.", ephemeral=True)

        overwrites = channel.overwrites_for(member)
        overwrites.read_messages = True
        overwrites.send_messages = True

        await channel.set_permissions(member, overwrite=overwrites)
        await interaction.response.send_message(f"{member.mention} wurde dem Ticket erfolgreich hinzugefügt.")

        log_embed = discord.Embed(
            title="Mitglied Hinzugefügt",
            description=f"{interaction.user.mention} hat {member.mention} zum Ticket {channel.mention} hinzugefügt.",
            color=discord.Color.blue()
        )
        await log_to_channel(self.bot, interaction.guild, log_embed)


class RemoveMember(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = bot.db_pool

    @discord.app_commands.command(name="ticket-removemember", description="Entfernt einen Nutzer aus dem aktuellen Ticket.")
    @discord.app_commands.checks.has_permissions(manage_messages=True)
    async def ticket_remove_member(self, interaction: discord.Interaction, member: discord.Member):
        channel = interaction.channel
        ticket_data = await get_ticket_data(self.db, channel.id)
        if not ticket_data:
            return await interaction.response.send_message("❌ Dieser Befehl kann nur in einem registrierten Ticket-Kanal verwendet werden.", ephemeral=True)
        if ticket_data["status"] != 'offen':
            return await interaction.response.send_message("⚠️ Mitglieder können nur in offenen Tickets entfernt werden.", ephemeral=True)

        overwrites = channel.overwrites_for(member)
        overwrites.read_messages = False
        overwrites.send_messages = False

        await channel.set_permissions(member, overwrite=overwrites)
        await interaction.response.send_message(f"{member.mention} wurde vom Ticket erfolgreich entfernt.")

        log_embed = discord.Embed(
            title="Mitglied Entfernt",
            description=f"{interaction.user.mention} hat {member.mention} aus dem Ticket {channel.mention} entfernt.",
            color=discord.Color.blue()
        )
        await log_to_channel(self.bot, interaction.guild, log_embed)

async def setup(bot):
    await bot.add_cog(TicketCog(bot))
    await bot.add_cog(AddMember(bot))
    await bot.add_cog(RemoveMember(bot))

class TicketLayout(discord.ui.LayoutView):
    def __init__(self):
        super().__init__(timeout=None)

        container = discord.ui.Container()

        container.add_item(discord.ui.Separator())

        title = discord.ui.TextDisplay("## <:zerotwochibi:1329390728299937845>  Ticket-Support")
        container.add_item(title)
        container.add_item(discord.ui.Separator())

        desc = discord.ui.TextDisplay("Bitte wähle ein Anliegen aus, um ein Ticket zu erstellen!\n\n"
                                    "✉️ **Allgemeiner Support:**\n"
                                    "Bitte öffne dieses Ticket, wenn du allgemeine Anliegen, Fragen oder Anfragen hast!\n\n"
                                    "❗ **Bug-Report:**\n"
                                    "Bitte öffne dieses Ticket, wenn du einen bestimmten Bug auf dem Discord Server oder woanders gefunden hast!\n"
                                    "Wir bitten darum, den Bug genaustens zu beschreiben und, wenn möglich, Anhänge (zB. Bilder, Videos) als Anhang anzuhängen.\n\n"
                                    "🗂️ **Team-Bewerbung:**\n"
                                    "Wenn das Team es ankündigt, kannst du hier eine Bewerbung für's Team senden. \nFalls derzeit keine Bewerbungszeit ist, bitten wir darum, keine Bewerbungen zu senden.\n\n"
                                    "⚠️ **User Report:**\n"
                                    "Wenn ihr einen User auf diesem Discord reporten wollt, öffnet bitte dieses Ticket. \n\n"
                                    "🛡️ **Admin Ticket:**\n"
                                    "Hier kannst du dich bei uns melden, wenn du ein Anliegen hast, das direkt das Admin-Team betrifft. Dazu gehören z.B. spezielle Anfragen, Probleme, Mod Abuse, Beschwerden oder andere wichtige Themen, die nicht in andere Ticket-Kategorien passen.\n\n\n"
                                    "Euer Florian1447-Team")
        container.add_item(desc)
        container.add_item(discord.ui.Separator())
        row = discord.ui.ActionRow()
        row.add_item(TicketReasonSelect())
        container.add_item(row)

        self.add_item(container)

async def ticketpanel(bot: commands.Bot, guild, channel: discord.TextChannel = None):
    if channel is None:
        async with bot.db_pool.acquire() as conn:
            channel_config = await get_channel_config(conn, guild.id)
        if not channel_config:
            return
        channel_id = channel_config["ticket_panel_channel_id"]
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if channel is None:
            return
    try:
        await channel.send(view=TicketLayout())
    except discord.Forbidden:
        pass