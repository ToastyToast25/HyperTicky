import discord
from discord.ext import commands
from discord import app_commands, ui
import datetime
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class SuggestionModal(ui.Modal, title="Community Suggestion"):
    suggestion_title = ui.TextInput(
        label="Suggestion Title",
        style=discord.TextStyle.short,
        placeholder="Brief title for your suggestion...",
        min_length=5,
        max_length=100
    )
    suggestion_description = ui.TextInput(
        label="Describe your suggestion", 
        style=discord.TextStyle.paragraph,
        placeholder="Provide detailed description of your suggestion...",
        min_length=20,
        max_length=2000
    )
    category = ui.TextInput(
        label="Category (Optional)",
        style=discord.TextStyle.short,
        placeholder="gameplay, features, events, etc.",
        max_length=50,
        required=False
    )
    implementation = ui.TextInput(
        label="How should it work? (Optional)",
        style=discord.TextStyle.paragraph,
        placeholder="Describe how this could be implemented...",
        max_length=1000,
        required=False
    )

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validate inputs
            title = ValidationFramework.validate_user_input(self.suggestion_title.value, min_length=5, max_length=100)
            description = ValidationFramework.validate_ticket_description(self.suggestion_description.value)
            category = ValidationFramework.validate_user_input(self.category.value, min_length=0, max_length=50) if self.category.value else "General"
            implementation = ValidationFramework.validate_user_input(self.implementation.value, min_length=0, max_length=1000) if self.implementation.value else ""
            
            await self.create_suggestion(interaction, title, description, category, implementation)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {str(e)}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error submitting suggestion: {str(e)}", ephemeral=True)

    async def create_suggestion(self, interaction: discord.Interaction, title: str, description: str, category: str, implementation: str):
        user = interaction.user
        guild = interaction.guild

        # Permission check
        if not self.cog.has_suggestion_permission(user):
            await interaction.response.send_message("🚫 You don't have permission to submit suggestions.", ephemeral=True)
            return

        # Check for existing suggestions (prevent spam)
        recent_suggestions = await interaction.client.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE user_id = ? AND type = 'suggestion' AND created_at > datetime('now', '-1 hour')",
            (user.id,)
        )
        if recent_suggestions and recent_suggestions["count"] >= 3:
            await interaction.response.send_message("⏰ You can only submit 3 suggestions per hour. Please wait before submitting more.", ephemeral=True)
            return

        # Generate suggestion number
        suggestion_number = await self.cog.generate_suggestion_number()

        # Create suggestion channel
        suggestion_channel = await self.cog.create_suggestion_channel(guild, user, title)

        # Create professional embed
        embed = discord.Embed(
            title=f"💡 Suggestion #{suggestion_number}: {title}",
            description=description,
            color=0x00D4AA,  # Teal for suggestions
            timestamp=datetime.datetime.now()
        )
        embed.add_field(name="📂 Category", value=category, inline=True)
        embed.add_field(name="👤 Suggested by", value=user.mention, inline=True)
        embed.add_field(name="🆔 Suggestion ID", value=suggestion_number, inline=True)
        
        if implementation:
            embed.add_field(name="⚙️ Implementation Ideas", value=implementation, inline=False)
        
        # Add voting information
        embed.add_field(
            name="🗳️ Community Voting",
            value="React with 👍 to support or 👎 if you disagree with this suggestion.",
            inline=False
        )
        
        embed.set_footer(text=f"{interaction.client.config.get_footer_text()} • Suggestion #{suggestion_number}")
        
        msg = await suggestion_channel.send(embed=embed)

        # Add voting reactions
        await msg.add_reaction("👍")
        await msg.add_reaction("👎")

        # Community feedback notice
        feedback_embed = discord.Embed(
            title="📢 Community Feedback Welcome",
            description=f"{user.mention}, thank you for your suggestion! The community and staff can now provide feedback.",
            color=interaction.client.config.get_color("primary")
        )
        feedback_embed.add_field(
            name="📋 Review Process",
            value="• Community voting (👍/👎)\n• Staff discussion and evaluation\n• Implementation feasibility review\n• Final decision and feedback",
            inline=False
        )
        feedback_embed.add_field(
            name="💬 Additional Input",
            value="Community members can reply with constructive feedback, concerns, or improvements to this suggestion.",
            inline=False
        )
        
        await suggestion_channel.send(embed=feedback_embed)

        # Save to database
        suggestion_data = {
            "channel_id": suggestion_channel.id,
            "user_id": user.id,
            "created_at": datetime.datetime.now(),
            "initial_message_id": msg.id,
            "type": "suggestion",
            "suggestion_title": title,
            "suggestion_description": description,
            "category": category,
            "implementation": implementation,
            "suggestion_number": suggestion_number
        }
        await interaction.client.db.insert_ticket(suggestion_data)

        # Trigger statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_suggestion_created(suggestion_data)

        # Add management buttons
        view = SuggestionManagementView(suggestion_channel, self.cog)
        await suggestion_channel.send(view=view)
        
        # Send confirmation
        success_embed = discord.Embed(
            title="✅ Suggestion Submitted",
            description=f"Your suggestion has been posted for community review: {suggestion_channel.mention}",
            color=interaction.client.config.get_color("success")
        )
        success_embed.add_field(name="💡 Suggestion #", value=suggestion_number, inline=True)
        success_embed.add_field(name="📂 Category", value=category, inline=True)
        success_embed.add_field(
            name="📈 Next Steps",
            value="The community will vote and provide feedback. Staff will review and provide updates.",
            inline=False
        )
        
        await interaction.response.send_message(embed=success_embed, ephemeral=True)
        
        # DM notification
        try:
            dm_embed = discord.Embed(
                title="💡 Suggestion Submitted",
                description=f"Your suggestion has been submitted in **{guild.name}**",
                color=0x00D4AA
            )
            dm_embed.add_field(name="Title", value=title, inline=False)
            dm_embed.add_field(name="Suggestion #", value=suggestion_number, inline=True)
            dm_embed.add_field(name="Category", value=category, inline=True)
            dm_embed.add_field(
                name="Direct Link", 
                value=f"[View Suggestion]({suggestion_channel.jump_url})",
                inline=False
            )
            await user.send(embed=dm_embed)
        except:
            pass

        # Staff notification for new suggestions
        staff_channel = guild.get_channel(interaction.client.config.channels.get("staff_panel"))
        if staff_channel:
            staff_embed = discord.Embed(
                title="💡 New Community Suggestion",
                description=f"New suggestion submitted: {suggestion_channel.mention}",
                color=0x00D4AA
            )
            staff_embed.add_field(name="Title", value=title, inline=False)
            staff_embed.add_field(name="Author", value=user.mention, inline=True)
            staff_embed.add_field(name="Category", value=category, inline=True)
            staff_embed.add_field(name="Suggestion #", value=suggestion_number, inline=True)
            
            await staff_channel.send(embed=staff_embed)

class SuggestionManagementView(ui.View):
    def __init__(self, channel: discord.TextChannel, cog):
        super().__init__(timeout=None)
        self.channel = channel
        self.cog = cog

    @ui.button(label="✅ Approve", style=discord.ButtonStyle.success, custom_id="suggestion_approve")
    async def approve(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        await interaction.response.send_modal(SuggestionDecisionModal(self.channel, self.cog, decision="approved"))

    @ui.button(label="🤔 Under Review", style=discord.ButtonStyle.secondary, custom_id="suggestion_review")
    async def under_review(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        embed = discord.Embed(
            title="🤔 Suggestion Under Review",
            description=f"This suggestion is now under staff review by {interaction.user.mention}",
            color=0xFFAA00,
            timestamp=datetime.datetime.now()
        )
        embed.add_field(
            name="📋 Review Status",
            value="Staff are discussing this suggestion and will provide updates soon.",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed)

    @ui.button(label="❌ Decline", style=discord.ButtonStyle.danger, custom_id="suggestion_decline")
    async def decline(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        await interaction.response.send_modal(SuggestionDecisionModal(self.channel, self.cog, decision="declined"))

    @ui.button(label="📊 View Stats", style=discord.ButtonStyle.primary, custom_id="suggestion_stats")
    async def view_stats(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Get voting stats from the original message
        try:
            suggestion_data = await interaction.client.db.get_ticket(self.channel.id)
            if suggestion_data:
                original_msg = await self.channel.fetch_message(suggestion_data["initial_message_id"])
                
                upvotes = 0
                downvotes = 0
                for reaction in original_msg.reactions:
                    if str(reaction.emoji) == "👍":
                        upvotes = reaction.count - 1  # Subtract bot's reaction
                    elif str(reaction.emoji) == "👎":
                        downvotes = reaction.count - 1  # Subtract bot's reaction
                
                total_votes = upvotes + downvotes
                approval_rate = (upvotes / total_votes * 100) if total_votes > 0 else 0
                
                stats_embed = discord.Embed(
                    title="📊 Suggestion Statistics",
                    color=0x0099FF,
                    timestamp=datetime.datetime.now()
                )
                stats_embed.add_field(name="👍 Upvotes", value=str(upvotes), inline=True)
                stats_embed.add_field(name="👎 Downvotes", value=str(downvotes), inline=True)
                stats_embed.add_field(name="📈 Total Votes", value=str(total_votes), inline=True)
                stats_embed.add_field(name="✅ Approval Rate", value=f"{approval_rate:.1f}%", inline=True)
                
                # Message count in channel
                message_count = 0
                async for _ in self.channel.history(limit=None):
                    message_count += 1
                
                stats_embed.add_field(name="💬 Discussion", value=f"{message_count} messages", inline=True)
                stats_embed.add_field(name="📅 Created", value=f"<t:{int(original_msg.created_at.timestamp())}:R>", inline=True)
                
                await interaction.response.send_message(embed=stats_embed, ephemeral=True)
            else:
                await interaction.response.send_message("❌ Could not find suggestion data.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error retrieving stats: {e}", ephemeral=True)

class SuggestionDecisionModal(ui.Modal):
    reason = ui.TextInput(
        label="Decision Reason/Feedback", 
        style=discord.TextStyle.paragraph,
        min_length=10,
        max_length=1000,
        placeholder="Explain the reasoning behind this decision..."
    )

    def __init__(self, channel: discord.TextChannel, cog, decision: str):
        super().__init__(title=f"{decision.title()} Suggestion")
        self.channel = channel
        self.cog = cog
        self.decision = decision

    async def on_submit(self, interaction: discord.Interaction):
        suggestion_data = await interaction.client.db.get_ticket(self.channel.id)
        if not suggestion_data:
            await interaction.response.send_message("❌ Suggestion data not found.", ephemeral=True)
            return
        
        user = await interaction.client.fetch_user(suggestion_data["user_id"])
        
        # Update database
        await interaction.client.db.update_ticket_status(self.channel.id, self.decision)
        
        # Create decision embed
        color_map = {"approved": 0x00FF00, "declined": 0xFF0000, "under_review": 0xFFAA00}
        emoji_map = {"approved": "✅", "declined": "❌", "under_review": "🤔"}
        
        embed = discord.Embed(
            title=f"{emoji_map[self.decision]} Suggestion {self.decision.title()}",
            description=f"This suggestion has been **{self.decision}** by {interaction.user.mention}",
            color=color_map[self.decision],
            timestamp=datetime.datetime.now()
        )
        embed.add_field(name="📝 Staff Feedback", value=self.reason.value, inline=False)
        
        if self.decision == "approved":
            embed.add_field(
                name="🎉 What's Next?",
                value="This suggestion will be considered for implementation. Development timelines will be shared when available.",
                inline=False
            )
        elif self.decision == "declined":
            embed.add_field(
                name="💡 Keep Contributing",
                value="Thank you for your suggestion! We encourage you to submit more ideas in the future.",
                inline=False
            )
        
        await self.channel.send(embed=embed)
        
        # Notify the user
        try:
            dm_embed = discord.Embed(
                title=f"{emoji_map[self.decision]} Suggestion Update",
                description=f"Your suggestion **{suggestion_data.get('suggestion_title', 'Unknown')}** has been **{self.decision}**.",
                color=color_map[self.decision]
            )
            dm_embed.add_field(name="Staff Feedback", value=self.reason.value, inline=False)
            
            if self.decision == "approved":
                dm_embed.add_field(
                    name="🎉 Congratulations!",
                    value="Your suggestion has been approved for consideration. Thank you for contributing to the community!",
                    inline=False
                )
            
            await user.send(embed=dm_embed)
        except:
            pass
        
        # Archive if declined
        if self.decision == "declined":
            await self.cog.archive_suggestion(self.channel, user)
        
        await interaction.response.send_message(f"✅ Suggestion {self.decision}.", ephemeral=True)

class SuggestionsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def generate_suggestion_number(self) -> str:
        """Generate unique suggestion number"""
        year = datetime.datetime.now().year
        today = datetime.datetime.now().date().isoformat()
        
        count_result = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE DATE(created_at) = ? AND type = 'suggestion'",
            (today,)
        )
        
        count = count_result["count"] if count_result else 0
        return f"SUG-{year}-{count + 1:04d}"

    def has_suggestion_permission(self, user: discord.Member) -> bool:
        """Check if user can create suggestions"""
        role_priorities = self.bot.config.role_priorities
        return any(user.get_role(int(role_id)) for role_id in role_priorities.keys())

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

    async def create_suggestion_channel(self, guild: discord.Guild, user: discord.Member, title: str) -> discord.TextChannel:
        """Create a new suggestion channel"""
        category_channel = guild.get_channel(self.bot.config.categories["tickets"])
        
        # Clean title for channel name
        clean_title = "".join(c for c in title.lower() if c.isalnum() or c in ' -').replace(' ', '-')
        channel_name = f"suggestion-{user.name}-{clean_title[:30]}"
        
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=True),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_messages=True, add_reactions=True)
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
                    add_reactions=True
                )

        return await guild.create_text_channel(
            channel_name, 
            category=category_channel, 
            overwrites=overwrites,
            topic=f"Community suggestion by {user.display_name}: {title[:50]}..."
        )

    async def archive_suggestion(self, channel: discord.TextChannel, user: discord.User):
        """Archive a declined suggestion"""
        # Generate transcript
        transcript = f"Suggestion Archive - {channel.name}\n"
        transcript += f"Generated: {datetime.datetime.now()}\n"
        transcript += "=" * 50 + "\n\n"
        
        async for message in channel.history(limit=None, oldest_first=True):
            transcript += f"[{message.created_at}] {message.author.name}: {message.content}\n"
            if message.embeds:
                for embed in message.embeds:
                    if embed.title:
                        transcript += f"  [EMBED: {embed.title}]\n"
        
        # Send transcript to user
        import io
        file = discord.File(io.BytesIO(transcript.encode()), filename=f"suggestion-{channel.name}.txt")
        try:
            await user.send("Your suggestion has been archived. Here's the discussion transcript:", file=file)
        except:
            pass
        
        # Move to archive
        archive_cat = channel.guild.get_channel(self.bot.config.categories["archive"])
        if archive_cat:
            await channel.edit(
                category=archive_cat, 
                name=f"declined-{channel.name}",
                topic=f"[DECLINED] {channel.topic or 'Archived suggestion'}"
            )

    @app_commands.command(name="post_suggestion_embed", description="Post the suggestion embed in a channel")
    @app_commands.describe(channel="The channel to post in")
    @LicenseValidator.require_feature("suggestions")
    async def post_suggestion_embed(self, interaction: discord.Interaction, channel: discord.TextChannel):
        """Post suggestion embed"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        embed = discord.Embed(
            title="💡 Community Suggestions", 
            description="Have an idea to improve our community? Share your suggestions here!",
            color=0x00D4AA
        )
        embed.add_field(
            name="🎯 What makes a good suggestion?",
            value="• **Clear and specific** - Explain exactly what you'd like to see\n• **Feasible** - Consider if it's realistic to implement\n• **Beneficial** - How would this help the community?\n• **Detailed** - Provide examples or mockups if possible",
            inline=False
        )
        embed.add_field(
            name="📋 Suggestion Process",
            value="• Submit your suggestion\n• Community votes and discusses\n• Staff reviews and evaluates\n• Decision communicated with feedback",
            inline=False
        )
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        
        view = ui.View()
        suggest_button = ui.Button(
            label="💡 Submit Suggestion",
            style=discord.ButtonStyle.primary,
            custom_id="persistent_suggestion"
        )
        view.add_item(suggest_button)
        
        await channel.send(embed=embed, view=view)
        await interaction.response.send_message("✅ Suggestion panel posted!", ephemeral=True)

    @app_commands.command(name="suggestion_stats", description="View suggestion statistics")
    @LicenseValidator.require_feature("suggestions")
    async def suggestion_stats(self, interaction: discord.Interaction):
        """Show suggestion statistics to staff"""
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("❌ Staff permissions required.", ephemeral=True)
            return
        
        # Get suggestion statistics
        total_suggestions = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'suggestion'"
        )
        
        # Status breakdown
        approved = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'suggestion' AND status = 'approved'"
        )
        declined = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'suggestion' AND status = 'declined'"
        )
        pending = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'suggestion' AND status = 'open'"
        )
        
        # Recent suggestions (last 7 days)
        week_ago = (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat()
        recent = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE type = 'suggestion' AND created_at > ?",
            (week_ago,)
        )
        
        # Top categories
        categories = await self.bot.db.fetchall("""
            SELECT category, COUNT(*) as count 
            FROM tickets 
            WHERE type = 'suggestion' AND category IS NOT NULL 
            GROUP BY category 
            ORDER BY count DESC 
            LIMIT 5
        """)
        
        embed = discord.Embed(
            title="📊 Suggestion Statistics",
            color=self.bot.config.get_color("primary"),
            timestamp=datetime.datetime.now()
        )
        
        embed.add_field(
            name="📈 Overview",
            value=f"Total: **{total_suggestions['count'] if total_suggestions else 0}**\n"
                  f"This Week: **{recent['count'] if recent else 0}**",
            inline=True
        )
        
        embed.add_field(
            name="📋 Status Breakdown",
            value=f"✅ Approved: **{approved['count'] if approved else 0}**\n"
                  f"❌ Declined: **{declined['count'] if declined else 0}**\n"
                  f"🤔 Pending: **{pending['count'] if pending else 0}**",
            inline=True
        )
        
        if categories:
            category_text = "\n".join([
                f"**{cat['category']}**: {cat['count']}"
                for cat in categories
            ])
            embed.add_field(name="🏷️ Top Categories", value=category_text, inline=True)
        
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(SuggestionsCog(bot))