from typing import Optional

import discord
from discord.ext import commands
from setup_config_db import get_channel_config
from simpleeval import simple_eval
import aiomysql
import re

async def get_counting_data(pool: aiomysql.Pool, server_id: int):
    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            await cursor.execute("SELECT current_count, last_member_id, server_id FROM counting WHERE server_id = %s", (server_id,))
            return await cursor.fetchone()


async def continue_count(pool: aiomysql.Pool, server_id: int, count: int, last_member_id: Optional[int]):
    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO counting (server_id, current_count, last_member_id)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                                     current_count = VALUES(current_count),
                                     last_member_id = VALUES(last_member_id)
                """,
                (server_id, count, last_member_id)
            )
        await db.commit()

async def get_stat_data(pool: aiomysql.Pool, server_id: int, member_id: int):
    async with pool.acquire() as db:
        async with db.cursor() as cur:
            await cur.execute("SELECT highest_count, fails, successes, saves FROM stats WHERE server_id = %s AND member_id = %s", (server_id, member_id))
            return await cur.fetchone()

async def save_stats(pool: aiomysql.Pool, user_id: int, server_id: int, success: bool, highest: int = None):
    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            await cursor.execute(
                "INSERT INTO stats (server_id, member_id, highest_count, fails, successes) VALUES (%s, %s, 0, 0, 0) "
                "ON DUPLICATE KEY UPDATE highest_count = highest_count",
                (server_id, user_id)
            )

            if success:
                await cursor.execute("UPDATE stats SET successes = successes + 1 WHERE server_id = %s AND member_id = %s", (server_id, user_id))
            else:
                await cursor.execute("UPDATE stats SET fails = fails + 1 WHERE server_id = %s AND member_id = %s", (server_id, user_id))

            if highest is not None:
                await cursor.execute("UPDATE stats SET highest_count = %s WHERE server_id = %s AND member_id = %s AND %s > highest_count", (highest, server_id, user_id, highest))

        await db.commit()

async def use_save(pool: aiomysql.Pool, user_id, server_id):
    async with pool.acquire() as db:
        async with db.cursor() as cursor:
            await cursor.execute(
                "SELECT saves FROM stats WHERE server_id = %s AND member_id = %s", (server_id, user_id)
            )
            result = await cursor.fetchone()
            if result is None or result["saves"] is None or result["saves"] < 1:
                return False
            await cursor.execute(
                "UPDATE stats SET saves = saves - 1 WHERE server_id = %s AND member_id = %s", (server_id, user_id)
            )
        await db.commit()
        return True

class CountingGame(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db_pool = bot.db_pool

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return

        async with self.db_pool.acquire() as conn:
            config = await get_channel_config(conn, message.guild.id)
        try:
            counting_channel_id = config["counting_channel_id"]
        except TypeError:
            counting_channel_id = None

        if message.channel.id == counting_channel_id:
            calculation = True

            pool = self.db_pool
            data = await get_counting_data(pool=pool, server_id=message.guild.id)
            current_count = data["current_count"] if data and data["current_count"] is not None else 0
            last_member_id = data["last_member_id"] if data else None

            content = message.content.strip()
            new_count = None

            if calculation == True:
                try:
                    if "`" in content:
                        match = re.search(r"`(.*?)`", content, re.DOTALL)
                        if match:
                            expression = match.group(1).strip()
                            result = simple_eval(expression)
                        else:
                            return
                    else:
                        result = simple_eval(content)
                    
                    if isinstance(result, (int, float)):
                        new_count = int(result)
                    else:
                        return
                except Exception:
                    return
            else:
                if content.isdigit():
                    new_count = int(content)
                else:
                    return

            reason = None
            if last_member_id == message.author.id:
                reason = "Du kannst nicht zweimal hintereinander zählen."
            elif new_count != current_count + 1:
                reason = "Falsche Zahl."

            if reason is not None:
                has_save = await use_save(pool, message.author.id, message.guild.id)
                
                if has_save:
                    embed = discord.Embed(
                        title=f"🛡️ **{message.author.name}** hat einen Save genutzt!",
                        description=f"{reason}\n Der Count wurde durch einen Save gerettet! Die nächste Zahl ist **{current_count + 1}**",
                        color=discord.Color.gold()
                    )
                    await message.reply(embed=embed, content=message.author.mention)
                    await continue_count(pool, message.guild.id, current_count, message.author.id)
                else:
                    embed = discord.Embed(
                        title=f"⛓️‍💥 **{message.author.name}** hat das Zählen bei {current_count} zerstört!",
                        description=f"{reason}\n Die nächste Zahl ist **1**",
                        color=discord.Color.dark_red()
                    )
                    await message.reply(embed=embed, content=message.author.mention)
                    await continue_count(pool, message.guild.id, 0, None)
                    await save_stats(pool, message.author.id, message.guild.id, False)
            else:
                await message.add_reaction("✅")
                db_count = current_count + 1
                await continue_count(pool, message.guild.id, db_count, message.author.id)
                await save_stats(pool, message.author.id, message.guild.id, True, db_count)

class StatCommand(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @discord.app_commands.command(name="counting-stats", description="Zeigt von einem User die Zähl-Statistiken an")
    @discord.app_commands.describe(member="Das Mitglied von dem die Statistiken angezeigt werden sollen.")
    async def countingstatscommand(self, interaction: discord.Interaction, member: discord.Member = None):
        pool = self.bot.db_pool

        if member is None:
            stat_data = await get_stat_data(pool=pool, server_id=interaction.guild.id, member_id=interaction.user.id)
            target_member = interaction.user
        else:
            stat_data = await get_stat_data(pool=pool, server_id=interaction.guild.id, member_id=member.id)
            target_member = member

        if stat_data is None:
            await interaction.response.send_message(f"❌ Der User {target_member.mention} hat noch nicht mitgezählt.", ephemeral=True)
            return

        highest = stat_data["highest_count"]
        fails = stat_data["fails"]
        successes = stat_data["successes"]

        total = successes + fails
        quote = (successes / total * 100) if total > 0 else 0.0
        final_quote = round(quote, 2)


        embed = discord.Embed(
            title=f"{target_member.display_name}'s Zähl-Statistiken",
            description=f"Hier kannst du die Statistiken des Users {target_member.mention} einsehen.",
            color=discord.Color.dark_red()
        )
        embed.set_thumbnail(url=target_member.display_avatar.url)
        embed.add_field(name="ℹ️ Erfolgsquote", value=f"{final_quote}%", inline=False)
        embed.add_field(name="✅ Erfolge", value=f"{successes} Nachrichten", inline=False)
        embed.add_field(name="❌ Fehler", value=f"{fails} Nachrichten", inline=False)
        embed.add_field(name="👑 Rekordzahl", value=f"{highest}", inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=False)

    @discord.app_commands.command(name="counting-saves", description="Zeigt deine verfügbaren Counting Saves an")
    async def savescommand(self, interaction: discord.Interaction):
        pool = self.bot.db_pool
        stat_data = await get_stat_data(pool=pool, server_id=interaction.guild.id, member_id=interaction.user.id)
        if stat_data is None:
            saves = 0
        else:
            saves = stat_data["saves"] if stat_data["saves"] is not None else 0
        saves_display = str(saves)
        
        embed = discord.Embed(
            title=f"🛡️ {interaction.user.display_name}'s Saves",
            description=f"Du hast **{saves_display}** Counting Saves verfügbar.",
            color=discord.Color.gold()
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.add_field(name="ℹ️ Info", value="Saves werden automatisch beim Zählen verbraucht.", inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(CountingGame(bot))
    await bot.add_cog(StatCommand(bot))