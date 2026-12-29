import discord
from discord.ext import commands
import aiomysql
import asyncio
import twitchio
from setup_config_db import get_channel_config, get_guilds_from_stream_alert
from cogs.TwitchStreamAlert import TwitchStreamAlertLayout
import aiohttp
import io
from datetime import datetime

POLL_INTERVAL = 60
FALLBACK_AVATAR = "https://img.magnific.com/vektoren-premium/kostenloses-twitch-vektor-logo-twitch-vektor-symbol-logotyp-social-media-symbole_901408-471.jpg"


async def get_streamers(db: aiomysql.Connection):
    async with db.cursor() as cursor:
        await cursor.execute("SELECT twitch_id FROM twitch_streamers")
        rows = await cursor.fetchall()
        return [str(row["twitch_id"]) for row in rows if row["twitch_id"] is not None]


class StreamAlertPoller(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db_pool
        self.tw_bot: twitchio.Client = bot.twitch_bot
        self.online: set[str] = set()
        self._initialized = False

    async def cog_load(self):
        self.bot.loop.create_task(self._poll_loop())

    async def _poll_loop(self):
        await self.tw_bot.wait_until_ready()
        while True:
            try:
                await self._poll_once()
            except Exception as e:
                print(f"[FEHLER] Stream-Polling: {e}")
            await asyncio.sleep(POLL_INTERVAL)

    async def _poll_once(self):
        async with self.db.acquire() as db:
            streamers = await get_streamers(db)

        if not streamers:
            self.online.clear()
            self._initialized = True
            return

        streams = []
        for i in range(0, len(streamers), 100):
            streams.extend(await self.tw_bot.fetch_streams(user_ids=streamers[i:i + 100]))

        live_ids = {str(stream.user.id) for stream in streams}

        if self._initialized:
            for stream in streams:
                if str(stream.user.id) not in self.online:
                    await self._send_alert(stream)
            for offline_id in self.online - live_ids:
                print(f"[INFO] Streamer {offline_id} ist offline gegangen.")
        else:
            print(f"[INFO] Stream-Polling gestartet: {len(live_ids)} Streamer gerade live.")

        self.online = live_ids
        self._initialized = True

    async def _send_alert(self, stream: twitchio.Stream):
        broadcaster_id = str(stream.user.id)

        async with self.db.acquire() as conn:
            guild_ids = await get_guilds_from_stream_alert(conn, broadcaster_id)
        if not guild_ids:
            return

        profile_image_url = None
        try:
            route = twitchio.Route("GET", "users", params={"id": broadcaster_id})
            data = await self.tw_bot._http.request_json(route)
            users_data = data.get("data", [])
            if users_data:
                profile_image_url = users_data[0].get("profile_image_url")
        except Exception as e:
            print(f"[FEHLER] Konnte Profilbild für {broadcaster_id} nicht laden: {e}")

        thumbnail_url = f"https://static-cdn.jtvnw.net/previews-ttv/live_user_{stream.user.name}-1280x720.jpg"
        broadcaster_name = stream.user.name
        game_name = stream.game_name

        async with aiohttp.ClientSession() as session:
            async with session.get(thumbnail_url) as resp:
                if resp.status != 200:
                    return
                thumbnail_data = await resp.read()

        for guild_id in guild_ids:
            async with self.db.acquire() as conn:
                config = await get_channel_config(conn, guild_id)
            if not config:
                continue
            channel_id = config["twitch_alerts_channel_id"]
            if not channel_id:
                continue
            channel = self.bot.get_channel(channel_id)
            if not channel:
                continue
            time = datetime.now().astimezone()
            formatted_time = time.strftime("%Y%m%d_%H%M%S")
            file = discord.File(io.BytesIO(thumbnail_data), filename=f"tn_{broadcaster_id}_{formatted_time}.png")
            await channel.send(
                view=TwitchStreamAlertLayout(
                    broadcaster_name,
                    profile_image_url if profile_image_url else FALLBACK_AVATAR,
                    game_name,
                    file,
                )
            )


async def setup(bot):
    await bot.add_cog(StreamAlertPoller(bot))
