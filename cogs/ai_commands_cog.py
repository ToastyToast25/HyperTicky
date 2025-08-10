import discord
from discord.ext import commands
from discord import app_commands, ui
import datetime
import asyncio
from typing import Optional, Dict, Any
from commercial_licensing import LicenseValidator
from config import ValidationFramework
from ai_service import AIServiceManager, AIRequest, AIResponse

class APIKeyModal(ui.Modal, title="Configure AI API Key"):
    """Modal for users to configure their own API keys"""
    
    provider = ui.TextInput(
        label="AI Provider",
        placeholder="anthropic or openai",
        min_length=6,
        max_length=20
    )
    
    api_key = ui.TextInput(
        label="API Key",
        placeholder="sk-ant-... or sk-...",
        min_length=20,
        max_length=200,
        style=discord.TextStyle.paragraph
    )
    
    nickname = ui.TextInput(
        label="Nickname (Optional)",
        placeholder="My Claude API Key",
        required=False,
        max_length=50
    )
    
    def __init__(self, cog):
        super().__init__()
        self.cog = cog
    
    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validate provider
            provider = self.provider.value.lower().strip()
            if provider not in ["anthropic", "openai"]:
                await interaction.response.send_message(
                    "❌ Invalid provider. Please use 'anthropic' or 'openai'", 
                    ephemeral=True
                )
                return
            
            # Validate API key format
            api_key = self.api_key.value.strip()
            if provider == "anthropic" and not api_key.startswith("sk-ant-"):
                await interaction.response.send_message(
                    "❌ Anthropic API keys should start with 'sk-ant-'", 
                    ephemeral=True
                )
                return
            elif provider == "openai" and not api_key.startswith("sk-"):
                await interaction.response.send_message(
                    "❌ OpenAI API keys should start with 'sk-'", 
                    ephemeral=True
                )
                return
            
            # Store the API key
            success = await self.cog.ai_service.store_user_api_key(
                interaction.user.id, 
                provider, 
                api_key, 
                self.nickname.value or f"{provider.title()} API Key"
            )
            
            if success:
                embed = discord.Embed(
                    title="✅ API Key Configured",
                    description=f"Your {provider.title()} API key has been securely stored.",
                    color=0x00FF00
                )
                embed.add_field(
                    name="🔒 Security",
                    value="Your API key is encrypted and stored securely. Only you can use it.",
                    inline=False
                )
                embed.add_field(
                    name="💡 Benefits",
                    value="• Unlimited AI requests\n• Direct billing to your account\n• No daily limits",
                    inline=False
                )
                embed.set_footer(text="You can remove this key anytime with /ai_key remove")
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(
                    "❌ Failed to store API key. Please try again.", 
                    ephemeral=True
                )
                
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Error configuring API key: {str(e)}", 
                ephemeral=True
            )

class AICommandsCog(commands.Cog):
    """AI-powered features for HyperTicky Pro"""
    
    def __init__(self, bot):
        self.bot = bot
        self.ai_service = None  # Will be initialized in setup
    
    async def cog_load(self):
        """Initialize AI service when cog loads"""
        self.ai_service = AIServiceManager(self.bot)
        await self.ai_service.initialize()
    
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

    @app_commands.command(name="ai_analyze", description="AI analysis of current ticket")
    @app_commands.describe(focus="Specific aspect to analyze")
    @app_commands.choices(focus=[
        app_commands.Choice(name="General Analysis", value="general"),
        app_commands.Choice(name="Priority Assessment", value="priority"),
        app_commands.Choice(name="Resolution Strategy", value="resolution"),
        app_commands.Choice(name="Escalation Check", value="escalation")
    ])
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_analyze(self, interaction: discord.Interaction, focus: str = "general"):
        """AI-powered ticket analysis"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Check if this is a ticket/report/application channel
        valid_prefixes = ("ticket-", "report-", "application-", "suggestion-")
        if not interaction.channel.name.startswith(valid_prefixes):
            await interaction.response.send_message(
                "❌ This command can only be used in ticket, report, application, or suggestion channels.", 
                ephemeral=True
            )
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Gather channel context
            ticket_data = await self.bot.db.get_ticket(interaction.channel.id)
            if not ticket_data:
                await interaction.followup.send("❌ No ticket data found for this channel.")
                return
            
            # Get recent messages for context
            messages = []
            message_count = 0
            async for msg in interaction.channel.history(limit=25):
                if message_count >= 25:
                    break
                if not msg.author.bot and msg.content.strip():
                    author_role = "Staff" if self.is_staff(msg.author) else "User"
                    timestamp = msg.created_at.strftime("%H:%M")
                    messages.append(f"[{timestamp}] {author_role}: {msg.content}")
                    message_count += 1
            
            messages.reverse()  # Chronological order
            
            # Build analysis prompt based on focus
            prompts = {
                "general": f"""
                Analyze this support ticket comprehensively:
                
                **Ticket Information:**
                - Type: {ticket_data.get('type', 'ticket')}
                - Category: {ticket_data.get('category', 'N/A')}
                - Current Priority: {ticket_data.get('priority', 'N/A')}
                - Status: {ticket_data.get('status', 'open')}
                - Created: {ticket_data.get('created_at', 'Unknown')}
                
                **Recent Conversation:**
                {chr(10).join(messages[-15:])}
                
                Please provide:
                1. **Issue Summary**: What is the main problem?
                2. **Current Status**: What stage is this ticket in?
                3. **Recommended Actions**: What should staff do next?
                4. **Priority Assessment**: Is the current priority appropriate?
                5. **Estimated Timeline**: How long might resolution take?
                """,
                
                "priority": f"""
                Assess the priority level for this support ticket:
                
                **Current Details:**
                - Type: {ticket_data.get('type', 'ticket')}
                - Category: {ticket_data.get('category', 'N/A')}
                - Current Priority: {ticket_data.get('priority', 'N/A')}
                
                **User Messages:**
                {chr(10).join([msg for msg in messages[-10:] if "User:" in msg])}
                
                Evaluate:
                1. **Impact**: How many users affected? Business impact?
                2. **Urgency**: How time-sensitive is this issue?
                3. **Complexity**: How difficult will this be to resolve?
                4. **Priority Recommendation**: Should priority be adjusted?
                5. **Justification**: Why this priority level?
                """,
                
                "resolution": f"""
                Develop a resolution strategy for this ticket:
                
                **Issue Context:**
                {chr(10).join(messages[-12:])}
                
                Provide:
                1. **Root Cause Analysis**: What's likely causing this issue?
                2. **Resolution Steps**: Specific actions to resolve this
                3. **Resources Needed**: What tools/info/people are required?
                4. **Testing Strategy**: How to verify the fix works?
                5. **Prevention**: How to prevent this issue in the future?
                """,
                
                "escalation": f"""
                Determine if this ticket needs escalation:
                
                **Ticket Details:**
                - Age: {ticket_data.get('created_at', 'Unknown')}
                - Type: {ticket_data.get('type', 'ticket')}
                - Priority: {ticket_data.get('priority', 'N/A')}
                
                **Communication History:**
                {chr(10).join(messages[-10:])}
                
                Assess:
                1. **Escalation Need**: Should this be escalated? Why?
                2. **Escalation Target**: Who should handle this?
                3. **Urgency Level**: How quickly should escalation happen?
                4. **Key Information**: What should be communicated during escalation?
                5. **Next Steps**: Immediate actions required?
                """
            }
            
            prompt = prompts.get(focus, prompts["general"])
            
            # Make AI request
            result = await self.ai_service.process_request(
                user_id=interaction.user.id,
                guild_id=interaction.guild.id,
                prompt=prompt,
                context_type="ticket_analysis",
                max_tokens=1200
            )
            
            if result.success:
                embed = discord.Embed(
                    title=f"🤖 AI Ticket Analysis - {focus.title()}",
                    description=result.response,
                    color=self.bot.config.get_color("primary")
                )
                embed.add_field(
                    name="📊 Analysis Details",
                    value=f"**Model**: {result.model}\n**Tokens**: {result.tokens_used}\n**Provider**: {result.provider.title()}",
                    inline=True
                )
                embed.add_field(
                    name="🎫 Ticket Info",
                    value=f"**Type**: {ticket_data.get('type', 'N/A')}\n**Priority**: {ticket_data.get('priority', 'N/A')}\n**Status**: {ticket_data.get('status', 'N/A')}",
                    inline=True
                )
                embed.set_footer(text="AI Analysis • Review suggestions before acting")
                
                await interaction.followup.send(embed=embed)
                
                # Log AI usage for staff analytics
                await self.bot.config.license_manager.report_usage(
                    "ai_analysis_used",
                    {
                        "staff_id": interaction.user.id,
                        "ticket_id": ticket_data.get("channel_id"),
                        "analysis_type": focus,
                        "tokens_used": result.tokens_used
                    }
                )
            else:
                # Handle different error types
                if "limit" in result.error.lower():
                    embed = discord.Embed(
                        title="📊 Usage Limit Reached",
                        description=result.error,
                        color=0xFFAA00
                    )
                    embed.add_field(
                        name="💎 Need More AI?",
                        value="[Upgrade Your License](https://hyperticky.com/upgrade) for higher limits",
                        inline=False
                    )
                elif "license" in result.error.lower():
                    embed = discord.Embed(
                        title="🔒 Feature Locked",
                        description=result.error,
                        color=0xFF6B6B
                    )
                    embed.add_field(
                        name="💎 Unlock AI Features",
                        value="[Get Professional License](https://hyperticky.com/upgrade)",
                        inline=False
                    )
                else:
                    embed = discord.Embed(
                        title="❌ AI Analysis Failed",
                        description=f"Sorry, the AI analysis couldn't be completed: {result.error}",
                        color=0xFF0000
                    )
                
                await interaction.followup.send(embed=embed)
                
        except Exception as e:
            await interaction.followup.send(f"❌ Error during analysis: {str(e)}")

    @app_commands.command(name="ai_suggest", description="Get AI-suggested response")
    @app_commands.describe(
        context="Additional context for the suggestion",
        tone="Response tone to use"
    )
    @app_commands.choices(tone=[
        app_commands.Choice(name="Professional", value="professional"),
        app_commands.Choice(name="Friendly", value="friendly"),
        app_commands.Choice(name="Empathetic", value="empathetic"),
        app_commands.Choice(name="Technical", value="technical"),
        app_commands.Choice(name="Apologetic", value="apologetic")
    ])
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_suggest(self, interaction: discord.Interaction, context: str = "", tone: str = "professional"):
        """AI-powered response suggestions"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Get recent conversation
            messages = []
            async for msg in interaction.channel.history(limit=15):
                if msg.content.strip():
                    role = "Staff" if self.is_staff(msg.author) else "User"
                    timestamp = msg.created_at.strftime("%H:%M")
                    messages.append(f"[{timestamp}] {role}: {msg.content}")
            
            messages.reverse()
            
            # Tone-specific instructions
            tone_instructions = {
                "professional": "Maintain a formal, business-appropriate tone",
                "friendly": "Use a warm, approachable tone while staying professional",
                "empathetic": "Show understanding and compassion for the user's situation",
                "technical": "Use technical language appropriate for the issue, but remain accessible",
                "apologetic": "Acknowledge any inconvenience and express genuine concern"
            }
            
            prompt = f"""
            Based on this support conversation, suggest a helpful response from the support team.
            
            **Conversation Context:**
            {chr(10).join(messages)}
            
            **Additional Context:** {context if context else "None provided"}
            
            **Response Requirements:**
            - Tone: {tone_instructions.get(tone, "Professional and helpful")}
            - Length: 50-150 words
            - Include specific next steps or solutions
            - Be actionable and clear
            - Match the {self.bot.config.license_manager.get_license_tier()} service level
            
            Provide only the suggested response text, ready to copy and send.
            """
            
            result = await self.ai_service.process_request(
                user_id=interaction.user.id,
                guild_id=interaction.guild.id,
                prompt=prompt,
                context_type="response_suggestion",
                max_tokens=800,
                temperature=0.7
            )
            
            if result.success:
                embed = discord.Embed(
                    title="💡 AI Response Suggestion",
                    description=result.response,
                    color=0x00D4AA
                )
                embed.add_field(
                    name="📝 Tone",
                    value=tone.title(),
                    inline=True
                )
                embed.add_field(
                    name="📊 Details",
                    value=f"Tokens: {result.tokens_used}",
                    inline=True
                )
                embed.add_field(
                    name="⚠️ Important",
                    value="Review and edit before sending. AI suggestions should be verified for accuracy.",
                    inline=False
                )
                
                await interaction.followup.send(embed=embed)
            else:
                await interaction.followup.send(f"❌ Suggestion failed: {result.error}")
                
        except Exception as e:
            await interaction.followup.send(f"❌ Error generating suggestion: {str(e)}")

    @app_commands.command(name="ai_faq", description="Generate FAQ entry with AI")
    @app_commands.describe(
        question="The question for the FAQ",
        category="FAQ category"
    )
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_faq(self, interaction: discord.Interaction, question: str, category: str = "General"):
        """AI-powered FAQ generation"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Validate inputs
            question = ValidationFramework.validate_user_input(question, min_length=10, max_length=200)
            category = ValidationFramework.validate_user_input(category, min_length=1, max_length=50)
            
            prompt = f"""
            Generate a comprehensive FAQ answer for this question:
            
            **Question:** {question}
            **Category:** {category}
            
            Create an answer that:
            1. Directly addresses the question
            2. Provides step-by-step instructions if applicable
            3. Includes relevant warnings or tips
            4. Is clear and user-friendly
            5. Is appropriate for a Discord support system
            6. Mentions relevant commands or features when helpful
            
            Also suggest 3-5 relevant keywords for search optimization.
            
            Format:
            **Answer:** [Your detailed answer]
            **Keywords:** [comma-separated keywords]
            """
            
            result = await self.ai_service.process_request(
                user_id=interaction.user.id,
                guild_id=interaction.guild.id,
                prompt=prompt,
                context_type="faq_generation",
                max_tokens=1000
            )
            
            if result.success:
                embed = discord.Embed(
                    title="📚 AI-Generated FAQ Entry",
                    description=result.response,
                    color=self.bot.config.get_color("primary")
                )
                embed.add_field(
                    name="❓ Question",
                    value=question,
                    inline=False
                )
                embed.add_field(
                    name="📂 Category", 
                    value=category,
                    inline=True
                )
                embed.add_field(
                    name="📊 Generated",
                    value=f"Tokens: {result.tokens_used}",
                    inline=True
                )
                embed.add_field(
                    name="💡 Next Steps",
                    value="Review the answer and use `/add_faq` to add it to your FAQ system.",
                    inline=False
                )
                
                await interaction.followup.send(embed=embed)
            else:
                await interaction.followup.send(f"❌ FAQ generation failed: {result.error}")
                
        except ValueError as e:
            await interaction.followup.send(f"❌ Validation Error: {e}")
        except Exception as e:
            await interaction.followup.send(f"❌ Error generating FAQ: {str(e)}")

    @app_commands.command(name="ai_settings", description="Configure AI settings and view usage")
    @LicenseValidator.require_feature("ai_assistance")
    async def ai_settings(self, interaction: discord.Interaction):
        """Configure AI settings and view usage"""
        license_tier = self.bot.config.license_manager.get_license_tier()
        
        # Get current usage
        usage_stats = await self.ai_service.get_usage_stats(interaction.user.id, days=30)
        
        embed = discord.Embed(
            title="🤖 AI Assistant Settings",
            color=self.bot.config.get_color("primary")
        )
        
        # License tier info
        embed.add_field(
            name="📜 Current License",
            value=f"{license_tier.title()} Tier",
            inline=True
        )
        
        # Usage stats
        requests = usage_stats.get("total_requests", 0)
        tokens = usage_stats.get("total_tokens", 0)
        embed.add_field(
            name="📊 30-Day Usage",
            value=f"**{requests}** requests\n**{tokens:,}** tokens",
            inline=True
        )
        
        # Check current limits
        limit_check = await self.ai_service.usage_tracker.check_user_limits(interaction.user.id, license_tier)
        if limit_check["allowed"]:
            remaining = f"**{limit_check['remaining_daily']}** requests today\n**{limit_check['remaining_monthly_tokens']:,}** tokens this month"
        else:
            remaining = f"❌ {limit_check['message']}"
        
        embed.add_field(
            name="📈 Remaining Quota",
            value=remaining,
            inline=True
        )
        
        # BYOK info
        if self.bot.config.license_manager.can_use_feature("byok_ai"):
            # Check if user has API key configured
            has_key = await self.bot.db.fetchone(
                "SELECT service_provider FROM user_ai_keys WHERE user_id = ? AND is_active = 1",
                (interaction.user.id,)
            )
            
            if has_key:
                embed.add_field(
                    name="🔑 Your API Key",
                    value=f"✅ {has_key['service_provider'].title()} key configured\nUnlimited usage available",
                    inline=False
                )
            else:
                embed.add_field(
                    name="🔑 Bring Your Own Key",
                    value="✅ Available - Configure your API key for unlimited usage",
                    inline=False
                )
        else:
            embed.add_field(
                name="🔑 Bring Your Own Key",
                value="🔒 Upgrade to Professional for unlimited AI with your own API key",
                inline=False
            )
        
        # Add buttons for actions
        view = ui.View()
        
        if self.bot.config.license_manager.can_use_feature("byok_ai"):
            configure_btn = ui.Button(
                label="🔑 Configure API Key",
                style=discord.ButtonStyle.primary
            )
            
            async def configure_callback(btn_interaction):
                await btn_interaction.response.send_modal(APIKeyModal(self))
            
            configure_btn.callback = configure_callback
            view.add_item(configure_btn)
            
            # Remove key button if user has one
            has_key = await self.bot.db.fetchone(
                "SELECT 1 FROM user_ai_keys WHERE user_id = ? AND is_active = 1",
                (interaction.user.id,)
            )
            
            if has_key:
                remove_btn = ui.Button(
                    label="🗑️ Remove API Key",
                    style=discord.ButtonStyle.danger
                )
                
                async def remove_callback(btn_interaction):
                    success = await self.ai_service.remove_user_api_key(btn_interaction.user.id)
                    if success:
                        await btn_interaction.response.send_message(
                            "✅ API key removed successfully.", ephemeral=True
                        )
                    else:
                        await btn_interaction.response.send_message(
                            "❌ Failed to remove API key.", ephemeral=True
                        )
                
                remove_btn.callback = remove_callback
                view.add_item(remove_btn)
        
        # Usage details button for staff
        if self.is_staff(interaction.user):
            usage_btn = ui.Button(
                label="📊 Detailed Usage",
                style=discord.ButtonStyle.secondary
            )
            
            async def usage_callback(btn_interaction):
                await self._show_detailed_usage(btn_interaction)
            
            usage_btn.callback = usage_callback
            view.add_item(usage_btn)
        
        embed.add_field(
            name="🤖 Available Commands",
            value="`/ai_analyze` - Analyze tickets\n`/ai_suggest` - Response suggestions\n`/ai_faq` - Generate FAQ entries",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    async def _show_detailed_usage(self, interaction: discord.Interaction):
        """Show detailed usage statistics"""
        await interaction.response.defer(ephemeral=True)
        
        # Get comprehensive stats
        user_stats = await self.ai_service.get_usage_stats(interaction.user.id, days=30)
        global_stats = await self.ai_service.get_usage_stats(days=30)
        
        embed = discord.Embed(
            title="📊 Detailed AI Usage Statistics",
            color=self.bot.config.get_color("primary")
        )
        
        # Personal stats
        embed.add_field(
            name="👤 Your Usage (30 days)",
            value=f"**Requests**: {user_stats.get('total_requests', 0)}\n**Tokens**: {user_stats.get('total_tokens', 0):,}\n**Avg per request**: {user_stats.get('avg_tokens_per_request', 0):.0f}",
            inline=True
        )
        
        # Global stats (if admin)
        if self.is_admin(interaction.user):
            embed.add_field(
                name="🌐 Server Usage (30 days)",
                value=f"**Total requests**: {global_stats.get('total_requests', 0)}\n**Total tokens**: {global_stats.get('total_tokens', 0):,}\n**Unique users**: {global_stats.get('unique_users', 0)}",
                inline=True
            )
        
        # Usage by context type
        context_stats = await self.bot.db.fetchall("""
            SELECT context_type, COUNT(*) as count, SUM(tokens_used) as tokens
            FROM ai_usage_tracking 
            WHERE user_id = ? AND timestamp > datetime('now', '-30 days')
            GROUP BY context_type
            ORDER BY count DESC
        """, (interaction.user.id,))
        
        if context_stats:
            context_text = ""
            for stat in context_stats[:5]:
                context_text += f"**{stat['context_type']}**: {stat['count']} requests ({stat['tokens']} tokens)\n"
            
            embed.add_field(
                name="📈 Usage by Type",
                value=context_text,
                inline=False
            )
        
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="ai_key", description="Manage your AI API key")
    @app_commands.describe(action="Action to perform")
    @app_commands.choices(action=[
        app_commands.Choice(name="Configure", value="configure"),
        app_commands.Choice(name="Remove", value="remove"),
        app_commands.Choice(name="Status", value="status")
    ])
    @LicenseValidator.require_feature("byok_ai")
    async def ai_key(self, interaction: discord.Interaction, action: str):
        """Manage user's AI API key"""
        
        if action == "configure":
            await interaction.response.send_modal(APIKeyModal(self))
            
        elif action == "remove":
            success = await self.ai_service.remove_user_api_key(interaction.user.id)
            if success:
                embed = discord.Embed(
                    title="✅ API Key Removed",
                    description="Your API key has been removed successfully.",
                    color=0x00FF00
                )
                embed.add_field(
                    name="📊 Back to Hosted Service",
                    value="You'll now use the hosted AI service with standard quotas.",
                    inline=False
                )
            else:
                embed = discord.Embed(
                    title="❌ Removal Failed",
                    description="No API key found to remove.",
                    color=0xFF0000
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        elif action == "status":
            key_data = await self.bot.db.fetchone(
                "SELECT service_provider, key_nickname, created_at, last_used FROM user_ai_keys WHERE user_id = ? AND is_active = 1",
                (interaction.user.id,)
            )
            
            if key_data:
                embed = discord.Embed(
                    title="🔑 API Key Status",
                    color=self.bot.config.get_color("primary")
                )
                embed.add_field(
                    name="✅ Configured",
                    value=f"**Provider**: {key_data['service_provider'].title()}\n**Nickname**: {key_data['key_nickname']}\n**Added**: {key_data['created_at'][:10]}",
                    inline=False
                )
                
                if key_data['last_used']:
                    embed.add_field(
                        name="📊 Last Used",
                        value=key_data['last_used'][:16].replace('T', ' '),
                        inline=True
                    )
                
                embed.add_field(
                    name="💡 Benefits",
                    value="• Unlimited AI requests\n• Direct billing to your account\n• No daily/monthly limits",
                    inline=False
                )
            else:
                embed = discord.Embed(
                    title="🔑 No API Key Configured",
                    description="You haven't configured your own API key yet.",
                    color=0xFFAA00
                )
                embed.add_field(
                    name="💡 Configure Your Key",
                    value="Use `/ai_key configure` to add your Anthropic or OpenAI API key for unlimited usage.",
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(AICommandsCog(bot))