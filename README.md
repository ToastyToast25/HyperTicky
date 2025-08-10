# Discord Ticket Bot - Setup Guide

A modular Discord ticket bot with MariaDB support, automatic priority calculation, and comprehensive statistics.

## Features

- 🎫 **Ticket System**: Bug reports, general support, billing issues
- 📊 **Reporting System**: Player reports and mod abuse reports  
- 💼 **Staff Applications**: Automated staff application process
- 💡 **Suggestions**: Community suggestion system
- 📈 **Statistics**: Real-time statistics with auto-updating embeds
- ⚡ **Priority System**: Automatic priority calculation based on roles
- 🗄️ **Database Support**: MariaDB with SQLite fallback
- 🧩 **Modular Design**: Cog-based system for easy maintenance

## Installation

### 1. Install Dependencies

Run the installation script:
```batch
install.bat
```

Or manually install:
```bash
pip install -r requirements.txt
```

### 2. Database Setup (Optional)

#### MariaDB Setup:
1. Install MariaDB Server
2. Create a database:
```sql
CREATE DATABASE discord_tickets CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'bot_user'@'localhost' IDENTIFIED BY 'your_password';
GRANT ALL PRIVILEGES ON discord_tickets.* TO 'bot_user'@'localhost';
FLUSH PRIVILEGES;
```

#### SQLite Fallback:
If MariaDB connection fails, the bot will automatically use SQLite (no setup required).

### 3. Configuration

1. Copy `config.json5` and edit it with your values:
   - `bot_token`: Your Discord bot token
   - `guild_id`: Your Discord server ID
   - `database`: Database connection details
   - `roles`: Discord role IDs
   - `channels`: Discord channel IDs  
   - `categories`: Discord category IDs

2. Required Discord permissions for the bot:
   - Manage Channels
   - Manage Messages
   - Send Messages
   - Embed Links
   - Read Message History
   - Use Slash Commands

### 4. Discord Setup

1. Create the bot application at https://discord.com/developers/applications
2. Get the bot token and add it to config.json5
3. Invite the bot to your server with the required permissions
4. Create the necessary channels and categories
5. Note down all the IDs and add them to the config

## Usage

### Starting the Bot
```batch
python main.py
```

### Admin Commands

#### Setup Commands:
- `/setup_panel` - Create the main ticket panel
- `/setup_staff_panel` - Create the staff application panel  
- `/post_suggestion_embed` - Post suggestion button
- `/post_statistics` - Post auto-updating statistics

#### Category Management:
- `/add_category <name>` - Add ticket category
- `/remove_category <name>` - Remove ticket category

#### Priority Management:
- `/add_priority <name> <description> <color> <threshold>` - Add priority level
- `/remove_priority <name>` - Remove priority level
- `/list_priorities` - List all priorities
- `/priority_info` - Show priority calculation info

#### Position Management:
- `/add_position <name> <description> <openings> <role_id>` - Add staff position
- `/remove_position <name>` - Remove staff position
- `/list_positions` - List open positions

#### Statistics:
- `/ticket_stats` - View ticket statistics
- `/user_stats <user>` - View user-specific stats
- `/cleanup_statistics` - Clean up deleted stat messages

#### Ticket Management:
- `/set_priority <priority> <reason>` - Change ticket priority
- `/comment <text>` - Add admin comment to ticket

## File Structure

```
├── main.py              # Bot entry point
├── config.py            # Configuration manager
├── database.py          # Database abstraction layer
├── requirements.txt     # Python dependencies
├── config.json5         # Bot configuration
├── install.bat         # Installation script
└── cogs/               # Bot modules
    ├── tickets.py      # Ticket management
    ├── reports.py      # Report system
    ├── applications.py # Staff applications
    ├── suggestions.py  # Suggestion system
    ├── statistics.py   # Statistics and analytics
    └── priorities.py   # Priority management
```

## How It Works

### Priority System
Tickets are automatically assigned priorities based on:
- **Role Priority**: Higher roles get higher priority (configurable)
- **Issue Severity**: Game-breaking issues get +5 priority points
- **Final Priority**: Determined by total score vs configured thresholds

### Database Design
The bot uses a single `tickets` table to store all types of interactions:
- Regular tickets
- Player reports  
- Mod abuse reports
- Staff applications
- Suggestions

This unified approach makes statistics and management much easier.

### Modular Cogs
Each feature is separated into its own cog:
- Easy to maintain and debug
- Can enable/disable features individually
- Clean separation of concerns

## Troubleshooting

### Common Issues:

1. **"Module not found" errors**:
   - Run `install.bat` or `pip install -r requirements.txt`

2. **Database connection failed**:
   - Check MariaDB credentials in config.json5
   - Bot will fall back to SQLite automatically

3. **Commands not showing**:
   - Check bot permissions
   - Verify guild_id in config
   - Bot needs "applications.commands" scope

4. **Tickets not creating**:
   - Verify channel/category IDs in config
   - Check bot permissions in those channels
   - Ensure roles are configured correctly

### Logs
The bot prints detailed logs to console. Check for error messages if something isn't working.

## Support

If you need help:
1. Check the troubleshooting section above
2. Verify your configuration matches the examples
3. Check bot permissions and Discord IDs
4. Review console logs for error messages

## License

This project is open source and available under the MIT License.