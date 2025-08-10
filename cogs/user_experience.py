import discord
from discord.ext import commands
from discord import app_commands, ui
import datetime
from typing import Dict, List, Optional
import asyncio
import json
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class UserExperienceCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.faq_data: Dict[str, str] = {}
        asyncio.create_task(self.load_faq_data())

    async def load_faq_data(self):
        """Load FAQ data from database"""
        await self.bot.wait_until_ready()
        try:
            # Create FAQ table
            await self.bot.db.execute("""
                CREATE TABLE IF NOT EXISTS faq_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    keywords TEXT,
                    category TEXT,
                    created_by INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    usage_count INTEGER DEFAULT 0
                )
            """)
            
            # Create ticket templates table
            await self.bot.db.execute("""
                CREATE TABLE IF NOT EXISTS ticket_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    fields TEXT, -- JSON string of field definitions
                    category TEXT,
                    created_by INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create satisfaction surveys table
            await self.bot.db.execute("""
                CREATE TABLE IF NOT EXISTS satisfaction_surveys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id INTEGER,
                    user_id INTEGER,
                    rating INTEGER, -- 1-5 stars
                    feedback TEXT,
                    submitted_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Load FAQ into memory for quick search
            await self.refresh_faq_cache()
            
            # Add default FAQ if none exist
            if not self.faq_data:
                await self.add_default_faq()
                
        except Exception as e:
            print(f"Error setting up user experience tables: {e}")

    async def refresh_faq_cache(self):
        """Refresh FAQ cache from database"""
        faqs = await self.bot.db.fetchall("SELECT question, answer, keywords FROM faq_entries")
        self.faq_data = {row["question"]: {"answer": row["answer"], "keywords": row["keywords"]} for row in faqs}

    async def add_default_faq(self):
        """Add default FAQ entries"""
        default_faqs = [
            {
                "question": "How do I reset my password?",
                "answer": "To reset your password, go to the login page and click 'Forgot Password'. Enter your email address and follow the instructions sent to your email.",
                "keywords": "password reset login forgot email",
                "category": "Account"
            },
            {
                "question": "How do I report a bug?",
                "answer": "To report a bug, use the ticket system and select 'Bug Report'. Please provide detailed steps to reproduce the issue and any error messages you see.",
                "keywords": "bug report error issue problem",
                "category": "Technical"
            },
            {
                "question": "How long does support take to respond?",
                "answer": "Our support team typically responds within 2-24 hours depending on the priority of your ticket. High priority issues are addressed first.",
                "keywords": "response time support how long wait",
                "category": "General"
            },
            {
                "question": "Can I delete my account?",
                "answer": "Yes, you can delete your account by contacting support. Please note that this action is permanent and cannot be undone.",
                "keywords": "delete account remove gdpr data",
                "category": "Account"
            },
            {
                "question": "How do I change my username?",
                "answer": "Usernames can be changed once per month. Go to your account settings and click 'Change Username'. Note that your old username may become available to others.",
                "keywords": "username change display name",
                "category": "Account"
            },
            {
                "question": "What features are included in HyperTicky Pro?",
                "answer": "HyperTicky Pro includes advanced ticketing, reports, applications, suggestions, analytics, and more. Visit https://hyperticky.com/features for a complete feature comparison.",
                "keywords": "features pro license upgrade premium",
                "category": "License"
            }
        ]
        
        for faq in default_faqs:
            await self.bot.db.execute(
                "INSERT OR IGNORE INTO faq_entries (question, answer, keywords, category, created_by) VALUES (?, ?, ?, ?, ?)",
                (faq["question"], faq["answer"], faq["keywords"], faq["category"], self.bot.user.id)
            )
        
        await self.refresh_faq_cache()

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

    # 1. Enhanced Ticket Templates System
    class TicketTemplateModal(ui.Modal, title="Create Template"):
        name = ui.TextInput(
            label="Template Name", 
            placeholder="e.g., bug-report",
            min_length=2,
            max_length=50
        )
        title = ui.TextInput(
            label="Ticket Title Template", 
            placeholder="e.g., Bug Report: {issue_type}",
            min_length=5,
            max_length=100
        )
        description = ui.TextInput(
            label="Description", 
            style=discord.TextStyle.paragraph, 
            placeholder="Template description and instructions...",
            required=False,
            max_length=1000
        )
        category = ui.TextInput(
            label="Default Category",
            placeholder="e.g., Bug Report",
            required=False,
            max_length=50
        )
        
        def __init__(self, cog):
            super().__init__()
            self.cog = cog

        async def on_submit(self, interaction: discord.Interaction):
            if not self.cog.is_admin(interaction.user):
                await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
                return
            
            try:
                # Validate inputs
                name = ValidationFramework.validate_user_input(self.name.value, min_length=2, max_length=50)
                title = ValidationFramework.validate_user_input(self.title.value, min_length=5, max_length=100)
                description = ValidationFramework.validate_user_input(self.description.value, min_length=0, max_length=1000) if self.description.value else ""
                category = ValidationFramework.validate_user_input(self.category.value, min_length=0, max_length=50) if self.category.value else ""
                
                await self.cog.bot.db.execute(
                    "INSERT OR REPLACE INTO ticket_templates (name, title, description, category, created_by) VALUES (?, ?, ?, ?, ?)",
                    (name, title, description, category, interaction.user.id)
                )
                
                embed = discord.Embed(
                    title="✅ Template Created",
                    description=f"Ticket template **{name}** has been created successfully.",
                    color=self.cog.bot.config.get_color("success")
                )
                embed.add_field(name="Name", value=name, inline=True)
                embed.add_field(name="Title", value=title, inline=True)
                embed.add_field(name="Category", value=category or "None", inline=True)
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
            except ValueError as e:
                await interaction.response.send_message(f"❌ Validation Error: {e}", ephemeral=True)

    @app_commands.command(name="create_template", description="Create a ticket template")
    @LicenseValidator.require_feature("ticket_templates")
    async def create_template(self, interaction: discord.Interaction):
        """Create a new ticket template - Professional feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ You need admin permissions.", ephemeral=True)
            return
        
        await interaction.response.send_modal(self.TicketTemplateModal(self))

    @app_commands.command(name="list_templates", description="List all ticket templates")
    @LicenseValidator.require_feature("ticket_templates")
    async def list_templates(self, interaction: discord.Interaction):
        """List all available templates"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        templates = await self.bot.db.fetchall("SELECT name, title, description, category FROM ticket_templates ORDER BY name")
        
        if not templates:
            embed = discord.Embed(
                title="📋 No Templates Available",
                description="No ticket templates have been created yet.",
                color=self.bot.config.get_color("warning")
            )
            embed.add_field(
                name="💡 Create Templates",
                value="Use `/create_template` to create your first template.",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        embed = discord.Embed(
            title="📋 Ticket Templates",
            description=f"Available templates ({len(templates)} total)",
            color=self.bot.config.get_color("primary")
        )
        
        for template in templates[:15]:  # Show max 15 templates
            embed.add_field(
                name=f"📄 {template['name']}",
                value=f"**Title:** {template['title']}\n**Category:** {template['category'] or 'None'}\n**Desc:** {template['description'][:50] + '...' if template['description'] and len(template['description']) > 50 else template['description'] or 'None'}",
                inline=False
            )
        
        if len(templates) > 15:
            embed.set_footer(text=f"Showing 15 of {len(templates)} templates")
        
        embed.add_field(
            name="💡 Usage",
            value="Templates can be used by staff when creating tickets on behalf of users.",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="remove_template", description="Remove a ticket template")
    @app_commands.describe(name="Template name to remove")
    @LicenseValidator.require_feature("ticket_templates")
    async def remove_template(self, interaction: discord.Interaction, name: str):
        """Remove a ticket template"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        result = await self.bot.db.execute("DELETE FROM ticket_templates WHERE name = ?", (name,))
        
        if result > 0:
            embed = discord.Embed(
                title="✅ Template Removed",
                description=f"Template **{name}** has been removed successfully.",
                color=self.bot.config.get_color("success")
            )
        else:
            embed = discord.Embed(
                title="❌ Template Not Found",
                description=f"No template named **{name}** was found.",
                color=self.bot.config.get_color("error")
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # 2. Enhanced FAQ Integration with Smart Search
    def search_faq(self, query: str) -> List[Dict[str, str]]:
        """Search FAQ entries by keywords with enhanced relevance scoring"""
        query_lower = query.lower()
        matches = []
        
        for question, data in self.faq_data.items():
            score = 0
            
            # Exact question match gets highest score
            if query_lower == question.lower():
                score += 50
            elif query_lower in question.lower():
                score += 20
            
            # Check individual words in question
            question_words = question.lower().split()
            query_words = query_lower.split()
            
            for query_word in query_words:
                for question_word in question_words:
                    if query_word == question_word:
                        score += 15
                    elif query_word in question_word or question_word in query_word:
                        score += 5
            
            # Check keywords
            keywords = data.get("keywords", "").lower()
            for word in query_words:
                if word in keywords:
                    score += 10
            
            # Check answer content
            answer = data["answer"].lower()
            for word in query_words:
                if word in answer:
                    score += 3
            
            if score > 0:
                matches.append({
                    "question": question,
                    "answer": data["answer"],
                    "score": score
                })
        
        # Sort by relevance score
        matches.sort(key=lambda x: x["score"], reverse=True)
        return matches[:5]  # Top 5 matches

    class FAQSearchView(ui.View):
        def __init__(self, cog, matches: List[Dict[str, str]], query: str):
            super().__init__(timeout=300)
            self.cog = cog
            self.matches = matches
            self.query = query
            
            # Add buttons for each FAQ match
            for i, match in enumerate(matches[:5]):
                button = ui.Button(
                    label=f"{i+1}. {match['question'][:50]}{'...' if len(match['question']) > 50 else ''}",
                    style=discord.ButtonStyle.secondary,
                    custom_id=f"faq_{i}",
                    row=i // 5
                )
                button.callback = self.create_callback(i)
                self.add_item(button)
            
            # Add "None of these" button
            none_button = ui.Button(
                label="❓ None of these - Create Ticket",
                style=discord.ButtonStyle.primary,
                custom_id="create_ticket",
                emoji="🎫"
            )
            none_button.callback = self.create_ticket_callback
            self.add_item(none_button)

        def create_callback(self, index: int):
            async def callback(interaction: discord.Interaction):
                match = self.matches[index]
                
                # Update usage count
                await self.cog.bot.db.execute(
                    "UPDATE faq_entries SET usage_count = usage_count + 1 WHERE question = ?",
                    (match["question"],)
                )
                
                # Create enhanced FAQ response
                embed = discord.Embed(
                    title=f"❓ {match['question']}",
                    description=match["answer"],
                    color=self.cog.bot.config.get_color("success")
                )
                embed.add_field(
                    name="💡 Was this helpful?",
                    value="React with 👍 if this solved your issue, or 👎 if you need more help.",
                    inline=False
                )
                embed.set_footer(text="HyperTicky Pro FAQ System")
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
                # Log FAQ usage for analytics
                await self.cog.bot.config.license_manager.report_usage(
                    "faq_used",
                    {
                        "question": match["question"],
                        "user_id": interaction.user.id,
                        "search_query": self.query
                    }
                )
            return callback

        async def create_ticket_callback(self, interaction: discord.Interaction):
            # Enhanced ticket creation prompt
            embed = discord.Embed(
                title="🎫 Create Support Ticket",
                description="Since the FAQ didn't help, let's get you connected with our support team!",
                color=self.cog.bot.config.get_color("primary")
            )
            embed.add_field(
                name="📋 Next Steps",
                value="1. Use the ticket panel to create a new support request\n2. Provide detailed information about your issue\n3. Our team will respond promptly",
                inline=False
            )
            
            # Add license-based response time info
            tier = self.cog.bot.config.license_manager.get_license_tier()
            sla_times = {
                "trial": "24-48 hours",
                "basic": "12-24 hours", 
                "professional": "4-12 hours",
                "enterprise": "1-4 hours"
            }
            
            embed.add_field(
                name="⏰ Expected Response Time",
                value=f"**{sla_times.get(tier, '24-48 hours')}** ({tier.title()} tier)",
                inline=True
            )
            
            if tier in ["trial", "basic"]:
                embed.add_field(
                    name="💎 Faster Support",
                    value="[Upgrade for Priority Support](https://hyperticky.com/upgrade)",
                    inline=True
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="faq", description="Search the FAQ")
    @app_commands.describe(query="What are you looking for?")
    @LicenseValidator.require_feature("faq_system")
    async def faq_search(self, interaction: discord.Interaction, query: str):
        """Search FAQ entries with enhanced relevance"""
        try:
            query = ValidationFramework.validate_user_input(query, min_length=2, max_length=200)
        except ValueError as e:
            await interaction.response.send_message(f"❌ Invalid search query: {e}", ephemeral=True)
            return
        
        matches = self.search_faq(query)
        
        if not matches:
            embed = discord.Embed(
                title="❓ No FAQ Results Found",
                description=f"No FAQ entries found for **'{query}'**. Let's get you the help you need!",
                color=self.bot.config.get_color("warning")
            )
            
            view = ui.View()
            create_ticket_btn = ui.Button(
                label="🎫 Create Support Ticket", 
                style=discord.ButtonStyle.primary,
                emoji="🎫"
            )
            
            async def create_ticket_callback(btn_interaction):
                tier = self.bot.config.license_manager.get_license_tier()
                embed_response = discord.Embed(
                    title="🎫 Create Support Ticket",
                    description="Please use the ticket panel to create a personalized support request.",
                    color=self.bot.config.get_color("primary")
                )
                embed_response.add_field(
                    name="📋 Include in your ticket:",
                    value=f"• Your original question: '{query}'\n• Detailed description of your issue\n• Any error messages or screenshots",
                    inline=False
                )
                
                sla_times = {
                    "trial": "24-48 hours",
                    "basic": "12-24 hours", 
                    "professional": "4-12 hours",
                    "enterprise": "1-4 hours"
                }
                
                embed_response.add_field(
                    name="⏰ Response Time",
                    value=f"**{sla_times.get(tier, '24-48 hours')}** ({tier.title()} tier)",
                    inline=True
                )
                
                await btn_interaction.response.send_message(embed=embed_response, ephemeral=True)
            
            create_ticket_btn.callback = create_ticket_callback
            view.add_item(create_ticket_btn)
            
            # Add suggestion to search differently
            embed.add_field(
                name="💡 Search Tips",
                value="• Try different keywords\n• Use simpler terms\n• Check spelling",
                inline=True
            )
            
            embed.add_field(
                name="🎫 Need Personal Help?",
                value="Create a support ticket for one-on-one assistance.",
                inline=True
            )
            
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
            return
        
        # Show search results
        embed = discord.Embed(
            title=f"❓ FAQ Results for '{query}'",
            description=f"Found **{len(matches)}** relevant FAQ entries:",
            color=self.bot.config.get_color("primary")
        )
        
        # Show preview of top result
        top_match = matches[0]
        embed.add_field(
            name=f"🏆 Top Result: {top_match['question']}",
            value=f"{top_match['answer'][:150]}{'...' if len(top_match['answer']) > 150 else ''}",
            inline=False
        )
        
        embed.add_field(
            name="📋 Choose an Option",
            value="Click a button below to view the full answer, or create a ticket if none match your question.",
            inline=False
        )
        
        view = self.FAQSearchView(self, matches, query)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="add_faq", description="Add a new FAQ entry")
    @app_commands.describe(
        question="The question", 
        answer="The answer", 
        keywords="Search keywords (space separated)",
        category="FAQ category"
    )
    @LicenseValidator.require_feature("faq_system")
    async def add_faq(self, interaction: discord.Interaction, question: str, answer: str, keywords: str = "", category: str = "General"):
        """Add a new FAQ entry - Admin only"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        try:
            # Validate inputs
            question = ValidationFramework.validate_user_input(question, min_length=10, max_length=300)
            answer = ValidationFramework.validate_user_input(answer, min_length=20, max_length=2000)
            keywords = ValidationFramework.validate_user_input(keywords, min_length=0, max_length=500) if keywords else ""
            category = ValidationFramework.validate_user_input(category, min_length=1, max_length=50)
            
            await self.bot.db.execute(
                "INSERT OR REPLACE INTO faq_entries (question, answer, keywords, category, created_by) VALUES (?, ?, ?, ?, ?)",
                (question, answer, keywords, category, interaction.user.id)
            )
            
            await self.refresh_faq_cache()
            
            embed = discord.Embed(
                title="✅ FAQ Entry Added",
                description="New FAQ entry has been created successfully.",
                color=self.bot.config.get_color("success")
            )
            embed.add_field(name="❓ Question", value=question[:100] + "..." if len(question) > 100 else question, inline=False)
            embed.add_field(name="📂 Category", value=category, inline=True)
            embed.add_field(name="🔍 Keywords", value=keywords or "None", inline=True)
            embed.add_field(name="💡 Test It", value=f"Try `/faq {keywords.split()[0] if keywords else question.split()[0]}`", inline=True)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {e}", ephemeral=True)

    @app_commands.command(name="faq_stats", description="View FAQ usage statistics")
    @LicenseValidator.require_feature("faq_system")
    async def faq_stats(self, interaction: discord.Interaction):
        """View FAQ statistics - Staff only"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Get top FAQ entries by usage
        top_faqs = await self.bot.db.fetchall(
            "SELECT question, usage_count, category FROM faq_entries ORDER BY usage_count DESC LIMIT 10"
        )
        
        # Get category breakdown
        category_stats = await self.bot.db.fetchall(
            "SELECT category, COUNT(*) as count, SUM(usage_count) as total_usage FROM faq_entries GROUP BY category ORDER BY total_usage DESC"
        )
        
        embed = discord.Embed(
            title="📊 FAQ Usage Statistics",
            color=self.bot.config.get_color("primary")
        )
        
        if top_faqs:
            top_list = ""
            for i, faq in enumerate(top_faqs[:5], 1):
                top_list += f"{i}. **{faq['question'][:50]}{'...' if len(faq['question']) > 50 else ''}**\n   Used {faq['usage_count']} times\n\n"
            
            embed.add_field(name="🏆 Most Used FAQs", value=top_list, inline=False)
        
        if category_stats:
            category_list = ""
            for cat in category_stats[:5]:
                category_list += f"**{cat['category']}**: {cat['count']} entries, {cat['total_usage']} uses\n"
            
            embed.add_field(name="📂 Categories", value=category_list, inline=True)
        
        # Get total stats
        total_result = await self.bot.db.fetchone("SELECT COUNT(*) as total, SUM(usage_count) as total_uses FROM faq_entries")
        if total_result:
            embed.add_field(
                name="📈 Overview",
                value=f"**{total_result['total']}** total FAQs\n**{total_result['total_uses']}** total uses",
                inline=True
            )
        
        embed.set_footer(text="FAQ analytics help improve self-service support")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # 3. Enhanced Satisfaction Surveys
    class SatisfactionSurvey(ui.View):
        def __init__(self, cog, ticket_id: int):
            super().__init__(timeout=86400)  # 24 hours
            self.cog = cog
            self.ticket_id = ticket_id

        @ui.select(
            placeholder="How would you rate your support experience?",
            options=[
                discord.SelectOption(label="⭐ 1 - Very Poor", value="1", description="Very dissatisfied with support"),
                discord.SelectOption(label="⭐⭐ 2 - Poor", value="2", description="Dissatisfied with support"),
                discord.SelectOption(label="⭐⭐⭐ 3 - Average", value="3", description="Neutral about support"),
                discord.SelectOption(label="⭐⭐⭐⭐ 4 - Good", value="4", description="Satisfied with support"),
                discord.SelectOption(label="⭐⭐⭐⭐⭐ 5 - Excellent", value="5", description="Very satisfied with support"),
            ]
        )
        async def rating_select(self, interaction: discord.Interaction, select: ui.Select):
            rating = int(select.values[0])
            
            # Show feedback modal for ratings 1-3
            if rating <= 3:
                await interaction.response.send_modal(self.FeedbackModal(self.cog, self.ticket_id, rating))
            else:
                # Save positive rating
                await self.cog.bot.db.execute(
                    "INSERT INTO satisfaction_surveys (ticket_id, user_id, rating, submitted_at) VALUES (?, ?, ?, ?)",
                    (self.ticket_id, interaction.user.id, rating, datetime.datetime.now().isoformat())
                )
                
                embed = discord.Embed(
                    title="🌟 Thank You!",
                    description=f"Thank you for rating your experience **{rating}/5 stars**!",
                    color=self.cog.bot.config.get_color("success")
                )
                embed.add_field(
                    name="💝 Your Feedback Matters",
                    value="Your positive feedback helps us continue providing great support!",
                    inline=False
                )
                
                # Add referral/upgrade prompt for good experiences
                tier = self.cog.bot.config.license_manager.get_license_tier()
                if tier == "trial" and rating >= 4:
                    embed.add_field(
                        name="💎 Enjoying HyperTicky Pro?",
                        value="[Upgrade to unlock all features](https://hyperticky.com/upgrade)",
                        inline=False
                    )
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
                # Log positive feedback for analytics
                await self.cog.bot.config.license_manager.report_usage(
                    "positive_feedback",
                    {
                        "rating": rating,
                        "ticket_id": self.ticket_id,
                        "user_id": interaction.user.id
                    }
                )

        class FeedbackModal(ui.Modal, title="Help Us Improve"):
            feedback = ui.TextInput(
                label="How can we improve our support?", 
                style=discord.TextStyle.paragraph,
                placeholder="Your detailed feedback helps us provide better service...",
                min_length=10,
                max_length=1000
            )

            def __init__(self, cog, ticket_id: int, rating: int):
                super().__init__()
                self.cog = cog
                self.ticket_id = ticket_id
                self.rating = rating

            async def on_submit(self, interaction: discord.Interaction):
                await self.cog.bot.db.execute(
                    "INSERT INTO satisfaction_surveys (ticket_id, user_id, rating, feedback, submitted_at) VALUES (?, ?, ?, ?, ?)",
                    (self.ticket_id, interaction.user.id, self.rating, self.feedback.value, datetime.datetime.now().isoformat())
                )
                
                embed = discord.Embed(
                    title="📝 Feedback Received",
                    description="Thank you for your detailed feedback! We'll use it to improve our service.",
                    color=self.cog.bot.config.get_color("success")
                )
                embed.add_field(
                    name="📞 Follow-up",
                    value="If needed, our team may reach out to address your concerns.",
                    inline=False
                )
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
                # Alert staff about negative feedback
                if self.rating <= 2:
                    staff_channel = interaction.guild.get_channel(self.cog.bot.config.channels.get("staff_panel"))
                    if staff_channel:
                        alert_embed = discord.Embed(
                            title="🚨 Negative Feedback Alert",
                            description=f"User rated their experience **{self.rating}/5 stars**",
                            color=0xFF0000
                        )
                        alert_embed.add_field(name="Feedback", value=self.feedback.value[:500], inline=False)
                        alert_embed.add_field(name="Ticket ID", value=str(self.ticket_id), inline=True)
                        alert_embed.add_field(name="User", value=f"<@{interaction.user.id}>", inline=True)
                        
                        await staff_channel.send(embed=alert_embed)

    async def send_satisfaction_survey(self, channel: discord.TextChannel, user_id: int):
        """Send satisfaction survey after ticket closure"""
        # Check if feature is enabled
        if not self.bot.config.is_feature_enabled("satisfaction_survey"):
            return
            
        try:
            user = await self.bot.fetch_user(user_id)
            if user:
                embed = discord.Embed(
                    title="📊 How was your support experience?",
                    description="We'd love to hear about your experience with our support team!",
                    color=self.bot.config.get_color("primary")
                )
                embed.add_field(
                    name="⭐ Your Rating Helps",
                    value="• Improve our service quality\n• Recognize excellent staff\n• Identify areas for improvement",
                    inline=False
                )
                embed.set_footer(text="Survey powered by HyperTicky Pro")
                
                view = self.SatisfactionSurvey(self, channel.id)
                await user.send(embed=embed, view=view)
        except Exception as e:
            print(f"Error sending satisfaction survey: {e}")

    # 4. Advanced Search with Filters
    @app_commands.command(name="search_tickets", description="Advanced ticket search")
    @app_commands.describe(
        query="Search terms",
        status="Filter by status",
        category="Filter by category",
        user="Filter by user",
        days="Created in last X days"
    )
    @app_commands.choices(status=[
        app_commands.Choice(name="All", value="all"),
        app_commands.Choice(name="Open", value="open"),
        app_commands.Choice(name="Closed", value="closed"),
        app_commands.Choice(name="Resolved", value="resolved")
    ])
    @LicenseValidator.require_feature("advanced_search")
    async def search_tickets(
        self, 
        interaction: discord.Interaction, 
        query: str = None,
        status: str = "all",
        category: str = None,
        user: discord.Member = None,
        days: int = None
    ):
        """Advanced ticket search with multiple filters"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Build search query
        sql_query = "SELECT channel_id, user_id, category, priority, status, created_at, type FROM tickets WHERE 1=1"
        params = []
        
        if status != "all":
            sql_query += " AND status = ?"
            params.append(status)
        
        if category:
            sql_query += " AND category LIKE ?"
            params.append(f"%{category}%")
        
        if user:
            sql_query += " AND user_id = ?"
            params.append(user.id)
        
        if days:
            cutoff_date = (datetime.datetime.now() - datetime.timedelta(days=days)).isoformat()
            sql_query += " AND created_at > ?"
            params.append(cutoff_date)
        
        if query:
            # Enhanced search across multiple fields
            sql_query += " AND (category LIKE ? OR type LIKE ? OR priority LIKE ?)"
            search_term = f"%{query}%"
            params.extend([search_term, search_term, search_term])
        
        sql_query += " ORDER BY created_at DESC LIMIT 25"
        
        results = await self.bot.db.fetchall(sql_query, tuple(params))
        
        if not results:
            embed = discord.Embed(
                title="🔍 No Results Found",
                description="No tickets found matching your search criteria.",
                color=self.bot.config.get_color("warning")
            )
            embed.add_field(
                name="💡 Search Tips",
                value="• Try broader search terms\n• Remove some filters\n• Check spelling",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        embed = discord.Embed(
            title="🔍 Advanced Search Results",
            description=f"Found **{len(results)}** tickets matching your criteria",
            color=self.bot.config.get_color("primary")
        )
        
        # Show search parameters
        search_info = []
        if query:
            search_info.append(f"Query: {query}")
        if status != "all":
            search_info.append(f"Status: {status}")
        if category:
            search_info.append(f"Category: {category}")
        if user:
            search_info.append(f"User: {user.display_name}")
        if days:
            search_info.append(f"Last {days} days")
        
        if search_info:
            embed.add_field(name="🔍 Search Filters", value=" • ".join(search_info), inline=False)
        
        # Display results (first 15)
        for i, result in enumerate(results[:15]):
            channel = self.bot.get_channel(result["channel_id"])
            channel_mention = channel.mention if channel else f"#{result['channel_id']}"
            
            created_date = datetime.datetime.fromisoformat(result["created_at"]).strftime("%m/%d %H:%M")
            
            embed.add_field(
                name=f"{i+1}. {result['type'].title()} - {result['status'].title()}",
                value=f"Channel: {channel_mention}\nCategory: {result['category'] or 'N/A'}\nPriority: {result['priority'] or 'N/A'}\nUser: <@{result['user_id']}>\nCreated: {created_date}",
                inline=True
            )
        
        if len(results) > 15:
            embed.set_footer(text=f"Showing 15 of {len(results)} results")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # 5. Survey Analytics Dashboard
    @app_commands.command(name="survey_analytics", description="Comprehensive satisfaction survey analytics")
    @LicenseValidator.require_feature("advanced_analytics")
    async def survey_analytics(self, interaction: discord.Interaction):
        """Comprehensive survey analytics - Enterprise feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        # Get comprehensive survey stats
        stats = await self.bot.db.fetchall(
            "SELECT rating, COUNT(*) as count FROM satisfaction_surveys GROUP BY rating ORDER BY rating"
        )
        
        if not stats:
            embed = discord.Embed(
                title="📊 No Survey Data",
                description="No satisfaction surveys have been completed yet.",
                color=self.bot.config.get_color("warning")
            )
            embed.add_field(
                name="💡 Survey Collection",
                value="Surveys are automatically sent when tickets are closed.",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        total_responses = sum(row["count"] for row in stats)
        avg_rating = await self.bot.db.fetchone("SELECT AVG(rating) as avg FROM satisfaction_surveys")
        
        # Get recent feedback
        recent_feedback = await self.bot.db.fetchall(
            "SELECT rating, feedback, submitted_at FROM satisfaction_surveys WHERE feedback IS NOT NULL ORDER BY submitted_at DESC LIMIT 5"
        )
        
        # Get trends (last 30 days vs previous 30 days)
        thirty_days_ago = (datetime.datetime.now() - datetime.timedelta(days=30)).isoformat()
        sixty_days_ago = (datetime.datetime.now() - datetime.timedelta(days=60)).isoformat()
        
        recent_avg = await self.bot.db.fetchone(
            "SELECT AVG(rating) as avg FROM satisfaction_surveys WHERE submitted_at > ?",
            (thirty_days_ago,)
        )
        
        previous_avg = await self.bot.db.fetchone(
            "SELECT AVG(rating) as avg FROM satisfaction_surveys WHERE submitted_at BETWEEN ? AND ?",
            (sixty_days_ago, thirty_days_ago)
        )
        
        embed = discord.Embed(
            title="📊 Satisfaction Survey Analytics",
            color=self.bot.config.get_color("primary")
        )
        
        # Rating breakdown with visual representation
        rating_breakdown = ""
        for row in stats:
            stars = "⭐" * row["rating"]
            percentage = (row["count"] / total_responses) * 100
            bar_length = int(percentage / 5)  # Scale bar length
            bar = "█" * bar_length + "░" * (20 - bar_length)
            rating_breakdown += f"{stars} ({row['rating']}): {row['count']} ({percentage:.1f}%)\n`{bar}`\n"
        
        embed.add_field(name="📊 Rating Distribution", value=rating_breakdown, inline=False)
        
        # Summary stats
        summary_stats = f"**Total Responses:** {total_responses}\n"
        summary_stats += f"**Average Rating:** {avg_rating['avg']:.2f}/5.0\n" if avg_rating['avg'] else "**Average Rating:** N/A\n"
        
        if recent_avg['avg'] and previous_avg['avg']:
            trend = recent_avg['avg'] - previous_avg['avg']
            trend_emoji = "📈" if trend > 0 else "📉" if trend < 0 else "➡️"
            summary_stats += f"**30-Day Trend:** {trend_emoji} {trend:+.2f}\n"
        
        embed.add_field(name="📈 Summary", value=summary_stats, inline=True)
        
        # Satisfaction level
        if avg_rating['avg']:
            if avg_rating['avg'] >= 4.5:
                satisfaction = "🌟 Excellent"
            elif avg_rating['avg'] >= 4.0:
                satisfaction = "😊 Good"
            elif avg_rating['avg'] >= 3.0:
                satisfaction = "😐 Average"
            else:
                satisfaction = "😞 Needs Improvement"
            
            embed.add_field(name="🎯 Overall Satisfaction", value=satisfaction, inline=True)
        
        # Recent feedback highlights
        if recent_feedback:
            feedback_text = ""
            for feedback in recent_feedback[:3]:
                date = datetime.datetime.fromisoformat(feedback["submitted_at"]).strftime("%m/%d")
                stars = "⭐" * feedback["rating"]
                feedback_preview = feedback["feedback"][:100] + "..." if len(feedback["feedback"]) > 100 else feedback["feedback"]
                feedback_text += f"**{date}** {stars}\n*{feedback_preview}*\n\n"
            
            embed.add_field(name="💬 Recent Feedback", value=feedback_text, inline=False)
        
        embed.set_footer(text="Enterprise Analytics • HyperTicky Pro")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # 6. Smart Auto-Responses
    @app_commands.command(name="setup_autoresponse", description="Configure smart auto-responses")
    @app_commands.describe(
        trigger="Keyword that triggers the response",
        response="Auto-response message",
        enabled="Enable/disable this auto-response"
    )
    @LicenseValidator.require_feature("auto_responses")
    async def setup_autoresponse(self, interaction: discord.Interaction, trigger: str, response: str, enabled: bool = True):
        """Setup smart auto-responses - Professional feature"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        try:
            # Validate inputs
            trigger = ValidationFramework.validate_user_input(trigger, min_length=2, max_length=100)
            response = ValidationFramework.validate_user_input(response, min_length=10, max_length=1000)
            
            # Store auto-response rule
            await self.bot.db.execute("""
                CREATE TABLE IF NOT EXISTS auto_responses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trigger TEXT NOT NULL,
                    response TEXT NOT NULL,
                    enabled INTEGER DEFAULT 1,
                    created_by INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    usage_count INTEGER DEFAULT 0
                )
            """)
            
            await self.bot.db.execute(
                "INSERT OR REPLACE INTO auto_responses (trigger, response, enabled, created_by) VALUES (?, ?, ?, ?)",
                (trigger, response, 1 if enabled else 0, interaction.user.id)
            )
            
            embed = discord.Embed(
                title="🤖 Auto-Response Configured",
                description="Smart auto-response has been set up successfully.",
                color=self.bot.config.get_color("success")
            )
            embed.add_field(name="🔤 Trigger", value=f"`{trigger}`", inline=True)
            embed.add_field(name="📝 Response", value=response[:200] + "..." if len(response) > 200 else response, inline=False)
            embed.add_field(name="⚡ Status", value="Enabled" if enabled else "Disabled", inline=True)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {e}", ephemeral=True)

async def setup(bot):
    await bot.add_cog(UserExperienceCog(bot))