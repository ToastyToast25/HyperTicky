import discord
from discord.ext import commands, tasks
from discord import app_commands
import datetime
import asyncio
from typing import Dict, List

class RestartRecoveryCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recovery_check.start()
        self.last_seen_file = "last_seen.txt"
    
    def cog_unload(self):
        self.recovery_check.cancel()
    
    @tasks.loop(count=1)  # Run only once on startup
    async def recovery_check(self):
        """Check what needs to be recovered after restart"""
        try:
            print("🔄 Running post-restart recovery check...")
            
            # Check last restart time
            restart_time = await self.get_last_restart_time()
            
            # Verify statistics messages are still active
            await self.verify_statistics_messages()
            
            # Check for stuck tickets that need attention
            await self.check_stuck_tickets()
            
            # Log successful restart
            await self.log_restart_event()
            
            print("✅ Post-restart recovery completed successfully")
            
        except Exception as e:
            print(f"❌ Error during restart recovery: {e}")
    
    @recovery_check.before_loop
    async def before_recovery_check(self):
        await self.bot.wait_until_ready()
        # Wait a bit more to ensure all cogs are loaded
        await asyncio.sleep(5)
    
    async def get_last_restart_time(self) -> datetime.datetime:
        """Get the last time the bot was restarted"""
        try:
            with open(self.last_seen_file, 'r') as f:
                last_seen_str = f.read().strip()
                return datetime.datetime.fromisoformat(last_seen_str)
        except (FileNotFoundError, ValueError):
            # First run or corrupted file
            return datetime.datetime.now() - datetime.timedelta(hours=1)
    
    async def log_restart_event(self):
        """Log that the bot has restarted successfully"""
        current_time = datetime.datetime.now()
        
        # Save current time
        with open(self.last_seen_file, 'w') as f:
            f.write(current_time.isoformat())
        
        # Log to database if possible
        try:
            await self.bot.db.execute("""
                CREATE TABLE IF NOT EXISTS restart_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    restart_time TEXT DEFAULT CURRENT_TIMESTAMP,
                    version TEXT,
                    guild_count INTEGER,
                    command_count INTEGER
                )
            """)
            
            command_count = len([cmd for cmd in self.bot.tree.get_commands()])
            
            await self.bot.db.execute(
                "INSERT INTO restart_log (restart_time, guild_count, command_count) VALUES (?, ?, ?)",
                (current_time.isoformat(), len(self.bot.guilds), command_count)
            )
        except Exception as e:
            print(f"Could not log restart to database: {e}")
    
    async def verify_statistics_messages(self):
        """Verify all statistics messages are working"""
        try:
            stats_messages = await self.bot.db.get_statistics_messages()
            working_count = 0
            failed_count = 0
            
            for msg_data in stats_messages:
                try:
                    channel = self.bot.get_channel(msg_data["channel_id"])
                    if not channel:
                        await self.bot.db.remove_statistics_message(msg_data["message_id"])
                        failed_count += 1
                        continue
                    
                    # Try to fetch the message
                    message = await channel.fetch_message(msg_data["message_id"])
                    working_count += 1
                    
                except discord.NotFound:
                    await self.bot.db.remove_statistics_message(msg_data["message_id"])
                    failed_count += 1
                except Exception as e:
                    print(f"Error verifying statistics message {msg_data['message_id']}: {e}")
                    failed_count += 1
            
            if working_count > 0:
                print(f"📊 Statistics: {working_count} active messages")
            if failed_count > 0:
                print(f"🗑️ Cleaned up {failed_count} orphaned statistics messages")
                
        except Exception as e:
            print(f"Error verifying statistics messages: {e}")
    
    async def check_stuck_tickets(self):
        """Check for tickets that might need attention after restart"""
        try:
            # Find tickets that have been open for a very long time
            old_date = (datetime.datetime.now() - datetime.timedelta(days=30)).isoformat()
            old_tickets = await self.bot.db.fetchall(
                "SELECT channel_id, user_id, category, created_at FROM tickets WHERE status = 'open' AND created_at < ?",
                (old_date,)
            )
            
            if old_tickets:
                print(f"⚠️ Found {len(old_tickets)} tickets older than 30 days")
                
                # Optionally notify admins about very old tickets
                for guild in self.bot.guilds:
                    admin_role = guild.get_role(self.bot.config.roles.get("admin", 0))
                    if admin_role and len(old_tickets) > 10:  # Only if many old tickets
                        try:
                            # Find a channel to notify in
                            for channel in guild.text_channels:
                                if channel.permissions_for(guild.me).send_messages:
                                    embed = discord.Embed(
                                        title="🧹 Housekeeping Notice",
                                        description=f"Found {len(old_tickets)} tickets older than 30 days. Consider reviewing for cleanup.",
                                        color=0xFFAA00
                                    )
                                    embed.add_field(
                                        name="Suggested Action",
                                        value="Use `/search_tickets` to review old tickets",
                                        inline=False
                                    )
                                    await channel.send(embed=embed)
                                    break
                        except:
                            pass
            
        except Exception as e:
            print(f"Error checking stuck tickets: {e}")
            
    @app_commands.command(name="reload_cog", description="Reload a specific cog")
    @app_commands.describe(cog_name="Name of the cog to reload")
    async def reload_cog(self, interaction: discord.Interaction, cog_name: str):
        """Reload a specific cog"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("Admin permissions required.", ephemeral=True)
            return
        
        try:
            await interaction.response.defer(ephemeral=True)
            
            # Reload the cog
            await self.bot.reload_extension(f"cogs.{cog_name}")
            
            await interaction.followup.send(f"✅ Successfully reloaded cog: {cog_name}")
            
        except Exception as e:
            await interaction.followup.send(f"❌ Failed to reload {cog_name}: {e}")
    
    @app_commands.command(name="restart_info", description="Get information about the last restart")
    async def restart_info(self, interaction: discord.Interaction):
        """Show restart information"""
        if not interaction.user.get_role(self.bot.config.roles.get("admin", 0)):
            await interaction.response.send_message("Admin permissions required.", ephemeral=True)
            return
        
        try:
            last_restart = await self.get_last_restart_time()
            uptime = datetime.datetime.now() - last_restart
            
            # Get recent restart history
            restart_history = await self.bot.db.fetchall(
                "SELECT restart_time, guild_count, command_count FROM restart_log ORDER BY restart_time DESC LIMIT 5"
            )
            
            embed = discord.Embed(title="🔄 Restart Information", color=0x0099FF)
            embed.add_field(
                name="Current Uptime",
                value=f"{uptime.days} days, {uptime.seconds // 3600} hours, {(uptime.seconds % 3600) // 60} minutes",
                inline=False
            )
            embed.add_field(name="Last Restart", value=last_restart.strftime("%Y-%m-%d %H:%M:%S"), inline=True)
            embed.add_field(name="Current Guilds", value=len(self.bot.guilds), inline=True)
            embed.add_field(name="Active Commands", value=len([cmd for cmd in self.bot.tree.get_commands()]), inline=True)
            
            # Add restart history
            if restart_history:
                history_text = ""
                for restart in restart_history:
                    dt = datetime.datetime.fromisoformat(restart["restart_time"])
                    history_text += f"• {dt.strftime('%m-%d %H:%M')} - {restart['guild_count']} guilds, {restart['command_count']} commands\n"
                
                embed.add_field(name="Recent Restarts", value=history_text, inline=False)
            
            # Check statistics status
            stats_messages = await self.bot.db.get_statistics_messages()
            embed.add_field(name="Statistics Messages", value=len(stats_messages), inline=True)
            
            # Check tasks status
            tasks_status = "✅ Running" if not self.recovery_check.is_running() else "🔄 Starting up"
            embed.add_field(name="Recovery Tasks", value=tasks_status, inline=True)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            await interaction.response.send_message(f"Error getting restart info: {e}", ephemeral=True)
    
    @app_commands.command(name="force_stats_update", description="Force update all statistics messages")
    async def force_stats_update(self, interaction: discord.Interaction):
        """Manually trigger statistics update"""
        if not interaction.user.get_role(self.bot.config.roles.get("admin", 0)):
            await interaction.response.send_message("Admin permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Get statistics cog
            stats_cog = self.bot.get_cog("StatisticsCog")
            if not stats_cog:
                await interaction.followup.send("Statistics cog not loaded.", ephemeral=True)
                return
            
            # Force update
            stats_messages = await self.bot.db.get_statistics_messages()
            updated_count = 0
            failed_count = 0
            
            for msg_data in stats_messages:
                try:
                    channel = self.bot.get_channel(msg_data["channel_id"])
                    if channel:
                        message = await channel.fetch_message(msg_data["message_id"])
                        embed = await stats_cog.get_statistics_embed()
                        await message.edit(embed=embed)
                        updated_count += 1
                except Exception as e:
                    failed_count += 1
                    print(f"Failed to update message {msg_data['message_id']}: {e}")
            
            await interaction.followup.send(
                f"✅ Updated {updated_count} statistics messages. {failed_count} failed.",
                ephemeral=True
            )
            
        except Exception as e:
            await interaction.followup.send(f"Error forcing stats update: {e}", ephemeral=True)
    
    @app_commands.command(name="health_check", description="Check bot health status")
    async def health_check(self, interaction: discord.Interaction):
        """Comprehensive health check with timeouts"""
        if not interaction.user.get_role(self.bot.config.roles.get("admin", 0)):
            await interaction.response.send_message("Admin permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        embed = discord.Embed(title="🏥 Bot Health Check", color=0x00FF00)
        
        # Database check with timeout
        try:
            async with asyncio.timeout(5):  # 5 second timeout
                await self.bot.db.fetchone("SELECT 1")
                embed.add_field(name="Database", value="✅ Connected", inline=True)
        except asyncio.TimeoutError:
            embed.add_field(name="Database", value="❌ Timeout (>5s)", inline=True)
            embed.color = 0xFF0000
        except Exception as e:
            embed.add_field(name="Database", value=f"❌ Error: {str(e)[:50]}", inline=True)
            embed.color = 0xFF0000
        
        # Cogs check (safe)
        try:
            total_cogs = len(self.bot.cogs)
            embed.add_field(name="Cogs Loaded", value=f"✅ {total_cogs}", inline=True)
        except Exception as e:
            embed.add_field(name="Cogs Loaded", value=f"❌ Error: {str(e)[:50]}", inline=True)
        
        # Commands check (safe)
        try:
            total_commands = len([cmd for cmd in self.bot.tree.get_commands()])
            embed.add_field(name="Commands", value=f"✅ {total_commands}", inline=True)
        except Exception as e:
            embed.add_field(name="Commands", value=f"❌ Error: {str(e)[:50]}", inline=True)
        
        # Statistics messages check with timeout
        try:
            async with asyncio.timeout(3):  # 3 second timeout
                stats_messages = await self.bot.db.get_statistics_messages()
                embed.add_field(name="Statistics", value=f"✅ {len(stats_messages)} active", inline=True)
        except asyncio.TimeoutError:
            embed.add_field(name="Statistics", value="❌ Timeout (>3s)", inline=True)
            embed.color = 0xFF0000
        except Exception as e:
            embed.add_field(name="Statistics", value=f"❌ Error: {str(e)[:50]}", inline=True)
            embed.color = 0xFF0000
        
        # Memory usage (with fallback)
        try:
            import psutil
            memory_mb = psutil.Process().memory_info().rss / 1024 / 1024
            embed.add_field(name="Memory Usage", value=f"📊 {memory_mb:.1f} MB", inline=True)
        except ImportError:
            embed.add_field(name="Memory Usage", value="📦 Install psutil for memory info", inline=True)
        except Exception as e:
            embed.add_field(name="Memory Usage", value="❓ Unknown", inline=True)
        
        # Latency (safe)
        try:
            latency_ms = round(self.bot.latency * 1000, 1)
            latency_status = "✅" if latency_ms < 200 else "⚠️" if latency_ms < 500 else "❌"
            embed.add_field(name="Latency", value=f"{latency_status} {latency_ms}ms", inline=True)
        except Exception as e:
            embed.add_field(name="Latency", value="❓ Unknown", inline=True)
        
        # Add timestamp
        embed.set_footer(text=f"Health check completed at {datetime.datetime.now().strftime('%H:%M:%S')}")
        
        try:
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            # Fallback if embed fails
            await interaction.followup.send(f"Health check completed with errors: {e}", ephemeral=True)

async def setup(bot):
    await bot.add_cog(RestartRecoveryCog(bot))