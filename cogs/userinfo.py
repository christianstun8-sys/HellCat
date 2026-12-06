import discord
from discord.ext import commands
from datetime import datetime, timezone


class UserInfo(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @discord.app_commands.command(name="userinfo", description="Zeigt Informationen über einen Benutzer an")
    @discord.app_commands.describe(member="Das Mitglied von dem die Informationen angezeigt werden sollen.")
    async def userinfo_command(self, interaction: discord.Interaction, member: discord.Member = None):
        user = member or interaction.user

        created_at = user.created_at
        created_str = created_at.strftime("%d.%m.%Y %H:%M:%S")
        created_ago = (datetime.now(timezone.utc) - created_at).days

        joined_str = "N/A"
        joined_ago = "N/A"
        if hasattr(user, 'joined_at') and user.joined_at:
            joined_at = user.joined_at
            joined_str = joined_at.strftime("%d.%m.%Y %H:%M:%S")
            joined_ago = (datetime.now(timezone.utc) - joined_at).days

        flags_info = []
        if user.public_flags:
            if user.public_flags.staff:
                flags_info.append("👨‍💼 Discord Staff")
            if user.public_flags.partner:
                flags_info.append("🤝 Discord Partner")
            if user.public_flags.verified_bot:
                flags_info.append("✅ Verifizierter Bot")
            if user.public_flags.verified_bot_developer:
                flags_info.append("🛠️ Verifizierter Bot Entwickler")
            if user.public_flags.bug_hunter:
                flags_info.append("🐛 Bug Hunter (Level 1)")
            if user.public_flags.bug_hunter_level_2:
                flags_info.append("🐛 Bug Hunter (Level 2)")
            if user.public_flags.hypesquad:
                flags_info.append("⚡ HypeSquad")
            if user.public_flags.hypesquad_bravery:
                flags_info.append("🦁 HypeSquad Bravery")
            if user.public_flags.hypesquad_brilliance:
                flags_info.append("💎 HypeSquad Brilliance")
            if user.public_flags.hypesquad_balance:
                flags_info.append("⚖️ HypeSquad Balance")
            if user.public_flags.active_developer:
                flags_info.append("🚀 Aktiver Bot Entwickler")

        if user.public_flags.spammer:
            flags_info.append("⚠️ Verdächtige Aktivitäten (Spammer)")

        flags_text = "\n".join(flags_info) if flags_info else "Keine besonderen Flags"

        embed = discord.Embed(
            title=f"👤 User Info: {user.display_name}",
            color=discord.Color.dark_red()
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(name="🆔 User ID", value=f"`{user.id}`", inline=False)
        embed.add_field(name="📅 Konto erstellt", value=f"{created_str}\n(vor {created_ago} Tagen)", inline=True)
        
        if hasattr(user, 'joined_at') and user.joined_at:
            embed.add_field(name="📆 Server beigetreten", value=f"{joined_str}\n(vor {joined_ago} Tagen)", inline=True)
        
        embed.add_field(name="🏷️ Flags", value=flags_text, inline=False)

        if hasattr(user, 'roles'):
            role_count = len(user.roles) - 1
            embed.add_field(name="🎭 Rollen", value=f"{role_count} Rollen", inline=True)

        if user.bot:
            embed.add_field(name="🤖 Bot", value="Ja", inline=True)
        else:
            embed.add_field(name="🤖 Bot", value="Nein", inline=True)

        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(UserInfo(bot))
