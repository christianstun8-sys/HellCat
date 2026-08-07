import discord
from discord import ui
from discord.ext import commands
from twitchio.ext import commands as twitch_commands
from setup_config_db import get_channel_config, get_guilds_from_stream_alert
import asyncio
import twitchio


class TwitchStreamAlertLayout(ui.LayoutView):
    def __init__(self, event: twitchio.StreamOnline, thumbnail_url: str, avatar_url: str):
        super().__init__()

        container = ui.Container()
        title = ui.TextDisplay("🔴 Live-Announcement")
        container.add_item(title)
        container.add_item(ui.Separator())

        desc = ui.Section(f"### {event.broadcaster.name} ist nun live!\nSchaut vorbei!", accessory=ui.Thumbnail(media=avatar_url))
        container.add_item(desc)
        container.add_item(ui.Separator())

        thumbnail = ui.MediaGallery()
        thumbnail.add_item(media=thumbnail_url)
        container.add_item(thumbnail)
        container.add_item(ui.Separator())

        row = ui.ActionRow()
        row.add_item(ui.Button(label="Stream ansehen", style=discord.ButtonStyle.url, url=f"https://twitch.tv/{event.broadcaster.name}"))
        container.add_item(row)

        self.add_item(container)

class TwitchStreamAlert(commands.Cog, twitch_commands.Component):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.configdb
        self.twitch_bot: twitchio.Client = bot.twitch_bot

    async def cog_load(self):
        await self.twitch_bot.add_component(self)

    async def cog_unload(self):
        await self.twitch_bot.remove_component(self)

    @twitch_commands.Component.listener()
    async def event_stream_online(self, event: twitchio.StreamOnline):
        max_retries = 3
        retry_delay = 10
        stream = None

        for attempt in range(3):
            streams = await self.twitch_bot.fetch_streams(user_ids=[event.broadcaster.id])

            if streams:
                stream = streams[0]
                break

            if attempt < max_retries - 1:
                print(f"Versuch {attempt + 1} fehlgeschlagen. Erneuter Versuch in {retry_delay}s...")
                await asyncio.sleep(retry_delay)

        if not stream:
            print("Stream konnte auch nach mehreren Versuchen nicht gefunden werden.")
            return


        guilds = await get_guilds_from_stream_alert(self.db, event.broadcaster.id)
        if guilds is None: return

        for guild in guilds:
            config = await get_channel_config(self.db, guild.id)
            channel_id = config["twitch_alerts_channel_id"]
            channel = self.bot.get_channel(channel_id)
            http = event.broadcaster._http

            route = twitchio.Route(
                "GET",
                "users",
                params={"id": event.broadcaster.id}
            )

            data = await http.request_json(route)
            users_data = data.get("data", [])
            profile_image_url = None
            if users_data:
                user_info = users_data[0]
                profile_image_url = user_info.get("profile_image_url")

            thumbnail_url = stream.thumbnail.url

            if channel:
                await channel.send(view=TwitchStreamAlertLayout(event, thumbnail_url, profile_image_url if profile_image_url else "https://img.magnific.com/vektoren-premium/kostenloses-twitch-vektor-logo-twitch-vektor-symbol-logotyp-social-media-symbole_901408-471.jpg"))

async def setup(bot):
    await bot.add_cog(TwitchStreamAlert(bot))