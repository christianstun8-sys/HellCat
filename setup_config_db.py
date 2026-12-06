import aiomysql


async def get_role_config(db: aiomysql.Connection, guild_id: int):
    async with db.cursor() as cursor:
        await cursor.execute("""SELECT * FROM roles WHERE guild_id = %s""", (guild_id,))
        return await cursor.fetchone()

async def get_channel_config(db: aiomysql.Connection, guild_id: int):
    async with db.cursor() as cursor:
        await cursor.execute("""SELECT * FROM channels WHERE guild_id = %s""", (guild_id,))
        return await cursor.fetchone()

async def get_category_config(db: aiomysql.Connection, guild_id: int):
    async with db.cursor() as cursor:
        await cursor.execute("""SELECT * FROM categories WHERE guild_id = %s""", (guild_id,))
        return await cursor.fetchone()

async def get_bansync_config(db: aiomysql.Connection, guild_id: int):
    async with db.cursor() as cursor:
        await cursor.execute("""SELECT activated FROM bansync_config WHERE guild_id = %s""", (guild_id,))
        return await cursor.fetchone()

async def get_activated_bansync_guilds(db: aiomysql.Connection):
    async with db.cursor() as cursor:
        await cursor.execute("""SELECT guild_id FROM bansync_config WHERE activated=TRUE""")
        rows = await cursor.fetchall()
    return [row["guild_id"] for row in rows]

async def get_guilds_from_stream_alert(db: aiomysql.Connection, twitch_uid: str):
    async with db.cursor() as cursor:
        await cursor.execute("""SELECT guild_id FROM twitch_streamers WHERE twitch_id = %s""", (twitch_uid,))
        rows = await cursor.fetchall()
    return [row["guild_id"] for row in rows]