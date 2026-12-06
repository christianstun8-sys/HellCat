import discord
from discord.ext import commands
from discord import app_commands
import time
import aiomysql


class SystemCommands(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="ping", description="Zeigt die aktuelle Latenz des Bots an.")
    async def ping_command(self, interaction: discord.Interaction):
        discord_latency_ms = round(self.bot.latency * 1000)
        await interaction.response.defer(thinking=True, ephemeral=True)
        start_time = time.perf_counter()

        db_start_time = time.perf_counter()

        try:
            async with self.bot.db_pool.acquire() as conn:
                async with conn.cursor() as cursor:
                        await cursor.execute("SELECT 1")
                        db_end_time = time.perf_counter()
                        db_latency_str = f"`{round((db_end_time - db_start_time) * 1000)}ms`"

        except Exception as e:
            print(e)
            db_latency_str = "❌ Datenbankfehler"



        embed = discord.Embed(
            title="⏱️ Ping-Ergebnisse",
            description="Latenzzeiten des Bots zu verschiedenen Komponenten:",
            color=discord.Color.dark_red()
        )

        end_time = time.perf_counter()
        processing_latency_ms = round((end_time - start_time) * 1000)

        embed.add_field(
            name="🤖 Interne Verarbeitung",
            value=f"`{processing_latency_ms}ms`",
            inline=True
        )
        embed.add_field(
            name="🌐 Discord API (Heartbeat)",
            value=f"`{discord_latency_ms}ms`",
            inline=True
        )
        embed.add_field(
            name="💾 Datenbank",
            value=db_latency_str,
            inline=True
        )

        await interaction.followup.send(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(SystemCommands(bot))