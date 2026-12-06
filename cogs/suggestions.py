import discord
from discord.ext import commands
from discord import ui
import aiomysql
import time
from setup_config_db import get_channel_config

vote_cooldowns = {}

async def update_vote(interaction: discord.Interaction, message_id: int, new_vote: int, pool: aiomysql.Pool):
    uid = interaction.user.id
    now = time.time()

    if uid in vote_cooldowns and now - vote_cooldowns[uid] < 10:
        remaining = int(10 - (now - vote_cooldowns[uid]))
        return await interaction.response.send_message(
            f"Bitte warte **{remaining} Sekunden**, bevor du erneut votest.",
            ephemeral=True
        )

    vote_cooldowns[uid] = now

    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            if new_vote == 0:
                await cursor.execute(
                    "DELETE FROM votes WHERE message_id = %s AND user_id = %s",
                    (message_id, uid)
                )
            else:
                await cursor.execute(
                    """
                    INSERT INTO votes (message_id, user_id, vote)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE vote = VALUES(vote)
                    """,
                    (message_id, uid, new_vote)
                )
            await db.commit()

            await cursor.execute(
                "SELECT vote FROM votes WHERE message_id = %s",
                (message_id,)
            )
            rows = await cursor.fetchall()

    upvotes = sum(1 for r in rows if r["vote"] == 1)
    downvotes = sum(1 for r in rows if r["vote"] == -1)

    embed = interaction.message.embeds[0]
    embed.set_field_at(
        0,
        name="",
        value=f"👍Upvotes: **{upvotes}**\n👎Downvotes: **{downvotes}**",
        inline=False
    )

    await interaction.message.edit(embed=embed)
    await interaction.response.send_message("Deine Stimme wurde gespeichert!", ephemeral=True)


class UpvoteButton(ui.Button):
    def __init__(self, pool: aiomysql.Pool):
        super().__init__(label="⬆️ Upvote", style=discord.ButtonStyle.success, custom_id="vote_up")
        self.pool = pool

    async def callback(self, interaction: discord.Interaction):
        await update_vote(interaction, interaction.message.id, 1, self.pool)


class RemoveVoteButton(ui.Button):
    def __init__(self, pool: aiomysql.Pool):
        super().__init__(label="🤷 Vote entfernen", style=discord.ButtonStyle.secondary, custom_id="vote_remove")
        self.pool = pool

    async def callback(self, interaction: discord.Interaction):
        await update_vote(interaction, interaction.message.id, 0, self.pool)


class DownvoteButton(ui.Button):
    def __init__(self, pool: aiomysql.Pool):
        super().__init__(label="⬇️ Downvote", style=discord.ButtonStyle.danger, custom_id="vote_down")
        self.pool = pool

    async def callback(self, interaction: discord.Interaction):
        await update_vote(interaction, interaction.message.id, -1, self.pool)


class AcceptButton(ui.Button):
    def __init__(self):
        super().__init__(label="✅ Annehmen", style=discord.ButtonStyle.success, custom_id="vote_accept")

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("Keine Berechtigung!", ephemeral=True)

        embed = interaction.message.embeds[0]
        embed.title = "Vorschlag angenommen"
        embed.color = discord.Color.green()

        await interaction.message.edit(embed=embed, view=None)
        await interaction.response.send_message("Der Vorschlag wurde angenommen.", ephemeral=True)


class RejectButton(ui.Button):
    def __init__(self):
        super().__init__(label="❌ Ablehnen", style=discord.ButtonStyle.danger, custom_id="vote_reject")

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("Keine Berechtigung!", ephemeral=True)

        embed = interaction.message.embeds[0]
        embed.title = "Vorschlag abgelehnt"
        embed.color = discord.Color.dark_red()

        await interaction.message.edit(embed=embed, view=None)
        await interaction.response.send_message("Der Vorschlag wurde abgelehnt.", ephemeral=True)


class VoteView(ui.View):
    def __init__(self, pool: aiomysql.Pool):
        super().__init__(timeout=None)
        self.add_item(UpvoteButton(pool))
        self.add_item(RemoveVoteButton(pool))
        self.add_item(DownvoteButton(pool))
        self.add_item(AcceptButton())
        self.add_item(RejectButton())


choice1 = discord.SelectOption(label="Ja", value="Du wirst beim Voting gezeigt.", emoji="👍", default=True)
choice2 = discord.SelectOption(label="Nein", value="Du wirst nicht beim Voting gezeigt.", emoji="👎")


class SuggestionForm(ui.Modal):
    def __init__(self, pool: aiomysql.Pool):
        super().__init__(title="Vorschlag zum Voting einreichen")
        self.pool = pool

        self.suggestion = ui.TextInput(
            placeholder="Bitte beschreibe deinen Vorschlag so detailliert wie möglich.",
            style=discord.TextStyle.long,
            required=True
        )

        self.anonym_new = ui.Select(
            placeholder="Wähle aus...",
            max_values=1,
            required=True,
            options=[choice1, choice2]
        )

        self.select_wrapper = ui.Label(text="Name anzeigen?", component=self.anonym_new)
        self.text_wrapper = ui.Label(text="Vorschlag beschreiben", component=self.suggestion)

        self.add_item(self.text_wrapper)
        self.add_item(self.select_wrapper)

    async def on_submit(self, interaction: discord.Interaction):
        suggestion = self.suggestion.value
        anonym = self.anonym_new.values[0]

        embed = discord.Embed(
            title="Neuer Vorschlag",
            description=f"*,,{suggestion}''*",
            color=discord.Color.orange()
        )

        if anonym == choice1.value:
            embed.set_author(
                name=interaction.user.name,
                icon_url=interaction.user.display_avatar.url,
                url=f"https://discord.com/users/{interaction.user.id}"
            )

        embed.add_field(
            name="",
            value="👍Upvotes: **0**\n👎Downvotes: **0**",
            inline=False
        )

        async with self.pool.acquire() as db:
            config = await get_channel_config(db, interaction.guild.id)

        voting_channel_id = config["vote_channel_id"]
        channel = interaction.guild.get_channel(voting_channel_id)

        msg = await channel.send(embed=embed)
        await msg.edit(view=VoteView(self.pool))

        await interaction.response.send_message(
            f"✅ Dein Vorschlag wurde erfolgreich eingereicht und ist nun zum Voting in {channel.mention} veröffentlicht.",
            ephemeral=True
        )


class ModalButton(ui.Button):
    def __init__(self):
        super().__init__(
            label="Vorschlag einreichen",
            style=discord.ButtonStyle.success,
            custom_id="modal_open",
            emoji="📫"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SuggestionForm(interaction.client.db_pool))


class SuggPanelLayout(ui.LayoutView):
    def __init__(self, voting_channel_id: int = None, icon_url: str = None):
        super().__init__(timeout=None)

        container = ui.Container()
        container.add_item(ui.TextDisplay("# 🤔 Vorschlag zum Voting einreichen"))
        container.add_item(ui.Separator())
        container.add_item(ui.Section(
            "Hey! 👋\n"
            "Du hast Verbesserungswünsche für den Server? Dann drücke unten auf den Button, "
            "um das Formular zu öffnen und deinen Vorschlag einzureichen!\n\n"
            f"Anschließend wird dein Vorschlag zu einem Voting in den Kanal <#{voting_channel_id}> gesendet.\n"
            "Dort können alle Mitglieder deinen Vorschlag ansehen und abstimmen.\n\n"
            "Sollte er der Community gefallen, sind die Chancen höher, dass er umgesetzt wird. Viel Glück! 🥳",
            accessory=ui.Thumbnail(media=icon_url)
        ))
        container.add_item(ui.Separator())
        container.add_item(ui.ActionRow(ModalButton()))

        self.add_item(container)


class Panel(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(SuggPanelLayout(123, self.bot.user.display_avatar.url))
        self.bot.add_view(VoteView(self.bot.db_pool))


async def panel_suggestion(bot, guild: discord.Guild, channel_id: int = None):
    async with bot.db_pool.acquire() as conn:
        config = await get_channel_config(conn, guild.id)

    voting_channel_id = config["suggestions_panel_channel_id"]
    channel = guild.get_channel(channel_id if channel_id else voting_channel_id)

    avatar_url = channel.guild.icon.url if channel.guild.icon else bot.user.display_avatar.url
    await channel.send(view=SuggPanelLayout(voting_channel_id, avatar_url))


async def setup(bot):
    await bot.add_cog(Panel(bot))