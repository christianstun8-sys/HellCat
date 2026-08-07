import discord
from discord.ext import commands
from setup_config_db import get_channel_config, get_category_config
from cogs.suggestions import panel_suggestion
from cogs.Ticket import ticketpanel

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
        self.configdb = bot.configdb
        self.countingdb = bot.counting_db
        self.leveldb = bot.level_db

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        print("OnGuildJoin fired")

        await self.configdb.execute("INSERT OR IGNORE INTO channels (guild_id) VALUES (?)", (guild.id,))
        await self.configdb.execute("INSERT OR IGNORE INTO roles (guild_id) VALUES (?)", (guild.id,))
        await self.configdb.execute("INSERT OR IGNORE INTO bansync_config (guild_id, activated) VALUES (?, ?)", (guild.id, 1))
        await self.configdb.commit()

        channel_config = await get_channel_config(self.configdb, guild.id)
        for id, name in channel_names.items():
            try:
                val = channel_config[id] if channel_config else None
                if val is not None and val != 0:
                    continue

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

                query = f"UPDATE channels SET {id} = ? WHERE guild_id = ?"
                await self.configdb.execute(query, (channel.id, guild.id))
                await self.configdb.commit()

                if id == "suggestions_panel_channel_id":
                    await panel_suggestion(self.bot, guild, channel.id)
                elif id == "ticket_panel_channel_id":
                    await ticketpanel(self.bot, guild, channel)
            except Exception as e:
                print(f"Fehler bei Kanal {id}: {e}")

        await self.configdb.execute("INSERT OR IGNORE INTO categories (guild_id) VALUES (?)", (guild.id,))
        await self.configdb.commit()

        cat_config = await get_category_config(self.configdb, guild.id)
        for id, name in category_names.items():
            try:
                val = cat_config[id] if cat_config else None
                if val is not None and val != 0:
                    continue

                cat = await guild.create_category(
                    name,
                    reason="Automatisches Guild-Setup."
                )
                await cat.set_permissions(guild.default_role, overwrite=discord.PermissionOverwrite(view_channel=False))

                query = f"UPDATE categories SET {id} = ? WHERE guild_id = ?"
                await self.configdb.execute(query, (cat.id, guild.id))
                await self.configdb.commit()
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
        for table in tables_config:
            await self.configdb.execute(f"DELETE FROM {table} WHERE guild_id = ?", (guild.id,))
        await self.configdb.commit()

        tables_counting = [
            "counting",
            "stats"
        ]
        for table in tables_counting:
            await self.countingdb.execute(f"DELETE FROM {table} WHERE guild_id = ?", (guild.id,))
        await self.countingdb.commit()

        await self.leveldb.execute("DELETE FROM levels WHERE guild_id = ?", (guild.id,))
        await self.leveldb.commit()


async def setup(bot):
    await bot.add_cog(SetupGuildOnJoin(bot))