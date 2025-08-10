import discord
from discord.ext import commands
from discord import app_commands

class PrioritiesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def is_admin(self, member: discord.Member) -> bool:
        """Check if member is admin"""
        return member.get_role(self.bot.config.roles["admin"]) is not None

    @app_commands.command(name="add_priority", description="Add a new priority level")
    @app_commands.describe(
        name="Priority name", 
        description="Description of the priority level", 
        color_hex="Color in hex format (e.g., #FF0000)", 
        threshold="Score threshold for this priority"
    )
    async def add_priority(self, interaction: discord.Interaction, name: str, description: str, color_hex: str, threshold: int):
        """Add a new priority level"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("You need admin permissions to use this command.", ephemeral=True)
            return
            
        try:
            color = int(color_hex.lstrip('#'), 16)
        except ValueError:
            await interaction.response.send_message("Invalid hex color format. Use #RRGGBB format.", ephemeral=True)
            return
        
        if await self.bot.db.add_priority(name, description, color, threshold):
            embed = discord.Embed(
                title="Priority Added",
                description=f"Priority '{name}' has been added successfully.",
                color=color
            )
            embed.add_field(name="Name", value=name, inline=True)
            embed.add_field(name="Description", value=description, inline=True)
            embed.add_field(name="Threshold", value=threshold, inline=True)
            embed.add_field(name="Color", value=color_hex.upper(), inline=True)
            
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("Priority already exists.", ephemeral=True)

    @app_commands.command(name="remove_priority", description="Remove a priority level")
    @app_commands.describe(name="Priority name to remove")
    async def remove_priority(self, interaction: discord.Interaction, name: str):
        """Remove a priority level"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("You need admin permissions to use this command.", ephemeral=True)
            return
            
        if await self.bot.db.remove_priority(name):
            await interaction.response.send_message(f"Priority '{name}' removed successfully.")
        else:
            await interaction.response.send_message("Priority not found.", ephemeral=True)

    @app_commands.command(name="list_priorities", description="List all priority levels")
    async def list_priorities(self, interaction: discord.Interaction):
        """List all priorities"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("You need admin permissions to use this command.", ephemeral=True)
            return
            
        priorities = await self.bot.db.get_priorities()
        
        if not priorities:
            await interaction.response.send_message("No priorities configured.", ephemeral=True)
            return
        
        embed = discord.Embed(title="Priority Levels", color=0x00FF00)
        
        for prio in priorities:
            embed.add_field(
                name=f"{prio['name'].title()} (Threshold: {prio['score_threshold']})",
                value=prio['description'],
                inline=False
            )
        
        embed.set_footer(text="- HyberAbyss Network")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="priority_info", description="Get information about priority calculation")
    async def priority_info(self, interaction: discord.Interaction):
        """Show priority calculation information"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("You need admin permissions to use this command.", ephemeral=True)
            return
            
        embed = discord.Embed(
            title="Priority Calculation System",
            description="How ticket priorities are automatically calculated",
            color=0x0099FF
        )
        
        embed.add_field(
            name="Calculation Formula",
            value="**Total Score = Role Priority + Issue Priority**\n\n"
                  "• Role Priority: Based on user's highest role\n"
                  "• Issue Priority: +5 if marked as game-breaking, +0 if not\n"
                  "• Final priority is determined by the highest threshold the total score meets",
            inline=False
        )
        
        # Show role priorities
        role_priorities = self.bot.config.role_priorities
        role_text = ""
        for role_id_str, priority in role_priorities.items():
            role = interaction.guild.get_role(int(role_id_str))
            role_name = role.name if role else f"Unknown Role ({role_id_str})"
            role_text += f"• {role_name}: +{priority}\n"
        
        embed.add_field(name="Role Priorities", value=role_text or "None configured", inline=True)
        
        # Show priority thresholds
        priorities = await self.bot.db.get_priorities()
        threshold_text = ""
        for prio in priorities:
            threshold_text += f"• {prio['name'].title()}: {prio['score_threshold']}+ points\n"
        
        embed.add_field(name="Priority Thresholds", value=threshold_text or "None configured", inline=True)
        
        embed.add_field(
            name="Examples",
            value="• VIP user (+3) with game-breaking issue (+5) = 8 points → High priority\n"
                  "• Member (+1) with normal issue (+0) = 1 point → Low priority\n"
                  "• Donator (+2) with game-breaking issue (+5) = 7 points → High priority",
            inline=False
        )
        
        embed.set_footer(text="- HyberAbyss Network")
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(PrioritiesCog(bot))