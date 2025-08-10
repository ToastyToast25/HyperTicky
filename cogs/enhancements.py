import discord
from discord.ext import commands, tasks
from discord import app_commands, ui
import datetime
import asyncio
import os
from pathlib import Path
from typing import Dict, List, Optional
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class CogSelectView(ui.View):
    def __init__(self, cog_instance, action: str):
        super().__init__(timeout=300)
        self.cog = cog_instance
        self.action = action
        self.add_cog_select()
    
    def add_cog_select(self):
        """Add select menu with available cogs"""
        options = []
        
        if self.action in ["reload", "unload"]:
            # Show loaded cogs
            for cog_name, cog_obj in self.cog.bot.cogs.items():
                module_name = cog_obj.__module__.split('.')[-1]
                options.append(discord.SelectOption(
                    label=cog_name,
                    value=module_name,
                    description=f"Module: {module_name}"
                ))
        
        elif self.action == "load":
            # Show available cog files that aren't loaded
            cogs_dir = Path("cogs")
            loaded_modules = {cog.__module__.split('.')[-1] for cog in self.cog.bot.cogs.values()}
            
            for file in cogs_dir.glob("*.py"):
                if file.stem.startswith("__"):
                    continue
                if file.stem not in loaded_modules:
                    options.append(discord.SelectOption(
                        label=f"{file.stem} (Not Loaded)",
                        value=file.stem,
                        description=f"File: {file.name}"
                    ))
        
        if not options:
            # Add a placeholder if no options
            options.append(discord.SelectOption(
                label="No cogs available",
                value="none",
                description="No cogs available for this action"
            ))
        
        select = ui.Select(
            placeholder=f"Select a cog to {self.action}...",
            options=options[:25],  # Discord limit
            custom_id=f"cog_select_{self.action}"
        )
        select.callback = self.cog_selected
        self.add_item(select)
    
    async def cog_selected(self, interaction: discord.Interaction):
        """Handle cog selection"""
        if interaction.data["values"][0] == "none":
            await interaction.response.send_message("No cogs available for this action.", ephemeral=True)
            return
        
        cog_name = interaction.data["values"][0]
        extension_name = f"cogs.{cog_name}"
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            if self.action == "reload":
                await self.cog.bot.reload_extension(extension_name)
                await interaction.followup.send(f"✅ Successfully reloaded: **{cog_name}**")
                
            elif self.action == "unload":
                await self.cog.bot.unload_extension(extension_name)
                await interaction.followup.send(f"✅ Successfully unloaded: **{cog_name}**")
                
            elif self.action == "load":
                await self.cog.bot.load_extension(extension_name)
                await interaction.followup.send(f"✅ Successfully loaded: **{cog_name}**")
                
        except commands.ExtensionNotLoaded:
            await interaction.followup.send(f"❌ Cog **{cog_name}** is not currently loaded.")
        except commands.ExtensionNotFound:
            await interaction.followup.send(f"❌ Could not find cog file: `cogs/{cog_name}.py`")
        except commands.ExtensionFailed as e:
            await interaction.followup.send(f"❌ Failed to {self.action} **{cog_name}**:\n```{str(e.original)[:1500]}```")
        except Exception as e:
            await interaction.followup.send(f"❌ Unexpected error with **{cog_name}**:\n```{str(e)[:1500]}```")

class EnhancementsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.auto_close_tickets.start()
        self.ticket_counter = 0
        
        # Load canned responses from database
        self.canned_responses: Dict[str, str] = {}
        asyncio.create_task(self.load_canned_responses())

    def cog_unload(self):
        self.auto_close_tickets.cancel()

    async def load_canned_responses(self):
        """Load canned responses from database"""
        await self.bot.wait_until_ready()
        try:
            # Create canned responses table if it doesn't exist
            await self.bot.db.execute("""
                CREATE TABLE IF NOT EXISTS canned_responses (
                    name TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    created_by INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Load existing responses
            responses = await self.bot.db.fetchall("SELECT name, content FROM canned_responses")
            self.canned_responses = {row["name"]: row["content"] for row in responses}
            
            # Add default responses if none exist
            if not self.canned_responses:
                await self.add_default_responses()
                
        except Exception as e:
            print(f"Error loading canned responses: {e}")

    async def add_default_responses(self):
        """Add default canned responses"""
        defaults = {
            "welcome": "Thank you for contacting support! We've received your ticket and will respond as soon as possible.",
            "investigating": "We're currently investigating this issue. We'll update you with our findings shortly.",
            "need_info": "To better assist you, could you please provide more details about the issue you're experiencing?",
            "resolved": "This issue has been resolved. If you continue to experience problems, please let us know!",
            "closing": "We're closing this ticket as it appears to be resolved. Feel free to create a new ticket if you need further assistance.",
            "escalated": "Your ticket has been escalated to our senior support team for further review.",
            "server_restart": "We're performing a server restart to resolve this issue. This should take approximately 5-10 minutes.",
            "known_issue": "This is a known issue that our development team is working on. We'll notify you once it's fixed.",
            "license_upgrade": "This feature requires a higher license tier. Please visit https://hyperticky.com/upgrade to unlock premium features.",
            "trial_limit": "You've reached your trial usage limit. Upgrade to continue using this feature without restrictions."
        }
        
        for name, content in defaults.items():
            await self.bot.db.execute(
                "INSERT OR IGNORE INTO canned_responses (name, content, created_by) VALUES (?, ?, ?)",
                (name, content, self.bot.user.id)
            )
        
        await self.load_canned_responses()  # Reload

    @tasks.loop(hours=24)
    async def auto_close_tickets(self):
        """Auto-close inactive tickets - Professional feature"""
        # Check license for auto-close feature
        if not self.bot.config.license_manager.can_use_feature("auto_close"):
            return
            
        try:
            # Get auto-close days from config (trial gets less time)
            close_days = self.bot.config.features.get("auto_close_days", 7)
            tier = self.bot.config.license_manager.get_license_tier()
            
            # Trial mode gets shorter auto-close period
            if tier == "trial":
                close_days = min(close_days, 3)
            
            cutoff_date = (datetime.datetime.now() - datetime.timedelta(days=close_days)).isoformat()
            
            # Find inactive tickets
            query = """
                SELECT channel_id, user_id, type 
                FROM tickets 
                WHERE status = 'open' 
                AND created_at < ? 
                AND (read_at IS NULL OR read_at < ?)
            """
            
            inactive_tickets = await self.bot.db.fetchall(query, (cutoff_date, cutoff_date))
            
            for ticket in inactive_tickets:
                try:
                    channel = self.bot.get_channel(ticket["channel_id"])
                    if channel:
                        # Check if there are recent messages
                        has_recent_activity = False
                        async for message in channel.history(limit=50):
                            if (datetime.datetime.now() - message.created_at).days < close_days:
                                has_recent_activity = True
                                break
                        
                        if not has_recent_activity:
                            # Send auto-close warning
                            embed = discord.Embed(
                                title="⏰ Ticket Auto-Close Notice",
                                description=f"This ticket has been inactive for {close_days} days and will be automatically closed in 24 hours.\nReply to this ticket to keep it open.",
                                color=0xFFAA00
                            )
                            embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
                            await channel.send(embed=embed)
                            
                            # Schedule actual closure
                            await asyncio.sleep(86400)  # 24 hours
                            
                            # Double-check if still inactive
                            recent_messages = [m async for m in channel.history(limit=5)]
                            if not any((datetime.datetime.now() - m.created_at).days < 1 for m in recent_messages):
                                await self.auto_close_ticket(channel, ticket["user_id"])
                
                except Exception as e:
                    print(f"Error processing auto-close for ticket {ticket['channel_id']}: {e}")
                    
        except Exception as e:
            print(f"Error in auto_close_tickets task: {e}")

    async def auto_close_ticket(self, channel: discord.TextChannel, user_id: int):
        """Close a ticket automatically"""
        try:
            # Update database
            await self.bot.db.update_ticket_status(channel.id, "closed")
            
            # Send closure message
            embed = discord.Embed(
                title="🔒 Ticket Automatically Closed",
                description="This ticket has been automatically closed due to inactivity.",
                color=0x808080
            )
            embed.add_field(
                name="💡 Need More Help?",
                value="Create a new ticket if you need further assistance.",
                inline=False
            )
            embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
            
            await channel.send(embed=embed)
            
            # Generate transcript and move to archive
            user = await self.bot.fetch_user(user_id)
            if user:
                # Use the close_channel method from tickets cog
                tickets_cog = self.bot.get_cog("TicketCog")
                if tickets_cog:
                    await tickets_cog.close_channel(channel, user)
                    
        except Exception as e:
            print(f"Error auto-closing ticket: {e}")

    @auto_close_tickets.before_loop
    async def before_auto_close(self):
        await self.bot.wait_until_ready()

    async def get_next_ticket_number(self) -> str:
        """Generate next ticket number"""
        # Get current year
        year = datetime.datetime.now().year
        
        # Get count of tickets created this year
        count_result = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE created_at LIKE ?",
            (f"{year}%",)
        )
        
        count = count_result["count"] if count_result else 0
        return f"TKT-{year}-{count + 1:04d}"

    def is_admin(self, member: discord.Member) -> bool:
        """Check if member is admin"""
        return member.get_role(self.bot.config.roles["admin"]) is not None

    def is_staff(self, member: discord.Member) -> bool:
        """Check if member is staff"""
        staff_roles = [
            self.bot.config.roles["support"],
            self.bot.config.roles["moderator"], 
            self.bot.config.roles["admin"]
        ]
        return any(member.get_role(role_id) for role_id in staff_roles)

    # Commercial Canned Responses Commands
    @app_commands.command(name="response", description="Send a canned response")
    @app_commands.describe(name="Response name")
    @LicenseValidator.require_feature("canned_responses")
    async def send_response(self, interaction: discord.Interaction, name: str):
        """Send a canned response - Professional feature"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("🚫 You need staff permissions to use canned responses.", ephemeral=True)
            return
        
        if name not in self.canned_responses:
            available = ", ".join(list(self.canned_responses.keys())[:10])
            embed = discord.Embed(
                title="❌ Response Not Found",
                description=f"Response '{name}' not found.",
                color=self.bot.config.get_color("error")
            )
            embed.add_field(
                name="Available Responses",
                value=available or "None configured",
                inline=False
            )
            embed.add_field(
                name="💡 Need More?",
                value="Use `/add_response` to create new canned responses.",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        content = self.canned_responses[name]
        embed = discord.Embed(
            description=content,
            color=self.bot.config.get_color("success"),
            timestamp=datetime.datetime.now()
        )
        embed.set_footer(text=f"Canned response: {name} | Staff: {interaction.user.display_name}")
        
        await interaction.response.send_message(embed=embed)
        
        # Log usage for analytics
        await self.bot.config.license_manager.report_usage(
            "canned_response_used",
            {
                "response_name": name,
                "staff_id": interaction.user.id,
                "channel_id": interaction.channel.id
            }
        )

    @app_commands.command(name="add_response", description="Add a new canned response")
    @app_commands.describe(name="Response name", content="Response content")
    @LicenseValidator.require_feature("canned_responses")
    async def add_response(self, interaction: discord.Interaction, name: str, content: str):
        """Add a new canned response - Admin only"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ You need admin permissions to add responses.", ephemeral=True)
            return
        
        try:
            # Validate inputs
            name = ValidationFramework.validate_user_input(name, min_length=2, max_length=50)
            content = ValidationFramework.validate_user_input(content, min_length=10, max_length=2000)
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {e}", ephemeral=True)
            return
        
        # Add to database
        await self.bot.db.execute(
            "INSERT OR REPLACE INTO canned_responses (name, content, created_by) VALUES (?, ?, ?)",
            (name, content, interaction.user.id)
        )
        
        # Update cache
        self.canned_responses[name] = content
        
        embed = discord.Embed(
            title="✅ Canned Response Added",
            description=f"Response **{name}** has been added successfully.",
            color=self.bot.config.get_color("success")
        )
        embed.add_field(name="Usage", value=f"`/response {name}`", inline=False)
        embed.add_field(name="Content Preview", value=content[:200] + "..." if len(content) > 200 else content, inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="list_responses", description="List all canned responses")
    @LicenseValidator.require_feature("canned_responses")
    async def list_responses(self, interaction: discord.Interaction):
        """List all available canned responses"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ You need staff permissions to view responses.", ephemeral=True)
            return
        
        if not self.canned_responses:
            embed = discord.Embed(
                title="📝 No Canned Responses",
                description="No canned responses available. Admins can add them using `/add_response`.",
                color=self.bot.config.get_color("warning")
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        embed = discord.Embed(
            title="📝 Available Canned Responses",
            color=self.bot.config.get_color("primary")
        )
        
        # Group responses by type for better organization
        response_items = list(self.canned_responses.items())
        for i in range(0, len(response_items), 3):  # Show 3 per field
            field_responses = response_items[i:i+3]
            field_content = ""
            
            for name, content in field_responses:
                preview = content[:80] + "..." if len(content) > 80 else content
                field_content += f"**`{name}`**\n{preview}\n\n"
            
            embed.add_field(
                name=f"Responses {i+1}-{min(i+3, len(response_items))}",
                value=field_content,
                inline=True
            )
        
        embed.add_field(
            name="💡 Usage",
            value="Use `/response <name>` to send a canned response",
            inline=False
        )
        embed.set_footer(text=f"{len(self.canned_responses)} total responses available")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="remove_response", description="Remove a canned response")
    @app_commands.describe(name="Response name to remove")
    @LicenseValidator.require_feature("canned_responses")
    async def remove_response(self, interaction: discord.Interaction, name: str):
        """Remove a canned response - Admin only"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ You need admin permissions to remove responses.", ephemeral=True)
            return
        
        if name not in self.canned_responses:
            await interaction.response.send_message(f"❌ Response '{name}' not found.", ephemeral=True)
            return
        
        # Remove from database
        await self.bot.db.execute("DELETE FROM canned_responses WHERE name = ?", (name,))
        
        # Remove from cache
        del self.canned_responses[name]
        
        embed = discord.Embed(
            title="✅ Response Removed",
            description=f"Canned response **{name}** has been removed.",
            color=self.bot.config.get_color("success")
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # Quick Stats Command
    @app_commands.command(name="quick_stats", description="Get quick ticket statistics")
    @LicenseValidator.require_feature("basic_stats")
    async def quick_stats(self, interaction: discord.Interaction):
        """Show quick statistics"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ You need staff permissions to view statistics.", ephemeral=True)
            return
        
        # Get today's stats
        today = datetime.datetime.now().date().isoformat()
        
        today_tickets = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE created_at LIKE ?",
            (f"{today}%",)
        )
        
        open_tickets = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE status = 'open'"
        )
        
        resolved_today = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE status = 'resolved' AND read_at LIKE ?",
            (f"{today}%",)
        )
        
        # License-based stats
        embed = discord.Embed(
            title="📊 Quick Stats",
            color=self.bot.config.get_color("primary")
        )
        embed.add_field(name="Today's Tickets", value=today_tickets["count"] if today_tickets else 0, inline=True)
        embed.add_field(name="Open Tickets", value=open_tickets["count"] if open_tickets else 0, inline=True)
        embed.add_field(name="Resolved Today", value=resolved_today["count"] if resolved_today else 0, inline=True)
        
        # Add license info
        license_info = self.bot.config.license_manager.get_license_info()
        tier = license_info['tier'].upper()
        embed.add_field(
            name="📜 License",
            value=f"{tier} Tier",
            inline=True
        )
        
        if self.bot.config.license_manager.can_use_feature("advanced_stats"):
            # Show advanced stats for higher tiers
            avg_response = await self.bot.db.fetchone(
                "SELECT AVG(julianday(read_at) - julianday(created_at)) * 24 as avg_hours FROM tickets WHERE read_at IS NOT NULL"
            )
            if avg_response and avg_response["avg_hours"]:
                embed.add_field(
                    name="Avg Response Time",
                    value=f"{avg_response['avg_hours']:.1f} hours",
                    inline=True
                )
        
        embed.add_field(
            name="💡 More Stats",
            value="Use `/ticket_stats` for detailed statistics",
            inline=False
        )
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # Enhanced Cog Management Commands
    @app_commands.command(name="reload_all_cogs", description="Reload all currently loaded cogs")
    async def reload_all_cogs(self, interaction: discord.Interaction):
        """Reload all cogs at once - Admin only"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        cog_list = list(self.bot.cogs.items())  # Get list to avoid dict change during iteration
        success_count = 0
        failed_count = 0
        failures = []
        
        for cog_name, cog_obj in cog_list:
            try:
                module_name = cog_obj.__module__
                await self.bot.reload_extension(module_name)
                success_count += 1
            except Exception as e:
                failed_count += 1
                failures.append(f"**{cog_name}**: {str(e)[:100]}")
        
        # Create result embed
        embed = discord.Embed(
            title="🔄 Reload All Cogs Results",
            color=self.bot.config.get_color("success") if failed_count == 0 else self.bot.config.get_color("warning")
        )
        embed.add_field(name="✅ Successfully Reloaded", value=success_count, inline=True)
        embed.add_field(name="❌ Failed", value=failed_count, inline=True)
        embed.add_field(name="📊 Total", value=len(cog_list), inline=True)
        
        if failures:
            failure_text = "\n".join(failures[:10])  # Show first 10 failures
            if len(failures) > 10:
                failure_text += f"\n... and {len(failures) - 10} more"
            embed.add_field(name="Failures", value=failure_text, inline=False)
        
        embed.set_footer(text=f"Reload completed at {datetime.datetime.now().strftime('%H:%M:%S')}")
        
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="manage_cogs", description="Interactive cog management")
    @app_commands.describe(action="What action to perform on cogs")
    @app_commands.choices(action=[
        app_commands.Choice(name="Reload Cog", value="reload"),
        app_commands.Choice(name="Load Cog", value="load"),
        app_commands.Choice(name="Unload Cog", value="unload")
    ])
    async def manage_cogs(self, interaction: discord.Interaction, action: str):
        """Interactive cog management with dropdown selection"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        view = CogSelectView(self, action)
        
        embed = discord.Embed(
            title=f"🔧 {action.title()} Cog",
            description=f"Select a cog to {action} from the dropdown below:",
            color=self.bot.config.get_color("primary")
        )
        
        if action == "reload":
            embed.add_field(name="ℹ️ Info", value="Reloading updates the cog with any file changes", inline=False)
        elif action == "load":
            embed.add_field(name="ℹ️ Info", value="Loading enables a cog that's currently disabled", inline=False)
        elif action == "unload":
            embed.add_field(name="⚠️ Warning", value="Unloading will disable the cog and its commands", inline=False)
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="sync_commands", description="Manually sync slash commands")
    async def sync_commands(self, interaction: discord.Interaction):
        """Manually sync all slash commands"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Sync to current guild
            synced = await self.bot.tree.sync(guild=discord.Object(id=self.bot.config.guild_id))
            
            embed = discord.Embed(
                title="🔄 Command Sync Complete",
                color=self.bot.config.get_color("success")
            )
            embed.add_field(name="Commands Synced", value=len(synced), inline=True)
            embed.add_field(name="Guild", value=interaction.guild.name, inline=True)
            
            # Show command names (first 10)
            if synced:
                command_names = [cmd.name for cmd in synced[:10]]
                commands_text = ", ".join(command_names)
                if len(synced) > 10:
                    commands_text += f", ... (+{len(synced) - 10} more)"
                embed.add_field(name="Commands", value=commands_text, inline=False)
            
            embed.set_footer(text=f"Synced at {datetime.datetime.now().strftime('%H:%M:%S')}")
            
            await interaction.followup.send(embed=embed)
            
        except Exception as e:
            await interaction.followup.send(f"❌ Sync failed: {e}")

    @app_commands.command(name="status", description="Quick bot status overview")
    async def status(self, interaction: discord.Interaction):
        """Quick overview of bot status with license info"""
        embed = discord.Embed(
            title="🤖 HyperTicky Pro Status",
            color=self.bot.config.get_color("primary")
        )
        
        # Basic info
        embed.add_field(name="🟢 Online", value=f"Latency: {round(self.bot.latency * 1000)}ms", inline=True)
        embed.add_field(name="🏠 Guilds", value=len(self.bot.guilds), inline=True)
        embed.add_field(name="👥 Users", value=len(self.bot.users), inline=True)
        
        # License information
        license_info = self.bot.config.license_manager.get_license_info()
        tier = license_info['tier'].upper()
        valid = "✅" if license_info['valid'] else "❌"
        embed.add_field(name="📜 License", value=f"{valid} {tier}", inline=True)
        
        if license_info['valid'] and license_info['expires_in_days'] < 999999:
            embed.add_field(name="⏰ Expires", value=f"{license_info['expires_in_days']} days", inline=True)
        
        # Cogs and commands
        embed.add_field(name="🔧 Cogs", value=len(self.bot.cogs), inline=True)
        embed.add_field(name="⚡ Commands", value=len([cmd for cmd in self.bot.tree.get_commands()]), inline=True)
        
        # Memory (if psutil available)
        try:
            import psutil
            memory_mb = psutil.Process().memory_info().rss / 1024 / 1024
            embed.add_field(name="💾 Memory", value=f"{memory_mb:.1f} MB", inline=True)
        except:
            embed.add_field(name="💾 Memory", value="N/A", inline=True)
        
        # Database status
        try:
            await self.bot.db.fetchone("SELECT 1")
            embed.add_field(name="🗄️ Database", value="✅ Connected", inline=True)
        except:
            embed.add_field(name="🗄️ Database", value="❌ Error", inline=True)
        
        embed.set_footer(text=f"HyperTicky Pro v2.0 • Bot ID: {self.bot.user.id}")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # Commercial Rate Limiting Implementation
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        """Apply enhanced rate limiting to interactions"""
        if not interaction.data or interaction.data.get("type") != 2:  # Not a component interaction
            return
        
        # Check if this is a ticket creation interaction
        custom_id = str(interaction.data.get("custom_id", "")).lower()
        if "ticket" in custom_id or "suggestion" in custom_id or "application" in custom_id:
            user_id = interaction.user.id
            now = datetime.datetime.now()
            
            # Get rate limits based on license tier
            tier = self.bot.config.license_manager.get_license_tier()
            
            # Rate limits by tier
            rate_limits = {
                "trial": {"tickets": 2, "window": 300},      # 2 per 5 minutes
                "basic": {"tickets": 3, "window": 300},      # 3 per 5 minutes
                "professional": {"tickets": 5, "window": 300}, # 5 per 5 minutes
                "enterprise": {"tickets": 10, "window": 300}  # 10 per 5 minutes
            }
            
            limits = rate_limits.get(tier, rate_limits["trial"])
            window_start = now - datetime.timedelta(seconds=limits["window"])
            
            # Check recent interactions from this user
            recent_count = await self.bot.db.fetchone(
                "SELECT COUNT(*) as count FROM tickets WHERE user_id = ? AND created_at > ?",
                (user_id, window_start.isoformat())
            )
            
            if recent_count and recent_count["count"] >= limits["tickets"]:
                embed = discord.Embed(
                    title="⏰ Rate Limited",
                    description=f"You can create {limits['tickets']} tickets per {limits['window']//60} minutes.",
                    color=self.bot.config.get_color("error")
                )
                embed.add_field(
                    name="Current License",
                    value=f"{tier.title()} Tier",
                    inline=True
                )
                
                if tier in ["trial", "basic"]:
                    embed.add_field(
                        name="💎 Upgrade for Higher Limits",
                        value="[View Pricing](https://hyperticky.com/upgrade)",
                        inline=True
                    )
                
                embed.add_field(
                    name="⏰ Try Again",
                    value=f"<t:{int((now + datetime.timedelta(seconds=limits['window'])).timestamp())}:R>",
                    inline=False
                )
                
                try:
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                except:
                    pass  # Interaction might have been handled already

    # Advanced Automation Features
    @app_commands.command(name="auto_assign", description="Automatically assign tickets to available staff")
    @app_commands.describe(enabled="Enable/disable auto-assignment")
    @LicenseValidator.require_feature("auto_assignment")
    async def auto_assign(self, interaction: discord.Interaction, enabled: bool):
        """Configure automatic ticket assignment - Professional feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        # Store setting in database
        await self.bot.db.execute(
            "INSERT OR REPLACE INTO bot_settings (key, value) VALUES (?, ?)",
            ("auto_assign_enabled", str(enabled))
        )
        
        status = "enabled" if enabled else "disabled"
        embed = discord.Embed(
            title="🤖 Auto-Assignment Configuration",
            description=f"Automatic ticket assignment has been **{status}**.",
            color=self.bot.config.get_color("success")
        )
        
        if enabled:
            embed.add_field(
                name="📋 How it works",
                value="• New tickets will be automatically assigned to available staff\n• Load balancing based on current ticket count\n• Priority given to support role members",
                inline=False
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="escalation_rules", description="Configure automatic ticket escalation")
    @app_commands.describe(hours="Hours before auto-escalation", priority="Minimum priority for escalation")
    @LicenseValidator.require_feature("auto_escalation")
    async def escalation_rules(self, interaction: discord.Interaction, hours: int, priority: str = "high"):
        """Configure auto-escalation rules - Enterprise feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        if hours < 1 or hours > 168:  # 1 hour to 1 week
            await interaction.response.send_message("❌ Hours must be between 1 and 168 (1 week).", ephemeral=True)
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
        
        # Store escalation rules
        await self.bot.db.execute(
            "INSERT OR REPLACE INTO bot_settings (key, value) VALUES (?, ?)",
            ("escalation_hours", str(hours))
        )
        await self.bot.db.execute(
            "INSERT OR REPLACE INTO bot_settings (key, value) VALUES (?, ?)",
            ("escalation_priority", priority.lower())
        )
        
        embed = discord.Embed(
            title="⚡ Escalation Rules Updated",
            description="Automatic escalation has been configured.",
            color=self.bot.config.get_color("success")
        )
        embed.add_field(name="⏰ Escalation Time", value=f"{hours} hours", inline=True)
        embed.add_field(name="📊 Minimum Priority", value=priority.title(), inline=True)
        embed.add_field(
            name="📋 What happens",
            value="Tickets meeting these criteria will be automatically escalated to senior staff.",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # Bulk Operations
    @app_commands.command(name="bulk_close", description="Bulk close resolved tickets")
    @app_commands.describe(days="Close tickets resolved more than X days ago")
    @LicenseValidator.require_feature("bulk_operations")
    async def bulk_close(self, interaction: discord.Interaction, days: int = 7):
        """Bulk close resolved tickets - Professional feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        if days < 1 or days > 90:
            await interaction.response.send_message("❌ Days must be between 1 and 90.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        cutoff_date = (datetime.datetime.now() - datetime.timedelta(days=days)).isoformat()
        
        # Find tickets to close
        tickets_to_close = await self.bot.db.fetchall(
            "SELECT channel_id, user_id FROM tickets WHERE status = 'resolved' AND read_at < ?",
            (cutoff_date,)
        )
        
        if not tickets_to_close:
            await interaction.followup.send(f"✅ No resolved tickets older than {days} days found.")
            return
        
        closed_count = 0
        failed_count = 0
        
        for ticket in tickets_to_close:
            try:
                channel = self.bot.get_channel(ticket["channel_id"])
                if channel:
                    user = await self.bot.fetch_user(ticket["user_id"])
                    tickets_cog = self.bot.get_cog("TicketCog")
                    if tickets_cog and user:
                        await tickets_cog.close_channel(channel, user)
                        closed_count += 1
                    else:
                        failed_count += 1
                else:
                    # Channel doesn't exist, just update database
                    await self.bot.db.update_ticket_status(ticket["channel_id"], "closed")
                    closed_count += 1
            except Exception as e:
                print(f"Error bulk closing ticket {ticket['channel_id']}: {e}")
                failed_count += 1
        
        embed = discord.Embed(
            title="📦 Bulk Close Complete",
            color=self.bot.config.get_color("success")
        )
        embed.add_field(name="✅ Closed", value=closed_count, inline=True)
        embed.add_field(name="❌ Failed", value=failed_count, inline=True)
        embed.add_field(name="📊 Total Processed", value=len(tickets_to_close), inline=True)
        
        await interaction.followup.send(embed=embed)

    # Advanced Analytics Preview
    @app_commands.command(name="response_analytics", description="View staff response time analytics")
    @LicenseValidator.require_feature("advanced_analytics")
    async def response_analytics(self, interaction: discord.Interaction):
        """View response time analytics - Enterprise feature"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Get response time data
        query = """
            SELECT 
                resolved_by,
                AVG(julianday(read_at) - julianday(created_at)) * 24 as avg_hours,
                COUNT(*) as ticket_count
            FROM tickets 
            WHERE read_at IS NOT NULL AND resolved_by IS NOT NULL
            GROUP BY resolved_by
            ORDER BY avg_hours ASC
            LIMIT 10
        """
        
        analytics = await self.bot.db.fetchall(query)
        
        if not analytics:
            await interaction.response.send_message("📊 No response time data available yet.", ephemeral=True)
            return
        
        embed = discord.Embed(
            title="📈 Response Time Analytics",
            description="Average response times by staff member",
            color=self.bot.config.get_color("primary")
        )
        
        for data in analytics:
            try:
                user = await self.bot.fetch_user(data["resolved_by"])
                name = user.display_name if user else f"User {data['resolved_by']}"
                
                embed.add_field(
                    name=name,
                    value=f"**{data['avg_hours']:.1f}h** avg\n{data['ticket_count']} tickets",
                    inline=True
                )
            except:
                continue
        
        embed.set_footer(text="Enterprise Analytics • HyperTicky Pro")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    # Create additional tables for enhanced features
    await bot.db.execute("""
        CREATE TABLE IF NOT EXISTS bot_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    await bot.add_cog(EnhancementsCog(bot))