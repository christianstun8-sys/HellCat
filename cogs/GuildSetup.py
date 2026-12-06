import re
import discord
from discord.ext import commands
from setup_config_db import get_channel_config, get_category_config
from cogs.suggestions import panel_suggestion
from cogs.Ticket import ticketpanel


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9\-]", "", name.lower())


def _find_by_name(channels, name: str):
    target = _normalize_name(name)
    for channel in channels:
        if channel.name.lower() == name.lower() or _normalize_name(channel.name) == target:
            return channel
    return None

channel_names = {
    "vote_channel_id": "👍|Voting",
    "counting_channel_id": "🔢|Counting-Channel",
    "ban_forum_channel_id": "🔨|Bann-Forum",
    "suggestions_panel_channel_id": "🧐|Vorschläge",
    "twitch_alerts_channel_id": "📣|Twitch-Streams",
    "ticket_log_channel_id": "🎫|Ticket-logs",
    "ticket_panel_channel_id": "🎫|Ticket-System"
}

category_names = {
    "open_tickets_cat_id": "🎫🔓 Geöffnete Tickets",
    "closed_tickets_cat_id": "🎫🔒 Geschlossene Tickets",
    "claimed_tickets_cat_id": "🎫👍 Geclaimte Tickets"
}

class SetupGuildOnJoin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_pool = bot.db_pool

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        async with self.db_pool.acquire() as db:
            async with db.cursor() as cur:
                await cur.execute("INSERT IGNORE INTO channels (guild_id) VALUES (%s)", (guild.id,))
                await cur.execute("INSERT IGNORE INTO roles (guild_id) VALUES (%s)", (guild.id,))
                await cur.execute("INSERT IGNORE INTO bansync_config (guild_id, activated) VALUES (%s, %s)", (guild.id, 1))
                await cur.execute("INSERT IGNORE INTO counting (server_id) VALUES (%s)", guild.id)
                await db.commit()

        async with self.db_pool.acquire() as db:
            channel_config = await get_channel_config(db, guild.id)
        for id, name in channel_names.items():
            try:
                val = channel_config[id] if channel_config else None
                if val is not None and val != 0:
                    continue

                existing = _find_by_name(guild.channels, name)
                if existing is None:
                    if id == "ban_forum_channel_id":
                        channel = await guild.create_forum(
                            name,
                            reason="Automatisches Guild-Setup."
                        )
                    else:
                        channel = await guild.create_text_channel(
                            name,
                            reason="Automatisches Guild-Setup."
                        )

                    await channel.set_permissions(guild.default_role, overwrite=discord.PermissionOverwrite(view_channel=False))
                else:
                    channel = existing

                query = f"UPDATE channels SET {id} = %s WHERE guild_id = %s"
                async with self.db_pool.acquire() as db:
                    async with db.cursor() as cur:
                        await cur.execute(query, (channel.id, guild.id))
                        await db.commit()

                if id == "suggestions_panel_channel_id":
                    await panel_suggestion(self.bot, guild, channel.id)
                elif id == "ticket_panel_channel_id":
                    await ticketpanel(self.bot, guild, channel)
            except Exception as e:
                print(f"Fehler bei Kanal {id}: {e}")

        async with self.db_pool.acquire() as db:
            async with db.cursor() as cur:
                await cur.execute("INSERT IGNORE INTO categories (guild_id) VALUES (%s)", (guild.id,))
                await db.commit()

        async with self.db_pool.acquire() as db:
            cat_config = await get_category_config(db, guild.id)
        for id, name in category_names.items():
            try:
                val = cat_config[id] if cat_config else None
                if val is not None and val != 0:
                    continue

                existing_cat = _find_by_name(guild.categories, name)
                if existing_cat is None:
                    cat = await guild.create_category(
                        name,
                        reason="Automatisches Guild-Setup."
                    )
                    await cat.set_permissions(guild.default_role, overwrite=discord.PermissionOverwrite(view_channel=False))
                else:
                    cat = existing_cat

                query = f"UPDATE categories SET {id} = %s WHERE guild_id = %s"
                async with self.db_pool.acquire() as db:
                    async with db.cursor() as cur:
                        await cur.execute(query, (cat.id, guild.id))
                        await db.commit()

            except Exception as e:
                print(f"Fehler bei Kategorie {id}: {e}")

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        print("OnGuildRemove fired")

        tables_config = [
            "roles",
            "channels",
            "categories",
            "bansync_config",
            "twitch_streamers"
        ]
        async with self.db_pool.acquire() as db:
            async with db.cursor() as cur:
                for table in tables_config:
                    await cur.execute(f"DELETE FROM {table} WHERE guild_id = %s", (guild.id,))
                await db.commit()

        tables_counting = [
            ("counting", "server_id"),
            ("stats", "server_id")
        ]
        async with self.db_pool.acquire() as db:
            async with db.cursor() as cur:
                for table, column in tables_counting:
                    await cur.execute(f"DELETE FROM {table} WHERE {column} = %s", (guild.id,))
                await db.commit()

        async with self.db_pool.acquire() as db:
            async with db.cursor() as cur:
                await cur.execute("DELETE FROM levels WHERE guild_id = %s", (guild.id,))
                await db.commit()


async def setup(bot):
    await bot.add_cog(SetupGuildOnJoin(bot))