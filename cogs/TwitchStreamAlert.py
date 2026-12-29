import discord
from discord import ui
from discord.ext import commands


class TwitchStreamAlertLayout(ui.LayoutView):
    def __init__(self, broadcaster_name: str, avatar_url: str, game_name = None, thumbnail_file = None):
        super().__init__()

        container = ui.Container()
        title = ui.TextDisplay("# 🔴 Live-Announcement")
        container.add_item(title)
        container.add_item(ui.Separator())

        desc = ui.Section(f"### {broadcaster_name} ist nun live{' mit ' + game_name if game_name else ''}!\nSchaut vorbei!", accessory=ui.Thumbnail(media=avatar_url))
        container.add_item(desc)
        container.add_item(ui.Separator())

        if thumbnail_file:
            thumbnail = ui.MediaGallery()
            thumbnail.add_item(media=thumbnail_file)
            container.add_item(thumbnail)
            container.add_item(ui.Separator())

        row = ui.ActionRow()
        row.add_item(ui.Button(label="Stream ansehen", style=discord.ButtonStyle.url, url=f"https://twitch.tv/{broadcaster_name}"))
        container.add_item(row)

        self.add_item(container)


class TwitchStreamAlert(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(TwitchStreamAlert(bot))
