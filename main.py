import os
import discord
from discord.ext import commands
import dotenv
import logging
from twitchio.ext import commands as twitch_commands
import aiomysql


# --- Beta Config ---
beta = False
debug = False
twitch = True
# -------------------

crashed = False

if debug:
    logging.getLogger("discord").setLevel(logging.DEBUG)
    logging.getLogger("discord.http").setLevel(logging.DEBUG)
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
            if await bot.is_owner(message.author) and beta:
                prefixes.append("hdev!")
            return prefixes
        self.db_pool: aiomysql.Pool | None = None

        super().__init__(command_prefix=dynamic_prefix, intents=intents)
        self.twitch_bot = Twitchbot()
        os.makedirs("cogs", exist_ok=True)
        os.makedirs("data", exist_ok=True)

    async def setup_hook(self):
        self.tree.on_error = self.on_app_command_error
        self.db_pool = await aiomysql.create_pool(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", 3306)),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            db=os.getenv("MYSQL_DATABASE"),
            autocommit=True,
            minsize=1,
            maxsize=10,
            cursorclass=aiomysql.DictCursor
        )
        self.loop.create_task(self.twitch_bot.start(token=os.getenv("ACCESS_TOKEN")))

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

        if debug:
            synced = await self.tree.sync()
            print(f"[BETA] Erfolgreich {len(synced)} Slash-Befehle synchronisiert")



    async def on_ready(self):
        await self.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name="Macht die Hölle heiß! 😈🔥"))
        print(f"Bot eingeloggt als {self.user}")
        print("------------------------------")

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return
        logging.getLogger("discord").error("Fehler in Prefix-Command '%s':", ctx.command, exc_info=error)

    async def on_app_command_error(self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
        logging.getLogger("discord").error(
            "Fehler in Slash-Command '%s' (User: %s, Guild: %s):",
            interaction.command and interaction.command.qualified_name,
            interaction.user,
            interaction.guild_id,
            exc_info=error.original if isinstance(error, discord.app_commands.CommandInvokeError) else error,
        )
        if not interaction.response.is_done():
            try:
                await interaction.response.send_message("❌ Ein interner Fehler ist aufgetreten.", ephemeral=True)
            except Exception:
                pass

    async def close(self):
        if self.db_pool:
            self.db_pool.close()
            await self.db_pool.wait_closed()
        await super().close()

class Twitchbot(twitch_commands.Bot):
    def __init__(self):
        super().__init__(client_id=os.getenv("TWITCH_CLIENT_ID"), client_secret=os.getenv("TWITCH_CLIENT_SECRET"), bot_id=os.getenv("TWITCH_USER_ID"), owner_id='944541512', prefix="h!", redirect_uri="http://localhost", scopes=['chat:read', 'chat:edit'])

    async def event_ready(self):
        print(f'[TWITCH]: Eingeloggt als {self.user.name} ({self.user.id})')

OAUTHTOKEN = os.getenv("ACCESS_TOKEN")

bot = HellCat()
bot.run(DCTOKEN)
