import os
import discord
from discord.ext import commands
import dotenv
import logging
import aiosqlite
from twitchio.ext import commands as twitch_commands

from setup_config_db import config_setup_db

# --- Beta Config ---
beta = False
debug = False
twitch = True
# -------------------

crashed = False

if debug:
    logging.getLogger("discord").setLevel(logging.DEBUG)
else:
    logging.getLogger("discord").setLevel(logging.WARNING)

dotenv.load_dotenv()
if beta:
    DCTOKEN = os.getenv("DISCORD_BETA_TOKEN")
elif not beta:
    DCTOKEN = os.getenv("DISCORD_TOKEN")
else:
    print("Beta Function not defined. Stopping...")
    crashed = True

intents = discord.Intents.all()

class HellCat(commands.Bot):
    def __init__(self):
        async def dynamic_prefix(bot, message):
            prefixes = ["h!"]
            if await bot.is_owner(message.author):
                prefixes.append("hdev!")
            return prefixes
        self.level_db = None
        self.suggestions_db = None
        self.ticketdb = None
        self.counting_db = None
        self.application_db = None
        self.banforum_db = None
        self.configdb = None

        super().__init__(command_prefix=dynamic_prefix, intents=intents)
        self.twitch_bot = Twitchbot()
        os.makedirs("cogs", exist_ok=True)
        os.makedirs("databases", exist_ok=True)
        os.makedirs("data", exist_ok=True)

    async def setup_hook(self):
        self.level_db = await aiosqlite.connect("databases/levels.db")
        self.suggestions_db = await aiosqlite.connect("databases/suggestions.db")
        self.ticketdb = await aiosqlite.connect("databases/tickets.db")
        self.counting_db = await aiosqlite.connect("databases/counting.db")
        self.application_db = await aiosqlite.connect("databases/applications.db")
        self.banforum_db = await aiosqlite.connect("databases/banforum.db")
        self.configdb = await aiosqlite.connect("databases/config.db")
        self.loop.create_task(self.twitch_bot.start(token=os.getenv("ACCESS_TOKEN")))

        await config_setup_db(self.configdb)

        done = True
        print("Starte Cogs-Ladevorgang...")
        for filename in os.listdir("cogs"):
            if filename.endswith(".py"):
                try:
                    await self.load_extension(f"cogs.{filename[:-3]}")
                except Exception as e:
                    print(f"❌ Fehler beim Laden von Cog '{filename[:-3]}': {e}")
                    done = False

        if done:
            print("✅ Alle Cogs geladen!")

        try:
            await self.load_extension('jishaku')
            jsk = self.get_command('jsk')
            if jsk:
                jsk.hidden = True
            print("✅ Jishaku erfolgreich geladen!")
        except Exception as e:
            print(f"Fehler beim Laden von Jishaku: {e}")

#        if beta:
#            synced = await self.tree.sync()
#            print(f"[BETA] Erfolgreich {len(synced)} Slash-Befehle synchronisiert")

    async def on_ready(self):
        await self.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name="Macht die Hölle heiß! 😈🔥"))
        print(f"Bot eingeloggt als {self.user}")
        print("------------------------------")

class Twitchbot(twitch_commands.Bot):
    def __init__(self):
        super().__init__(client_id=os.getenv("TWITCH_CLIENT_ID"), client_secret=os.getenv("TWITCH_CLIENT_SECRET"), bot_id=os.getenv("TWITCH_USER_ID"), owner_id='944541512', prefix="h!", redirect_uri="http://localhost", scopes=['chat:read', 'chat:edit'])

    async def event_ready(self):
        print(f'[TWITCH]: Eingeloggt als {self.user.name} ({self.user.id})')

OAUTHTOKEN = os.getenv("ACCESS_TOKEN")

bot = HellCat()
bot.run(DCTOKEN)
