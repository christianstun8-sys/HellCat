import aiosqlite


async def add_column_if_not_exists(db: aiosqlite.Connection, table_name: str, column_name: str, column_type: str):
    async with db.execute(f"PRAGMA table_info({table_name})") as cursor:
        columns = [row[1] for row in await cursor.fetchall()]
        if column_name not in columns:
            await db.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
            print(f"Spalte '{column_name}' wurde zur Tabelle '{table_name}' hinzugefügt.")
            await db.commit()

async def config_setup_db(db: aiosqlite.Connection):
    await db.execute("""CREATE TABLE IF NOT EXISTS roles (
                                                             guild_id INTEGER PRIMARY KEY,
                                                             moderator_id INTEGER,
                                                             developer_id INTEGER,
                                                             supporter_id INTEGER,
                                                             administrator_id INTEGER,
                                                             staff_id INTEGER,
                                                             member_id INTEGER,
                                                             lvl10_id INTEGER,
                                                             lvl25_id INTEGER,
                                                             lvl50_id INTEGER,
                                                             lvl100_id INTEGER
                        )""")
    role_columns = [
        "guild_id",
        "moderator_id",
        "developer_id",
        "supporter_id",
        "administrator_id",
        "staff_id",
        "member_id"
    ]
    for column in role_columns:
        await add_column_if_not_exists(db, "roles", column, "INTEGER")

    await db.execute("""CREATE TABLE IF NOT EXISTS channels (
                                                                guild_id INTEGER PRIMARY KEY,
                                                                level_up_channel_id INTEGER,
                                                                vote_channel_id INTEGER,
                                                                counting_channel_id INTEGER,
                                                                ban_forum_channel_id INTEGER,
                                                                rule_panel_channel_id INTEGER,
                                                                role_panel_channel_id INTEGER,
                                                                suggestions_panel_channel_id INTEGER,
                                                                twitch_alerts_channel_id INTEGER,
                                                                ticket_log_channel_id INTEGER,
                                                                ticket_panel_channel_id INTEGER)
                     """)

    channels_columns = [
        "guild_id",
        "level_up_channel_id",
        "vote_channel_id",
        "counting_channel_id",
        "ban_forum_channel_id",
        "rule_panel_channel_id",
        "suggestions_panel_channel_id",
        "twitch_alerts_channel_id",
        "ticket_log_channel_id",
        "ticket_panel_channel_id"
    ]

    for column in channels_columns:
        await add_column_if_not_exists(db, "channels", column, "INTEGER")
    await db.execute("""CREATE TABLE IF NOT EXISTS categories (
                                                                  guild_id INTEGER PRIMARY KEY,
                                                                  open_tickets_cat_id INTEGER,
                                                                  closed_tickets_cat_id INTEGER,
                                                                  claimed_tickets_cat_id INTEGER,
                                                                  application_tickets_cat_id INTEGER)""")

    categories_columns = [
        "guild_id",
        "open_tickets_cat_id",
        "closed_tickets_cat_id",
        "claimed_tickets_cat_id",
        "application_tickets_cat_id"
    ]
    for column in categories_columns:
        await add_column_if_not_exists(db, "categories", column, "INTEGER")
    await db.execute("""CREATE TABLE IF NOT EXISTS bansync_config(
                                                                    guild_id INTEGER PRIMARY KEY,
                                                                    activated BOOLEAN DEFAULT TRUE)""")
    await db.execute("""CREATE TABLE IF NOT EXISTS twitch_streamers(
                                                                       guild_id INTEGER,
                                                                       twitch_id TEXT,
                                                                       PRIMARY KEY (guild_id, twitch_id))""")
    await db.commit()

async def get_role_config(db: aiosqlite.Connection, guild_id: int):
    db.row_factory = aiosqlite.Row
    async with db.execute("""SELECT * FROM roles WHERE guild_id = ?""", (guild_id,)) as cursor:
        return await cursor.fetchone()

async def get_channel_config(db: aiosqlite.Connection, guild_id: int):
    db.row_factory = aiosqlite.Row
    async with db.execute("""SELECT * FROM channels WHERE guild_id = ?""", (guild_id,)) as cursor:
        return await cursor.fetchone()

async def get_category_config(db: aiosqlite.Connection, guild_id: int):
    db.row_factory = aiosqlite.Row
    async with db.execute("""SELECT * FROM categories WHERE guild_id = ?""", (guild_id,)) as cursor:
        return await cursor.fetchone()

async def get_bansync_config(db: aiosqlite.Connection, guild_id: int):
    async with db.execute("""SELECT activated FROM bansync_config WHERE guild_id = ?""", (guild_id,)) as cursor:
        return await cursor.fetchone()

async def get_activated_bansync_guilds(db: aiosqlite.Connection):
    async with db.execute("""SELECT guild_id FROM bansync_config WHERE activated=TRUE""") as cursor:
        return await cursor.fetchone()

async def get_guilds_from_stream_alert(db: aiosqlite.Connection, twitch_uid: str):
    async with db.execute("""SELECT guild_id FROM twitch_streamers WHERE twitch_id = ?""", (twitch_uid,)) as cursor:
        return await cursor.fetchall()