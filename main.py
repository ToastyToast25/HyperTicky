import discord
from discord.ext import commands
from discord import ui
import asyncio
import os
import sys
import traceback
from pathlib import Path
import datetime
import logging
import os
os.environ['PYTHONIOENCODING'] = 'utf-8'
from database import DatabaseManager
from config import SecureConfig, ValidationFramework, RateLimiter
from commercial_licensing import LicenseManager, TrialLimitations, LicenseValidator

# Setup enhanced logging with rotation
from logging.handlers import RotatingFileHandler

def setup_logging():
    """Setup professional logging system"""
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    
    # Create formatters WITHOUT emojis
    detailed_formatter = logging.Formatter(
        '%(asctime)s | %(name)-20s | %(levelname)-8s | %(message)s'
    )
    simple_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s'
    )
    
    # File handler with rotation
    from logging.handlers import RotatingFileHandler
    file_handler = RotatingFileHandler(
        'hyperticky.log', 
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5,
        encoding='utf-8'  # Add UTF-8 encoding
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(detailed_formatter)
    
    # Console handler with UTF-8 encoding
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(simple_formatter)
    
    # Set console encoding explicitly
    if hasattr(console_handler.stream, 'reconfigure'):
        console_handler.stream.reconfigure(encoding='utf-8', errors='replace')
    
    # Add handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logging.getLogger(__name__)

# CALL THE FUNCTION AND ASSIGN TO LOGGER
logger = setup_logging()

# Enhanced Persistent Views with License Validation and Rate Limiting
class LicensedPersistentCategorySelect(ui.Select):
    """Enhanced category select with commercial features"""
    
    def __init__(self):
        super().__init__(
            placeholder="Select a category to create ticket...",
            custom_id="persistent_category_select",
            options=[
                discord.SelectOption(
                    label="Loading categories...", 
                    value="loading", 
                    description="Please wait while categories load..."
                )
            ]
        )

    async def callback(self, interaction: discord.Interaction):
        """Handle category selection with comprehensive validation"""
        try:
            # License validation
            if not interaction.client.config.license_manager.can_use_feature("tickets"):
                embed = discord.Embed(
                    title="🔒 Feature Locked",
                    description="Ticket creation requires a valid license.",
                    color=0xFF6B6B
                )
                tier = interaction.client.config.license_manager.get_license_tier()
                if tier == "trial":
                    embed.add_field(
                        name="💎 Upgrade to Unlock",
                        value="[Get HyperTicky Pro License](https://hyperticky.com/upgrade)",
                        inline=False
                    )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            # Rate limiting check
            rate_config = interaction.client.config.security
            if interaction.client.rate_limiter.is_rate_limited(
                interaction.user.id,
                max_requests=rate_config.get("max_requests_per_window", 5),
                window=rate_config.get("rate_limit_window", 300)
            ):
                embed = discord.Embed(
                    title="⏰ Rate Limited",
                    description="You're creating tickets too quickly. Please wait before trying again.",
                    color=0xFFAA00
                )
                embed.add_field(
                    name="Limit Info",
                    value=f"Max {rate_config.get('max_requests_per_window', 5)} tickets per {rate_config.get('rate_limit_window', 300)//60} minutes",
                    inline=False
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            # Trial limitations check
            if not await interaction.client.trial_limits.check_ticket_limit(interaction.client):
                trial_status = interaction.client.trial_limits.get_trial_status()
                if trial_status.get('is_trial'):
                    embed = discord.Embed(
                        title="📝 Trial Limit Reached",
                        description=f"You've reached the daily limit of **{trial_status['limits']['max_tickets_per_day']} tickets** for trial accounts.",
                        color=0xFF6B6B
                    )
                    embed.add_field(
                        name="💎 Upgrade for Unlimited Tickets",
                        value="[Get HyperTicky Pro](https://hyperticky.com/upgrade)",
                        inline=False
                    )
                    embed.add_field(
                        name="Trial Status",
                        value=f"Days Remaining: **{trial_status.get('days_remaining', 0)}**",
                        inline=True
                    )
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                    return
            
            # Get fresh categories from database
            categories = await interaction.client.db.get_categories()
            
            # Update options if still loading
            if self.options[0].value == "loading":
                self.options = [
                    discord.SelectOption(
                        label=cat,
                        value=cat,
                        description=f"Create a {cat.lower()} ticket"
                    ) for cat in categories
                ]
            
            category = self.values[0]
            
            if category == "loading":
                await interaction.response.send_message(
                    "⏳ Categories are still loading, please try again in a moment.", 
                    ephemeral=True
                )
                return
            
            # Route to appropriate handler based on category and license
            if category == "Report Player":
                if not interaction.client.config.license_manager.can_use_feature("reports"):
                    embed = discord.Embed(
                        title="🔒 Professional Feature",
                        description="Player reporting requires **Professional** license or higher.",
                        color=0xFF6B6B
                    )
                    embed.add_field(
                        name="💎 Upgrade Now",
                        value="[Unlock Professional Features](https://hyperticky.com/upgrade)",
                        inline=False
                    )
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                    return
                    
                reports_cog = interaction.client.get_cog("ReportsCog")
                if reports_cog:
                    from cogs.reports import ReportPlayerModal
                    await interaction.response.send_modal(ReportPlayerModal(category, reports_cog))
                else:
                    await interaction.response.send_message("[ERROR] Reports system not available.", ephemeral=True)
                    
            elif category == "Report Mod Abuse":
                if not interaction.client.config.license_manager.can_use_feature("reports"):
                    embed = discord.Embed(
                        title="🔒 Professional Feature",
                        description="Mod abuse reporting requires **Professional** license or higher.",
                        color=0xFF6B6B
                    )
                    embed.add_field(
                        name="💎 Upgrade Now",
                        value="[Unlock Professional Features](https://hyperticky.com/upgrade)",
                        inline=False
                    )
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                    return
                    
                reports_cog = interaction.client.get_cog("ReportsCog")
                if reports_cog:
                    from cogs.reports import ReportModAbuseModal
                    await interaction.response.send_modal(ReportModAbuseModal(category, reports_cog))
                else:
                    await interaction.response.send_message("❌ Reports system not available.", ephemeral=True)
                    
            else:
                # Regular ticket creation
                tickets_cog = interaction.client.get_cog("TicketCog")
                if tickets_cog:
                    from cogs.tickets import TicketModal
                    await interaction.response.send_modal(TicketModal(category, tickets_cog))
                else:
                    await interaction.response.send_message("❌ Ticket system not available.", ephemeral=True)
                    
            # Report usage analytics
            await interaction.client.config.license_manager.report_usage(
                "ticket_creation_started",
                {
                    "category": category,
                    "user_id": interaction.user.id,
                    "guild_id": interaction.guild.id
                }
            )
                    
        except Exception as e:
            logger.error(f"Error in category selection: {e}")
            traceback.print_exc()
            
            embed = discord.Embed(
                title="❌ System Error",
                description="An unexpected error occurred. Please try again or contact support.",
                color=0xFF0000
            )
            embed.add_field(
                name="Support",
                value="[Get Help](https://support.hyperticky.com)",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

class LicensedPersistentCategoryView(ui.View):
    """Enhanced category view with timeout disabled"""
    
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(LicensedPersistentCategorySelect())

class EnhancedPersistentTicketButtons(ui.View):
    """Enhanced ticket management buttons with instant statistics updates"""
    
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="👤 Claim", style=discord.ButtonStyle.primary, custom_id="persistent_ticket_claim")
    async def claim(self, interaction: discord.Interaction, button: ui.Button):
        """Claim a ticket with staff validation"""
        tickets_cog = interaction.client.get_cog("TicketCog")
        if not tickets_cog or not tickets_cog.is_staff(interaction.user):
            await interaction.response.send_message("🚫 You don't have permission to claim tickets.", ephemeral=True)
            return
        
        ticket_data = await interaction.client.db.get_ticket(interaction.channel.id)
        if not ticket_data:
            await interaction.response.send_message("❌ No ticket data found for this channel.", ephemeral=True)
            return
        
        ticket_type = ticket_data.get("type", "ticket")
        type_display = ticket_type.replace("_", " ").title()
        
        embed = discord.Embed(
            title="✅ Ticket Claimed",
            description=f"{type_display} has been claimed by {interaction.user.mention}",
            color=0x00FF00,
            timestamp=datetime.datetime.now()
        )
        embed.set_footer(text=f"Claimed by {interaction.user.display_name}")
        
        await interaction.response.send_message(embed=embed)
        
        # Trigger instant statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_ticket_claimed({
                **ticket_data,
                "claimed_by": interaction.user.id,
                "claimed_at": datetime.datetime.now().isoformat()
            })
        
        # Notify user
        try:
            user = await interaction.client.fetch_user(ticket_data["user_id"])
            embed_dm = discord.Embed(
                title="📬 Ticket Update",
                description=f"Your {type_display.lower()} has been claimed by **{interaction.user.display_name}**.",
                color=0x00FF00
            )
            embed_dm.add_field(
                name="Next Steps",
                value="A staff member will respond to your ticket shortly.",
                inline=False
            )
            await user.send(embed=embed_dm)
        except:
            logger.warning(f"Could not notify user {ticket_data['user_id']} about ticket claim")

    @ui.button(label="✅ Resolve", style=discord.ButtonStyle.success, custom_id="persistent_ticket_resolve")
    async def resolve(self, interaction: discord.Interaction, button: ui.Button):
        """Resolve a ticket with instant statistics update"""
        tickets_cog = interaction.client.get_cog("TicketCog")
        if not tickets_cog or not tickets_cog.is_staff(interaction.user):
            await interaction.response.send_message("🚫 You don't have permission to resolve tickets.", ephemeral=True)
            return
        
        ticket_data = await interaction.client.db.get_ticket(interaction.channel.id)
        if not ticket_data:
            await interaction.response.send_message("❌ No ticket data found for this channel.", ephemeral=True)
            return
        
        # Update database
        await interaction.client.db.update_ticket_status(interaction.channel.id, "resolved")
        await interaction.client.db.set_resolved_by(interaction.channel.id, interaction.user.id)
        
        ticket_type = ticket_data.get("type", "ticket")
        type_display = ticket_type.replace("_", " ").title()
        
        embed = discord.Embed(
            title="✅ Ticket Resolved",
            description=f"{type_display} has been marked as **resolved** by {interaction.user.mention}",
            color=0x00FF00,
            timestamp=datetime.datetime.now()
        )
        embed.set_footer(text=f"Resolved by {interaction.user.display_name}")
        
        await interaction.response.send_message(embed=embed)
        
        # Trigger instant statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_ticket_resolved({
                **ticket_data,
                "resolved_by": interaction.user.id,
                "resolved_at": datetime.datetime.now().isoformat()
            })
        
        # Send satisfaction survey if enabled
        if (interaction.client.config.is_feature_enabled("satisfaction_survey") and
            ticket_type in ["ticket", "report_player"]):
            try:
                user_experience_cog = interaction.client.get_cog("UserExperienceCog")
                if user_experience_cog:
                    await user_experience_cog.send_satisfaction_survey(
                        interaction.channel, 
                        ticket_data["user_id"]
                    )
            except Exception as e:
                logger.error(f"Error sending satisfaction survey: {e}")
        
        # Notify user
        try:
            user = await interaction.client.fetch_user(ticket_data["user_id"])
            embed_dm = discord.Embed(
                title="🎉 Ticket Resolved",
                description=f"Your {type_display.lower()} has been **resolved**!",
                color=0x00FF00
            )
            embed_dm.add_field(
                name="What's Next?",
                value="If you're satisfied with the resolution, this ticket will be automatically closed. If you need further assistance, please reply to this ticket.",
                inline=False
            )
            await user.send(embed=embed_dm)
        except:
            logger.warning(f"Could not notify user {ticket_data['user_id']} about resolution")

    @ui.button(label="🔒 Close", style=discord.ButtonStyle.danger, custom_id="persistent_ticket_close")
    async def close(self, interaction: discord.Interaction, button: ui.Button):
        """Close a ticket with transcript generation"""
        tickets_cog = interaction.client.get_cog("TicketCog")
        if not tickets_cog or not tickets_cog.is_staff(interaction.user):
            await interaction.response.send_message("🚫 You don't have permission to close tickets.", ephemeral=True)
            return
        
        ticket_data = await interaction.client.db.get_ticket(interaction.channel.id)
        if not ticket_data:
            await interaction.response.send_message("❌ No ticket data found for this channel.", ephemeral=True)
            return
        
        await interaction.response.defer()
        
        try:
            user = await interaction.client.fetch_user(ticket_data["user_id"])
            await tickets_cog.close_channel(interaction.channel, user)
            
            ticket_type = ticket_data.get("type", "ticket")
            type_display = ticket_type.replace("_", " ").title()
            
            # Trigger instant statistics update
            if hasattr(interaction.client, 'stats_events'):
                await interaction.client.stats_events.on_ticket_closed({
                    **ticket_data,
                    "closed_by": interaction.user.id,
                    "closed_at": datetime.datetime.now().isoformat()
                })
            
            embed = discord.Embed(
                title="🔒 Ticket Closed",
                description=f"{type_display} has been closed and transcript sent to user.",
                color=0x808080,
                timestamp=datetime.datetime.now()
            )
            embed.set_footer(text=f"Closed by {interaction.user.display_name}")
            
            await interaction.followup.send(embed=embed)
            
        except Exception as e:
            logger.error(f"Error closing ticket: {e}")
            await interaction.followup.send(f"❌ Error closing ticket: {str(e)}", ephemeral=True)

    @ui.button(label="🔄 Reopen", style=discord.ButtonStyle.secondary, custom_id="persistent_ticket_reopen")
    async def reopen(self, interaction: discord.Interaction, button: ui.Button):
        """Reopen a closed ticket (admin only)"""
        tickets_cog = interaction.client.get_cog("TicketCog")
        if not tickets_cog or not tickets_cog.is_admin(interaction.user):
            await interaction.response.send_message("🚫 Only administrators can reopen tickets.", ephemeral=True)
            return
        
        ticket_data = await interaction.client.db.get_ticket(interaction.channel.id)
        if not ticket_data:
            await interaction.response.send_message("❌ No ticket data found for this channel.", ephemeral=True)
            return
        
        user = interaction.guild.get_member(ticket_data["user_id"])
        if user:
            # Restore user permissions
            overwrites = interaction.channel.overwrites
            overwrites[user] = discord.PermissionOverwrite(
                view_channel=True, 
                send_messages=True, 
                read_messages=True,
                add_reactions=True,
                attach_files=True
            )
            await interaction.channel.edit(overwrites=overwrites)
            
            # Move back to active category
            active_cat = interaction.guild.get_channel(interaction.client.config.categories["tickets"])
            await interaction.channel.edit(category=active_cat)
            
            # Update database
            await interaction.client.db.update_ticket_status(interaction.channel.id, "open")
            
            ticket_type = ticket_data.get("type", "ticket")
            type_display = ticket_type.replace("_", " ").title()
            
            # Trigger instant statistics update
            if hasattr(interaction.client, 'stats_events'):
                await interaction.client.stats_events.on_ticket_reopened({
                    **ticket_data,
                    "reopened_by": interaction.user.id,
                    "reopened_at": datetime.datetime.now().isoformat()
                })
            
            embed = discord.Embed(
                title="🔄 Ticket Reopened",
                description=f"{type_display} has been reopened by {interaction.user.mention}",
                color=0x0099FF,
                timestamp=datetime.datetime.now()
            )
            embed.set_footer(text=f"Reopened by {interaction.user.display_name}")
            
            await interaction.response.send_message(embed=embed)
            
            # Notify user
            try:
                embed_dm = discord.Embed(
                    title="🔄 Ticket Reopened",
                    description=f"Your {type_display.lower()} has been reopened by an administrator.",
                    color=0x0099FF
                )
                embed_dm.add_field(
                    name="What Now?",
                    value="You can continue the conversation in your ticket channel.",
                    inline=False
                )
                await user.send(embed=embed_dm)
            except:
                logger.warning(f"Could not notify user {ticket_data['user_id']} about reopening")
        else:
            await interaction.response.send_message("❌ User not found in server.", ephemeral=True)

class LicensedPersistentStaffApply(ui.View):
    """Enhanced staff application system with license validation"""
    
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="💼 Apply for Staff", style=discord.ButtonStyle.primary, custom_id="persistent_staff_apply")
    async def apply_now(self, interaction: discord.Interaction, button: ui.Button):
        """Handle staff application with license check"""
        # License check for applications feature
        if not interaction.client.config.license_manager.can_use_feature("applications"):
            embed = discord.Embed(
                title="🔒 Professional Feature",
                description="Staff applications require **Professional** license or higher.",
                color=0xFF6B6B
            )
            embed.add_field(
                name="💎 Upgrade to Professional",
                value="[Unlock Staff Applications](https://hyperticky.com/upgrade)",
                inline=False
            )
            embed.add_field(
                name="Professional Features Include:",
                value="• Staff Applications\n• Advanced Reports\n• Multi-Guild Support\n• Priority Support",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        applications_cog = interaction.client.get_cog("ApplicationsCog")
        if not applications_cog:
            await interaction.response.send_message("❌ Applications system not available.", ephemeral=True)
            return
            
        open_positions = await interaction.client.db.get_open_positions()
        if not open_positions:
            embed = discord.Embed(
                title="📋 No Open Positions",
                description="There are currently no open staff positions.",
                color=0xFFAA00
            )
            embed.add_field(
                name="Check Back Later",
                value="New positions are posted regularly. Please check back soon!",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        from cogs.applications import PositionSelect
        view = ui.View()
        view.add_item(PositionSelect(open_positions, applications_cog))
        
        embed = discord.Embed(
            title="💼 Staff Application",
            description=f"Select from **{len(open_positions)}** available position(s):",
            color=0x0099FF
        )
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

class LicensedPersistentSuggestion(ui.View):
    """Enhanced suggestion system with license validation"""
    
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="💡 Submit Suggestion", style=discord.ButtonStyle.primary, custom_id="persistent_suggestion")
    async def suggest(self, interaction: discord.Interaction, button: ui.Button):
        """Handle suggestion submission with license check"""
        # License check for suggestions feature
        if not interaction.client.config.license_manager.can_use_feature("suggestions"):
            embed = discord.Embed(
                title="🔒 Professional Feature",
                description="Community suggestions require **Professional** license or higher.",
                color=0xFF6B6B
            )
            embed.add_field(
                name="💎 Upgrade to Professional",
                value="[Unlock Suggestion System](https://hyperticky.com/upgrade)",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        suggestions_cog = interaction.client.get_cog("SuggestionsCog")
        if not suggestions_cog:
            await interaction.response.send_message("❌ Suggestions system not available.", ephemeral=True)
            return
            
        from cogs.suggestions import SuggestionModal
        await interaction.response.send_modal(SuggestionModal(suggestions_cog))

class HyperTickyBot(commands.Bot):
    """
    HyperTicky Pro - Enterprise Discord Ticket Bot
    Commercial Version 2.0 with Advanced Licensing and Features
    """
    
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.guilds = True
        
        super().__init__(
            command_prefix=['!ht.', '!hyperticky.'],  # Professional branded prefixes
            intents=intents,
            help_command=None,
            case_insensitive=True,
            strip_after_prefix=True
        )
        
        logger.info("[INIT] Initializing HyperTicky Pro components...")
        
        # Initialize enhanced configuration system
        try:
            self.config = SecureConfig()
            logger.info("✅ Secure configuration loaded")
        except Exception as e:
            logger.error(f"❌ Configuration failed: {e}")
            raise
        
        # Initialize commercial components
        self.license_manager = self.config.license_manager
        self.trial_limits = TrialLimitations(self.license_manager)
        self.rate_limiter = RateLimiter()
        self.validation_framework = ValidationFramework()
        
        # Initialize database with enhanced connection
        self.db = DatabaseManager(self.config.database)
        
        # Bot state tracking
        self.synced = False
        self.startup_time = datetime.datetime.now()
        self.shutdown_initiated = False
        
        # Performance tracking
        self.command_count = 0
        self.error_count = 0
        
        # Add enhanced persistent views
        self.add_persistent_views()
        logger.info("✅ HyperTicky Pro initialized successfully")
        
    def add_persistent_views(self):
        """Add commercial persistent views with enhanced features"""
        try:
            self.add_view(LicensedPersistentCategoryView())
            self.add_view(EnhancedPersistentTicketButtons())
            self.add_view(LicensedPersistentStaffApply())
            self.add_view(LicensedPersistentSuggestion())
            logger.info("✅ Licensed persistent views registered")
        except Exception as e:
            logger.error(f"❌ Failed to add persistent views: {e}")
        
    async def setup_hook(self):
        """Enhanced setup process with comprehensive validation"""
        logger.info("🚀 Starting HyperTicky Pro setup process...")
        
        # Step 1: License Validation
        await self._validate_license()
        
        # Step 2: Database Initialization
        await self._initialize_database()
        
        # Step 3: Load Licensed Cogs
        await self._load_licensed_cogs()
        
        # Step 4: Setup Event-Driven Statistics
        await self._setup_statistics_system()
        
        # Step 5: Update UI Components
        await self._update_ui_components()
        
        logger.info("🎯 HyperTicky Pro setup completed successfully")
    
    async def _validate_license(self):
        """Validate license with comprehensive error handling"""
        try:
            logger.info("🔐 Validating license...")
            license_result = await self.config.validate_license_async()
            
            if not license_result.get('valid'):
                error = license_result.get('error', 'Unknown error')
                
                if error == 'No license key provided':
                    logger.warning("⚠️ No license key - running in TRIAL mode")
                    logger.info("💎 Get your license: https://hyperticky.com/purchase")
                    logger.info("🎯 Trial limitations: 14 days, 10 tickets/day, basic features only")
                elif 'timeout' in error.lower():
                    logger.warning("⚠️ License server timeout - attempting offline validation")
                else:
                    logger.error(f"❌ License validation failed: {error}")
                    logger.info("🔄 Continuing in trial mode...")
                    
            else:
                tier = license_result.get('tier', 'unknown').upper()
                expires_in = self.license_manager.get_days_until_expiry()
                
                if expires_in < 999999:  # Not perpetual
                    logger.info(f"✅ License VALID - Tier: {tier} (expires in {expires_in} days)")
                    if expires_in <= 7:
                        logger.warning(f"⚠️ License expires in {expires_in} days - renewal required soon!")
                else:
                    logger.info(f"✅ License VALID - Tier: {tier} (perpetual)")
                
                # Report successful startup
                await self.license_manager.report_usage("bot_startup", {
                    "version": "2.0.0",
                    "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
                    "platform": sys.platform
                })
                
        except Exception as e:
            logger.error(f"❌ License validation error: {e}")
            logger.info("🔄 Continuing in trial mode with limited features...")
    
    async def _initialize_database(self):
        """Initialize database with error handling"""
        try:
            logger.info("🗄️ Initializing database...")
            await self.db.initialize()
            logger.info("✅ Database connection established")
            
            # Test database connectivity
            test_result = await self.db.fetchone("SELECT 1 as test")
            if test_result and test_result.get("test") == 1:
                logger.info("✅ Database functionality verified")
            else:
                raise Exception("Database test query failed")
                
        except Exception as e:
            logger.error(f"❌ Database initialization failed: {e}")
            logger.error("Bot cannot start without database. Please check your configuration.")
            raise
    
    async def _load_licensed_cogs(self):
        """Load cogs based on license tier with detailed logging"""
        logger.info("📦 Loading cogs based on license tier...")
        
        cogs_dir = Path("cogs")
        if not cogs_dir.exists():
            logger.error("❌ Cogs directory not found!")
            return
        
        # Core cogs (always available)
        core_cogs = {
            "tickets": "Core ticket management",
            "priorities": "Priority system",
        }
        
        # License-gated features
        licensed_features = {
            "reports": ("reports", "Player and mod reporting system"),
            "applications": ("applications", "Staff application system"), 
            "suggestions": ("suggestions", "Community suggestion system"),
            "faq_system": ("user_experience", "FAQ and user experience features"),
            "canned_responses": ("enhancements", "Canned responses and automation"),
            "advanced_analytics": ("statistics", "Advanced analytics and reporting")
        }
        
        # Utility cogs (always loaded if available)
        utility_cogs = {
            "restart_recovery": "System recovery and monitoring",
            "updater": "Auto-update system"
        }
        
        loaded_count = 0
        skipped_count = 0
        
        # Load core cogs first
        logger.info("📋 Loading core cogs...")
        for cog_name, description in core_cogs.items():
            if await self._load_cog_safe(f"cogs.{cog_name}", description):
                loaded_count += 1
            else:
                skipped_count += 1
        
        # Load licensed features
        logger.info("🔐 Loading licensed features...")
        for feature, (cog_name, description) in licensed_features.items():
            if self.license_manager.can_use_feature(feature):
                if await self._load_cog_safe(f"cogs.{cog_name}", f"{description} (Licensed)"):
                    loaded_count += 1
                    logger.info(f"  ✅ {feature} - {description}")
                else:
                    skipped_count += 1
            else:
                tier = self.license_manager.get_license_tier()
                logger.info(f"  🔒 {feature} - Requires higher license (current: {tier})")
                skipped_count += 1
        
        # Load utility cogs
        logger.info("🛠️ Loading utility cogs...")
        for cog_name, description in utility_cogs.items():
            if await self._load_cog_safe(f"cogs.{cog_name}", description):
                loaded_count += 1
            else:
                skipped_count += 1
        
        # Statistics cog is special - always load but features may be limited
        if await self._load_cog_safe("cogs.statistics", "Statistics system (Event-driven)"):
            loaded_count += 1
        
        logger.info(f"📦 Cog loading complete: {loaded_count} loaded, {skipped_count} skipped")
    
    async def _load_cog_safe(self, cog_path: str, description: str = "") -> bool:
        """Safely load a cog with comprehensive error handling"""
        try:
            await self.load_extension(cog_path)
            logger.info(f"  ✅ {cog_path.split('.')[-1]} - {description}")
            return True
        except commands.ExtensionNotFound:
            logger.warning(f"  ⚠️ {cog_path} - File not found")
            return False
        except commands.ExtensionFailed as e:
            logger.error(f"  ❌ {cog_path} - Load failed: {e.original}")
            return False
        except Exception as e:
            logger.error(f"  ❌ {cog_path} - Unexpected error: {e}")
            return False
    
    async def _setup_statistics_system(self):
        """Setup event-driven statistics system"""
        try:
            logger.info("📊 Setting up event-driven statistics...")
            
            # Import the statistics event manager
            from cogs.statistics import StatisticsEventManager
            
            # Initialize the statistics event manager
            self.stats_events = StatisticsEventManager(self)
            
            # Load existing statistics messages for auto-update
            stats_messages = await self.db.get_statistics_messages()
            for msg_data in stats_messages:
                self.stats_events.registered_messages.add((msg_data["channel_id"], msg_data["message_id"]))
            
            logger.info(f"✅ Statistics system ready - {len(stats_messages)} auto-update targets loaded")
            
        except ImportError:
            logger.warning("⚠️ Statistics cog not available - event system disabled")
        except Exception as e:
            logger.error(f"❌ Statistics setup failed: {e}")
    
    async def _update_ui_components(self):
        """Update UI components with fresh data"""
        try:
            logger.info("🎨 Updating UI components...")
            await asyncio.sleep(2)  # Wait for database to be fully ready
            
            categories = await self.db.get_categories()
            if categories:
                for view in self.persistent_views:
                    if isinstance(view, LicensedPersistentCategoryView):
                        select = view.children[0]
                        select.options = [
                            discord.SelectOption(
                                label=cat,
                                value=cat,
                                description=f"Create a {cat.lower()} ticket"
                            ) for cat in categories
                        ]
                        logger.info(f"✅ Updated category options: {', '.join(categories)}")
                        break
            else:
                logger.warning("⚠️ No categories found - creating defaults")
                
        except Exception as e:
            logger.error(f"❌ UI update failed: {e}")
    
    async def on_ready(self):
        """Enhanced ready event with comprehensive status display"""
        uptime = datetime.datetime.now() - self.startup_time
        
        # Display startup banner
        logger.info("=" * 60)
        logger.info("🎫 HyperTicky Pro - READY FOR SERVICE")
        logger.info(f"🤖 Bot: {self.user} (ID: {self.user.id})")
        logger.info(f"⏱️ Startup Time: {uptime.total_seconds():.2f} seconds")
        logger.info(f"🌐 Guilds: {len(self.guilds)} connected")
        logger.info(f"👥 Users: {len(self.users)} total")
        logger.info(f"🔧 Cogs: {len(self.cogs)} loaded")
        
        # Validate target guild
        guild = self.get_guild(self.config.guild_id)
        if guild:
            logger.info(f"✅ Target Guild: {guild.name} ({guild.member_count} members)")
            
            # Display license status
            license_info = self.license_manager.get_license_info()
            await self._display_license_status(license_info)
            
            # Sync commands if needed
            if not self.synced:
                await self._sync_commands_with_validation(guild)
                self.synced = True
            
            # Auto-refresh existing panels
            await self._auto_refresh_panels(guild)
            
            # Display feature availability
            await self._display_feature_status()
            
        else:
            logger.error(f"❌ TARGET GUILD NOT FOUND: {self.config.guild_id}")
            logger.error("Please check your guild_id in config.json5")
            return
        
        logger.info("=" * 60)
        logger.info("🚀 HyperTicky Pro is FULLY OPERATIONAL!")
        logger.info("📞 Support: https://support.hyperticky.com")
        logger.info("📖 Docs: https://docs.hyperticky.com")
        logger.info("=" * 60)
    
    async def _display_license_status(self, license_info: dict):
        """Display detailed license status"""
        tier = license_info['tier'].upper()
        
        if license_info['valid']:
            if license_info['expires_in_days'] < 999999:
                logger.info(f"📜 License: {tier} (expires in {license_info['expires_in_days']} days)")
                
                # Warning for soon-to-expire licenses
                if license_info['expires_in_days'] <= 7:
                    logger.warning("⚠️ LICENSE EXPIRING SOON! Please renew at https://hyperticky.com/renew")
                elif license_info['expires_in_days'] <= 30:
                    logger.info("ℹ️ License renewal recommended: https://hyperticky.com/renew")
            else:
                logger.info(f"📜 License: {tier} (perpetual)")
                
            if license_info.get('offline_mode'):
                logger.warning("⚠️ Running in OFFLINE mode - limited license validation")
        else:
            logger.info(f"📜 License: {tier} MODE")
            trial_status = self.trial_limits.get_trial_status()
            if trial_status.get('is_trial'):
                days_remaining = trial_status.get('days_remaining', 0)
                logger.info(f"🎯 Trial: {days_remaining} days remaining")
                if days_remaining <= 3:
                    logger.warning("⚠️ TRIAL EXPIRING SOON! Upgrade at https://hyperticky.com/upgrade")
    
    async def _sync_commands_with_validation(self, guild):
        """Sync commands with license validation and detailed logging"""
        try:
            logger.info("🔄 Syncing slash commands...")
            
            # Clear existing commands
            self.tree.clear_commands(guild=guild)
            
            # Track command registration
            registered_commands = []
            skipped_commands = []
            
            # Register commands from each cog
            for cog_name, cog in self.cogs.items():
                cog_commands = 0
                for cmd in cog.get_app_commands():
                    try:
                        # Check if command requires specific features
                        required_features = getattr(cmd, '_required_features', [])
                        if required_features:
                            if not all(self.license_manager.can_use_feature(f) for f in required_features):
                                skipped_commands.append(f"{cog_name}.{cmd.name} (license required)")
                                continue
                        
                        self.tree.add_command(cmd, guild=guild)
                        registered_commands.append(f"{cog_name}.{cmd.name}")
                        cog_commands += 1
                        
                    except Exception as e:
                        skipped_commands.append(f"{cog_name}.{cmd.name} (error: {e})")
                
                if cog_commands > 0:
                    logger.info(f"  ✅ {cog_name}: {cog_commands} commands registered")
            
            # Perform the sync
            synced = await self.tree.sync(guild=guild)
            logger.info(f"✅ Command sync complete: {len(synced)} commands active")
            
            # Log detailed results
            if registered_commands:
                logger.info(f"📋 Active commands: {', '.join([cmd.split('.')[-1] for cmd in registered_commands])}")
            
            if skipped_commands:
                logger.info(f"🔒 Skipped commands: {len(skipped_commands)} (license restrictions)")
                
        except Exception as e:
            logger.error(f"❌ Command sync failed: {e}")
            traceback.print_exc()
    
    async def _auto_refresh_panels(self, guild):
        """Auto-refresh existing panels with enhanced detection"""
        try:
            logger.info("🔄 Auto-refreshing existing panels...")
            refreshed_count = 0
            
            categories = await self.db.get_categories()
            
            for channel in guild.text_channels:
                # Check permissions
                if not channel.permissions_for(guild.me).read_message_history:
                    continue
                if not channel.permissions_for(guild.me).send_messages:
                    continue
                
                try:
                    async for message in channel.history(limit=50):
                        if message.author != self.user or not message.embeds:
                            continue
                        
                        embed = message.embeds[0]
                        title = embed.title or ""
                        description = embed.description or ""
                        
                        # Ticket creation panels
                        if any(keyword in title.lower() for keyword in ["ticket", "report", "create"]):
                            if categories and self.license_manager.can_use_feature("tickets"):
                                view = LicensedPersistentCategoryView()
                                select = view.children[0]
                                select.options = [
                                    discord.SelectOption(label=cat, value=cat, description=f"Create a {cat.lower()} ticket")
                                    for cat in categories
                                ]
                                await message.edit(view=view)
                                refreshed_count += 1
                                logger.info(f"  ✅ Ticket panel refreshed in #{channel.name}")
                        
                        # Staff application panels
                        elif "application" in title.lower() or "staff" in title.lower():
                            if self.license_manager.can_use_feature("applications"):
                                view = LicensedPersistentStaffApply()
                                await message.edit(view=view)
                                refreshed_count += 1
                                logger.info(f"  ✅ Staff panel refreshed in #{channel.name}")
                        
                        # Suggestion panels
                        elif "suggestion" in title.lower():
                            if self.license_manager.can_use_feature("suggestions"):
                                view = LicensedPersistentSuggestion()
                                await message.edit(view=view)
                                refreshed_count += 1
                                logger.info(f"  ✅ Suggestion panel refreshed in #{channel.name}")
                        
                        # Ticket management buttons
                        elif (channel.name.startswith(("ticket-", "report-", "suggestion-", "application-")) 
                              and message.components):
                            view = EnhancedPersistentTicketButtons()
                            await message.edit(view=view)
                            refreshed_count += 1
                            logger.info(f"  ✅ Ticket buttons refreshed in #{channel.name}")
                
                except (discord.Forbidden, discord.HTTPException):
                    continue
                except Exception as e:
                    logger.warning(f"Error refreshing #{channel.name}: {e}")
                    continue
            
            if refreshed_count > 0:
                logger.info(f"✅ Auto-refresh complete: {refreshed_count} panels updated")
            else:
                logger.info("ℹ️ No existing panels found to refresh")
                
        except Exception as e:
            logger.error(f"❌ Auto-refresh failed: {e}")
    
    async def _display_feature_status(self):
        """Display current feature availability"""
        tier = self.license_manager.get_license_tier()
        
        features = {
            "tickets": "Core Ticketing",
            "reports": "Player/Mod Reports", 
            "applications": "Staff Applications",
            "suggestions": "Community Suggestions",
            "advanced_analytics": "Advanced Analytics",
            "multi_guild": "Multi-Guild Support",
            "white_label": "White Label Branding"
        }
        
        logger.info(f"🎯 Feature Status (License: {tier.upper()}):")
        
        for feature, name in features.items():
            if self.license_manager.can_use_feature(feature):
                logger.info(f"  ✅ {name}")
            else:
                logger.info(f"  🔒 {name} (requires upgrade)")
    
    def get_persistent_ticket_buttons(self):
        """Get enhanced persistent ticket buttons for new tickets"""
        return EnhancedPersistentTicketButtons()
    
    async def on_application_command(self, interaction: discord.Interaction):
        """Track command usage and performance"""
        self.command_count += 1
        
        # Log command usage for analytics
        try:
            await self.license_manager.report_usage(
                "command_executed",
                {
                    "command": interaction.command.name if interaction.command else "unknown",
                    "user_id": interaction.user.id,
                    "guild_id": interaction.guild.id if interaction.guild else None
                }
            )
        except:
            pass  # Don't let analytics break functionality
    
    async def on_application_command_error(self, interaction: discord.Interaction, error):
        """Enhanced error handling with license-aware messages"""
        self.error_count += 1
        
        # Handle license-related errors
        if isinstance(error, PermissionError):
            embed = discord.Embed(
                title="🔒 Feature Not Available",
                description=str(error),
                color=0xFF6B6B
            )
            
            license_info = self.license_manager.get_license_info()
            current_tier = license_info['tier']
            
            if current_tier in ['trial', 'basic']:
                embed.add_field(
                    name="💎 Upgrade Your License",
                    value="[View Pricing & Upgrade](https://hyperticky.com/upgrade)",
                    inline=False
                )
                
                if current_tier == 'trial':
                    trial_status = self.trial_limits.get_trial_status()
                    embed.add_field(
                        name="Trial Status",
                        value=f"Days Remaining: **{trial_status.get('days_remaining', 0)}**",
                        inline=True
                    )
            
            embed.set_footer(text="HyperTicky Pro - Enterprise Discord Solutions")
            
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(embed=embed, ephemeral=True)
                else:
                    await interaction.followup.send(embed=embed, ephemeral=True)
            except:
                pass
            
            logger.warning(f"License restriction: {interaction.user} tried to use {interaction.command}")
            return
        
        # Handle other errors
        logger.error(f"Command error in {interaction.command}: {error}")
        
        # User-friendly error message
        embed = discord.Embed(
            title="❌ Command Error",
            description="An unexpected error occurred. Please try again later.",
            color=0xFF0000
        )
        
        if isinstance(error, commands.CommandOnCooldown):
            embed.description = f"Command is on cooldown. Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error, commands.MissingPermissions):
            embed.description = "You don't have permission to use this command."
        elif isinstance(error, commands.BotMissingPermissions):
            embed.description = "I don't have the required permissions to execute this command."
        
        embed.set_footer(text="If this persists, contact support at https://support.hyperticky.com")
        
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)
        except:
            pass
    
    async def on_error(self, event, *args, **kwargs):
        """Enhanced error logging"""
        logger.error(f"Unhandled error in {event}: {traceback.format_exc()}")
    
    async def close(self):
        """Enhanced cleanup on shutdown"""
        if self.shutdown_initiated:
            return
        
        self.shutdown_initiated = True
        logger.info("🔄 Initiating HyperTicky Pro shutdown...")
        
        # Calculate uptime
        uptime = datetime.datetime.now() - self.startup_time
        
        # Report shutdown statistics
        try:
            await self.license_manager.report_usage("bot_shutdown", {
                "uptime_seconds": uptime.total_seconds(),
                "commands_executed": self.command_count,
                "errors_encountered": self.error_count
            })
        except:
            pass
        
        # Close database connection
        if hasattr(self, 'db'):
            try:
                await self.db.close()
                logger.info("✅ Database connection closed")
            except Exception as e:
                logger.error(f"❌ Error closing database: {e}")
        
        # Shutdown logging
        logger.info(f"📊 Session Stats: {self.command_count} commands, {self.error_count} errors")
        logger.info(f"⏱️ Total Uptime: {uptime}")
        logger.info("✅ HyperTicky Pro shutdown complete")
        
        await super().close()

async def main():
    """Enhanced main function with professional error handling and reporting"""
    
    # Check Python version
    if sys.version_info < (3, 8):
        print("❌ Python 3.8+ required")
        print(f"Current version: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
        return 1
    
    # Check for configuration file
    if not os.path.exists('config.json5'):
        logger.error("❌ Configuration file 'config.json5' not found!")
        logger.info("Please run the bot once to generate the default configuration.")
        logger.info("Then edit config.json5 with your bot token and settings.")
        return 1
    
    try:
        # Display startup banner
        print("=" * 60)
        print("🎫 HyperTicky Pro - Enterprise Discord Ticket Bot")
        print("Version 2.0.0 - Commercial Edition")
        print("© 2024 HyperTicky Solutions")
        print("🌐 https://hyperticky.com")
        print("=" * 60)
        
        # Initialize bot
        logger.info("🔧 Initializing HyperTicky Pro...")
        bot = HyperTickyBot()
        
        # Validate critical configuration
        if bot.config.bot_token in ["YOUR_BOT_TOKEN_HERE", ""]:
            logger.error("❌ Bot token not configured!")
            logger.info("Please edit config.json5 and set your Discord bot token.")
            logger.info("Get your bot token from: https://discord.com/developers/applications")
            return 1
        
        if bot.config.guild_id == 0:
            logger.error("❌ Guild ID not configured!")
            logger.info("Please edit config.json5 and set your Discord server ID.")
            return 1
        
        # Set event loop policy for Windows
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        
        # Start the bot
        logger.info("🚀 Starting HyperTicky Pro...")
        await bot.start(bot.config.bot_token)
        
    except discord.LoginFailure:
        logger.error("❌ Invalid bot token!")
        logger.info("Please check your bot token in config.json5")
        logger.info("Get a new token from: https://discord.com/developers/applications")
        return 1
        
    except discord.PrivilegedIntentsRequired:
        logger.error("❌ Bot needs privileged intents!")
        logger.info("Enable these intents in Discord Developer Portal:")
        logger.info("• Message Content Intent")
        logger.info("• Server Members Intent")
        logger.info("• Presence Intent")
        return 1
        
    except discord.HTTPException as e:
        logger.error(f"❌ Discord API error: {e}")
        if e.status == 401:
            logger.info("This usually means your bot token is invalid.")
        return 1
        
    except KeyboardInterrupt:
        logger.info("\n👋 Shutdown requested by user")
        return 0
        
    except Exception as e:
        logger.error(f"❌ Unexpected startup error: {e}")
        logger.error("Full traceback:")
        traceback.print_exc()
        return 1
        
    finally:
        # Ensure cleanup
        if 'bot' in locals() and not bot.shutdown_initiated:
            try:
                await bot.close()
            except:
                pass
    
    return 0

if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")
        sys.exit(0)
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        sys.exit(1)