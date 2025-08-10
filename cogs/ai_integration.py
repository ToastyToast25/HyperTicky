import asyncio
import aiohttp
import json
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class AIServiceManager:
    """
    Commercial AI service manager for HyperTicky Pro
    Supports both hosted AI service and BYOK (Bring Your Own Key)
    """
    
    def __init__(self, bot):
        self.bot = bot
        self.usage_tracker = AIUsageTracker()
        
        # AI Service Configuration
        self.services = {
            "anthropic": {
                "base_url": "https://api.anthropic.com/v1",
                "model": "claude-3-sonnet-20240229",
                "max_tokens": 1000,
                "cost_per_1k_tokens": 0.003  # Example pricing
            },
            "openai": {
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4-turbo-preview", 
                "max_tokens": 1000,
                "cost_per_1k_tokens": 0.01
            }
        }
        
        # License-based AI quotas
        self.ai_quotas = {
            "trial": {"daily_requests": 5, "monthly_tokens": 10000},
            "basic": {"daily_requests": 25, "monthly_tokens": 50000},
            "professional": {"daily_requests": 100, "monthly_tokens": 200000},
            "enterprise": {"daily_requests": 500, "monthly_tokens": 1000000}
        }

    async def process_ai_request(self, user_id: int, prompt: str, context_type: str = "general") -> Dict[str, Any]:
        """
        Process AI request with license validation and usage tracking
        """
        license_tier = self.bot.config.license_manager.get_license_tier()
        
        # Check if AI features are available for this tier
        if not self.bot.config.license_manager.can_use_feature("ai_assistance"):
            return {
                "success": False,
                "error": "AI assistance requires Professional license or higher",
                "upgrade_message": "Upgrade to Professional for AI-powered support"
            }
        
        # Check usage limits
        usage_check = await self.usage_tracker.check_limits(user_id, license_tier)
        if not usage_check["allowed"]:
            return {
                "success": False,
                "error": f"AI usage limit exceeded. {usage_check['limit_info']}",
                "reset_time": usage_check["reset_time"]
            }
        
        # Try user's API key first (if BYOK enabled)
        if self.bot.config.license_manager.can_use_feature("byok_ai"):
            user_key = await self.get_user_api_key(user_id)
            if user_key:
                result = await self._make_ai_request(prompt, context_type, user_key, use_user_key=True)
                if result["success"]:
                    await self.usage_tracker.track_usage(user_id, result["tokens_used"], "user_key")
                    return result
        
        # Fallback to hosted service
        result = await self._make_ai_request(prompt, context_type, self.get_service_key(), use_user_key=False)
        if result["success"]:
            await self.usage_tracker.track_usage(user_id, result["tokens_used"], "hosted")
            
            # Track revenue for hosted usage
            await self.track_revenue(license_tier, result["tokens_used"])
        
        return result

    async def _make_ai_request(self, prompt: str, context_type: str, api_key: str, use_user_key: bool = False) -> Dict[str, Any]:
        """Make actual AI API request"""
        try:
            # Choose service (could be configurable)
            service = "anthropic"  # or "openai"
            config = self.services[service]
            
            # Build system prompt based on context
            system_prompt = self.get_system_prompt(context_type)
            
            if service == "anthropic":
                return await self._anthropic_request(prompt, system_prompt, api_key, config)
            elif service == "openai":
                return await self._openai_request(prompt, system_prompt, api_key, config)
                
        except Exception as e:
            logging.error(f"AI request failed: {e}")
            return {
                "success": False,
                "error": "AI service temporarily unavailable",
                "technical_error": str(e)
            }

    async def _anthropic_request(self, prompt: str, system_prompt: str, api_key: str, config: Dict) -> Dict[str, Any]:
        """Make Anthropic API request"""
        headers = {
            "x-api-key": api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01"
        }
        
        payload = {
            "model": config["model"],
            "max_tokens": config["max_tokens"],
            "system": system_prompt,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{config['base_url']}/messages",
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=30)
            ) as response:
                
                if response.status == 200:
                    data = await response.json()
                    return {
                        "success": True,
                        "response": data["content"][0]["text"],
                        "tokens_used": data["usage"]["input_tokens"] + data["usage"]["output_tokens"],
                        "model": config["model"]
                    }
                else:
                    error_data = await response.json()
                    return {
                        "success": False,
                        "error": error_data.get("error", {}).get("message", "API request failed"),
                        "status_code": response.status
                    }

    def get_system_prompt(self, context_type: str) -> str:
        """Get appropriate system prompt based on context"""
        prompts = {
            "ticket_analysis": """You are an AI assistant for HyperTicky Pro, a professional Discord ticket management system. 
            Analyze support tickets and provide helpful suggestions to staff. Be concise, professional, and focus on actionable advice.
            Consider priority levels, user experience, and efficient resolution strategies.""",
            
            "faq_generation": """You are helping generate FAQ entries for a Discord support system. 
            Create clear, helpful answers that users can easily understand. Focus on common issues and step-by-step solutions.""",
            
            "response_suggestion": """You are assisting support staff with response suggestions. 
            Provide professional, empathetic, and solution-focused responses. Maintain the brand voice and be helpful.""",
            
            "general": """You are an AI assistant for HyperTicky Pro Discord bot support system. 
            Provide helpful, professional assistance while maintaining a friendly tone."""
        }
        
        return prompts.get(context_type, prompts["general"])

    async def get_user_api_key(self, user_id: int) -> Optional[str]:
        """Get user's stored API key (encrypted)"""
        # This would retrieve from database with encryption
        # Implementation depends on your security requirements
        result = await self.bot.db.fetchone(
            "SELECT encrypted_api_key FROM user_ai_keys WHERE user_id = ?",
            (user_id,)
        )
        
        if result:
            # Decrypt the key (implement proper encryption)
            return self.decrypt_api_key(result["encrypted_api_key"])
        return None

    def get_service_key(self) -> str:
        """Get your hosted service API key"""
        # This should be stored securely (environment variable, etc.)
        import os
        return os.getenv("HYPERTICKY_AI_API_KEY")

    async def track_revenue(self, license_tier: str, tokens_used: int):
        """Track revenue from AI usage"""
        # Calculate cost based on your pricing model
        cost_per_token = 0.000005  # Example: $0.005 per 1k tokens
        revenue = tokens_used * cost_per_token
        
        await self.bot.db.execute("""
            INSERT INTO ai_revenue_tracking 
            (license_tier, tokens_used, revenue, timestamp) 
            VALUES (?, ?, ?, ?)
        """, (license_tier, tokens_used, revenue, datetime.now().isoformat()))


class AIUsageTracker:
    """Track AI usage limits and quotas"""
    
    def __init__(self):
        self.daily_cache = {}  # In-memory cache for performance
    
    async def check_limits(self, user_id: int, license_tier: str) -> Dict[str, Any]:
        """Check if user can make AI request"""
        quotas = {
            "trial": {"daily": 5, "monthly": 100},
            "basic": {"daily": 25, "monthly": 500}, 
            "professional": {"daily": 100, "monthly": 2000},
            "enterprise": {"daily": 500, "monthly": 10000}
        }
        
        tier_quotas = quotas.get(license_tier, quotas["trial"])
        
        # Check daily usage
        today = datetime.now().date().isoformat()
        daily_usage = await self.get_usage(user_id, "daily", today)
        
        if daily_usage >= tier_quotas["daily"]:
            return {
                "allowed": False,
                "limit_info": f"Daily limit reached ({daily_usage}/{tier_quotas['daily']})",
                "reset_time": "Tomorrow"
            }
        
        # Check monthly usage
        month = datetime.now().strftime("%Y-%m")
        monthly_usage = await self.get_usage(user_id, "monthly", month)
        
        if monthly_usage >= tier_quotas["monthly"]:
            return {
                "allowed": False,
                "limit_info": f"Monthly limit reached ({monthly_usage}/{tier_quotas['monthly']})",
                "reset_time": "Next month"
            }
        
        return {
            "allowed": True,
            "remaining_daily": tier_quotas["daily"] - daily_usage,
            "remaining_monthly": tier_quotas["monthly"] - monthly_usage
        }
    
    async def get_usage(self, user_id: int, period: str, period_value: str) -> int:
        """Get current usage for user in specified period"""
        # Implementation would query database
        # This is a simplified version
        return 0
    
    async def track_usage(self, user_id: int, tokens_used: int, source: str):
        """Track AI usage"""
        await self.bot.db.execute("""
            INSERT INTO ai_usage_tracking 
            (user_id, tokens_used, source, timestamp) 
            VALUES (?, ?, ?, ?)
        """, (user_id, tokens_used, source, datetime.now().isoformat()))


class AIFeaturesCog(commands.Cog):
    """AI-powered features for HyperTicky Pro"""
    
    def __init__(self, bot):
        self.bot = bot
        self.ai_service = AIServiceManager(bot)
    
    @app_commands.command(name="ai_analyze", description="AI analysis of current ticket")
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_analyze(self, interaction: discord.Interaction):
        """AI-powered ticket analysis"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Check if this is a ticket channel
        if not interaction.channel.name.startswith(("ticket-", "report-", "application-")):
            await interaction.response.send_message("❌ This command can only be used in ticket channels.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Gather ticket context
            ticket_data = await self.bot.db.get_ticket(interaction.channel.id)
            if not ticket_data:
                await interaction.followup.send("❌ No ticket data found.")
                return
            
            # Get recent messages for context
            messages = []
            async for msg in interaction.channel.history(limit=20):
                if not msg.author.bot and msg.content.strip():
                    messages.append(f"{msg.author.display_name}: {msg.content}")
            
            messages.reverse()  # Chronological order
            
            # Build analysis prompt
            prompt = f"""
            Analyze this support ticket:
            
            Type: {ticket_data.get('type', 'ticket')}
            Category: {ticket_data.get('category', 'N/A')}
            Priority: {ticket_data.get('priority', 'N/A')}
            Status: {ticket_data.get('status', 'open')}
            
            Recent conversation:
            {chr(10).join(messages[-10:])}  # Last 10 messages
            
            Please provide:
            1. Summary of the issue
            2. Suggested next actions
            3. Priority assessment
            4. Estimated resolution time
            """
            
            # Make AI request
            result = await self.ai_service.process_ai_request(
                interaction.user.id, 
                prompt, 
                "ticket_analysis"
            )
            
            if result["success"]:
                embed = discord.Embed(
                    title="🤖 AI Ticket Analysis",
                    description=result["response"],
                    color=self.bot.config.get_color("primary")
                )
                embed.add_field(
                    name="🧠 Model",
                    value=result.get("model", "Unknown"),
                    inline=True
                )
                embed.add_field(
                    name="⚡ Tokens Used",
                    value=str(result.get("tokens_used", 0)),
                    inline=True
                )
                embed.set_footer(text="AI Analysis • HyperTicky Pro")
                
                await interaction.followup.send(embed=embed)
            else:
                await interaction.followup.send(f"❌ AI Analysis failed: {result['error']}")
                
        except Exception as e:
            await interaction.followup.send(f"❌ Error during analysis: {str(e)}")
    
    @app_commands.command(name="ai_suggest", description="Get AI-suggested response")
    @app_commands.describe(context="Additional context for the suggestion")
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_suggest(self, interaction: discord.Interaction, context: str = ""):
        """AI-powered response suggestions"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Get recent conversation
            messages = []
            async for msg in interaction.channel.history(limit=10):
                if msg.content.strip():
                    role = "Staff" if any(self.bot.get_role(rid) in msg.author.roles 
                                        for rid in [self.bot.config.roles.get("support"), 
                                                  self.bot.config.roles.get("moderator"),
                                                  self.bot.config.roles.get("admin")]) else "User"
                    messages.append(f"{role}: {msg.content}")
            
            messages.reverse()
            
            prompt = f"""
            Based on this support conversation, suggest a helpful professional response:
            
            {chr(10).join(messages)}
            
            Additional context: {context}
            
            Provide a response that is:
            - Professional and empathetic
            - Solution-focused
            - Clear and actionable
            - Appropriate for the {self.bot.config.license_manager.get_license_tier()} service tier
            """
            
            result = await self.ai_service.process_ai_request(
                interaction.user.id,
                prompt,
                "response_suggestion"
            )
            
            if result["success"]:
                embed = discord.Embed(
                    title="💡 AI Response Suggestion",
                    description=result["response"],
                    color=0x00D4AA
                )
                embed.add_field(
                    name="📝 Usage",
                    value="Review and edit before sending to ensure accuracy",
                    inline=False
                )
                
                await interaction.followup.send(embed=embed)
            else:
                await interaction.followup.send(f"❌ Suggestion failed: {result['error']}")
                
        except Exception as e:
            await interaction.followup.send(f"❌ Error generating suggestion: {str(e)}")

    @app_commands.command(name="ai_settings", description="Configure AI settings")
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_settings(self, interaction: discord.Interaction):
        """Configure AI settings and view usage"""
        license_tier = self.bot.config.license_manager.get_license_tier()
        
        embed = discord.Embed(
            title="🤖 AI Assistant Settings",
            color=self.bot.config.get_color("primary")
        )
        
        # Show current tier and quotas
        quotas = self.ai_service.ai_quotas.get(license_tier, {})
        embed.add_field(
            name="📜 Current License",
            value=f"{license_tier.title()} Tier",
            inline=True
        )
        embed.add_field(
            name="📊 Daily Quota",
            value=f"{quotas.get('daily_requests', 0)} requests",
            inline=True
        )
        embed.add_field(
            name="📈 Monthly Quota", 
            value=f"{quotas.get('monthly_tokens', 0):,} tokens",
            inline=True
        )
        
        # BYOK availability
        if self.bot.config.license_manager.can_use_feature("byok_ai"):
            embed.add_field(
                name="🔑 Bring Your Own Key",
                value="✅ Available - Set your API key for unlimited usage",
                inline=False
            )
        else:
            embed.add_field(
                name="🔑 Bring Your Own Key",
                value="🔒 Upgrade to Professional for BYOK",
                inline=False
            )
        
        # Usage stats (if admin)
        if self.is_admin(interaction.user):
            # Add usage statistics
            embed.add_field(
                name="📊 Usage Commands",
                value="`/ai_analyze` - Analyze tickets\n`/ai_suggest` - Response suggestions\n`/ai_usage` - View detailed usage",
                inline=False
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    def is_staff(self, member):
        """Check if member is staff"""
        staff_roles = [
            self.bot.config.roles["support"],
            self.bot.config.roles["moderator"], 
            self.bot.config.roles["admin"]
        ]
        return any(member.get_role(role_id) for role_id in staff_roles)
    
    def is_admin(self, member):
        """Check if member is admin"""
        return member.get_role(self.bot.config.roles["admin"]) is not None


async def setup(bot):
    # Create AI tables
    await bot.db.execute("""
        CREATE TABLE IF NOT EXISTS ai_usage_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            tokens_used INTEGER NOT NULL,
            source TEXT NOT NULL,
            timestamp TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    await bot.db.execute("""
        CREATE TABLE IF NOT EXISTS ai_revenue_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            license_tier TEXT NOT NULL,
            tokens_used INTEGER NOT NULL,
            revenue REAL NOT NULL,
            timestamp TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    await bot.db.execute("""
        CREATE TABLE IF NOT EXISTS user_ai_keys (
            user_id INTEGER PRIMARY KEY,
            encrypted_api_key TEXT NOT NULL,
            service_type TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    await bot.add_cog(AIFeaturesCog(bot))