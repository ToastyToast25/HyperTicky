import discord
from discord.ext import commands
from discord import app_commands, ui
import datetime
from commercial_licensing import LicenseValidator
from config import ValidationFramework

class ApplicationModal(ui.Modal, title="Staff Application"):
    first_name = ui.TextInput(
        label="First Name", 
        style=discord.TextStyle.short,
        min_length=2,
        max_length=50
    )
    last_name = ui.TextInput(
        label="Last Name", 
        style=discord.TextStyle.short,
        min_length=2,
        max_length=50
    )
    birthdate = ui.TextInput(
        label="Birthdate (YYYY-MM-DD)", 
        style=discord.TextStyle.short,
        placeholder="1995-12-25",
        min_length=10,
        max_length=10
    )
    ingame_name = ui.TextInput(
        label="Ingame Name", 
        style=discord.TextStyle.short,
        min_length=2,
        max_length=50
    )
    why = ui.TextInput(
        label="Why should you be accepted?", 
        style=discord.TextStyle.paragraph,
        min_length=50,
        max_length=2000
    )

    def __init__(self, position: str, cog):
        super().__init__()
        self.position = position
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validate inputs
            first_name = ValidationFramework.validate_user_input(self.first_name.value, min_length=2, max_length=50)
            last_name = ValidationFramework.validate_user_input(self.last_name.value, min_length=2, max_length=50)
            ingame_name = ValidationFramework.validate_user_input(self.ingame_name.value, min_length=2, max_length=50)
            why_description = ValidationFramework.validate_ticket_description(self.why.value)
            
            # Validate birthdate format
            try:
                birthdate = datetime.datetime.strptime(self.birthdate.value, "%Y-%m-%d").date()
                if birthdate > datetime.date.today():
                    raise ValueError("Birthdate cannot be in the future")
                if datetime.date.today().year - birthdate.year < 13:
                    raise ValueError("Must be at least 13 years old to apply")
            except ValueError as e:
                if "does not match format" in str(e):
                    raise ValueError("Invalid birthdate format. Use YYYY-MM-DD")
                raise e
            
            await self.create_application(interaction, first_name, last_name, self.birthdate.value, ingame_name, why_description)
            
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {str(e)}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error submitting application: {str(e)}", ephemeral=True)

    async def create_application(self, interaction: discord.Interaction, first_name: str, last_name: str, birthdate: str, ingame_name: str, why_description: str):
        user = interaction.user
        guild = interaction.guild

        # Check for existing application
        existing = await interaction.client.db.fetchone(
            "SELECT channel_id FROM tickets WHERE user_id = ? AND type = 'application' AND status = 'open'",
            (user.id,)
        )
        if existing:
            await interaction.response.send_message("❌ You already have an open application. Please wait for it to be reviewed.", ephemeral=True)
            return

        # Generate application number
        app_number = await self.cog.generate_application_number()

        # Create admin-only channel
        channel_name = f"application-{user.name}-{self.position.lower().replace(' ', '-')}"
        app_channel = await self.cog.create_application_channel(guild, user, channel_name)

        # Create professional embed
        embed = discord.Embed(
            title=f"💼 Staff Application #{app_number}",
            description=f"**Position:** {self.position}",
            color=0x0099FF,
            timestamp=datetime.datetime.now()
        )
        embed.add_field(name="👤 First Name", value=first_name, inline=True)
        embed.add_field(name="👤 Last Name", value=last_name, inline=True)
        embed.add_field(name="📅 Birthdate", value=birthdate, inline=True)
        embed.add_field(name="🎮 Ingame Name", value=ingame_name, inline=True)
        embed.add_field(name="📝 Applicant", value=f"{user.mention} ({user.id})", inline=True)
        embed.add_field(name="⏰ Submitted", value=f"<t:{int(datetime.datetime.now().timestamp())}:F>", inline=True)
        embed.add_field(name="💭 Why should you be accepted?", value=why_description, inline=False)
        
        # Add position details
        position_data = await interaction.client.db.get_position(self.position)
        if position_data:
            remaining_slots = position_data["openings"] - position_data["accepted_count"]
            embed.add_field(
                name="📊 Position Status",
                value=f"Remaining slots: **{remaining_slots}/{position_data['openings']}**",
                inline=False
            )
        
        embed.set_footer(text=f"{interaction.client.config.get_footer_text()} • Application #{app_number}")
        
        msg = await app_channel.send(embed=embed)

        # Review instructions
        review_embed = discord.Embed(
            title="📋 Application Review Process",
            description=f"New staff application for **{self.position}** position requires admin review.",
            color=0x0099FF
        )
        review_embed.add_field(
            name="📝 Review Steps",
            value="• Review applicant's qualifications\n• Check application completeness\n• Interview if required\n• Make acceptance/rejection decision\n• Provide feedback to applicant",
            inline=False
        )
        review_embed.add_field(
            name="⏰ Review Timeline",
            value="Applications should be reviewed within 5-7 business days.",
            inline=False
        )
        
        await app_channel.send(embed=review_embed)

        # Save to database
        app_data = {
            "channel_id": app_channel.id,
            "user_id": user.id,
            "created_at": datetime.datetime.now(),
            "initial_message_id": msg.id,
            "type": "application",
            "position_name": self.position,
            "first_name": first_name,
            "last_name": last_name,
            "birthdate": birthdate,
            "ingame_name": ingame_name,
            "why_description": why_description,
            "application_number": app_number
        }
        await interaction.client.db.insert_ticket(app_data)

        # Trigger statistics update
        if hasattr(interaction.client, 'stats_events'):
            await interaction.client.stats_events.on_application_submitted(app_data)

        # Add review buttons
        view = ApplicationReviewView(app_channel, self.cog)
        await app_channel.send(view=view)
        
        # Confirmation
        success_embed = discord.Embed(
            title="✅ Application Submitted",
            description=f"Your application for **{self.position}** has been submitted successfully.",
            color=interaction.client.config.get_color("success")
        )
        success_embed.add_field(name="📋 Application #", value=f"#{app_number}", inline=True)
        success_embed.add_field(name="💼 Position", value=self.position, inline=True)
        success_embed.add_field(
            name="📅 Next Steps",
            value="Admins will review your application and contact you within 5-7 business days.",
            inline=False
        )
        
        await interaction.response.send_message(embed=success_embed, ephemeral=True)
        
        # DM notification
        try:
            dm_embed = discord.Embed(
                title="💼 Staff Application Submitted",
                description=f"Your application for **{self.position}** in **{guild.name}** has been submitted.",
                color=0x0099FF
            )
            dm_embed.add_field(name="Application #", value=app_number, inline=True)
            dm_embed.add_field(name="Position", value=self.position, inline=True)
            dm_embed.add_field(
                name="What's Next?",
                value="Our admin team will review your application. You'll be contacted with updates or if additional information is needed.",
                inline=False
            )
            await user.send(embed=dm_embed)
        except:
            pass

        # Admin notification
        admin_role = guild.get_role(interaction.client.config.roles.get("admin"))
        if admin_role:
            notify_embed = discord.Embed(
                title="💼 New Staff Application",
                description=f"New application for **{self.position}**: {app_channel.mention}",
                color=0x0099FF
            )
            notify_embed.add_field(name="Applicant", value=user.mention, inline=True)
            notify_embed.add_field(name="Application #", value=app_number, inline=True)
            notify_embed.add_field(name="Position", value=self.position, inline=True)
            
            staff_channel = guild.get_channel(interaction.client.config.channels.get("staff_panel"))
            if staff_channel:
                await staff_channel.send(f"{admin_role.mention}", embed=notify_embed)

class PositionSelect(ui.Select):
    def __init__(self, positions, cog):
        options = [
            discord.SelectOption(
                label=p["name"], 
                description=f"{p['description'][:80]}..." if len(p['description']) > 80 else p['description'],
                value=p["name"]
            ) for p in positions
        ]
        super().__init__(placeholder="Select position to apply for...", options=options)
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        position = self.values[0]
        
        # Check if position is still available
        position_data = await interaction.client.db.get_position(position)
        if not position_data or position_data["status"] != "open":
            await interaction.response.send_message("❌ This position is no longer available.", ephemeral=True)
            return
        
        remaining_slots = position_data["openings"] - position_data["accepted_count"]
        if remaining_slots <= 0:
            await interaction.response.send_message("❌ This position is currently full.", ephemeral=True)
            return
        
        await interaction.response.send_modal(ApplicationModal(position, self.cog))

class ApplicationReviewView(ui.View):
    def __init__(self, channel: discord.TextChannel, cog):
        super().__init__(timeout=None)
        self.channel = channel
        self.cog = cog

    @ui.button(label="✅ Accept", style=discord.ButtonStyle.success, custom_id="app_accept")
    async def accept(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        await interaction.response.send_modal(ReviewModal(self.channel, self.cog, is_accept=True))

    @ui.button(label="❌ Reject", style=discord.ButtonStyle.danger, custom_id="app_reject")
    async def reject(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        await interaction.response.send_modal(ReviewModal(self.channel, self.cog, is_accept=False))

    @ui.button(label="📝 Interview", style=discord.ButtonStyle.secondary, custom_id="app_interview")
    async def interview(self, interaction: discord.Interaction, button: ui.Button):
        if not self.cog.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        embed = discord.Embed(
            title="📞 Interview Scheduled",
            description=f"Interview scheduled by {interaction.user.mention}",
            color=0xFFAA00,
            timestamp=datetime.datetime.now()
        )
        embed.add_field(
            name="📋 Next Steps",
            value="The applicant will be contacted to schedule an interview.",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed)

class ReviewModal(ui.Modal):
    reason = ui.TextInput(
        label="Reason/Feedback", 
        style=discord.TextStyle.paragraph,
        min_length=10,
        max_length=1000
    )

    def __init__(self, channel: discord.TextChannel, cog, is_accept: bool):
        super().__init__(title="Accept Application" if is_accept else "Reject Application")
        self.channel = channel
        self.cog = cog
        self.is_accept = is_accept

    async def on_submit(self, interaction: discord.Interaction):
        ticket_data = await interaction.client.db.get_ticket(self.channel.id)
        if not ticket_data:
            await interaction.response.send_message("❌ Application data not found.", ephemeral=True)
            return
        
        user = await interaction.client.fetch_user(ticket_data["user_id"])
        position = ticket_data["position_name"]
        
        if self.is_accept:
            # Check if position is still available
            position_data = await interaction.client.db.get_position(position)
            if position_data["accepted_count"] >= position_data["openings"]:
                await interaction.response.send_message("❌ Position is already full.", ephemeral=True)
                return
            
            # Grant role
            role = interaction.guild.get_role(position_data["role_id"])
            if role:
                member = interaction.guild.get_member(ticket_data["user_id"])
                if member:
                    await member.add_roles(role)
            
            # Accept applicant
            await interaction.client.db.accept_applicant(position, ticket_data["user_id"])
            await interaction.client.db.update_ticket_status(self.channel.id, "accepted")
            
            # Check if position is now full
            updated_position = await interaction.client.db.get_position(position)
            if updated_position["accepted_count"] >= updated_position["openings"]:
                await interaction.client.db.execute(
                    "UPDATE positions SET status = 'closed' WHERE name = ?", 
                    (position,)
                )
                
                # Announce position filled
                staff_channel = interaction.guild.get_channel(interaction.client.config.channels["staff_panel"])
                if staff_channel:
                    accepted_users = await interaction.client.db.get_accepted_users(position)
                    mentions = ' '.join(f"<@{uid}>" for uid in accepted_users)
                    
                    filled_embed = discord.Embed(
                        title=f"💼 Position Filled: {position}",
                        description=f"Congratulations to {mentions} on joining our team!",
                        color=0x00FF00
                    )
                    await staff_channel.send(embed=filled_embed)
            
            # Trigger statistics
            if hasattr(interaction.client, 'stats_events'):
                await interaction.client.stats_events.on_application_accepted({
                    **ticket_data,
                    "accepted_by": interaction.user.id,
                    "accepted_at": datetime.datetime.now().isoformat()
                })
            
            # Notify applicant
            embed = discord.Embed(
                title="🎉 Application Accepted!",
                description=f"Congratulations! Your application for **{position}** has been accepted.",
                color=0x00FF00
            )
            embed.add_field(name="Feedback", value=self.reason.value, inline=False)
            embed.add_field(
                name="🎯 Welcome to the Team!",
                value="You should now have access to staff channels and resources.",
                inline=False
            )
            
            await self.channel.send(embed=embed)
            await user.send(embed=embed)
            
        else:
            # Reject application
            await interaction.client.db.update_ticket_status(self.channel.id, "rejected")
            
            embed = discord.Embed(
                title="📝 Application Decision",
                description=f"Unfortunately, your application for **{position}** has not been accepted at this time.",
                color=0xFF6B6B
            )
            embed.add_field(name="Feedback", value=self.reason.value, inline=False)
            embed.add_field(
                name="💡 Future Opportunities",
                value="Thank you for your interest! Feel free to apply again in the future as new positions become available.",
                inline=False
            )
            
            await self.channel.send(embed=embed)
            await user.send(embed=embed)
        
        # Close application
        await self.cog.close_application(self.channel, user)
        await interaction.response.send_message("✅ Application processed.", ephemeral=True)

class ApplicationsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def generate_application_number(self) -> str:
        """Generate unique application number"""
        year = datetime.datetime.now().year
        today = datetime.datetime.now().date().isoformat()
        
        count_result = await self.bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE DATE(created_at) = ? AND type = 'application'",
            (today,)
        )
        
        count = count_result["count"] if count_result else 0
        return f"APP-{year}-{count + 1:04d}"

    def is_admin(self, member: discord.Member) -> bool:
        """Check if member is admin"""
        return member.get_role(self.bot.config.roles["admin"]) is not None

    async def create_application_channel(self, guild: discord.Guild, user: discord.Member, channel_name: str) -> discord.TextChannel:
        """Create admin-only application channel"""
        category_channel = guild.get_channel(self.bot.config.categories["tickets"])
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_messages=True, attach_files=True)
        }
        
        admin_role = guild.get_role(self.bot.config.roles["admin"])
        if admin_role:
            overwrites[admin_role] = discord.PermissionOverwrite(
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
            topic=f"Staff application by {user.display_name} ({user.id})"
        )

    async def close_application(self, channel: discord.TextChannel, user: discord.User):
        """Close application channel"""
        # Generate transcript
        transcript = f"Application Transcript - {channel.name}\n"
        transcript += f"Generated: {datetime.datetime.now()}\n"
        transcript += "=" * 50 + "\n\n"
        
        async for message in channel.history(limit=None, oldest_first=True):
            transcript += f"[{message.created_at}] {message.author.name}: {message.content}\n"
        
        # Send transcript
        import io
        file = discord.File(io.BytesIO(transcript.encode()), filename=f"application-transcript-{channel.name}.txt")
        try:
            await user.send("Your staff application has been processed. Here's the transcript:", file=file)
        except:
            pass
        
        # Move to archive
        archive_cat = channel.guild.get_channel(self.bot.config.categories["archive"])
        overwrites = channel.overwrites
        overwrites.pop(user, None)
        await channel.edit(category=archive_cat, overwrites=overwrites, name=f"closed-{channel.name}")

    @app_commands.command(name="setup_staff_panel", description="Setup staff application panel")
    @LicenseValidator.require_feature("applications")
    async def setup_staff_panel(self, interaction: discord.Interaction):
        """Setup staff application panel"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        open_positions = await self.bot.db.get_open_positions()
        
        embed = discord.Embed(
            title="💼 Staff Applications", 
            description="Join our team! Apply for open staff positions below.",
            color=self.bot.config.get_color("primary")
        )
        
        if open_positions:
            positions_text = ""
            for pos in open_positions[:5]:  # Show first 5
                remaining = pos["openings"] - pos["accepted_count"]
                positions_text += f"**{pos['name']}** - {remaining} slot(s) available\n"
            embed.add_field(name="🔓 Open Positions", value=positions_text, inline=False)
        else:
            embed.add_field(name="📋 Status", value="No open positions currently available.", inline=False)
        
        embed.add_field(
            name="📋 Application Process",
            value="• Submit your application\n• Admin review (5-7 days)\n• Interview if required\n• Decision notification",
            inline=False
        )
        
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        
        view = ui.View()
        apply_button = ui.Button(
            label="💼 Apply Now",
            style=discord.ButtonStyle.primary,
            custom_id="persistent_staff_apply"
        )
        view.add_item(apply_button)
        
        await interaction.channel.send(embed=embed, view=view)
        await interaction.response.send_message("✅ Staff application panel created!", ephemeral=True)

    @app_commands.command(name="add_position", description="Add staff position")
    @app_commands.describe(name="Position name", description="Description", openings="Number of openings", role_id="Role ID to grant")
    @LicenseValidator.require_feature("applications")
    async def add_position(self, interaction: discord.Interaction, name: str, description: str, openings: int, role_id: str):
        """Add staff position"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        try:
            name = ValidationFramework.validate_user_input(name, min_length=2, max_length=100)
            description = ValidationFramework.validate_user_input(description, min_length=10, max_length=500)
            role_id_int = ValidationFramework.validate_discord_id(role_id)
        except ValueError as e:
            await interaction.response.send_message(f"❌ Validation Error: {e}", ephemeral=True)
            return
        
        if await self.bot.db.add_position(name, description, openings, role_id_int):
            embed = discord.Embed(
                title="✅ Position Added",
                description=f"Position **{name}** has been created successfully.",
                color=self.bot.config.get_color("success")
            )
            embed.add_field(name="📝 Description", value=description, inline=False)
            embed.add_field(name="👥 Openings", value=str(openings), inline=True)
            embed.add_field(name="🎭 Role", value=f"<@&{role_id_int}>", inline=True)
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("❌ Failed to add position.", ephemeral=True)

    @app_commands.command(name="remove_position", description="Remove staff position")
    @app_commands.describe(name="Position name")
    @LicenseValidator.require_feature("applications")
    async def remove_position(self, interaction: discord.Interaction, name: str):
        """Remove staff position"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        if await self.bot.db.remove_position(name):
            await interaction.response.send_message(f"✅ Position **{name}** removed successfully.")
        else:
            await interaction.response.send_message("❌ Position not found.", ephemeral=True)

    @app_commands.command(name="list_positions", description="List staff positions")
    @LicenseValidator.require_feature("applications")
    async def list_positions(self, interaction: discord.Interaction):
        """List all positions"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ Admin permissions required.", ephemeral=True)
            return
        
        open_positions = await self.bot.db.get_open_positions()
        
        if not open_positions:
            await interaction.response.send_message("📋 No open positions available.", ephemeral=True)
            return
        
        embed = discord.Embed(title="💼 Open Staff Positions", color=self.bot.config.get_color("primary"))
        
        for pos in open_positions:
            remaining = pos["openings"] - pos["accepted_count"]
            embed.add_field(
                name=pos["name"],
                value=f"{pos['description']}\n**Available:** {remaining}/{pos['openings']} slots",
                inline=False
            )
        
        embed.set_footer(text=f"{self.bot.config.get_footer_text()}")
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(ApplicationsCog(bot))