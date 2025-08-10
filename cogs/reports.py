import discord
from discord.ext import commands
from discord import ui
import datetime
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class ReportPlayerModal(ui.Modal, title="Report Player"):
    player_ingame_name = ui.TextInput(
        label="Player's Ingame Name", 
        style=discord.TextStyle.short,
        placeholder="Enter the player's exact username",
        min_length=2,
        max_length=50
    )
    tribe = ui.TextInput(
        label="Tribe", 
        style=discord.TextStyle.short,
        placeholder="Player's tribe name (if applicable)",
        max_length=100,
        required=False
    )
    map_name = ui.TextInput(
        label="Map/Server", 
        style=discord.TextStyle.short,
        placeholder="Which map/server did this occur on?",
        max_length=100
    )
    incident_description = ui.TextInput(
        label="Description of Incident", 
        style=discord.TextStyle.paragraph,
        placeholder="Describe what the player did wrong, include evidence if possible...",
        min_length=20,
        max_length=2000
    )
    is_critical = ui.TextInput(
        label="Game-breaking issue? (yes/no)", 
        style=discord.TextStyle.short,
        placeholder="yes or no",
        max_length=3
    )

    def __init__(self, category: str, cog):
        super().__init__()
        self.category = category
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validate all inputs
            player_name = ValidationFramework.validate_user_input(self.player_ingame_name.value, min_length=2, max_length=50)
            tribe = ValidationFramework.validate_user_input(self.tribe.value, min_length=0, max_length=100) if self.tribe.value else "N/A"
            map_name = ValidationFramework.validate_user_input(self.map_name.value, min_length=1, max_length=100)
            description = ValidationFramework.validate_ticket_description(self.incident_description.value)
            is_crit = self.is_critical.value.lower().strip() in ["yes", "y", "true", "1"]
            
            await self.create_report(interaction, player_name, tribe, map_name, description, is_crit)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {str(e)}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error creating report: {str(e)}", ephemeral=True)

    async def create_report(self, interaction: discord.Interaction, player_name: str, tribe: str, map_name: str, description: str, is_crit: bool):
        user = interaction.user
        guild = interaction.guild
        
        # Permission check
        if not self.cog.has_report_permission(user):
            await interaction.response.send_message("🚫 You don't have permission to create reports.", ephemeral=True)
            return

        # Calculate priority
        role_prio = self.cog.get_user_priority(user)
        priority = await self.cog.get_overall_priority(role_prio, is_crit)
        prio_details = await interaction.client.db.get_priority_details(priority)

        # Generate report number
        report_number = await self.cog.generate_report_number()

        # Create channel
        channel_name = f"report-player-{user.name}-{player_name.lower().replace(' ', '-')}"
        report_channel = await self.cog.create_report_channel(guild, user, channel_name)

        # Create professional embed
        color = 0xFFAA00  # Orange for reports
        if prio_details:
            color = prio_details.get("color", color)

        embed = discord.Embed(
            title=f"🚨 Player Report #{report_number}", 
            color=color,
            timestamp=datetime.datetime.now()
        )
        embed.add_field(name="👤 Reported Player", value=f"**{player_name}**", inline=True)
        embed.add_field(name="🏛️ Tribe", value=tribe, inline=True)
        embed.add_field(name="🗺️ Map/Server", value=map_name, inline=True)
        embed.add_field(name="📊 Priority", value=f"**{priority.capitalize()}**", inline=True)
        embed.add_field(name="🚨 Critical", value="✅ Yes" if is_crit else "❌ No", inline=True)
        embed.add_field(name="📝 Reported by", value=user.mention, inline=True)
        embed.add_field(name="📄 Description", value=description, inline=False)
        
        # Add investigation timeline
        sla_hours = 12 if priority == "high" else 24 if priority == "medium" else 48
        sla_time = datetime.datetime.now() + datetime.timedelta(hours=sla_hours)
        embed.add_field(
            name="⏰ Investigation Target", 
            value=f"<t:{int(sla_time.timestamp())}:R>",
            inline=False
        )
        
        embed.set_footer(text=f"{interaction.client.config.get_footer_text()} • Report #{report_number}")
        
        msg = await report_channel.send(embed=embed)

        # Investigation notice
        notice_embed = discord.Embed(
            title="🔍 Investigation Started",
            description=f"{user.mention}, thank you for your report. Our moderation team will investigate this matter.",
            color=interaction.client.config.get_color("warning")
        )
        notice_embed.add_field(
            name="📋 What happens next?",
            value="• Staff will review the evidence\n• Player will be investigated\n• Action will be taken if warranted\n• You'll be notified of the outcome",
            inline=False
        )
        notice_embed.add_field(
            name="📎 Additional Evidence",
            value="Feel free to provide screenshots, videos, or additional details here.",
            inline=False
        )
        
        await report_channel.send(embed=notice_embed)

        # Save to database
        report_data = {
            "channel_id": report_channel.id,
            "user_id": user.id,
            "category": self.category,
            "priority": priority,
            "is_critical": is_crit,
            "created_at": datetime.datetime.now(),
            "initial_message_id": msg.id,
            "type": "report_player",
            "player_ingame_name": player_name,
            "tribe": tribe,
            "map_name": map_name,
            "incident_description": description,
            "report_number": report_number
        }
        await interaction.client.db.insert_ticket(report_data)

        # Trigger instant statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_report_created(report_data)

        # Add management buttons
        view = interaction.client.get_persistent_ticket_buttons()
        await report_channel.send(view=view)
        
        # Send confirmation
        success_embed = discord.Embed(
            title="✅ Player Report Submitted",
            description=f"Your report has been created: {report_channel.mention}",
            color=interaction.client.config.get_color("success")
        )
        success_embed.add_field(name="🚨 Report Number", value=f"#{report_number}", inline=True)
        success_embed.add_field(name="👤 Player", value=player_name, inline=True)
        success_embed.add_field(name="📊 Priority", value=priority.capitalize(), inline=True)
        
        await interaction.response.send_message(embed=success_embed, ephemeral=True)
        
        # DM notification
        try:
            dm_embed = discord.Embed(
                title="🚨 Player Report Submitted",
                description=f"Your player report has been submitted in **{guild.name}**",
                color=0xFFAA00
            )
            dm_embed.add_field(name="Report #", value=report_number, inline=True)
            dm_embed.add_field(name="Player", value=player_name, inline=True)
            dm_embed.add_field(name="Map", value=map_name, inline=True)
            dm_embed.add_field(
                name="Direct Link", 
                value=f"[Jump to Report]({report_channel.jump_url})",
                inline=False
            )
            await user.send(embed=dm_embed)
        except:
            pass

        # High priority alert
        if priority == "high":
            staff_channel = guild.get_channel(interaction.client.config.channels.get("staff_panel"))
            if staff_channel:
                alert_embed = discord.Embed(
                    title="🚨 High Priority Player Report",
                    description=f"Critical player report created: {report_channel.mention}",
                    color=0xFF0000
                )
                alert_embed.add_field(name="Reporter", value=user.mention, inline=True)
                alert_embed.add_field(name="Player", value=player_name, inline=True)
                alert_embed.add_field(name="Map", value=map_name, inline=True)
                
                mod_role = guild.get_role(interaction.client.config.roles.get("moderator"))
                ping_text = f"{mod_role.mention}" if mod_role else "@Moderator"
                
                await staff_channel.send(ping_text, embed=alert_embed)

class ReportModAbuseModal(ui.Modal, title="Report Mod Abuse"):
    mod_username = ui.TextInput(
        label="Mod's Username/Display Name", 
        style=discord.TextStyle.short,
        placeholder="Enter the moderator's name",
        min_length=2,
        max_length=100
    )
    abuse_location = ui.TextInput(
        label="Where did this occur?", 
        style=discord.TextStyle.short,
        placeholder="discord, in_game, forum, etc.",
        max_length=50
    )
    abuse_description = ui.TextInput(
        label="Description of Abuse", 
        style=discord.TextStyle.paragraph,
        placeholder="Describe the inappropriate behavior, include evidence if possible...",
        min_length=20,
        max_length=2000
    )
    witnesses = ui.TextInput(
        label="Witnesses (Optional)", 
        style=discord.TextStyle.short,
        placeholder="Any witnesses to the incident",
        max_length=200,
        required=False
    )

    def __init__(self, category: str, cog):
        super().__init__()
        self.category = category
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validate inputs
            mod_name = ValidationFramework.validate_user_input(self.mod_username.value, min_length=2, max_length=100)
            location = ValidationFramework.validate_user_input(self.abuse_location.value, min_length=1, max_length=50)
            description = ValidationFramework.validate_ticket_description(self.abuse_description.value)
            witnesses = ValidationFramework.validate_user_input(self.witnesses.value, min_length=0, max_length=200) if self.witnesses.value else "None"
            
            await self.create_mod_report(interaction, mod_name, location, description, witnesses)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {str(e)}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error creating report: {str(e)}", ephemeral=True)

    async def create_mod_report(self, interaction: discord.Interaction, mod_name: str, location: str, description: str, witnesses: str):
        user = interaction.user
        guild = interaction.guild
        
        # Permission check
        if not self.cog.has_report_permission(user):
            await interaction.response.send_message("🚫 You don't have permission to create reports.", ephemeral=True)
            return

        # Generate report number
        report_number = await self.cog.generate_report_number("MOD")

        # Create admin-only channel
        channel_name = f"report-mod-{user.name}-{mod_name.lower().replace(' ', '-')}"
        report_channel = await self.cog.create_admin_report_channel(guild, user, channel_name)

        # Create confidential embed
        embed = discord.Embed(
            title=f"⚖️ Mod Abuse Report #{report_number}", 
            color=0xFF0000,  # Red for serious reports
            timestamp=datetime.datetime.now()
        )
        embed.add_field(name="👮 Reported Mod", value=f"**{mod_name}**", inline=True)
        embed.add_field(name="📍 Location", value=location, inline=True)
        embed.add_field(name="👁️ Witnesses", value=witnesses, inline=True)
        embed.add_field(name="📝 Reported by", value=f"{user.mention} ({user.id})", inline=True)
        embed.add_field(name="🔒 Confidentiality", value="**ADMIN EYES ONLY**", inline=True)
        embed.add_field(name="⏰ Submitted", value=f"<t:{int(datetime.datetime.now().timestamp())}:F>", inline=True)
        embed.add_field(name="📄 Description", value=description, inline=False)
        
        # Add urgent investigation notice
        embed.add_field(
            name="🚨 URGENT INVESTIGATION REQUIRED",
            value="This report requires immediate admin attention within 24 hours.",
            inline=False
        )
        
        embed.set_footer(text=f"CONFIDENTIAL • Report #{report_number}")
        
        msg = await report_channel.send(embed=embed)

        # Admin investigation notice
        admin_notice = discord.Embed(
            title="⚖️ Confidential Investigation Required",
            description=f"A mod abuse report has been filed. This channel is **admin-only** for confidentiality.",
            color=0xFF0000
        )
        admin_notice.add_field(
            name="📋 Investigation Protocol",
            value="• Review all evidence carefully\n• Interview involved parties\n• Document all findings\n• Take appropriate action\n• Notify reporter of outcome",
            inline=False
        )
        admin_notice.add_field(
            name="⚠️ Confidentiality Notice",
            value="This report contains sensitive information. Maintain strict confidentiality throughout the investigation.",
            inline=False
        )
        
        await report_channel.send(embed=admin_notice)

        # Save to database
        report_data = {
            "channel_id": report_channel.id,
            "user_id": user.id,
            "category": self.category,
            "priority": "high",  # Always high priority
            "is_critical": True,  # Always critical
            "created_at": datetime.datetime.now(),
            "initial_message_id": msg.id,
            "type": "report_mod_abuse",
            "mod_username": mod_name,
            "abuse_location": location,
            "abuse_description": description,
            "witnesses": witnesses,
            "report_number": report_number
        }
        await interaction.client.db.insert_ticket(report_data)

        # Trigger statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_report_created(report_data)

        # Add admin management buttons
        view = interaction.client.get_persistent_ticket_buttons()
        await report_channel.send(view=view)
        
        # Send confirmation (no details for privacy)
        success_embed = discord.Embed(
            title="✅ Mod Abuse Report Submitted",
            description="Your confidential report has been submitted to administrators.",
            color=interaction.client.config.get_color("success")
        )
        success_embed.add_field(name="🚨 Report Number", value=f"#{report_number}", inline=True)
        success_embed.add_field(name="🔒 Confidentiality", value="Admin Eyes Only", inline=True)
        success_embed.add_field(
            name="📋 Next Steps",
            value="Administrators will investigate confidentially and contact you with updates.",
            inline=False
        )
        
        await interaction.response.send_message(embed=success_embed, ephemeral=True)
        
        # Confidential DM
        try:
            dm_embed = discord.Embed(
                title="⚖️ Confidential Report Submitted",
                description=f"Your mod abuse report has been submitted confidentially in **{guild.name}**",
                color=0xFF0000
            )
            dm_embed.add_field(name="Report #", value=report_number, inline=True)
            dm_embed.add_field(name="Status", value="Under Admin Review", inline=True)
            dm_embed.add_field(
                name="⚠️ Important",
                value="Keep this matter confidential while under investigation. You will be contacted with updates.",
                inline=False
            )
            await user.send(embed=dm_embed)
        except:
            pass

        # Immediate admin alert
        admin_role = guild.get_role(interaction.client.config.roles.get("admin"))
        if admin_role:
            alert_embed = discord.Embed(
                title="🚨 URGENT: Mod Abuse Report Filed",
                description=f"Confidential mod abuse report created: {report_channel.mention}",
                color=0xFF0000
            )
            alert_embed.add_field(name="Reporter", value=f"{user.mention} (ID: {user.id})", inline=True)
            alert_embed.add_field(name="Report #", value=report_number, inline=True)
            alert_embed.add_field(name="Accused Mod", value=mod_name, inline=True)
            alert_embed.add_field(
                name="⚠️ CONFIDENTIAL",
                value="Handle with discretion. Immediate admin review required.",
                inline=False
            )
            
            await report_channel.send(f"{admin_role.mention}", embed=alert_embed)

class ReportsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def generate_report_number(self, prefix: str = "RPT") -> str:
        """Generate unique report number"""
        year = datetime.datetime.now().year
        today = datetime.datetime.now().date().isoformat()
        
        # Count today's reports by type
        type_filter = "report_mod_abuse" if prefix == "MOD" else "report_player"
        count_result = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE DATE(created_at) = ? AND type = ?",
            (today, type_filter)
        )
        
        count = count_result["count"] if count_result else 0
        return f"{prefix}-{year}-{count + 1:04d}"

    def has_report_permission(self, user: discord.Member) -> bool:
        """Check if user can create reports"""
        role_priorities = self.bot.config.role_priorities
        return any(user.get_role(int(role_id)) for role_id in role_priorities.keys())

    def get_user_priority(self, user: discord.Member) -> int:
        """Get user's role priority"""
        priority = 0
        role_priorities = self.bot.config.role_priorities
        for role_id_str, prio in role_priorities.items():
            if user.get_role(int(role_id_str)):
                priority = max(priority, prio)
        return priority

    async def get_overall_priority(self, role_prio: int, is_critical: bool) -> str:
        """Calculate overall priority for reports"""
        priorities = await self.bot.db.get_priorities()
        if not priorities:
            return "medium"
        
        # Reports get higher base priority
        base_score = role_prio + 2  # +2 for being a report
        critical_bonus = 5 if is_critical else 0
        total = base_score + critical_bonus
        
        for prio in sorted(priorities, key=lambda x: x["score_threshold"], reverse=True):
            if total >= prio["score_threshold"]:
                return prio["name"]
        
        return priorities[-1]["name"] if priorities else "medium"

    async def create_report_channel(self, guild: discord.Guild, user: discord.Member, channel_name: str) -> discord.TextChannel:
        """Create a standard report channel (staff visible)"""
        category_channel = guild.get_channel(self.bot.config.categories["tickets"])
        
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_messages=True, attach_files=True)
        }
        
        # Add staff permissions
        staff_roles = ["support", "moderator", "admin"]
        for role_name in staff_roles:
            role = guild.get_role(self.bot.config.roles.get(role_name))
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True, 
                    send_messages=True, 
                    read_messages=True,
                    manage_messages=True,
                    attach_files=True
                )
        
        return await guild.create_text_channel(
            channel_name, 
            category=category_channel, 
            overwrites=overwrites,
            topic=f"Player report by {user.display_name} ({user.id})"
        )

    async def create_admin_report_channel(self, guild: discord.Guild, user: discord.Member, channel_name: str) -> discord.TextChannel:
        """Create admin-only report channel for sensitive reports"""
        category_channel = guild.get_channel(self.bot.config.categories["tickets"])
        
        # Admin-only permissions
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_messages=True, attach_files=True)
        }
        
        # Only admins can see mod abuse reports
        admin_role = guild.get_role(self.bot.config.roles.get("admin"))
        if admin_role:
            overwrites[admin_role] = discord.PermissionOverwrite(
                view_channel=True, 
                send_messages=True, 
                read_messages=True,
                manage_messages=True,
                manage_channels=True,
                attach_files=True
            )
        
        return await guild.create_text_channel(
            channel_name, 
            category=category_channel, 
            overwrites=overwrites,
            topic=f"[CONFIDENTIAL] Mod abuse report by {user.display_name} ({user.id})"
        )

    @app_commands.command(name="report_stats", description="View reporting statistics")
    @LicenseValidator.require_feature("reports")
    async def report_stats(self, interaction: discord.Interaction):
        """Show reporting statistics to staff"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("🚫 Staff permissions required.", ephemeral=True)
            return
        
        # Get report statistics
        player_reports = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'report_player'"
        )
        mod_reports = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'report_mod_abuse'"
        )
        
        # Recent reports (last 7 days)
        week_ago = (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat()
        recent_reports = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type LIKE 'report_%' AND created_at > ?",
            (week_ago,)
        )
        
        # Status breakdown
        open_reports = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type LIKE 'report_%' AND status = 'open'"
        )
        resolved_reports = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type LIKE 'report_%' AND status = 'resolved'"
        )
        
        embed = discord.Embed(
            title="📊 Reporting Statistics",
            color=self.bot.config.get_color("primary"),
            timestamp=datetime.datetime.now()
        )
        
        embed.add_field(
            name="📈 Total Reports",
            value=f"Player Reports: **{player_reports['count'] if player_reports else 0}**\n"
                  f"Mod Reports: **{mod_reports['count'] if mod_reports else 0}**",
            inline=True
        )
        
        embed.add_field(
            name="📅 Recent Activity",
            value=f"Last 7 days: **{recent_reports['count'] if recent_reports else 0}**",
            inline=True
        )
        
        embed.add_field(
            name="📋 Status Overview",
            value=f"Open: **{open_reports['count'] if open_reports else 0}**\n"
                  f"Resolved: **{resolved_reports['count'] if resolved_reports else 0}**",
            inline=True
        )
        
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    def is_staff(self, member: discord.Member) -> bool:
        """Check if member is staff"""
        staff_roles = [
            self.bot.config.roles["support"],
            self.bot.config.roles["moderator"], 
            self.bot.config.roles["admin"]
        ]
        return any(member.get_role(role_id) for role_id in staff_roles)

async def setup(bot):
    await bot.add_cog(ReportsCog(bot))