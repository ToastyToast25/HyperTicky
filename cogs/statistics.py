import discord
from discord.ext import commands
from discord import app_commands
import datetime
from datetime import timedelta
from typing import Dict, Any, Set, Tuple
import asyncio
from commercial_licensing import LicenseValidator

class StatisticsEventManager:
    """Event-driven statistics system for instant updates"""
    
    def __init__(self, bot):
        self.bot = bot
        self.registered_messages: Set[Tuple[int, int]] = set()  # (channel_id, message_id)
        self.update_queue = asyncio.Queue()
        self.processing_updates = False
        
        # Start update processor
        asyncio.create_task(self.process_updates())
    
    async def register_message(self, channel_id: int, message_id: int):
        """Register a message for auto-updates"""
        self.registered_messages.add((channel_id, message_id))
        await self.bot.db.add_statistics_message(channel_id, message_id)
    
    async def unregister_message(self, channel_id: int, message_id: int):
        """Unregister a message from auto-updates"""
        self.registered_messages.discard((channel_id, message_id))
        await self.bot.db.remove_statistics_message(message_id)
    
    async def trigger_update(self, event_type: str, data: Dict[str, Any] = None):
        """Trigger an instant statistics update"""
        await self.update_queue.put({
            "event_type": event_type,
            "data": data or {},
            "timestamp": datetime.datetime.now()
        })
    
    async def process_updates(self):
        """Process queued statistics updates"""
        if self.processing_updates:
            return
        
        self.processing_updates = True
        
        while True:
            try:
                # Wait for events
                event = await self.update_queue.get()
                
                # Debounce updates - wait a moment for more events
                await asyncio.sleep(0.5)
                
                # Process all pending events in batch
                events = [event]
                while not self.update_queue.empty():
                    try:
                        additional_event = self.update_queue.get_nowait()
                        events.append(additional_event)
                    except asyncio.QueueEmpty:
                        break
                
                # Update all registered statistics messages
                await self.update_all_statistics(events)
                
            except Exception as e:
                print(f"Error processing statistics updates: {e}")
                await asyncio.sleep(1)  # Brief pause before retrying
    
    async def update_all_statistics(self, events: list):
        """Update all registered statistics messages"""
        if not self.registered_messages:
            return
        
        try:
            # Get fresh statistics
            stats_cog = self.bot.get_cog("StatisticsCog")
            if not stats_cog:
                return
            
            embed = await stats_cog.get_statistics_embed()
            
            # Update all registered messages
            for channel_id, message_id in list(self.registered_messages):
                try:
                    channel = self.bot.get_channel(channel_id)
                    if not channel:
                        await self.unregister_message(channel_id, message_id)
                        continue
                    
                    message = await channel.fetch_message(message_id)
                    await message.edit(embed=embed)
                    
                except discord.NotFound:
                    # Message was deleted
                    await self.unregister_message(channel_id, message_id)
                except discord.Forbidden:
                    # No permission to edit
                    pass
                except Exception as e:
                    print(f"Error updating statistics message {message_id}: {e}")
        
        except Exception as e:
            print(f"Error in update_all_statistics: {e}")
    
    # Event handlers for instant updates
    async def on_ticket_created(self, ticket_data: Dict[str, Any]):
        """Handle ticket creation event"""
        await self.trigger_update("ticket_created", ticket_data)
    
    async def on_ticket_closed(self, ticket_data: Dict[str, Any]):
        """Handle ticket closure event"""
        await self.trigger_update("ticket_closed", ticket_data)
    
    async def on_ticket_resolved(self, ticket_data: Dict[str, Any]):
        """Handle ticket resolution event"""
        await self.trigger_update("ticket_resolved", ticket_data)
    
    async def on_ticket_claimed(self, ticket_data: Dict[str, Any]):
        """Handle ticket claim event"""
        await self.trigger_update("ticket_claimed", ticket_data)
    
    async def on_ticket_reopened(self, ticket_data: Dict[str, Any]):
        """Handle ticket reopening event"""
        await self.trigger_update("ticket_reopened", ticket_data)
    
    async def on_staff_response(self, ticket_data: Dict[str, Any]):
        """Handle staff response event"""
        await self.trigger_update("staff_response", ticket_data)
    
    async def on_ticket_priority_changed(self, ticket_data: Dict[str, Any]):
        """Handle priority change event"""
        await self.trigger_update("priority_changed", ticket_data)
    
    async def on_report_created(self, report_data: Dict[str, Any]):
        """Handle report creation event"""
        await self.trigger_update("report_created", report_data)
    
    async def on_application_submitted(self, app_data: Dict[str, Any]):
        """Handle application submission event"""
        await self.trigger_update("application_submitted", app_data)
    
    async def on_application_accepted(self, app_data: Dict[str, Any]):
        """Handle application acceptance event"""
        await self.trigger_update("application_accepted", app_data)
    
    async def on_suggestion_created(self, suggestion_data: Dict[str, Any]):
        """Handle suggestion creation event"""
        await self.trigger_update("suggestion_created", suggestion_data)

class StatisticsCog(commands.Cog):
    """Enhanced statistics system with instant updates and license-based features"""
    
    def __init__(self, bot):
        self.bot = bot
        # Note: No more polling loop - everything is event-driven now

    async def get_statistics_embed(self) -> discord.Embed:
        """Generate comprehensive statistics embed with license-aware features"""
        stats = await self.bot.db.get_ticket_statistics()
        license_info = self.bot.config.license_manager.get_license_info()
        tier = license_info['tier']
        
        # Calculate influx status
        status = await self._get_influx_status()
        
        # Dynamic color based on ticket volume
        if stats.get("open_tickets", 0) > 10:
            color = 0xFF6B6B  # Red for high volume
        elif stats.get("open_tickets", 0) > 5:
            color = 0xFFAA00  # Orange for medium volume
        else:
            color = 0x00FF00  # Green for low volume
        
        embed = discord.Embed(
            title="📊 Live Ticket Statistics",
            description="Real-time statistics updated instantly",
            color=color
        )
        
        # Core statistics (all tiers)
        embed.add_field(name="🟢 Open", value=stats.get("open_tickets", 0), inline=True)
        embed.add_field(name="🔒 Closed", value=stats.get("closed_tickets", 0), inline=True)
        embed.add_field(name="✅ Resolved", value=stats.get("resolved_tickets", 0), inline=True)
        
        # License-based enhanced statistics
        if self.bot.config.license_manager.can_use_feature("advanced_stats"):
            # Category breakdown for Professional+
            category_stats = stats.get("category_stats", {})
            if category_stats:
                category_text = ""
                for cat, cat_stats in list(category_stats.items())[:3]:  # Top 3 categories
                    total = cat_stats.get('open', 0) + cat_stats.get('closed', 0) + cat_stats.get('resolved', 0)
                    category_text += f"**{cat}**: {total}\n"
                
                if category_text:
                    embed.add_field(name="📂 Top Categories", value=category_text, inline=True)
            
            # Response time analytics for Professional+
            avg_response = await self.bot.db.fetchone(
                "SELECT AVG(julianday(read_at) - julianday(created_at)) * 24 as avg_hours FROM tickets WHERE read_at IS NOT NULL AND created_at > datetime('now', '-30 days')"
            )
            if avg_response and avg_response["avg_hours"]:
                embed.add_field(
                    name="⚡ Avg Response", 
                    value=f"{avg_response['avg_hours']:.1f}h",
                    inline=True
                )
            
            # User statistics for Professional+
            embed.add_field(name="👥 All Users", value=stats.get("unique_users_all", 0), inline=True)
            embed.add_field(name="🆕 This Week", value=stats.get("unique_users_week", 0), inline=True)
            
            # FIXED: Safe online member count
            try:
                target_guild = self.bot.get_guild(self.bot.config.guild_id)
                if target_guild:
                    online_members = len([m for m in target_guild.members if hasattr(m, 'status') and m.status != discord.Status.offline and not m.bot])
                    embed.add_field(name="📈 Online Now", value=f"{online_members}/{target_guild.member_count}", inline=True)
                else:
                    embed.add_field(name="📈 Online Now", value="N/A", inline=True)
            except Exception as e:
                embed.add_field(name="📈 Online Now", value="N/A", inline=True)
                print(f"Error counting online members: {e}")
        
        else:
            # Basic stats for Trial/Basic
            total_tickets = stats.get("open_tickets", 0) + stats.get("closed_tickets", 0) + stats.get("resolved_tickets", 0)
            embed.add_field(name="📊 Total", value=total_tickets, inline=True)
            embed.add_field(name="👥 Users", value=stats.get("unique_users_all", 0), inline=True)
            
            if tier == "trial":
                trial_status = self.bot.trial_limits.get_trial_status()
                embed.add_field(
                    name="🆓 Trial", 
                    value=f"{trial_status.get('days_remaining', 0)} days left",
                    inline=True
                )
        
        # Enterprise-only features
        if self.bot.config.license_manager.can_use_feature("enterprise_analytics"):
            # Staff performance metrics
            top_resolvers = stats.get("top_resolvers", [])
            if top_resolvers:
                resolver_text = ""
                for resolver in top_resolvers[:3]:
                    try:
                        user = await self.bot.fetch_user(resolver["resolved_by"])
                        resolver_text += f"**{user.display_name}**: {resolver['count']}\n"
                    except:
                        resolver_text += f"**User {resolver['resolved_by']}**: {resolver['count']}\n"
                
                if resolver_text:
                    embed.add_field(name="🏆 Top Staff", value=resolver_text, inline=True)
            
            # SLA compliance
            sla_compliance = await self._calculate_sla_compliance()
            embed.add_field(
                name="📋 SLA Compliance",
                value=f"{sla_compliance:.1f}%",
                inline=True
            )
        
        # Status message with license context
        embed.add_field(name="📊 Status", value=status, inline=False)
        
        # Footer with license tier and update info
        footer_text = f"{self.bot.config.get_footer_text()} • {tier.title()} License"
        if tier == "trial":
            footer_text += " • Upgrade for advanced analytics"
        
        embed.set_footer(text=footer_text)
        embed.timestamp = datetime.datetime.now()
        
        return embed

    async def _get_influx_status(self) -> str:
        """Calculate ticket influx status with enhanced analytics"""
        # Get earliest ticket date
        result = await self.bot.db.fetchone("SELECT MIN(created_at) as min_date FROM tickets")
        if not result or not result["min_date"]:
            return "No tickets yet."
        
        # Parse date based on database type
        min_date_str = result["min_date"]
        if isinstance(min_date_str, str):
            min_date = datetime.datetime.fromisoformat(min_date_str.replace('Z', '+00:00'))
        else:
            min_date = min_date_str
        
        # Calculate weeks since first ticket
        weeks = max((datetime.datetime.now() - min_date).days / 7, 1)
        
        # Get total tickets and recent counts
        total_result = await self.bot.db.fetchone("SELECT COUNT(*) as count FROM tickets")
        total = total_result["count"] if total_result else 0
        
        if total == 0:
            return "No tickets yet."
        
        average = total / weeks
        
        # Get past week count
        past_week = (datetime.datetime.now() - timedelta(days=7)).isoformat()
        week_result = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE created_at > ?", 
            (past_week,)
        )
        week_count = week_result["count"] if week_result else 0
        
        # Enhanced status with predictions
        if week_count > average * 1.5:
            return f"📈 High volume ({week_count} this week vs {average:.1f} avg) - Response times may be longer"
        elif week_count < average * 0.5:
            return f"📉 Low volume ({week_count} this week vs {average:.1f} avg) - Expect quick responses!"
        else:
            return f"📊 Normal volume ({week_count} this week vs {average:.1f} avg)"

    async def _calculate_sla_compliance(self) -> float:
        """Calculate SLA compliance percentage - Enterprise feature"""
        try:
            # Get tickets with response times from last 30 days
            thirty_days_ago = (datetime.datetime.now() - timedelta(days=30)).isoformat()
            
            tickets = await self.bot.db.fetchall("""
                SELECT 
                    priority,
                    created_at,
                    read_at,
                    (julianday(read_at) - julianday(created_at)) * 24 as response_hours
                FROM tickets 
                WHERE read_at IS NOT NULL 
                AND created_at > ?
            """, (thirty_days_ago,))
            
            if not tickets:
                return 100.0
            
            # SLA targets by priority (hours)
            sla_targets = {
                "high": 4,
                "medium": 12, 
                "low": 24
            }
            
            compliant_count = 0
            for ticket in tickets:
                priority = ticket.get("priority", "medium")
                target_hours = sla_targets.get(priority, 24)
                
                if ticket["response_hours"] <= target_hours:
                    compliant_count += 1
            
            return (compliant_count / len(tickets)) * 100
            
        except Exception as e:
            print(f"Error calculating SLA compliance: {e}")
            return 0.0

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

    @app_commands.command(name="post_statistics", description="Post live statistics embed")
    @app_commands.describe(channel="The channel to post in")
    @LicenseValidator.require_feature("basic_stats")
    async def post_statistics(self, interaction: discord.Interaction, channel: discord.TextChannel):
        """Post auto-updating statistics embed"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ You need admin permissions to use this command.", ephemeral=True)
            return
            
        embed = await self.get_statistics_embed()
        msg = await channel.send(embed=embed)
        
        # Register for auto-updates
        if hasattr(self.bot, 'stats_events'):
            await self.bot.stats_events.register_message(channel.id, msg.id)
        
        success_embed = discord.Embed(
            title="✅ Live Statistics Posted",
            description=f"Statistics embed posted in {channel.mention} with real-time updates enabled.",
            color=self.bot.config.get_color("success")
        )
        success_embed.add_field(
            name="📊 Features",
            value="• Updates instantly when tickets change\n• License-based analytics\n• Real-time status monitoring",
            inline=False
        )
        
        license_tier = self.bot.config.license_manager.get_license_tier()
        if license_tier == "trial":
            success_embed.add_field(
                name="💎 Upgrade for More",
                value="[Professional License](https://hyperticky.com/upgrade) includes advanced analytics",
                inline=False
            )
        
        await interaction.response.send_message(embed=success_embed, ephemeral=True)

    @app_commands.command(name="ticket_stats", description="View detailed ticket statistics")
    @LicenseValidator.require_feature("basic_stats")
    async def ticket_stats(self, interaction: discord.Interaction):
        """Show detailed ticket statistics"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ You need staff permissions to use this command.", ephemeral=True)
            return
            
        embed = await self.get_statistics_embed()
        
        # Add additional details for staff
        if self.bot.config.license_manager.can_use_feature("advanced_stats"):
            stats = await self.bot.db.get_ticket_statistics()
            
            # Add time-based breakdown
            today = datetime.datetime.now().date().isoformat()
            today_count = await self.bot.db.fetchone(
                "SELECT COUNT(*) as count FROM tickets WHERE DATE(created_at) = ?",
                (today,)
            )
            
            week_ago = (datetime.datetime.now() - timedelta(days=7)).isoformat()
            week_count = await self.bot.db.fetchone(
                "SELECT COUNT(*) as count FROM tickets WHERE created_at > ?",
                (week_ago,)
            )
            
            embed.add_field(
                name="📅 Recent Activity",
                value=f"Today: {today_count['count'] if today_count else 0}\nThis Week: {week_count['count'] if week_count else 0}",
                inline=True
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="user_stats", description="Get statistics for a specific user")
    @app_commands.describe(user="User to get statistics for")
    @LicenseValidator.require_feature("advanced_stats")
    async def user_stats(self, interaction: discord.Interaction, user: discord.Member):
        """Get user-specific statistics - Professional feature"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ You need staff permissions to use this command.", ephemeral=True)
            return
            
        # Get user's ticket counts by type and status
        query = """
            SELECT type, status, COUNT(*) as count 
            FROM tickets 
            WHERE user_id = ? 
            GROUP BY type, status
        """
        results = await self.bot.db.fetchall(query, (user.id,))
        
        if not results:
            embed = discord.Embed(
                title="📊 No Activity Found",
                description=f"{user.mention} has no recorded activity.",
                color=self.bot.config.get_color("warning")
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Organize data
        stats = {}
        total_tickets = 0
        for row in results:
            ticket_type = row["type"]
            status = row["status"]
            count = row["count"]
            total_tickets += count
            
            if ticket_type not in stats:
                stats[ticket_type] = {}
            stats[ticket_type][status] = count
        
        # Create enhanced embed
        embed = discord.Embed(
            title=f"📊 Activity Statistics: {user.display_name}",
            color=self.bot.config.get_color("primary")
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        
        embed.add_field(name="📈 Total Activity", value=str(total_tickets), inline=True)
        
        # Add user join date context
        if hasattr(user, 'joined_at') and user.joined_at:
            days_since_join = (datetime.datetime.now() - user.joined_at.replace(tzinfo=None)).days
            embed.add_field(name="📅 Member Since", value=f"{days_since_join} days ago", inline=True)
            
            if days_since_join > 0:
                activity_rate = total_tickets / days_since_join
                embed.add_field(name="📊 Activity Rate", value=f"{activity_rate:.2f}/day", inline=True)
        
        # Breakdown by type
        for ticket_type, statuses in stats.items():
            type_total = sum(statuses.values())
            status_breakdown = '\n'.join(f"• {status.title()}: {count}" for status, count in statuses.items())
            embed.add_field(
                name=f"{ticket_type.replace('_', ' ').title()} ({type_total})",
                value=status_breakdown,
                inline=True
            )
        
        # Get most recent activity
        recent_query = "SELECT created_at, type, category FROM tickets WHERE user_id = ? ORDER BY created_at DESC LIMIT 1"
        recent = await self.bot.db.fetchone(recent_query, (user.id,))
        if recent:
            created_at = recent["created_at"]
            if isinstance(created_at, str):
                created_at = datetime.datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            
            days_ago = (datetime.datetime.now() - created_at).days
            embed.add_field(
                name="🕒 Last Activity",
                value=f"{recent['type'].replace('_', ' ').title()}\n{days_ago} days ago",
                inline=True
            )
        
        embed.set_footer(text="Professional Analytics • HyperTicky Pro")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="analytics_dashboard", description="View comprehensive analytics dashboard")
    @LicenseValidator.require_feature("enterprise_analytics")
    async def analytics_dashboard(self, interaction: discord.Interaction):
        """Comprehensive analytics dashboard - Enterprise feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Gather comprehensive analytics
        thirty_days_ago = (datetime.datetime.now() - timedelta(days=30)).isoformat()
        
        # Volume trends
        daily_volumes = await self.bot.db.fetchall("""
            SELECT DATE(created_at) as date, COUNT(*) as count 
            FROM tickets 
            WHERE created_at > ?
            GROUP BY DATE(created_at)
            ORDER BY date DESC
            LIMIT 7
        """, (thirty_days_ago,))
        
        # Response time trends
        avg_response_times = await self.bot.db.fetchall("""
            SELECT 
                priority,
                AVG(julianday(read_at) - julianday(created_at)) * 24 as avg_hours,
                COUNT(*) as count
            FROM tickets 
            WHERE read_at IS NOT NULL AND created_at > ?
            GROUP BY priority
        """, (thirty_days_ago,))
        
        # Staff performance
        staff_performance = await self.bot.db.fetchall("""
            SELECT 
                resolved_by,
                COUNT(*) as resolved_count,
                AVG(julianday(read_at) - julianday(created_at)) * 24 as avg_response_hours
            FROM tickets 
            WHERE resolved_by IS NOT NULL AND created_at > ?
            GROUP BY resolved_by
            ORDER BY resolved_count DESC
            LIMIT 5
        """, (thirty_days_ago,))
        
        embed = discord.Embed(
            title="📈 Enterprise Analytics Dashboard",
            description="Comprehensive 30-day performance metrics",
            color=self.bot.config.get_color("primary")
        )
        
        # Volume trends
        if daily_volumes:
            volume_text = ""
            for day in daily_volumes:
                date_obj = datetime.datetime.fromisoformat(day["date"])
                day_name = date_obj.strftime("%a")
                volume_text += f"**{day_name}**: {day['count']} tickets\n"
            
            embed.add_field(name="📊 7-Day Volume", value=volume_text, inline=True)
        
        # Response time analysis
        if avg_response_times:
            response_text = ""
            for rt in avg_response_times:
                response_text += f"**{rt['priority'].title()}**: {rt['avg_hours']:.1f}h avg ({rt['count']} tickets)\n"
            
            embed.add_field(name="⚡ Response Times", value=response_text, inline=True)
        
        # Staff performance
        if staff_performance:
            staff_text = ""
            for staff in staff_performance:
                try:
                    user = await self.bot.fetch_user(staff["resolved_by"])
                    name = user.display_name
                except:
                    name = f"User {staff['resolved_by']}"
                
                staff_text += f"**{name}**: {staff['resolved_count']} resolved ({staff['avg_response_hours']:.1f}h avg)\n"
            
            embed.add_field(name="🏆 Top Performers", value=staff_text, inline=True)
        
        # SLA compliance
        sla_compliance = await self._calculate_sla_compliance()
        embed.add_field(name="📋 SLA Compliance", value=f"{sla_compliance:.1f}%", inline=True)
        
        # Satisfaction data (if available)
        satisfaction = await self.bot.db.fetchone("""
            SELECT AVG(rating) as avg_rating, COUNT(*) as total_surveys
            FROM satisfaction_surveys 
            WHERE submitted_at > ?
        """, (thirty_days_ago,))
        
        if satisfaction and satisfaction["total_surveys"] > 0:
            embed.add_field(
                name="🌟 Satisfaction",
                value=f"{satisfaction['avg_rating']:.1f}/5.0 stars\n({satisfaction['total_surveys']} surveys)",
                inline=True
            )
        
        embed.set_footer(text="Enterprise Analytics • Real-time data")
        embed.timestamp = datetime.datetime.now()
        
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="cleanup_statistics", description="Remove deleted statistics messages from database")
    async def cleanup_statistics(self, interaction: discord.Interaction):
        """Clean up orphaned statistics messages"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ You need admin permissions to use this command.", ephemeral=True)
            return
            
        await interaction.response.defer(ephemeral=True)
        
        messages = await self.bot.db.get_statistics_messages()
        removed = 0
        
        for msg_data in messages:
            channel = self.bot.get_channel(msg_data["channel_id"])
            if not channel:
                await self.bot.db.remove_statistics_message(msg_data["message_id"])
                if hasattr(self.bot, 'stats_events'):
                    await self.bot.stats_events.unregister_message(msg_data["channel_id"], msg_data["message_id"])
                removed += 1
                continue
            
            try:
                await channel.fetch_message(msg_data["message_id"])
            except discord.NotFound:
                await self.bot.db.remove_statistics_message(msg_data["message_id"])
                if hasattr(self.bot, 'stats_events'):
                    await self.bot.stats_events.unregister_message(msg_data["channel_id"], msg_data["message_id"])
                removed += 1
            except Exception:
                pass  # Keep in case of temporary errors
        
        embed = discord.Embed(
            title="🧹 Cleanup Complete",
            description=f"Removed {removed} orphaned statistics messages from the database.",
            color=self.bot.config.get_color("success")
        )
        embed.add_field(
            name="📊 Active Messages",
            value=f"{len(messages) - removed} statistics messages remain active",
            inline=True
        )
        
        await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(StatisticsCog(bot))