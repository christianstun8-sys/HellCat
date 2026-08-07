from discord.ext import commands
from cogs.admin_cmd.config import send_role_config_ui, send_channel_config_ui, send_category_config_ui, send_open_modal_add_twitch_streamer
from cogs.suggestions import panel_suggestion
from cogs.Ticket import ticketpanel
from cogs.rulepanel import send_rule_panel
class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.group(name="admin", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def admin_group(self, ctx):
        await ctx.send("🔧 Gruppen: `config, resend`")

    @admin_group.group(name="config", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def config_group(self, ctx):
        await ctx.send("🪛 Befehle: `roles, channels, categories, add-twitch-alert, remove-twitch-alert, setup, remove`")

    @config_group.command(name="roles")
    @commands.has_permissions(administrator=True)
    async def config_roles(self, ctx):
        await send_role_config_ui(ctx)

    @config_group.command(name="channels")
    @commands.has_permissions(administrator=True)
    async def config_channels(self, ctx):
        await send_channel_config_ui(ctx)

    @config_group.command(name="categories")
    @commands.has_permissions(administrator=True)
    async def config_categories(self, ctx):
        await send_category_config_ui(ctx)

    @config_group.command(name="add-twitch-alert")
    @commands.has_permissions(administrator=True)
    async def add_twitch_alert(self, ctx):
        await send_open_modal_add_twitch_streamer(ctx)

    @admin_group.group(name="resend", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def resend_group(self, ctx):
        await ctx.send("🪛 Befehle: `ticket-panel, rules-panel, suggestions-panel`")

    @resend_group.command(name="ticket-panel")
    @commands.has_permissions(administrator=True)
    async def resend_ticket_panel(self, ctx: commands.Context):
        await ticketpanel(ctx.bot, ctx.guild)
        await ctx.reply("✅ Ticket-Panel wurde erfolgreich in den konfigurierten Kanal gesendet. Falls keine Nachricht gesendet wurde, wurde noch kein existierender Kanal konfiguriert.")

    @resend_group.command(name="rules-panel")
    @commands.has_permissions(administrator=True)
    async def resend_rules_panel(self, ctx):
        await send_rule_panel(ctx.bot, ctx.guild)
        await ctx.reply("✅ Rule-Panel wurde erfolgreich in den konfigurierten Kanal gesendet. Falls keine Nachricht gesendet wurde, wurde noch kein existierender Kanal konfiguriert.")

    @resend_group.command(name="suggestions-panel")
    @commands.has_permissions(administrator=True)
    async def resend_suggestions_panel(self, ctx: commands.Context):
        await panel_suggestion(ctx.bot, ctx.guild)
        await ctx.reply("✅ Vorschlag-Panel wurde erfolgreich in den konfigurierten Kanal gesendet. Falls keine Nachricht gesendet wurde, wurde noch kein existierender Kanal konfiguriert.")

async def setup(bot):
    await bot.add_cog(Admin(bot))
