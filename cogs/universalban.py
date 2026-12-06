import discord
from discord.ext import commands
from setup_config_db import get_activated_bansync_guilds

class UniversalBan(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_ban(self, guild, user):
        async with self.bot.db_pool.acquire() as conn:
            target_guilds = await get_activated_bansync_guilds(conn)

        if guild.id not in target_guilds:
            return

        ban_embed = discord.Embed(
            title="🔨 Universal-Bann",
            description="Du wurdest aus dem Server-Netzwerk von House of Demons und anderen Servern ausgeschlossen.",
            color=discord.Color.red()
        )

        try:
            await user.send(embed=ban_embed)
        except discord.Forbidden:
            pass

        for guild_id in target_guilds:
            if guild_id == guild.id:
                continue

            target_guild = self.bot.get_guild(guild_id)
            if target_guild:
                try:
                    await target_guild.ban(user, reason="Universal-Bann")
                    print(f"User {user.name} auf {target_guild.name} gebannt.")
                except discord.NotFound:
                    print(f"User auf {target_guild.name} bereits gebannt oder nicht gefunden.")
                except discord.Forbidden:
                    print(f"Keine Rechte auf {target_guild.name} zu bannen.")
                except Exception as e:
                    print(f"Fehler auf {guild_id}: {e}")

async def setup(bot):
    await bot.add_cog(UniversalBan(bot))