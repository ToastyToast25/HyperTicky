import discord
from discord.ext import commands, tasks
from discord import app_commands
import aiohttp
import json
import os
import asyncio
import zipfile
import shutil
from pathlib import Path
import subprocess
import sys
from commercial_licensing import LicenseValidator

class UpdaterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.current_version = "2.0.0"  # HyperTicky Pro version
        self.repo_owner = None  # Will be set from config
        self.repo_name = None   # Will be set from config
        self.github_token = None  # Optional, for private repos
        self.check_updates.start()
        
        # Load update config if exists
        self.load_update_config()
    
    def load_update_config(self):
        """Load update configuration from config"""
        try:
            update_config = getattr(self.bot.config, 'updates', {})
            if isinstance(update_config, dict):
                self.repo_owner = update_config.get("github_owner")
                self.repo_name = update_config.get("github_repo")
                self.github_token = update_config.get("github_token")  # Optional
            
            # If no config, disable updates
            if not self.repo_owner or not self.repo_name:
                print("⚠️ GitHub update config not found. Auto-updates disabled.")
                print("💡 Configure 'updates' section in config.json5 to enable auto-updates")
                self.check_updates.cancel()
        except Exception as e:
            print(f"Error loading update config: {e}")
            self.check_updates.cancel()

    def cog_unload(self):
        self.check_updates.cancel()

    @tasks.loop(hours=6)  # Check every 6 hours
    async def check_updates(self):
        """Automatically check for updates - License-aware"""
        try:
            if not self.repo_owner or not self.repo_name:
                return
            
            # Check if auto-updates are allowed by license
            if not self.bot.config.license_manager.can_use_feature("auto_updates"):
                return  # Auto-updates only for Professional+ tiers
                
            latest_version = await self.get_latest_version()
            if latest_version and self.is_newer_version(latest_version):
                print(f"🔄 New version available: {latest_version} (current: {self.current_version})")
                
                # Notify admins with license-aware messaging
                await self.notify_admins_update(latest_version)
                
                # Report update availability
                await self.bot.config.license_manager.report_usage(
                    "update_available",
                    {
                        "current_version": self.current_version,
                        "latest_version": latest_version
                    }
                )
        except Exception as e:
            print(f"Error checking for updates: {e}")

    @check_updates.before_loop
    async def before_check_updates(self):
        await self.bot.wait_until_ready()

    async def get_latest_version(self) -> str:
        """Get latest release version from GitHub"""
        try:
            url = f"https://api.github.com/repos/{self.repo_owner}/{self.repo_name}/releases/latest"
            headers = {"User-Agent": "HyperTicky-Pro/2.0"}
            
            if self.github_token:
                headers["Authorization"] = f"token {self.github_token}"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get("tag_name", "").lstrip("v")
                    elif response.status == 404:
                        print("Repository not found or no releases available")
                    elif response.status == 401:
                        print("GitHub token invalid or insufficient permissions")
                    elif response.status == 403:
                        print("GitHub API rate limit exceeded")
                    else:
                        print(f"GitHub API error: {response.status}")
        except asyncio.TimeoutError:
            print("GitHub API request timed out")
        except Exception as e:
            print(f"Error fetching latest version: {e}")
        return None

    def is_newer_version(self, latest: str) -> bool:
        """Compare version strings"""
        try:
            current_parts = [int(x) for x in self.current_version.split('.')]
            latest_parts = [int(x) for x in latest.split('.')]
            
            # Pad shorter version with zeros
            max_len = max(len(current_parts), len(latest_parts))
            current_parts += [0] * (max_len - len(current_parts))
            latest_parts += [0] * (max_len - len(latest_parts))
            
            return latest_parts > current_parts
        except ValueError:
            return False

    async def notify_admins_update(self, version: str):
        """Notify admins about available update with license context"""
        license_info = self.bot.config.license_manager.get_license_info()
        tier = license_info['tier']
        
        embed = discord.Embed(
            title="🔄 HyperTicky Pro Update Available",
            description=f"A new version is available: **v{version}**\nCurrent version: **v{self.current_version}**",
            color=0x00FF00
        )
        
        # License-specific update messaging
        if tier in ["professional", "enterprise"]:
            embed.add_field(
                name="🚀 Auto-Update Available",
                value="`/update install` - Install latest version automatically",
                inline=False
            )
        else:
            embed.add_field(
                name="📥 Manual Update Required",
                value=f"Your **{tier.title()}** license requires manual updates.\n`/update check` - Check for updates\n`/update download` - Download update package",
                inline=False
            )
            embed.add_field(
                name="💎 Upgrade for Auto-Updates",
                value="[Professional License](https://hyperticky.com/upgrade) includes automatic updates",
                inline=False
            )
        
        embed.add_field(
            name="📋 Other Commands",
            value="`/update status` - View update information\n`/update changelog` - View changes",
            inline=False
        )
        embed.set_footer(text="HyperTicky Pro Update System")

        # Send to all guilds where bot has admin users
        for guild in self.bot.guilds:
            admin_role = guild.get_role(self.bot.config.roles.get("admin", 0))
            if admin_role:
                # Find a channel where we can notify admins
                for channel in guild.text_channels:
                    if channel.permissions_for(guild.me).send_messages:
                        try:
                            await channel.send(f"{admin_role.mention}", embed=embed)
                            break
                        except:
                            continue

    async def download_update(self, version: str) -> Path:
        """Download update from GitHub"""
        url = f"https://api.github.com/repos/{self.repo_owner}/{self.repo_name}/zipball/v{version}"
        headers = {"User-Agent": "HyperTicky-Pro/2.0"}
        
        if self.github_token:
            headers["Authorization"] = f"token {self.github_token}"
        
        download_path = Path(f"hyperticky_pro_v{version}.zip")
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=300)) as response:
                if response.status == 200:
                    total_size = int(response.headers.get('content-length', 0))
                    downloaded = 0
                    
                    with open(download_path, 'wb') as f:
                        async for chunk in response.content.iter_chunked(8192):
                            f.write(chunk)
                            downloaded += len(chunk)
                            
                            # Report progress for large downloads
                            if total_size > 0 and downloaded % (1024 * 1024) == 0:  # Every MB
                                progress = (downloaded / total_size) * 100
                                print(f"Download progress: {progress:.1f}%")
                    
                    return download_path
                else:
                    raise Exception(f"Download failed: HTTP {response.status}")

    async def apply_update(self, zip_path: Path, preserve_config: bool = True) -> bool:
        """Apply the downloaded update with enhanced safety"""
        try:
            # Create timestamped backup
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_dir = Path(f"backup_{timestamp}")
            backup_dir.mkdir(exist_ok=True)
            
            # Files to always preserve
            preserve_files = [
                "config.json5", 
                "tickets.db", 
                ".env",
                "hyperticky.log",
                "last_seen.txt"
            ]
            
            if preserve_config:
                preserve_files.extend([
                    "custom_responses.json",
                    "user_settings.json"
                ])
            
            # Backup current installation
            backup_items = ["main.py", "config.py", "database.py", "commercial_licensing.py", "cogs", "requirements.txt"]
            for item in backup_items:
                if os.path.exists(item):
                    dest_path = backup_dir / item
                    if os.path.isfile(item):
                        dest_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item, dest_path)
                    else:
                        shutil.copytree(item, dest_path, dirs_exist_ok=True)
            
            print(f"✅ Backup created: {backup_dir}")
            
            # Extract update
            extract_dir = Path("temp_extract")
            if extract_dir.exists():
                shutil.rmtree(extract_dir)
            extract_dir.mkdir()
            
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
            
            # Find the extracted folder (GitHub adds repo name prefix)
            extracted_folders = [d for d in extract_dir.iterdir() if d.is_dir()]
            if not extracted_folders:
                raise Exception("No folder found in update archive")
            
            source_dir = extracted_folders[0]
            
            # Verify this is a valid HyperTicky Pro update
            if not (source_dir / "main.py").exists() or not (source_dir / "commercial_licensing.py").exists():
                raise Exception("Invalid HyperTicky Pro update package")
            
            # Copy new files (preserve configured files)
            updated_files = []
            for item in source_dir.iterdir():
                if item.name in preserve_files:
                    print(f"⚠️ Preserving: {item.name}")
                    continue
                    
                dest = Path(item.name)
                if dest.exists():
                    if dest.is_file():
                        dest.unlink()
                    else:
                        shutil.rmtree(dest)
                
                if item.is_file():
                    shutil.copy2(item, dest)
                    updated_files.append(item.name)
                else:
                    shutil.copytree(item, dest)
                    updated_files.append(f"{item.name}/")
            
            print(f"✅ Updated files: {', '.join(updated_files)}")
            
            # Cleanup
            zip_path.unlink()
            shutil.rmtree(extract_dir)
            
            # Log successful update
            await self.bot.config.license_manager.report_usage(
                "update_applied",
                {
                    "version": zip_path.stem.replace("hyperticky_pro_v", ""),
                    "files_updated": len(updated_files),
                    "backup_location": str(backup_dir)
                }
            )
            
            return True
            
        except Exception as e:
            print(f"❌ Update failed: {e}")
            
            # Restore backup if it exists
            if backup_dir.exists():
                print("🔄 Restoring backup...")
                try:
                    for item in backup_dir.iterdir():
                        dest = Path(item.name)
                        if dest.exists():
                            if dest.is_file():
                                dest.unlink()
                            else:
                                shutil.rmtree(dest)
                        
                        if item.is_file():
                            shutil.copy2(item, dest)
                        else:
                            shutil.copytree(item, dest)
                    print("✅ Backup restored successfully")
                except Exception as restore_error:
                    print(f"❌ Backup restoration failed: {restore_error}")
            
            return False

    def is_admin(self, member: discord.Member) -> bool:
        """Check if member is admin"""
        return member.get_role(self.bot.config.roles["admin"]) is not None

    @app_commands.command(name="update", description="Manage HyperTicky Pro updates")
    @app_commands.describe(action="Action to perform", version="Specific version to install (optional)")
    @app_commands.choices(action=[
        app_commands.Choice(name="Check for Updates", value="check"),
        app_commands.Choice(name="Install Latest", value="install"),
        app_commands.Choice(name="Download Only", value="download"),
        app_commands.Choice(name="View Status", value="status"),
        app_commands.Choice(name="View Changelog", value="changelog"),
        app_commands.Choice(name="Rollback", value="rollback")
    ])
    async def update(self, interaction: discord.Interaction, action: str, version: str = None):
        """Handle update commands with license validation"""
        if not self.is_admin(interaction.user):
            await interaction.response.send_message("❌ You need admin permissions to use this command.", ephemeral=True)
            return

        if not self.repo_owner or not self.repo_name:
            embed = discord.Embed(
                title="❌ Update System Not Configured",
                description="GitHub update system is not properly configured.",
                color=0xFF0000
            )
            embed.add_field(
                name="📝 Configuration Required",
                value="Add `updates` section to your `config.json5`:\n```json\n\"updates\": {\n  \"github_owner\": \"yourusername\",\n  \"github_repo\": \"hyperticky-pro\"\n}\n```",
                inline=False
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        if action == "check":
            await interaction.response.defer(ephemeral=True)
            
            latest_version = await self.get_latest_version()
            license_info = self.bot.config.license_manager.get_license_info()
            
            if latest_version:
                if self.is_newer_version(latest_version):
                    embed = discord.Embed(
                        title="🔄 Update Available",
                        description=f"**Latest:** v{latest_version}\n**Current:** v{self.current_version}",
                        color=0x00FF00
                    )
                    
                    # License-specific options
                    if license_info['tier'] in ["professional", "enterprise"]:
                        embed.add_field(
                            name="🚀 Auto-Install",
                            value=f"`/update install`",
                            inline=True
                        )
                    else:
                        embed.add_field(
                            name="📥 Manual Install",
                            value=f"`/update download`\nThen follow installation instructions",
                            inline=True
                        )
                    
                    embed.add_field(
                        name="📖 View Changes",
                        value=f"`/update changelog`",
                        inline=True
                    )
                else:
                    embed = discord.Embed(
                        title="✅ Up to Date",
                        description=f"Current version v{self.current_version} is the latest available",
                        color=0x00FF00
                    )
            else:
                embed = discord.Embed(
                    title="❌ Check Failed",
                    description="Could not check for updates. Repository may be private, rate limited, or unavailable.",
                    color=0xFF0000
                )
                embed.add_field(
                    name="🔧 Troubleshooting",
                    value="• Check internet connection\n• Verify repository URL\n• Check GitHub API limits",
                    inline=False
                )
            
            embed.add_field(name="📜 License", value=f"{license_info['tier'].title()} Tier", inline=True)
            await interaction.followup.send(embed=embed)

        elif action == "install":
            # License check for auto-install
            if not self.bot.config.license_manager.can_use_feature("auto_updates"):
                embed = discord.Embed(
                    title="🔒 Professional Feature",
                    description="Automatic updates require **Professional** license or higher.",
                    color=0xFF6B6B
                )
                embed.add_field(
                    name="💎 Upgrade Benefits",
                    value="• Automatic updates\n• Priority support\n• Advanced features\n• Beta access",
                    inline=False
                )
                embed.add_field(
                    name="📥 Alternative",
                    value="Use `/update download` for manual installation",
                    inline=False
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
                
            await interaction.response.defer(ephemeral=True)
            
            target_version = version or await self.get_latest_version()
            if not target_version:
                await interaction.followup.send("❌ Could not determine version to install.")
                return
            
            if not version and not self.is_newer_version(target_version):
                await interaction.followup.send("✅ Already on latest version.")
                return
            
            try:
                await interaction.followup.send(f"🔄 Downloading HyperTicky Pro v{target_version}...")
                
                zip_path = await self.download_update(target_version)
                
                await interaction.edit_original_response(content="🔄 Installing update...")
                
                success = await self.apply_update(zip_path)
                
                if success:
                    embed = discord.Embed(
                        title="✅ Update Installed Successfully",
                        description=f"HyperTicky Pro has been updated to v{target_version}",
                        color=0x00FF00
                    )
                    embed.add_field(
                        name="🔄 Restart Required",
                        value="The bot must be restarted to complete the update.",
                        inline=False
                    )
                    embed.add_field(
                        name="⚡ Auto-Restart",
                        value="The bot will restart automatically in 5 seconds...",
                        inline=False
                    )
                    
                    await interaction.edit_original_response(content=None, embed=embed)
                    
                    # Auto-restart after brief delay
                    await asyncio.sleep(5)
                    await interaction.followup.send("🔄 Restarting HyperTicky Pro...")
                    
                    # Update version and restart
                    self.current_version = target_version
                    await self.bot.close()
                else:
                    await interaction.edit_original_response(content="❌ Update failed. Check console for details.")
                    
            except Exception as e:
                await interaction.edit_original_response(content=f"❌ Update failed: {str(e)}")

        elif action == "download":
            await interaction.response.defer(ephemeral=True)
            
            target_version = version or await self.get_latest_version()
            if not target_version:
                await interaction.followup.send("❌ Could not determine version to download.")
                return
            
            try:
                await interaction.followup.send(f"📥 Downloading HyperTicky Pro v{target_version}...")
                
                zip_path = await self.download_update(target_version)
                
                embed = discord.Embed(
                    title="📦 Download Complete",
                    description=f"HyperTicky Pro v{target_version} has been downloaded successfully.",
                    color=0x00FF00
                )
                embed.add_field(
                    name="📁 File Location",
                    value=f"`{zip_path.name}`",
                    inline=False
                )
                embed.add_field(
                    name="📋 Manual Installation Steps",
                    value="1. Stop the bot\n2. Extract the downloaded file\n3. Replace old files (preserve config.json5)\n4. Restart the bot",
                    inline=False
                )
                embed.add_field(
                    name="⚠️ Important",
                    value="Always backup your configuration files before updating!",
                    inline=False
                )
                
                await interaction.edit_original_response(content=None, embed=embed)
                
            except Exception as e:
                await interaction.edit_original_response(content=f"❌ Download failed: {str(e)}")

        elif action == "status":
            license_info = self.bot.config.license_manager.get_license_info()
            
            embed = discord.Embed(title="🤖 HyperTicky Pro Update Status", color=0x0099FF)
            embed.add_field(name="📦 Current Version", value=f"v{self.current_version}", inline=True)
            embed.add_field(name="📜 License Tier", value=f"{license_info['tier'].title()}", inline=True)
            
            if self.repo_owner and self.repo_name:
                embed.add_field(name="📂 Repository", value=f"`{self.repo_owner}/{self.repo_name}`", inline=True)
                
                # Check if auto-updates are available
                if self.bot.config.license_manager.can_use_feature("auto_updates"):
                    embed.add_field(name="🚀 Auto-Updates", value="✅ Available", inline=True)
                else:
                    embed.add_field(name="📥 Updates", value="🔒 Manual Only", inline=True)
                    embed.add_field(
                        name="💎 Upgrade for Auto-Updates",
                        value="[Professional License](https://hyperticky.com/upgrade)",
                        inline=True
                    )
            else:
                embed.add_field(name="🔧 Auto-Updates", value="❌ Not Configured", inline=True)
            
            # System info
            embed.add_field(name="🐍 Python", value=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}", inline=True)
            embed.add_field(name="💻 Platform", value=sys.platform, inline=True)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        elif action == "changelog":
            await interaction.response.defer(ephemeral=True)
            
            latest_version = await self.get_latest_version()
            if not latest_version:
                await interaction.followup.send("❌ Could not fetch changelog information.")
                return
            
            # Get release notes from GitHub
            try:
                url = f"https://api.github.com/repos/{self.repo_owner}/{self.repo_name}/releases/latest"
                headers = {"User-Agent": "HyperTicky-Pro/2.0"}
                
                if self.github_token:
                    headers["Authorization"] = f"token {self.github_token}"
                
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, headers=headers) as response:
                        if response.status == 200:
                            data = await response.json()
                            
                            embed = discord.Embed(
                                title=f"📋 HyperTicky Pro v{latest_version} Changelog",
                                color=0x0099FF
                            )
                            
                            body = data.get("body", "No changelog available.")
                            if len(body) > 2000:
                                body = body[:1900] + "\n\n... (truncated)"
                            
                            embed.description = body
                            embed.add_field(
                                name="📅 Release Date",
                                value=data.get("published_at", "Unknown")[:10],
                                inline=True
                            )
                            embed.add_field(
                                name="🔗 Full Release",
                                value=f"[View on GitHub]({data.get('html_url', '#')})",
                                inline=True
                            )
                            
                            await interaction.followup.send(embed=embed)
                        else:
                            await interaction.followup.send("❌ Could not fetch changelog from GitHub.")
            except Exception as e:
                await interaction.followup.send(f"❌ Error fetching changelog: {e}")

        elif action == "rollback":
            backup_dirs = [d for d in Path(".").iterdir() if d.is_dir() and d.name.startswith("backup_")]
            if not backup_dirs:
                await interaction.response.send_message("❌ No backup found to rollback to.", ephemeral=True)
                return
            
            await interaction.response.defer(ephemeral=True)
            
            # Use most recent backup
            latest_backup = max(backup_dirs, key=lambda x: x.stat().st_mtime)
            
            try:
                # Restore from backup
                for item in latest_backup.iterdir():
                    dest = Path(item.name)
                    if dest.exists():
                        if dest.is_file():
                            dest.unlink()
                        else:
                            shutil.rmtree(dest)
                    
                    if item.is_file():
                        shutil.copy2(item, dest)
                    else:
                        shutil.copytree(item, dest)
                
                embed = discord.Embed(
                    title="✅ Rollback Complete",
                    description=f"Successfully restored from backup: `{latest_backup.name}`",
                    color=0x00FF00
                )
                embed.add_field(
                    name="🔄 Restart Required",
                    value="Please restart the bot to complete the rollback process.",
                    inline=False
                )
                
                await interaction.followup.send(embed=embed)
                
            except Exception as e:
                await interaction.followup.send(f"❌ Rollback failed: {str(e)}")

async def setup(bot):
    await bot.add_cog(UpdaterCog(bot))