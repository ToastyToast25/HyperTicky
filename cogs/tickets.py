import discord
from discord.ext import commands
from discord import app_commands, ui
import datetime
import io
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class TicketModal(ui.Modal, title="Create Ticket"):
    description = ui.TextInput(
        label="Description", 
        style=discord.TextStyle.paragraph,
        placeholder="Please describe your issue in detail...",
        min_length=10,
        max_length=2000
    )
    is_critical = ui.TextInput(
        label="Is this game-breaking? (yes/no)", 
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
            # Validate inputs
            description = ValidationFramework.validate_ticket_description(self.description.value)
            is_crit = self.is_critical.value.lower().strip() in ["yes", "y", "true", "1"]
            
            await self.create_ticket(interaction, is_crit=is_crit, description=description)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {str(e)}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error creating ticket: {str(e)}", ephemeral=True)

    async def create_ticket(self, interaction: discord.Interaction, is_crit: bool, description: str):
        user = interaction.user
        guild = interaction.guild
        
        # Check permissions
        if not self.cog.has_ticket_permission(user):
            await interaction.response.send_message("🚫 You don't have permission to create tickets.", ephemeral=True)
            return

        # Calculate priority with enhanced system
        role_prio = self.cog.get_user_priority(user)
        priority = await self.cog.get_overall_priority(role_prio, is_crit)
        prio_details = await interaction.client.db.get_priority_details(priority)

        # Create channel with enhanced security
        ticket_channel = await self.cog.create_ticket_channel(
            guild, user, f"ticket-{user.name}-{self.category.lower().replace(' ', '-')}"
        )

        # Generate ticket number
        ticket_number = await self.cog.generate_ticket_number()

        # Create professional embed
        color = interaction.client.config.get_color("primary")
        if prio_details:
            color = prio_details.get("color", color)
            
        embed = discord.Embed(
            title=f"🎫 Ticket #{ticket_number}: {self.category}", 
            description=description, 
            color=color,
            timestamp=datetime.datetime.now()
        )
        embed.add_field(
            name="📊 Priority", 
            value=f"**{priority.capitalize()}** - {prio_details['description'] if prio_details else 'Standard'}",
            inline=True
        )
        embed.add_field(
            name="🚨 Critical Issue", 
            value="✅ Yes" if is_crit else "❌ No",
            inline=True
        )
        embed.add_field(
            name="👤 Created by", 
            value=user.mention,
            inline=True
        )
        
        # Add SLA information
        sla_hours = 24 if priority == "high" else 48 if priority == "medium" else 72
        sla_time = datetime.datetime.now() + datetime.timedelta(hours=sla_hours)
        embed.add_field(
            name="⏰ SLA Target", 
            value=f"<t:{int(sla_time.timestamp())}:R>",
            inline=False
        )
        
        embed.set_footer(text=f"{interaction.client.config.get_footer_text()} • Ticket #{ticket_number}")
        
        msg = await ticket_channel.send(embed=embed)
        
        # Welcome message
        welcome_embed = discord.Embed(
            title="👋 Welcome to Your Support Ticket",
            description=f"{user.mention}, thank you for contacting support! A staff member will assist you shortly.",
            color=interaction.client.config.get_color("success")
        )
        welcome_embed.add_field(
            name="📋 What happens next?",
            value="• Staff will review your ticket\n• You'll receive updates here\n• Feel free to add more details",
            inline=False
        )
        
        if interaction.client.config.is_feature_enabled("faq_system"):
            welcome_embed.add_field(
                name="💡 Quick Help",
                value="Try `/faq <your question>` for instant answers!",
                inline=False
            )
        
        await ticket_channel.send(embed=welcome_embed)

        # Save to database
        ticket_data = {
            "channel_id": ticket_channel.id,
            "user_id": user.id,
            "category": self.category,
            "priority": priority,
            "is_critical": is_crit,
            "created_at": datetime.datetime.now(),
            "initial_message_id": msg.id,
            "type": "ticket",
            "ticket_number": ticket_number
        }
        await interaction.client.db.insert_ticket(ticket_data)

        # Trigger instant statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_ticket_created(ticket_data)

        # Add persistent management buttons
        view = interaction.client.get_persistent_ticket_buttons()
        await ticket_channel.send(view=view)
        
        # Send confirmation
        success_embed = discord.Embed(
            title="✅ Ticket Created Successfully",
            description=f"Your ticket has been created: {ticket_channel.mention}",
            color=interaction.client.config.get_color("success")
        )
        success_embed.add_field(
            name="🎫 Ticket Number", 
            value=f"#{ticket_number}",
            inline=True
        )
        success_embed.add_field(
            name="📊 Priority", 
            value=priority.capitalize(),
            inline=True
        )
        
        await interaction.response.send_message(embed=success_embed, ephemeral=True)
        
        # Send DM notification
        try:
            dm_embed = discord.Embed(
                title="🎫 Ticket Created",
                description=f"Your support ticket has been created in **{guild.name}**",
                color=interaction.client.config.get_color("primary")
            )
            dm_embed.add_field(name="Category", value=self.category, inline=True)
            dm_embed.add_field(name="Ticket #", value=ticket_number, inline=True)
            dm_embed.add_field(name="Priority", value=priority.capitalize(), inline=True)
            dm_embed.add_field(
                name="Direct Link", 
                value=f"[Jump to Ticket]({ticket_channel.jump_url})",
                inline=False
            )
            await user.send(embed=dm_embed)
        except:
            pass  # User might have DMs disabled

        # High priority alert for staff
        if priority == "high" and interaction.client.config.features.get("high_priority_alert", True):
            staff_channel = guild.get_channel(interaction.client.config.channels.get("staff_panel"))
            if staff_channel:
                alert_embed = discord.Embed(
                    title="🚨 High Priority Ticket Alert",
                    description=f"New high priority ticket created: {ticket_channel.mention}",
                    color=0xFF0000
                )
                alert_embed.add_field(name="User", value=user.mention, inline=True)
                alert_embed.add_field(name="Category", value=self.category, inline=True)
                alert_embed.add_field(name="Ticket #", value=ticket_number, inline=True)
                
                # Ping support role
                support_role = guild.get_role(interaction.client.config.roles.get("support"))
                ping_text = f"{support_role.mention}" if support_role else "@Support"
                
                await staff_channel.send(ping_text, embed=alert_embed)

class CategorySelect(ui.Select):
    def __init__(self, cog):
        self.cog = cog
        super().__init__(placeholder="Select a category...", options=[])

    async def callback(self, interaction: discord.Interaction):
        category = self.values[0]
        
        # Route based on category type
        if category == "Report Player":
            if not interaction.client.config.license_manager.can_use_feature("reports"):
                await interaction.response.send_message(
                    "🔒 Player reporting requires Professional license or higher.", 
                    ephemeral=True
                )
                return
            from .reports import ReportPlayerModal
            await interaction.response.send_modal(ReportPlayerModal(category, self.cog))
            
        elif category == "Report Mod Abuse":
            if not interaction.client.config.license_manager.can_use_feature("reports"):
                await interaction.response.send_message(
                    "🔒 Mod abuse reporting requires Professional license or higher.", 
                    ephemeral=True
                )
                return
            from .reports import ReportModAbuseModal
            await interaction.response.send_modal(ReportModAbuseModal(category, self.cog))
            
        else:
            await interaction.response.send_modal(TicketModal(category, self.cog))

class TicketCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.ticket_counter = 0

    async def generate_ticket_number(self) -> str:
        """Generate unique ticket number"""
        # Get current year and count
        year = datetime.datetime.now().year
        
        # Get today's ticket count
        today = datetime.datetime.now().date().isoformat()
        count_result = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE DATE(created_at) = ? AND type = 'ticket'",
            (today,)
        )
        
        count = count_result["count"] if count_result else 0
        return f"TKT-{year}-{count + 1:04d}"

    def has_ticket_permission(self, user: discord.Member) -> bool:
        """Check if user can create tickets"""
        role_priorities = self.bot.config.role_priorities
        return any(user.get_role(int(role_id)) for role_id in role_priorities.keys())

    def get_user_priority(self, user: discord.Member) -> int:
        """Get user's role priority with caching"""
        priority = 0
        role_priorities = self.bot.config.role_priorities
        
        for role_id_str, prio in role_priorities.items():
            if user.get_role(int(role_id_str)):
                priority = max(priority, prio)
        
        return priority

    async def get_overall_priority(self, role_prio: int, is_critical: bool) -> str:
        """Calculate overall priority with enhanced logic"""
        priorities = await self.bot.db.get_priorities()
        if not priorities:
            return "medium"  # Default fallback
        
        # Enhanced priority calculation
        base_score = role_prio
        critical_bonus = 5 if is_critical else 0
        
        # Time-based urgency (during off-hours, increase priority)
        now = datetime.datetime.now()
        if now.hour < 9 or now.hour > 17 or now.weekday() >= 5:  # Outside business hours
            time_bonus = 1
        else:
            time_bonus = 0
        
        total_score = base_score + critical_bonus + time_bonus
        
        # Find matching priority
        for prio in sorted(priorities, key=lambda x: x["score_threshold"], reverse=True):
            if total_score >= prio["score_threshold"]:
                return prio["name"]
        
        # Return lowest priority if no match
        return priorities[-1]["name"] if priorities else "low"

    def is_staff(self, member: discord.Member) -> bool:
        """Check if member is staff"""
        staff_roles = [
            self.bot.config.roles["support"],
            self.bot.config.roles["moderator"], 
            self.bot.config.roles["admin"]
        ]
        return any(member.get_role(role_id) for role_id in staff_roles)

    def is_admin(self, member: discord.Member) -> bool:
        """Check if member is admin"""
        return member.get_role(self.bot.config.roles["admin"]) is not None

    async def create_ticket_channel(self, guild: discord.Guild, user: discord.Member, channel_name: str) -> discord.TextChannel:
        """Create a new ticket channel with enhanced permissions"""
        category_channel = guild.get_channel(self.bot.config.categories["tickets"])
        
        # Enhanced permission system
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(
                view_channel=True, 
                send_messages=True, 
                read_messages=True,
                add_reactions=True,
                attach_files=True,
                read_message_history=True
            )
        }
        
        # Add staff permissions with different levels
        staff_roles = {
            "support": discord.PermissionOverwrite(
                view_channel=True, 
                send_messages=True, 
                read_messages=True,
                manage_messages=True,
                add_reactions=True,
                attach_files=True,
                read_message_history=True
            ),
            "moderator": discord.PermissionOverwrite(
                view_channel=True, 
                send_messages=True, 
                read_messages=True,
                manage_messages=True,
                manage_channels=True,
                add_reactions=True,
                attach_files=True,
                read_message_history=True
            ),
            "admin": discord.PermissionOverwrite(
                view_channel=True, 
                send_messages=True, 
                read_messages=True,
                manage_messages=True,
                manage_channels=True,
                manage_permissions=True,
                add_reactions=True,
                attach_files=True,
                read_message_history=True
            )
        }
        
        for role_name, permissions in staff_roles.items():
            role = guild.get_role(self.bot.config.roles.get(role_name))
            if role:
                overwrites[role] = permissions
        
        return await guild.create_text_channel(
            channel_name, 
            category=category_channel, 
            overwrites=overwrites,
            topic=f"Support ticket for {user.display_name} ({user.id})"
        )

    async def close_channel(self, channel: discord.TextChannel, user: discord.User):
        """Close a ticket channel with enhanced transcript generation"""
        try:
            # Generate comprehensive transcript
            transcript_lines = []
            transcript_lines.append(f"Ticket Transcript - {channel.name}")
            transcript_lines.append(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}")
            transcript_lines.append(f"Channel: #{channel.name} ({channel.id})")
            transcript_lines.append("=" * 50)
            transcript_lines.append("")
            
            message_count = 0
            async for message in channel.history(limit=None, oldest_first=True):
                timestamp = message.created_at.strftime('%Y-%m-%d %H:%M:%S')
                author = f"{message.author.display_name} ({message.author.id})"
                
                transcript_lines.append(f"[{timestamp}] {author}:")
                
                if message.content:
                    # Clean content for transcript
                    content = message.content.replace('\n', '\n    ')
                    transcript_lines.append(f"    {content}")
                
                if message.embeds:
                    for embed in message.embeds:
                        transcript_lines.append(f"    [EMBED] {embed.title or 'Untitled'}")
                        if embed.description:
                            transcript_lines.append(f"    {embed.description}")
                
                if message.attachments:
                    for attachment in message.attachments:
                        transcript_lines.append(f"    [ATTACHMENT] {attachment.filename} ({attachment.url})")
                
                transcript_lines.append("")
                message_count += 1
            
            transcript_lines.append("=" * 50)
            transcript_lines.append(f"Total Messages: {message_count}")
            transcript_lines.append(f"Transcript End")
            
            transcript_content = '\n'.join(transcript_lines)
            
            # Create file
            file = discord.File(
                io.BytesIO(transcript_content.encode('utf-8')), 
                filename=f"transcript-{channel.name}-{datetime.datetime.now().strftime('%Y%m%d')}.txt"
            )
            
            # Send transcript to user
            try:
                embed = discord.Embed(
                    title="🔒 Ticket Closed",
                    description=f"Your support ticket `{channel.name}` has been closed.",
                    color=0x808080,
                    timestamp=datetime.datetime.now()
                )
                embed.add_field(
                    name="📄 Transcript",
                    value="Your complete conversation history is attached.",
                    inline=False
                )
                embed.add_field(
                    name="💬 Need More Help?",
                    value="Feel free to create a new ticket if you need further assistance.",
                    inline=False
                )
                embed.set_footer(text=self.bot.config.get_footer_text())
                
                await user.send(embed=embed, file=file)
            except discord.Forbidden:
                # User has DMs disabled, save transcript to staff channel
                staff_channel = channel.guild.get_channel(self.bot.config.channels.get("staff_panel"))
                if staff_channel:
                    await staff_channel.send(
                        f"📄 Transcript for {user.mention} (DMs disabled):", 
                        file=file
                    )
        
        except Exception as e:
            print(f"Error generating transcript: {e}")
        
        # Update database status
        await self.bot.db.update_ticket_status(channel.id, "closed")
        
        # Move to archive category
        archive_cat = channel.guild.get_channel(self.bot.config.categories["archive"])
        if archive_cat:
            # Remove user permissions but keep staff access
            overwrites = channel.overwrites
            overwrites.pop(user, None)
            
            await channel.edit(
                category=archive_cat, 
                overwrites=overwrites,
                name=f"closed-{channel.name}",
                topic=f"[CLOSED] {channel.topic or 'Archived ticket'}"
            )

    @app_commands.command(name="setup_panel", description="Setup the ticket creation panel")
    @LicenseValidator.require_feature("tickets")
    async def setup_panel(self, interaction: discord.Interaction):
        """Setup enhanced ticket panel"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("🚫 Admin permissions required.", ephemeral=True)
            return
        
        # Get categories from database
        categories = await self.bot.db.get_categories()
        if not categories:
            await interaction.response.send_message("❌ No categories configured. Add categories first.", ephemeral=True)
            return
        
        # Create enhanced embed
        embed = discord.Embed(
            title="🎫 Create Ticket or Report",
            description="Select a category below to create a support ticket or submit a report.",
            color=self.bot.config.get_color("primary")
        )
        
        # Add feature information
        embed.add_field(
            name="📋 Available Categories",
            value=f"• {len(categories)} categories available\n• Automatic priority assignment\n• SLA tracking enabled",
            inline=False
        )
        
        # License-based features
        if self.bot.config.is_feature_enabled("reports"):
            embed.add_field(
                name="🚨 Reports",
                value="Player reports and mod abuse reports available",
                inline=True
            )
        
        if self.bot.config.is_feature_enabled("faq_system"):
            embed.add_field(
                name="💡 Quick Help",
                value="Try `/faq <question>` for instant answers",
                inline=True
            )
        
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        
        # Create view with categories
        view = ui.View()
        select = CategorySelect(self)
        select.options = [
            discord.SelectOption(
                label=cat,
                value=cat,
                description=f"Create a {cat.lower()} ticket"
            ) for cat in categories
        ]
        view.add_item(select)
        
        await interaction.channel.send(embed=embed, view=view)
        await interaction.response.send_message("✅ Enhanced ticket panel created!", ephemeral=True)

    @app_commands.command(name="add_category", description="Add a new ticket category")
    @app_commands.describe(name="Category name")
    @LicenseValidator.require_feature("tickets")
    async def add_category(self, interaction: discord.Interaction, name: str):
        """Add a ticket category with validation"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("🚫 Admin permissions required.", ephemeral=True)
            return
        
        # Validate category name
        try:
            name = ValidationFramework.validate_user_input(name, min_length=2, max_length=50)
        except ValueError as e:
            await interaction.response.send_message(f"❌ Invalid category name: {e}", ephemeral=True)
            return
        
        # Check for reserved names
        reserved_names = ["Report Player", "Report Mod Abuse"]
        if name in reserved_names:
            await interaction.response.send_message("❌ Cannot add reserved category names.", ephemeral=True)
            return
        
        if await self.bot.db.add_category(name):
            embed = discord.Embed(
                title="✅ Category Added",
                description=f"Category **{name}** has been added successfully.",
                color=self.bot.config.get_color("success")
            )
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("❌ Category already exists.", ephemeral=True)

    @app_commands.command(name="remove_category", description="Remove a ticket category")
    @app_commands.describe(name="Category name")
    @LicenseValidator.require_feature("tickets")
    async def remove_category(self, interaction: discord.Interaction, name: str):
        """Remove a ticket category with protection"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("🚫 Admin permissions required.", ephemeral=True)
            return
        
        # Protect reserved categories
        reserved_names = ["Report Player", "Report Mod Abuse"]
        if name in reserved_names:
            await interaction.response.send_message("❌ Cannot remove reserved category names.", ephemeral=True)
            return
        
        if await self.bot.db.remove_category(name):
            embed = discord.Embed(
                title="✅ Category Removed",
                description=f"Category **{name}** has been removed successfully.",
                color=self.bot.config.get_color("success")
            )
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("❌ Category not found.", ephemeral=True)

    @app_commands.command(name="set_priority", description="Change ticket priority")
    @app_commands.describe(priority="New priority level", reason="Reason for change")
    async def set_priority(self, interaction: discord.Interaction, priority: str, reason: str = "Manual adjustment"):
        """Change ticket priority with audit trail"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("🚫 Staff permissions required.", ephemeral=True)
            return
        
        # Must be in a ticket channel
        if not interaction.channel.name.startswith("ticket-"):
            await interaction.response.send_message("❌ This command can only be used in ticket channels.", ephemeral=True)
            return
        
        # Validate priority
        valid_priorities = await self.bot.db.get_priorities()
        priority_names = [p["name"] for p in valid_priorities]
        
        if priority.lower() not in priority_names:
            await interaction.response.send_message(
                f"❌ Invalid priority. Valid options: {', '.join(priority_names)}",
                ephemeral=True
            )
            return
        
        # Update priority
        if await self.bot.db.update_ticket_priority(interaction.channel.id, priority.lower()):
            embed = discord.Embed(
                title="📊 Priority Updated",
                description=f"Ticket priority changed to **{priority.capitalize()}**",
                color=self.bot.config.get_color("warning")
            )
            embed.add_field(name="Changed by", value=interaction.user.mention, inline=True)
            embed.add_field(name="Reason", value=reason, inline=True)
            embed.set_footer(text=f"Priority changed at {datetime.datetime.now().strftime('%H:%M')}")
            
            await interaction.response.send_message(embed=embed)
            
            # Trigger statistics update
            if hasattr(self.bot, 'stats_events'):
                ticket_data = await self.bot.db.get_ticket(interaction.channel.id)
                if ticket_data:
                    await self.bot.stats_events.on_ticket_priority_changed({
                        **ticket_data,
                        "new_priority": priority.lower(),
                        "changed_by": interaction.user.id,
                        "reason": reason
                    })
        else:
            await interaction.response.send_message("❌ Failed to update priority.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Enhanced message handling with statistics updates"""
        # Skip bot messages
        if message.author.bot:
            return
        
        # Check if this is a ticket/report/application/suggestion channel
        channel_prefixes = ("ticket-", "application-", "report-", "suggestion-")
        if not message.channel.name.startswith(channel_prefixes):
            return
        
        # Get ticket data
        ticket_data = await self.bot.db.get_ticket(message.channel.id)
        if not ticket_data:
            return
        
        try:
            user = await self.bot.fetch_user(ticket_data["user_id"])
            ticket_type = ticket_data.get("type", "ticket")
            type_display = ticket_type.replace("_", " ").title()
            
            # Handle staff responses
            if self.is_staff(message.author) and ticket_data["status"] == "open":
                # Update read timestamp if first staff response
                await self.bot.db.update_read_at(message.channel.id)
                
                # Notify user of staff response
                try:
                    embed = discord.Embed(
                        title="💬 Staff Response",
                        description=f"A staff member has responded to your {type_display.lower()}.",
                        color=self.bot.config.get_color("primary")
                    )
                    embed.add_field(
                        name="Direct Link",
                        value=f"[Jump to Response]({message.jump_url})",
                        inline=False
                    )
                    await user.send(embed=embed)
                except:
                    pass  # User might have DMs disabled
                
                # Trigger statistics update for response time
                if hasattr(self.bot, 'stats_events'):
                    await self.bot.stats_events.on_staff_response({
                        **ticket_data,
                        "staff_id": message.author.id,
                        "response_time": datetime.datetime.now().isoformat()
                    })
            
            # Handle user follow-ups
            elif message.author.id == ticket_data["user_id"]:
                # Update last activity
                await self.bot.db.execute(
                    "UPDATE tickets SET last_activity = ? WHERE channel_id = ?",
                    (datetime.datetime.now().isoformat(), message.channel.id)
                )
                
        except Exception as e:
            print(f"Error handling message in {message.channel}: {e}")

async def setup(bot):
    # Initialize default categories and priorities
    categories = await bot.db.get_categories()
    if not categories:
        for cat in bot.config.default_ticket_categories:
            await bot.db.add_category(cat)
    
    priorities = await bot.db.get_priorities()
    if not priorities:
        for prio in bot.config.default_priorities:
            color = int(prio["color"].lstrip('#'), 16)
            await bot.db.add_priority(
                prio["name"], 
                prio["description"], 
                color, 
                prio["score_threshold"]
            )
    
    await bot.add_cog(TicketCog(bot))