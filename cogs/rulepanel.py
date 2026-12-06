from discord import ui
from discord.ext import commands
from setup_config_db import get_channel_config
import discord
from setup_config_db import get_role_config

class AcceptRulesButton(ui.Button):
    def __init__(self):
        super().__init__(style=discord.ButtonStyle.success, label="Regeln akzeptieren!", emoji="👍", custom_id="accept_rules")

    async def callback(self, interaction):
        db_pool = interaction.client.db_pool
        async with db_pool.acquire() as db:
            role_config = await get_role_config(db, interaction.guild.id)
            member_role_id = role_config["member_id"]
            role = interaction.guild.get_role(member_role_id)
            if role is None:
                return await interaction.response.send_message("🫪 Anscheinend ist da etwas schiefgelaufen. Kontaktiere bitte `_chrxstianst.` oder einen anderen Administrator.", ephemeral=True)
            else:
                if role not in interaction.user.roles:
                    try:
                        await interaction.user.add_roles(role)
                        return await interaction.response.send_message("♥️ Danke für's Akzeptieren der Regeln. Du darfst nun auf den Server zugreifen.", ephemeral=True)
                    except Exception as e:
                        print("Fehler beim Vergeben der Mitgliedsrolle im Rulepanel: " + e)
                        return await interaction.response.send_message("🫪 Anscheinend ist da etwas schiefgelaufen. Kontaktiere bitte `_chrxstianst.` oder einen anderen Administrator.", ephemeral=True)
                else:
                    return await interaction.response.send_message("🤔 Du hast bereits die Regeln akzeptiert.", ephemeral=True)

class AcceptRulesLayout(ui.LayoutView):
    def __init__(self):
        super().__init__(timeout=None)

        self.container = ui.Container()
        self.container.add_item(ui.TextDisplay("# ✅ Regeln akzeptieren"))
        self.container.add_item(ui.Separator())
        self.container.add_item(ui.TextDisplay("Um die Regeln zu akzeptieren, drücke unten auf den Button. Danach erhältst du Zugang zum Server.\n*Funktioniert nicht? Dann kontaktiere bitte `_chrxstianst.`.*"))
        self.container.add_item(ui.ActionRow(AcceptRulesButton()))
        self.add_item(self.container)

class AnswerLayoutView(ui.LayoutView):
    def __init__(self, rules: str, rule_title: str):
        super().__init__()
        self.rules = rules

        answercontainer = ui.Container(accent_color=None)

        title = ui.TextDisplay(f"## {rule_title}")
        answercontainer.add_item(title)

        answercontainer.add_item(ui.Separator())

        answer = ui.TextDisplay(rules)
        answercontainer.add_item(answer)

        self.add_item(answercontainer)

class RuleLayout(ui.LayoutView):
    def __init__(self, icon_url: str = None):
        super().__init__(timeout=None)

        top_container = ui.Container()
        title = ui.TextDisplay("# 🧾 Regeln")
        top_container.add_item(title)

        top_container.add_item(ui.Separator())

        s1=ui.TextDisplay("❗ Das Regelwerk gilt für alle Benutzer, im VoiceChat und auf dem gesamten Florian1447 Discord Server.")
        top_container.add_item(s1)

        s2 = ui.Section("***WICHTIG:*** Das Team kann jederzeit Maßnahmen ergreifen – auch bei nicht explizit genannten Fällen.\n"
                            "**📣 Mit dem Betreten des Servers akzeptierst du alle folgenden Regeln.**", accessory=ui.Thumbnail(media=icon_url))
        top_container.add_item(s2)
        top_container.add_item(ui.Separator())



        rules_buttons = [
            ("Allgemeines & Verhalten", "🗨️", "rule_1"),
            ("Sicherheit & Accounts", "🛡️", "rule_2"),
            ("Inhalte & Werbung", "📢", "rule_3"),
            ("Team & Sanktionen", "⚖️", "rule_4"),
            ("Sonstiges", "📋", "rule_5")
        ]

        rules_buttons_row1=ui.ActionRow()
        rules_buttons_row2=ui.ActionRow()

        for i, (label, emoji, c_id) in enumerate(rules_buttons):
            btn = ui.Button(label=label, emoji=emoji, custom_id=c_id, style=discord.ButtonStyle.secondary)

            btn.callback = self.rule_button_callback

            if i < 2:
                rules_buttons_row1.add_item(btn)
            else:
                rules_buttons_row2.add_item(btn)

        top_container.add_item(rules_buttons_row1)
        top_container.add_item(rules_buttons_row2)

        self.add_item(top_container)

    async def rule_button_callback(self, interaction: discord.Interaction):
        custom_id = interaction.data['custom_id']

        responses = {
            "rule_1": "**§1.1** Ein freundlicher Umgang wird von jedem Nutzer erwartet.\n"
                      "**§1.2** Keine Toleranz für Rassismus, Antisemitismus, Nationalsozialismus oder Diskriminierung.\n"
                      "**§1.3** Belästigung, Beleidigungen, Mobbing und Provokationen sind untersagt.\n"
                      "**§1.4** Politik ist auf diesem Server nicht erwünscht.\n"
                      "**§1.5** Private Daten (Telefonnummer, Adresse, Alter etc.) dürfen nicht geteilt werden."
                      "**§1.8** Keine NSFW- oder Gore-Inhalte.\n**§1.9** Support nicht missbrauchen.\n**§1.10** Gesunder Menschenverstand gilt immer.",
            "rule_2": "**§2.1** Die Nutzung von Zweitaccounts ist strengstens untersagt.\n"
                      "**§2.2** Das Versenden von Schadsoftware führt zum direkten Ausschluss und einer Meldung an Discord.\n"
                      "**§2.3** Das Aufnehmen von Gesprächen ohne Erlaubnis aller Beteiligten ist verboten.\n"
                      "**§2.4** Aufnahmen im Voice-Chat müssen zwingend im Channel-Namen markiert werden.",
            "rule_3": "**§3.1** Alle Regeln gelten uneingeschränkt auch für das eigene Profil (Name, Bild, Status).\n"
                      "**§3.2** NSFW-Inhalte sind nur in den dafür vorgesehenen Channels erlaubt.\n"
                      "**§3.3** Generelle Werbung ist verboten (ausgenommen ist die reine Verlinkung im Profil).\n"
                      "**§3.4** Das aktive Hinweisen auf das eigene Discord-Profil ist untersagt.",
            "rule_4": "**§4.1** Das Serverteam behält sich das Hausrecht vor.\n"
                      "**§4.2** Strafen durch das Team sind final und bindend.\n"
                      "**§4.3** Beschwerden gegen Entscheidungen können jederzeit eingereicht werden.",
            "rule_5": "**§5.1** Das Regelwerk kann jederzeit ohne Vorankündigung geändert werden.\n"
                      "**§5.2** Nutzer sind selbst dafür verantwortlich, sich über den aktuellen Stand der Regeln zu informieren.\n"
                      "**§5.3** Die Regeln der Text-Channels gelten eins zu eins auch für alle Voice-Chats."
        }

        titles = {
            "rule_1": "💬 Allgemeines & Verhalten",
            "rule_2": "🛡️ Sicherheit & Accounts",
            "rule_3": "📢 Inhalte & Werbung",
            "rule_4": "⚖️ Team & Sanktionen",
            "rule_5": "📋 Sonstiges"

        }

        content = responses.get(custom_id)
        await interaction.response.send_message(view=AnswerLayoutView(content, titles.get(custom_id)), ephemeral=True)


class RuleCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(RuleLayout())
        self.bot.add_view(AcceptRulesLayout())

async def setup(bot):
    await bot.add_cog(RuleCog(bot))

async def send_rule_panel(bot, guild: discord.Guild, channel: discord.TextChannel = None):
    try:
        if channel is None:
            async with bot.db_pool.acquire() as conn:
                config = await get_channel_config(conn, guild.id)
                channel_id = config["rule_panel_channel_id"]
                channel = bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)

        await channel.send(view=RuleLayout(guild.icon.url if guild.icon else bot.user.avatar.url))
        await channel.send(view=AcceptRulesLayout())
    except Exception as e:
        print(e)