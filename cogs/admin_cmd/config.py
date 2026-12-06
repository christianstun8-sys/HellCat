import aiomysql
import discord
from discord import Interaction
from discord.ext import commands
from cogs.Ticket import ticketpanel
from cogs.rulepanel import send_rule_panel
from cogs.suggestions import panel_suggestion
import twitchio

async def add_streamer(twitch_uid: str, guild_id: int, db: aiomysql.Pool, twitch_client: twitchio.Client):
    async with db.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("""SELECT 1 FROM twitch_streamers WHERE guild_id = %s AND twitch_id = %s""", (guild_id, twitch_uid))
            exists = await cursor.fetchone()

    if exists:
        return False
    else:
        async with db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""INSERT INTO twitch_streamers(guild_id, twitch_id) VALUES (%s, %s)""", (guild_id, twitch_uid))
        return True

async def remove_streamer(twitch_uid: str, guild_id: int, db: aiomysql.Pool):
    async with db.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("""SELECT 1 FROM twitch_streamers WHERE guild_id = %s AND twitch_id = %s""", (guild_id, twitch_uid))
            exists = await cursor.fetchone()

    if not exists:
        return False
    else:
        async with db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""DELETE FROM twitch_streamers WHERE guild_id = %s AND twitch_id = %s""", (guild_id, twitch_uid))
        return True

def can_manage_role(bot_member: discord.Member, target_role: discord.Role) -> bool:
    if not bot_member.guild_permissions.manage_roles:
        return False

    if bot_member.top_role <= target_role:
        return False

    if target_role.managed:
        return False

    return True

def can_manage_channel(bot_member: discord.Member, target_channel: discord.TextChannel):
    if not bot_member.guild_permissions.manage_channels:
        return False

    if not target_channel.permissions_for(bot_member).manage_messages:
        return False

    if not target_channel.permissions_for(bot_member).send_messages:
        return False

    return True

def can_manage_category(bot_member: discord.Member, target_category: discord.CategoryChannel):
    if not bot_member.guild_permissions.manage_channels:
        return False

    if not target_category.permissions_for(bot_member).manage_channels:
        return False

    if not target_category.permissions_for(bot_member).send_messages:
        return False

    if not target_category.permissions_for(bot_member).manage_messages:
        return False

    return True

ROLE_MAPPING = {
    "moderator_id": "Moderator-Rolle",
    "developer_id": "Developer-Rolle",
    "supporter_id": "Supporter-Rolle",
    "administrator_id": "Admin-Rolle",
    "staff_id": "Team-Rolle",
    "member_id": "Mitgliedsrolle",
    "lvl10_id": "Level 10-Rolle",
    "lvl25_id": "Level 25-Rolle",
    "lvl50_id": "Level 50-Rolle",
    "lvl100_id": "Level 100-Rolle"
}

CHANNEL_MAPPING = {
    "level_up_channel_id": "Level Up-Kanal",
    "vote_channel_id": "Abstimmungskanal",
    "counting_channel_id": "Counting-Game Kanal",
    "ban_forum_channel_id": "Ban-Forum",
    "rule_panel_channel_id": "Regelpanel Kanal",
    "role_panel_channel_id": "Rollenpanel Kanal",
    "suggestions_panel_channel_id": "Vorschlagspanel Kanal",
    "twitch_alerts_channel_id": "Twitch Alert Kanal",
    "ticket_log_channel_id": "Ticketlog Kanal",
    "ticket_panel_channel_id": "Ticketpanel Kanal"
}

CATEGORY_MAPPING = {
    "open_tickets_cat_id": "Kategorie offene Tickets",
    "closed_tickets_cat_id": "Kategorie geschlossene Tickets",
    "claimed_tickets_cat_id": "Kategorie geclaimte Tickets"
}

class TwitchStreamerAddButton(discord.ui.View):
    def __init__(self, twitch_id: str):
        super().__init__()
        self.twitch_id = twitch_id

    @discord.ui.button(label="Ja, hinzufügen!", style=discord.ButtonStyle.success, emoji="✅")
    async def add_streamer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        worked = await add_streamer(self.twitch_id, interaction.guild.id, interaction.client.db_pool, interaction.client.twitch_bot)
        if worked:
            await interaction.response.send_message(f"✅ Der Streamer-Account wurde erfolgreich zu den Alerts hinzugefügt. Denke daran, den Alert-Kanal mit `h!admin config channels` zu setzen, falls noch nicht geschehen.", ephemeral=True)
            await interaction.edit_original_response(view=None)
        else:
            await interaction.response.send_message("❌ Der Streamer-Account wurde bereits hinzugefügt.", ephemeral=True)
            await interaction.edit_original_response(view=None)

class TwitchIdModal(discord.ui.Modal):
    def __init__(self, client: twitchio.Client):
        self.client = client
        super().__init__(title="Streamer-ID eingeben")

        self.idinput = discord.ui.TextInput(
            label="Twitch UID",
            placeholder="z.B. 944541512",
            min_length=5
        )

        self.add_item(self.idinput)

    async def on_submit(self, interaction: Interaction):
        value = self.idinput.value
        try:
            streamer = await self.client.fetch_user(id=value)
        except Exception:
            return await interaction.response.send_message(f"❌ Der Nutzer mit der ID {value} wurde nicht gefunden. Bitte überprüfe deine Eingabe.")

        if not streamer:
            return await interaction.response.send_message(f"❌ Der Nutzer mit der ID {value} wurde nicht gefunden. Bitte überprüfe deine Eingabe.")

        pp_url = streamer.profile_image.url
        name = streamer.name
        stream = await streamer.fetch_stream()
        if not stream:
            streaming = False

        else:
            streaming = True

        embed=discord.Embed(
            title="✅ Streamer/in gefunden!",
            description=f"Ist das der Streamer-Account, den du hinzufügen willst?",
            color=discord.Color.green()
        )
        embed.set_image(url=pp_url)

        embed.add_field(name="👤 Name:", value=name, inline=False)
        embed.add_field(name="🔴 Live:", value="Ja" if streaming else "Nein", inline=False)

        return await interaction.response.send_message(embed=embed, view=TwitchStreamerAddButton(value), ephemeral=True)

class OpenModalButton(discord.ui.Button):
    def __init__(self):
        super().__init__(style=discord.ButtonStyle.green, label="↗️ Modal öffnen")

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TwitchIdModal(interaction.client.twitch_bot))

async def send_open_modal_add_twitch_streamer(ctx: commands.Context):
    view=discord.ui.View()
    view.add_item(OpenModalButton())
    await ctx.reply(content="Drücke unten auf den Button, um das Modal zu öffnen und eine Twitch-Streamer-ID einzugeben und zu den Twitch-Alerts hinzuzufügen.\nDu kannst die Twitch-UID über **__[diese Website](https://www.streamweasels.com/tools/convert-twitch-username-to-user-id/)__** bekommen.", view=view)

class RolePicker(discord.ui.RoleSelect):
    def __init__(self, db_column, display_name):
        self.db_column = db_column
        self.display_name = display_name
        super().__init__(placeholder=f"Wähle die Rolle für {display_name}...", min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        db = interaction.client.db_pool

        ignore_perms = [
            "sub_id",
            "booster_id"
        ]
        if self.db_column not in ignore_perms:
            if not can_manage_role(interaction.guild.me, role):
                return await interaction.response.send_message(
                    f"❌ Ich kann {role.mention} nicht verwalten. Prüfe meine Position in der Rollenliste!",
                    ephemeral=True
                )

        query = f"UPDATE roles SET {self.db_column} = %s WHERE guild_id = %s"
        async with db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(query, (role.id, interaction.guild.id))

        await interaction.response.send_message(
            f"✅ Die Rolle für **{self.display_name}** wurde auf {role.mention} gesetzt.",
            ephemeral=True
        )

class RoleTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=name, value=key)
            for key, name in ROLE_MAPPING.items()
        ]
        super().__init__(placeholder="Was möchtest du konfigurieren?", options=options)

    async def callback(self, interaction: discord.Interaction):
        column = self.values[0]
        display_name = next(name for key, name in ROLE_MAPPING.items() if key == column)

        view = discord.ui.View()
        view.add_item(RolePicker(column, display_name))

        await interaction.response.send_message(
            f"Wähle jetzt die Server-Rolle aus, die als **{display_name}** fungieren soll:",
            view=view,
            ephemeral=True
        )

async def send_role_config_ui(ctx: commands.Context):
    embed = discord.Embed(
        title="⚙️ Rollen-Konfiguration",
        description="Wähle im untenstehenden Menü die Rolle aus, die du für den Bot definieren möchtest.",
        color=discord.Color.blue()
    )
    view = discord.ui.View()
    view.add_item(RoleTypeSelect())
    await ctx.send(embed=embed, view=view)


class ChannelPicker(discord.ui.ChannelSelect):
    def __init__(self, db_column, display_name):
        self.db_column = db_column
        self.display_name = display_name
        super().__init__(placeholder=f"Wähle den Kanal für {display_name}...", min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):

        channel_id = int(self.values[0].id)
        channel = interaction.guild.get_channel(channel_id)

        req_forum_channels = [
            "ban_forum_channel_id"
        ]
        if self.db_column not in req_forum_channels:
            if not isinstance(channel, discord.TextChannel):
                return await interaction.response.send_message(
                    "❌ Bitte wähle einen Textkanal aus!",
                    ephemeral=True
                )

        db = interaction.client.db_pool

        if not can_manage_channel(interaction.guild.me, channel):
            return await interaction.response.send_message(
                f"❌ Ich kann {channel.mention} nicht verwalten oder keine Nachrichten in {channel.mention} senden. Überprüfe meine Rechte.",
                ephemeral=True
            )

        query = f"UPDATE channels SET {self.db_column} = %s WHERE guild_id = %s"
        async with db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(query, (channel.id, interaction.guild.id))

        await interaction.response.send_message(
            f"✅ Der Kanal für **{self.display_name}** wurde auf {channel.mention} gesetzt.",
            ephemeral=True
        )

        if self.db_column == "ticket_panel_channel_id":
            await ticketpanel(interaction.client, interaction.guild, channel)
        elif self.db_column == "rule_panel_channel_id":
            await send_rule_panel(interaction.client, interaction.guild, channel)
        elif self.db_column == "suggestions_panel_channel_id":
            await panel_suggestion(interaction.client, interaction.guild, channel.id)

class ChannelTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=name, value=key)
            for key, name in CHANNEL_MAPPING.items()
        ]
        super().__init__(placeholder="Was möchtest du konfigurieren?", options=options)

    async def callback(self, interaction: discord.Interaction):
        column = self.values[0]
        display_name = next(name for key, name in CHANNEL_MAPPING.items() if key == column)

        view = discord.ui.View()
        view.add_item(ChannelPicker(column, display_name))

        await interaction.response.send_message(
            f"Wähle jetzt den Kanal aus, der als **{display_name}** fungieren soll:",
            view=view,
            ephemeral=True
        )

async def send_channel_config_ui(ctx: commands.Context):
    embed = discord.Embed(
        title="⚙️ Kanal-Konfiguration",
        description="Wähle im untenstehenden Menü den Kanal aus, den du für den Bot definieren möchtest.",
        color=discord.Color.blue()
    )
    view = discord.ui.View()
    view.add_item(ChannelTypeSelect())
    await ctx.send(embed=embed, view=view)

class CategoryPicker(discord.ui.Modal):
    def __init__(self, display_name, db_column):
        super().__init__(title=f"Kategorie definieren")
        self.display_name = display_name
        self.db_column = db_column

        self.idfield = discord.ui.TextInput(label="ID der Kategorie", style=discord.TextStyle.short, placeholder="Hier die ID eintragen")
        self.add_item(self.idfield)

    async def on_submit(self, interaction: discord.Interaction):
        value = self.idfield.value.strip()
        if not value.isnumeric():
            return await interaction.response.send_message(
                f"❌ Deine Eingabe {value} ist keine ID. Bitte verwende ausschließlich Nummern.", ephemeral=True
            )
        id = int(value)

        cat = interaction.guild.get_channel(id)
        if cat is None:
            return await interaction.response.send_message(f"❌ Deine Eingabe {id} ist keine ID einer existierenden Kategorie.", ephemeral=True)
        if not isinstance(cat, discord.CategoryChannel):
            return await interaction.response.send_message(f"❌ Deine Eingabe {id} ist keine ID einer Kategorie. Bitte gib eine Kategorien-ID an.", ephemeral=True)

        if not can_manage_category(interaction.guild.me, cat):
            return await interaction.response.send_message(f"❌ Ich kann in der Kategorie keine Kanäle verwalten oder Nachrichten senden. Überprüfe meine Rechte.", ephemeral=True)

        db = interaction.client.db_pool
        query = f"UPDATE categories SET {self.db_column} = %s WHERE guild_id = %s"
        async with db.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(query, (cat.id, interaction.guild.id))

        await interaction.response.send_message(f"✅ Die Kategorie für {self.display_name} wurde auf die ID {id} gesetzt!", ephemeral=True)

class CategoryTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=name, value=key)
            for key, name in CATEGORY_MAPPING.items()
        ]
        super().__init__(placeholder="Was möchtest du konfigurieren?", options=options)

    async def callback(self, interaction: discord.Interaction):
        column = self.values[0]
        display_name = next(name for key, name in CATEGORY_MAPPING.items() if key == column)

        view = discord.ui.View()
        view.add_item(ChannelPicker(column, display_name))

        await interaction.response.send_modal(CategoryPicker(display_name, column))

async def send_category_config_ui(ctx: commands.Context):
    embed = discord.Embed(
        title="⚙️ Kategorie-Konfiguration",
        description="Wähle im untenstehenden Menü die Kategorie aus, die du für den Bot definieren möchtest.",
        color=discord.Color.blue()
    )
    view = discord.ui.View()
    view.add_item(CategoryTypeSelect())
    await ctx.send(embed=embed, view=view)