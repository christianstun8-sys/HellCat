import discord
from discord.ext import commands, tasks
from datetime import datetime, timedelta
from setup_config_db import get_role_config, get_channel_config
import aiomysql

class LeaderboardView(discord.ui.View):
    def __init__(self, cog, total_users, interaction, embed_color):
        super().__init__(timeout=180)
        self.cog = cog
        self.total_users = total_users
        self.interaction = interaction
        self.embed_color = embed_color
        self.current_page = 0
        self.users_per_page = 10
        self.max_pages = (total_users + self.users_per_page - 1) // self.users_per_page

        if self.max_pages <= 1:
            self.children[0].disabled = True
            self.children[1].disabled = True
        else:
            self.children[0].disabled = True

    @discord.ui.button(label="← Zurück", style=discord.ButtonStyle.blurple)
    async def previous_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.interaction.user:
            return await interaction.response.send_message("Du kannst nicht mit dem Leaderboard eines anderen interagieren.", ephemeral=True)
        self.current_page -= 1
        await self.update_leaderboard(interaction)

    @discord.ui.button(label="Weiter →", style=discord.ButtonStyle.blurple)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.interaction.user:
            return await interaction.response.send_message("Du kannst nicht mit dem Leaderboard eines anderen interagieren.", ephemeral=True)
        self.current_page += 1
        await self.update_leaderboard(interaction)

    async def update_leaderboard(self, interaction: discord.Interaction):
        self.previous_button.disabled = self.current_page == 0
        self.next_button.disabled = self.current_page >= self.max_pages - 1
        offset = self.current_page * self.users_per_page
        new_embed = await self.cog._create_leaderboard_embed(interaction.guild, offset, self.users_per_page, self.total_users)
        await interaction.response.edit_message(embed=new_embed, view=self)

    async def on_timeout(self):
        try:
            message = await self.interaction.original_response()
            await message.edit(view=None)
        except:
            pass

class RankView(discord.ui.View):
    def __init__(self, cog, user: discord.Member):
        super().__init__(timeout=180)
        self.cog = cog
        self.user = user

    @discord.ui.button(label="Aktualisieren", style=discord.ButtonStyle.secondary, emoji="🔄")
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        xp, lvl, dm, dvm, streak, lsd = await self.cog._get_user_data_and_reset_daily_limits(interaction.guild_id, self.user.id)

        required_xp = self.cog.xp_needed_for_level(lvl)
        embed = self.cog._create_rank_embed(self.user, xp, required_xp, lvl, streak)

        await interaction.response.edit_message(embed=embed, view=self)

class Leveling(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db: aiomysql.Pool = bot.db_pool

        self.MESSAGE_XP = 1
        self.VOICE_XP_PER_MINUTE = 0.5
        self.MAX_MESSAGES_PER_DAY = 200
        self.MAX_VOICE_MINUTES_PER_DAY = 180
        self.STREAK_XP_BONUS_MULTIPLIER = 10

        self.voice_xp_task.start()

    def xp_needed_for_level(self, level):
        return 100 + (level * 50)

    def get_xp_multiplier(self):
        return 2 if datetime.now().weekday() >= 5 else 1

    async def _get_user_data_and_reset_daily_limits(self, guild_id, user_id):
        today = datetime.now().strftime('%Y-%m-%d')
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')

        async with self.db.acquire() as db:
            async with db.cursor() as cursor:
                await cursor.execute("""
                                     SELECT xp, level, daily_messages, daily_voice_minutes, last_update_date, current_streak, last_streak_date
                                     FROM levels WHERE guild_id = %s AND user_id = %s
                                     """, (guild_id, user_id))
                row = await cursor.fetchone()

                if not row:
                    await cursor.execute("""
                                         INSERT IGNORE INTO levels (guild_id, user_id, last_update_date, current_streak, last_streak_date)
                                         VALUES (%s, %s, %s, 0, %s)
                                         """, (guild_id, user_id, today, yesterday))
                    await db.commit()
                    return 0, 0, 0, 0, 0, yesterday

                xp = row["xp"]
                level = row["level"]
                daily_messages = row["daily_messages"]
                daily_voice_minutes = row["daily_voice_minutes"]
                last_update_date = row["last_update_date"]
                current_streak = row["current_streak"]
                last_streak_date = row["last_streak_date"]
                last_update_date = str(last_update_date)[:10] if last_update_date else None
                last_streak_date = str(last_streak_date)[:10] if last_streak_date else None
                if last_update_date != today:
                    daily_messages, daily_voice_minutes = 0, 0
                    await cursor.execute("""
                                         UPDATE levels SET daily_messages = 0, daily_voice_minutes = 0, last_update_date = %s
                                         WHERE guild_id = %s AND user_id = %s
                                         """, (today, guild_id, user_id))
                    await db.commit()

        return xp, level, daily_messages, daily_voice_minutes, current_streak, last_streak_date

    async def _check_and_assign_level_role(self, member: discord.Member, new_level: int):
        async with self.db.acquire() as db:
            role_config = await get_role_config(db, member.guild.id)
        if not role_config:
            return

        server_roles = {
            100: role_config["lvl100_id"],
            50: role_config["lvl50_id"],
            25: role_config["lvl25_id"],
            10: role_config["lvl10_id"],
        }
        all_role_ids = [r_id for r_id in server_roles.values() if r_id]

        target_role_id = None
        for lvl in sorted(server_roles.keys(), reverse=True):
            if new_level >= lvl and server_roles[lvl]:
                target_role_id = server_roles[lvl]
                break

        member_role_ids = {role.id for role in member.roles}
        roles_to_remove = [member.guild.get_role(rid) for rid in all_role_ids
                           if rid != target_role_id and rid in member_role_ids]

        if roles_to_remove:
            await member.remove_roles(*[r for r in roles_to_remove if r], reason="Alte Levelrolle entfernen")

        if target_role_id and target_role_id not in member_role_ids:
            target_role = member.guild.get_role(target_role_id)
            if target_role:
                await member.add_roles(target_role, reason=f"Level {new_level} erreicht")

    async def send_level_up_message(self, member: discord.Member, new_level: int):
        async with self.db.acquire() as db:
            config = await get_channel_config(db, member.guild.id)
        if not config or not config["level_up_channel_id"]:
            return

        channel = self.bot.get_channel(config["level_up_channel_id"])
        if channel:
            embed = discord.Embed(
                title="🎉 Levelaufstieg!",
                description=f"{member.mention} ist auf **Level {new_level}** aufgestiegen!",
                color=discord.Color.dark_red()
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            rest = new_level % 5
            if rest == 0:
                embed.add_field(name="🔢 Counting-Save freigeschaltet!", value="Du kannst nun einmal im Counting-Game etwas falsch machen, "
                                                                               "ohne dass die Zahlenfolge zurückgesetzt wird! Du erhältst einen Save alle 5 Level.")
                async with db.cursor() as cur:
                    await cur.execute("""UPDATE stats SET saves = saves + 1 WHERE server_id = %s AND member_id = %s""", (member.guild.id, member.id))
            try:
                await channel.send(embed=embed)
            except:
                pass

    async def _update_xp_and_counters(self, guild_id, user_id, xp, level, xp_to_add, new_msg_count, new_vc_minutes, new_streak, new_last_streak_date):
        guild = self.bot.get_guild(guild_id)
        member = guild.get_member(user_id) if guild else None

        new_xp = xp + xp_to_add
        new_level = level
        level_up = False

        while new_xp >= self.xp_needed_for_level(new_level):
            new_xp -= self.xp_needed_for_level(new_level)
            new_level += 1
            level_up = True

        today = datetime.now().strftime('%Y-%m-%d')

        async with self.db.acquire() as db:
            async with db.cursor() as cursor:
                await cursor.execute("""
                                     UPDATE levels SET xp = %s, level = %s, daily_messages = %s, daily_voice_minutes = %s,
                                                       last_update_date = %s, current_streak = %s, last_streak_date = %s
                                     WHERE guild_id = %s AND user_id = %s
                                     """, (new_xp, new_level, new_msg_count, new_vc_minutes, today, new_streak, new_last_streak_date, guild_id, user_id))
            await db.commit()

        if level_up and member:
            await self.send_level_up_message(member, new_level)
            await self._check_and_assign_level_role(member, new_level)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or not self.db:
            return

        guild_id, user_id = message.guild.id, message.author.id
        xp_multiplier = self.get_xp_multiplier()
        xp, level, daily_messages, daily_voice_minutes, current_streak, last_streak_date = await self._get_user_data_and_reset_daily_limits(guild_id, user_id)

        new_streak, new_last_streak_date, streak_bonus = current_streak, last_streak_date, 0

        if daily_messages < self.MAX_MESSAGES_PER_DAY:
            if daily_messages == 0:
                today_date = datetime.now().date()
                yesterday = today_date - timedelta(days=1)

                if last_streak_date:
                    last_streak_dt = datetime.strptime(last_streak_date, '%Y-%m-%d').date()
                else:
                    last_streak_dt = today_date

                if last_streak_dt == yesterday:
                    new_streak += 1
                elif last_streak_dt < yesterday:
                    new_streak = 1

                new_last_streak_date = today_date.strftime('%Y-%m-%d')

                if new_streak > 1:
                    streakembed = discord.Embed(
                        title="🔥 Streak verlängert!",
                        description=f"{message.author.mention} hat jetzt einen **Streak von {new_streak} Tagen**!",
                        color=discord.Color.dark_red()
                    )
                    streakembed.set_thumbnail(url=message.author.display_avatar.url)
                    await message.channel.send(embed=streakembed)

            base_xp = self.MESSAGE_XP * xp_multiplier
            streak_bonus = min(new_streak, 5)
            xp_to_add = base_xp + streak_bonus
            await self._update_xp_and_counters(guild_id, user_id, xp, level, xp_to_add, daily_messages + 1, daily_voice_minutes, new_streak, new_last_streak_date)

    @tasks.loop(minutes=1)
    async def voice_xp_task(self):
        if not self.db or not self.bot.is_ready():
            return

        xp_multiplier = self.get_xp_multiplier()
        for guild in self.bot.guilds:
            for member in guild.members:
                if (
                        member.voice
                        and member.voice.channel
                        and not member.bot
                        and not member.voice.self_mute
                        and not member.voice.self_deaf
                ):
                    xp, level, dm, dvm, streak, lsd = await self._get_user_data_and_reset_daily_limits(guild.id, member.id)
                    if dvm < self.MAX_VOICE_MINUTES_PER_DAY:
                        await self._update_xp_and_counters(guild.id, member.id, xp, level, self.VOICE_XP_PER_MINUTE * xp_multiplier, dm, dvm + 1, streak, lsd)

    @voice_xp_task.before_loop
    async def before_voice_xp_task(self):
        await self.bot.wait_until_ready()

    async def _create_leaderboard_embed(self, guild, offset, limit, total_users):
        async with self.db.acquire() as db:
            async with db.cursor() as cursor:
                await cursor.execute("""
                                     SELECT user_id, xp, level FROM levels WHERE guild_id = %s
                                     ORDER BY level DESC, xp DESC LIMIT %s OFFSET %s
                                     """, (guild.id, limit, offset))
                top_users = await cursor.fetchall()

        leaderboard_msg = ""
        for index, user_row in enumerate(top_users):
            u_id = user_row["user_id"]
            u_xp = user_row["xp"]
            u_lvl = user_row["level"]
            member = guild.get_member(u_id)
            name = member.display_name if member else f"User {u_id}"
            leaderboard_msg += f"**#{offset + index + 1}.** {name} - **Level {u_lvl}** ({u_xp} XP)\n"

        embed = discord.Embed(title="🏆 Server Leaderboard", description=leaderboard_msg or "Keine Daten.", color=discord.Color.dark_red())
        embed.set_footer(text=f"Seite {(offset // limit) + 1}/{(total_users + limit - 1) // limit}")
        return embed

    @discord.app_commands.command(name="leaderboard", description="Zeigt das Level-Ranking an.")
    async def leaderboard_command(self, interaction: discord.Interaction):
        await interaction.response.defer()

        async with self.db.acquire() as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM levels WHERE guild_id = %s", (interaction.guild_id,))
                row = await cursor.fetchone()
                total = next(iter(row.values())) if row else 0

        if total == 0:
            return await interaction.followup.send("Noch keine Daten vorhanden.")

        embed = await self._create_leaderboard_embed(interaction.guild, 0, 10, total)
        await interaction.followup.send(embed=embed, view=LeaderboardView(self, total, interaction, discord.Color.dark_red()))

    def _create_rank_embed(self, user, current_xp, required_xp, level, streak):
        progress = min(current_xp / required_xp, 1.0) if required_xp > 0 else 0

        bar_length = 15
        filled_blocks = int(progress * bar_length)
        empty_blocks = bar_length - filled_blocks
        progress_bar = "█" * filled_blocks + "░" * empty_blocks

        embed = discord.Embed(
            title=f"Rank Übersicht",
            color=discord.Color.dark_red()
        )
        embed.set_author(name=user.display_name, icon_url=user.display_avatar.url)
        embed.set_thumbnail(url=user.display_avatar.url)

        embed.add_field(name="Level", value=f"**{level}**", inline=True)
        embed.add_field(name="Streak", value=f"**{streak} Tage**", inline=True)
        embed.add_field(name="XP", value=f"**{int(current_xp)} / {required_xp}**", inline=True)

        embed.add_field(
            name="Fortschritt",
            value=f"`[{progress_bar}]` **{int(progress * 100)}%**",
            inline=False
        )

        return embed

    @discord.app_commands.command(name="rank", description="Zeigt deinen Level-Fortschritt an.")
    async def rank_command(self, interaction: discord.Interaction, member: discord.Member = None):
        user = member or interaction.user
        xp, lvl, dm, dvm, streak, lsd = await self._get_user_data_and_reset_daily_limits(interaction.guild_id, user.id)

        required_xp = self.xp_needed_for_level(lvl)
        embed = self._create_rank_embed(user, xp, required_xp, lvl, streak)
        await interaction.response.send_message(embed=embed, view=RankView(self, user))

    async def cog_unload(self):
        self.voice_xp_task.cancel()

async def setup(bot):
    await bot.add_cog(Leveling(bot))