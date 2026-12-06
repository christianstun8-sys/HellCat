import discord
from discord.ext import commands
from discord import ui, app_commands
from datetime import timedelta
import json
from setup_config_db import get_channel_config
import asyncio
import aiomysql

choice1 = discord.SelectOption(label="⏱️ Timeout", value="choice_to", default=True)
choice2 = discord.SelectOption(label="🔨 Bann", value="choice_ban")

async def save_case(msg_id, mod_id, reason, duration, images, pool: aiomysql.Pool):
    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            await cursor.execute(
                "INSERT INTO cases VALUES (%s, %s, %s, %s, %s)",
                (msg_id, mod_id, reason, duration, json.dumps(images))
            )
            await db.commit()

async def get_case(msg_id, pool: aiomysql.Pool):
    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            await cursor.execute("SELECT * FROM cases WHERE message_id = %s", (msg_id,))
            return await cursor.fetchone()

async def update_case_images(msg_id, images, pool: aiomysql.Pool):
    async with pool.acquire() as db:
        async with db.cursor() as cur:
            await cur.execute("UPDATE cases SET image_urls = %s WHERE message_id = %s", (json.dumps(images), msg_id))
            await db.commit()


class AddProofButton(ui.Button):
    def __init__(self, pool: aiomysql.Pool):
        super().__init__(
            label="Beweise hinzufügen",
            style=discord.ButtonStyle.blurple,
            custom_id="add_proof_static",
            emoji="↗️"
        )
        self.pool = pool

    async def callback(self, interaction: discord.Interaction):
        view: PunishmentLayout = self.view
        db_pool = self.pool or interaction.client.db_pool

        data = await get_case(interaction.message.id, db_pool)
        if data:
            view.moderator_id = data["moderator_id"]
            view.reason = data["reason"]
            view.duration = data["duration"]
            img_json = data["image_urls"]
            view.image_urls = json.loads(img_json)
        else:
            return await interaction.response.send_message("❌ Fehler: Fall nicht in DB gefunden.", ephemeral=True)

        await interaction.response.send_modal(UploadModal(view, interaction.message.id))

class UploadModal(ui.Modal, title="Beweis hochladen"):
    def __init__(self, parent_view, message_id):
        super().__init__()
        self.parent_view = parent_view
        self.message_id = message_id

        self.uploader = ui.FileUpload(
            custom_id="file_upload_input",
            min_values=1,
            max_values=5,
            required=True
        )
        self.add_item(ui.Label(text="Wähle die Bilder aus:", component=self.uploader))

    async def on_submit(self, interaction: discord.Interaction):
        attachments = self.uploader.values
        new_urls = [a.url for a in attachments if a.content_type and a.content_type.startswith("image/")]

        self.parent_view.image_urls.extend(new_urls)

        await update_case_images(self.message_id, self.parent_view.image_urls, interaction.client.db_pool)

        self.parent_view.build_layout()
        await interaction.response.edit_message(view=self.parent_view)


class PunishmentLayout(ui.LayoutView):
    def __init__(self, moderator_id=None, reason=None, duration=None, image_urls=None, db_pool: aiomysql.Pool = None):
        super().__init__(timeout=None)
        self.moderator_id = moderator_id
        self.reason = reason
        self.duration = duration
        self.db_pool = db_pool
        self.image_urls = image_urls if image_urls else []
        if all([moderator_id, reason, duration]):
            self.build_layout()

    def build_layout(self):
        self.clear_items()
        container = ui.Container()
        mod_mention = f"<@{self.moderator_id}>"

        container.add_item(ui.TextDisplay(
            f"## 👮 Moderator/in:\n{mod_mention}\n"
            f"## 🪧 Grund:\n{self.reason}\n"
            f"## ⏱️ Dauer:\n{self.duration}"
        ))

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay("## 👍 Beweise:"))

        if self.image_urls:
            gallery = ui.MediaGallery()
            for url in self.image_urls:
                gallery.add_item(media=url)
            container.add_item(gallery)
        else:
            container.add_item(ui.TextDisplay("*Noch keine Beweise angegeben*"))

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay("-# Zum Anhängen von Fotos den Button nutzen."))

        row = ui.ActionRow()
        row.add_item(AddProofButton(self.db_pool))
        container.add_item(row)

        self.add_item(container)

class TimeoutModal(ui.Modal, title='Mitglied sanktionieren'):
    def __init__(self, member: discord.Member, forum_channel_id: int, admin: bool):
        super().__init__()
        self.member = member
        self.forum_id = forum_channel_id

        self.reason = ui.TextInput(
            label='Grund für die Sanktion',
            style=discord.TextStyle.paragraph,
            placeholder='z.B. Beleidigung im Chat...',
            required=True
        )
        self.add_item(self.reason)

        self.duration = ui.TextInput(
            label='Dauer (in Minuten)',
            placeholder='60',
            default='60',
            min_length=1,
            max_length=5
        )
        self.add_item(self.duration)

        self.select_action = ui.Select(
            placeholder="Wähle eine Aktion aus",
            max_values=1,
            options=[choice1, choice2] if admin else [choice1]
        )
        self.select_wrapper = ui.Label(text="Sanktion-Typ", component=self.select_action)
        self.add_item(self.select_wrapper)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()

        ban = self.select_action.values[0] == "choice_ban"
        success = False
        duration_text = ""

        if not ban:
            try:
                minutes = int(self.duration.value)
                until = discord.utils.utcnow() + timedelta(minutes=minutes)
                timestamp = int(until.timestamp())
                duration_text = f"{minutes} Min. (<t:{timestamp}:f> <t:{timestamp}:R>)"

                await self.member.timeout(until, reason=self.reason.value)
                await interaction.followup.send(f"✅ Timeout für {self.member.mention} wurde gesetzt.", ephemeral=True)
                success = True
            except ValueError:
                return await interaction.followup.send(f"❌ Fehler: '{self.duration.value}' ist keine gültige Minutenzahl.", ephemeral=True)
            except Exception as e:
                return await interaction.followup.send(f"❌ Timeout fehlgeschlagen: {e}", ephemeral=True)
        else:
            try:
                duration_text = "Permanent"
                await self.member.ban(reason=self.reason.value)
                await interaction.followup.send(f"✅ {self.member.mention} wurde permanent gebannt.", ephemeral=True)
                success = True
            except Exception as e:
                return await interaction.followup.send(f"❌ Bann fehlgeschlagen: {e}", ephemeral=True)

        if success:
            forum_channel = interaction.guild.get_channel(self.forum_id)
            if forum_channel:
                try:
                    thread = await forum_channel.create_thread(
                        name=f"{'Bann' if ban else 'Timeout'}: {self.member.name} - {self.member.id}",
                        content="⌛ Erstelle Protokoll-Layout..."
                    )

                    starter_message = thread.message
                    layout = PunishmentLayout(
                        moderator_id=interaction.user.id,
                        reason=self.reason.value,
                        duration=duration_text,
                        db_pool=interaction.client.db_pool
                    )

                    await save_case(starter_message.id, interaction.user.id, self.reason.value, duration_text, [], interaction.client.db_pool)

                    await asyncio.sleep(1.0)
                    await starter_message.edit(content=None, view=layout)
                except Exception as e:
                    print(f"Kritischer Fehler im Forum-Logging: {e}")


class ModTools(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.ctx_menu = app_commands.ContextMenu(
            name='User sanktionieren',
            callback=self.show_timeout_modal,
        )
        self.bot.tree.add_command(self.ctx_menu)

    async def cog_load(self):
        async with self.bot.db_pool.acquire() as db:
            async with db.cursor() as cur:
                await cur.execute("SELECT message_id, moderator_id, reason, duration, image_urls FROM cases")
                rows = await cur.fetchall()

        for case in rows:
            msg_id = case["message_id"]
            mod_id = case["moderator_id"]
            reason = case["reason"]
            duration = case["duration"]
            img_json = case["image_urls"]
            view = PunishmentLayout(
                moderator_id=mod_id,
                reason=reason,
                duration=duration,
                image_urls=json.loads(img_json),
                db_pool=self.bot.db_pool
            )

            self.bot.add_view(view, message_id=msg_id)

    async def cog_unload(self):
        self.bot.tree.remove_command(self.ctx_menu.name, type=self.ctx_menu.type)

    async def show_timeout_modal(self, interaction: discord.Interaction, member: discord.Member):
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.response.send_message("⚠️ Dir fehlen die Rechte für Moderations-Aktionen!", ephemeral=True)

        if member.id == interaction.user.id or member.bot:
            return await interaction.response.send_message("🧐 Diese Aktion ist bei diesem User nicht möglich.", ephemeral=True)

        async with interaction.client.db_pool.acquire() as conn:
            config = await get_channel_config(conn, interaction.guild.id)

        forum_id = config["ban_forum_channel_id"]
        is_admin = interaction.user.guild_permissions.administrator
        await interaction.response.send_modal(TimeoutModal(member, forum_id, is_admin))

async def setup(bot):
    await bot.add_cog(ModTools(bot))