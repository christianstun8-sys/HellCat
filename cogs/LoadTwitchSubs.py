import twitchio
from discord.ext import commands
import aiosqlite


async def load_sub(broadcaster_id: str, client: twitchio.Client):
    subs = await client.fetch_eventsub_subscriptions(token_for=client.user.id)

    online = False
    offline = False

    async for sub in subs.subscriptions:
        if sub.condition.get("broadcaster_user_id") == broadcaster_id:
            if sub.type == "stream.online":
                online = True
            elif sub.type == "stream.offline":
                offline = True

    if not online:
        await client.subscribe_websocket(
            twitchio.eventsub.StreamOnlineSubscription(broadcaster_user_id=broadcaster_id),
            token_for=client.user.id
        )

    if not offline:
        await client.subscribe_websocket(
            twitchio.eventsub.StreamOfflineSubscription(broadcaster_user_id=broadcaster_id),
            token_for=client.user.id
        )

async def get_streamers(db: aiosqlite.Connection):
    async with db.cursor() as cursor:
        await cursor.execute("SELECT twitch_id FROM twitch_streamers")
        rows = await cursor.fetchall()
        return [str(row[0]) for row in rows if row[0] is not None]

class LoadTwitchSubsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.tw_bot: twitchio.Client = bot.twitch_bot

    async def cog_load(self):
        self.bot.loop.create_task(self.initialize_subscriptions())

    async def initialize_subscriptions(self):
        await self.tw_bot.wait_until_ready()

        streamers = await get_streamers(self.bot.configdb)

        if not streamers:
            print("[DEBUG]: Keine Streamer in der Datenbank gefunden.")
            return

        for streamer_id in streamers:
            if not streamer_id.isdigit():
                print(f"[WARNUNG]: Ungültige Twitch-ID in DB übersprungen: '{streamer_id}'")
                continue

            try:
                await load_sub(streamer_id, self.tw_bot)
                print(f"[DEBUG]: Abonnement für ID {streamer_id} aktiv.")
            except Exception as e:
                print(f"[FEHLER]: Konnte ID {streamer_id} nicht abonnieren: {e}")

async def setup(bot: commands.Bot):
    await bot.add_cog(LoadTwitchSubsCog(bot))