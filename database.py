import asyncio
import aiosqlite
import logging
from typing import Dict, List, Any, Optional, Union
from datetime import datetime

# Only import aiomysql if available
try:
    import aiomysql
    HAS_MYSQL = True
except ImportError:
    HAS_MYSQL = False
    aiomysql = None

logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.pool = None
        self.sqlite_conn = None
        self.db_type = config.get("type", "sqlite").lower()
        
    async def initialize(self):
        """Initialize database connection"""
        if self.db_type == "mariadb" and HAS_MYSQL:
            try:
                await self._init_mariadb()
                logger.info("Connected to MariaDB")
            except Exception as e:
                logger.error(f"Failed to connect to MariaDB: {e}")
                logger.info("Falling back to SQLite")
                await self._init_sqlite()
        else:
            await self._init_sqlite()
            
        await self._create_tables()
        
    async def _init_mariadb(self):
        """Initialize MariaDB connection pool"""
        if not HAS_MYSQL:
            raise Exception("aiomysql not installed")
            
        self.pool = await aiomysql.create_pool(
            host=self.config.get("host", "localhost"),
            port=self.config.get("port", 3306),
            user=self.config.get("user"),
            password=self.config.get("password"),
            db=self.config.get("database"),
            charset=self.config.get("charset", "utf8mb4"),
            autocommit=True,
            minsize=1,
            maxsize=10
        )
        self.db_type = "mariadb"
        
    async def _init_sqlite(self):
        """Initialize SQLite connection"""
        db_file = self.config.get("sqlite_file", "tickets.db")
        self.sqlite_conn = await aiosqlite.connect(db_file)
        self.sqlite_conn.row_factory = aiosqlite.Row
        self.db_type = "sqlite"
        
    async def _create_tables(self):
        """Create all necessary tables"""
        if self.db_type == "mariadb":
            await self._create_mariadb_tables()
        else:
            await self._create_sqlite_tables()
            
    async def _create_mariadb_tables(self):
        """Create MariaDB tables"""
        tables = {
            "tickets": """
                CREATE TABLE IF NOT EXISTS tickets (
                    channel_id BIGINT PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    category VARCHAR(100),
                    priority VARCHAR(50),
                    is_critical BOOLEAN DEFAULT FALSE,
                    status VARCHAR(50) DEFAULT 'open',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    initial_message_id BIGINT,
                    type VARCHAR(50) DEFAULT 'ticket',
                    position_name VARCHAR(100),
                    first_name VARCHAR(100),
                    last_name VARCHAR(100),
                    birthdate VARCHAR(20),
                    ingame_name VARCHAR(100),
                    why_description TEXT,
                    read_at DATETIME,
                    player_ingame_name VARCHAR(100),
                    tribe VARCHAR(100),
                    map_name VARCHAR(100),
                    incident_description TEXT,
                    mod_username VARCHAR(100),
                    abuse_location VARCHAR(100),
                    abuse_description TEXT,
                    suggestion_description TEXT,
                    resolved_by BIGINT,
                    INDEX idx_user_id (user_id),
                    INDEX idx_status (status),
                    INDEX idx_type (type),
                    INDEX idx_created_at (created_at)
                )
            """,
            "categories": "CREATE TABLE IF NOT EXISTS categories (name VARCHAR(100) PRIMARY KEY)",
            "priorities": """
                CREATE TABLE IF NOT EXISTS priorities (
                    name VARCHAR(50) PRIMARY KEY,
                    description TEXT,
                    color INT UNSIGNED,
                    score_threshold INT DEFAULT 0
                )
            """,
            "positions": """
                CREATE TABLE IF NOT EXISTS positions (
                    name VARCHAR(100) PRIMARY KEY,
                    description TEXT,
                    openings INT DEFAULT 1,
                    role_id BIGINT,
                    accepted_count INT DEFAULT 0,
                    status VARCHAR(50) DEFAULT 'open'
                )
            """,
            "accepted_applicants": """
                CREATE TABLE IF NOT EXISTS accepted_applicants (
                    position_name VARCHAR(100),
                    user_id BIGINT,
                    accepted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (position_name, user_id),
                    FOREIGN KEY (position_name) REFERENCES positions(name) ON DELETE CASCADE
                )
            """,
            "statistics_messages": """
                CREATE TABLE IF NOT EXISTS statistics_messages (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    channel_id BIGINT NOT NULL,
                    message_id BIGINT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY unique_message (channel_id, message_id)
                )
            """
        }
        
        for table_name, query in tables.items():
            await self.execute(query)
            
    async def _create_sqlite_tables(self):
        """Create SQLite tables with proper syntax"""
        tables = [
            """
            CREATE TABLE IF NOT EXISTS tickets (
                channel_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                category TEXT,
                priority TEXT,
                is_critical INTEGER DEFAULT 0,
                status TEXT DEFAULT 'open',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                initial_message_id INTEGER,
                type TEXT DEFAULT 'ticket',
                position_name TEXT,
                first_name TEXT,
                last_name TEXT,
                birthdate TEXT,
                ingame_name TEXT,
                why_description TEXT,
                read_at TEXT,
                player_ingame_name TEXT,
                tribe TEXT,
                map_name TEXT,
                incident_description TEXT,
                mod_username TEXT,
                abuse_location TEXT,
                abuse_description TEXT,
                suggestion_description TEXT,
                resolved_by INTEGER
            )
            """,
            "CREATE TABLE IF NOT EXISTS categories (name TEXT PRIMARY KEY)",
            """
            CREATE TABLE IF NOT EXISTS priorities (
                name TEXT PRIMARY KEY,
                description TEXT,
                color INTEGER,
                score_threshold INTEGER DEFAULT 0
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS positions (
                name TEXT PRIMARY KEY,
                description TEXT,
                openings INTEGER DEFAULT 1,
                role_id INTEGER,
                accepted_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'open'
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS accepted_applicants (
                position_name TEXT,
                user_id INTEGER,
                accepted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (position_name, user_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS statistics_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(channel_id, message_id)
            )
            """
        ]
        
        for query in tables:
            await self.execute(query)
            
        # Create indexes for SQLite
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_tickets_user_id ON tickets(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status)",
            "CREATE INDEX IF NOT EXISTS idx_tickets_type ON tickets(type)",
            "CREATE INDEX IF NOT EXISTS idx_tickets_created_at ON tickets(created_at)"
        ]
        
        for index_query in indexes:
            await self.execute(index_query)
            
    async def execute(self, query: str, params: tuple = None) -> int:
        """Execute a query and return affected rows"""
        if self.db_type == "mariadb" and self.pool:
            async with self.pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(query, params)
                    return cur.rowcount
        else:
            async with self.sqlite_conn.execute(query, params or ()) as cursor:
                await self.sqlite_conn.commit()
                return cursor.rowcount
                
    async def fetchone(self, query: str, params: tuple = None) -> Optional[Dict[str, Any]]:
        """Fetch one row"""
        if self.db_type == "mariadb" and self.pool:
            async with self.pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(query, params)
                    return await cur.fetchone()
        else:
            async with self.sqlite_conn.execute(query, params or ()) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None
                
    async def fetchall(self, query: str, params: tuple = None) -> List[Dict[str, Any]]:
        """Fetch all rows"""
        if self.db_type == "mariadb" and self.pool:
            async with self.pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(query, params)
                    return await cur.fetchall()
        else:
            async with self.sqlite_conn.execute(query, params or ()) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
    
    async def insert_ticket(self, ticket_data: Dict[str, Any]) -> bool:
        """Insert a new ticket"""
        query = """
            INSERT INTO tickets (
                channel_id, user_id, category, priority, is_critical, 
                created_at, initial_message_id, type, position_name,
                first_name, last_name, birthdate, ingame_name, why_description,
                player_ingame_name, tribe, map_name, incident_description,
                mod_username, abuse_location, abuse_description, suggestion_description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        params = (
            ticket_data.get("channel_id"),
            ticket_data.get("user_id"),
            ticket_data.get("category"),
            ticket_data.get("priority"),
            1 if ticket_data.get("is_critical", False) else 0,  # Convert bool to int for SQLite
            ticket_data.get("created_at", datetime.now().isoformat()),
            ticket_data.get("initial_message_id"),
            ticket_data.get("type", "ticket"),
            ticket_data.get("position_name"),
            ticket_data.get("first_name"),
            ticket_data.get("last_name"),
            ticket_data.get("birthdate"),
            ticket_data.get("ingame_name"),
            ticket_data.get("why_description"),
            ticket_data.get("player_ingame_name"),
            ticket_data.get("tribe"),
            ticket_data.get("map_name"),
            ticket_data.get("incident_description"),
            ticket_data.get("mod_username"),
            ticket_data.get("abuse_location"),
            ticket_data.get("abuse_description"),
            ticket_data.get("suggestion_description")
        )
        
        return await self.execute(query, params) > 0
    
    async def get_ticket(self, channel_id: int) -> Optional[Dict[str, Any]]:
        """Get ticket by channel ID"""
        query = "SELECT * FROM tickets WHERE channel_id = ?"
        return await self.fetchone(query, (channel_id,))
    
    async def update_ticket_status(self, channel_id: int, status: str) -> bool:
        """Update ticket status"""
        query = "UPDATE tickets SET status = ? WHERE channel_id = ?"
        return await self.execute(query, (status, channel_id)) > 0
    
    async def update_ticket_priority(self, channel_id: int, priority: str) -> bool:
        """Update ticket priority"""
        query = "UPDATE tickets SET priority = ? WHERE channel_id = ?"
        return await self.execute(query, (priority, channel_id)) > 0
    
    async def set_resolved_by(self, channel_id: int, user_id: int) -> bool:
        """Set who resolved the ticket"""
        query = "UPDATE tickets SET resolved_by = ? WHERE channel_id = ?"
        return await self.execute(query, (user_id, channel_id)) > 0
    
    async def update_read_at(self, channel_id: int) -> bool:
        """Update read timestamp"""
        query = "UPDATE tickets SET read_at = ? WHERE channel_id = ? AND read_at IS NULL"
        return await self.execute(query, (datetime.now().isoformat(), channel_id)) > 0
    
    async def get_categories(self) -> List[str]:
        """Get all categories"""
        rows = await self.fetchall("SELECT name FROM categories ORDER BY name")
        return [row["name"] for row in rows]
    
    async def add_category(self, name: str) -> bool:
        """Add a category"""
        query = "INSERT OR IGNORE INTO categories (name) VALUES (?)"
        return await self.execute(query, (name,)) > 0
    
    async def remove_category(self, name: str) -> bool:
        """Remove a category"""
        return await self.execute("DELETE FROM categories WHERE name = ?", (name,)) > 0
    
    async def get_priorities(self) -> List[Dict[str, Any]]:
        """Get all priorities"""
        return await self.fetchall("SELECT * FROM priorities ORDER BY score_threshold DESC")
    
    async def get_priority_details(self, name: str) -> Optional[Dict[str, Any]]:
        """Get priority details"""
        return await self.fetchone("SELECT * FROM priorities WHERE name = ?", (name,))
    
    async def add_priority(self, name: str, description: str, color: int, threshold: int) -> bool:
        """Add a priority"""
        query = "INSERT OR IGNORE INTO priorities (name, description, color, score_threshold) VALUES (?, ?, ?, ?)"
        return await self.execute(query, (name, description, color, threshold)) > 0
    
    async def remove_priority(self, name: str) -> bool:
        """Remove a priority"""
        return await self.execute("DELETE FROM priorities WHERE name = ?", (name,)) > 0
    
    async def get_open_positions(self) -> List[Dict[str, Any]]:
        """Get open positions"""
        query = "SELECT * FROM positions WHERE status = 'open' AND accepted_count < openings"
        return await self.fetchall(query)
    
    async def get_position(self, name: str) -> Optional[Dict[str, Any]]:
        """Get position details"""
        return await self.fetchone("SELECT * FROM positions WHERE name = ?", (name,))
    
    async def add_position(self, name: str, description: str, openings: int, role_id: int) -> bool:
        """Add or update a position"""
        query = "INSERT OR REPLACE INTO positions (name, description, openings, role_id, accepted_count, status) VALUES (?, ?, ?, ?, 0, 'open')"
        return await self.execute(query, (name, description, openings, role_id)) > 0
    
    async def remove_position(self, name: str) -> bool:
        """Remove a position"""
        await self.execute("DELETE FROM accepted_applicants WHERE position_name = ?", (name,))
        return await self.execute("DELETE FROM positions WHERE name = ?", (name,)) > 0
    
    async def accept_applicant(self, position_name: str, user_id: int) -> bool:
        """Accept an applicant"""
        query = "INSERT OR IGNORE INTO accepted_applicants (position_name, user_id) VALUES (?, ?)"
        if await self.execute(query, (position_name, user_id)) > 0:
            await self.execute("UPDATE positions SET accepted_count = accepted_count + 1 WHERE name = ?", (position_name,))
            return True
        return False
    
    async def get_accepted_users(self, position_name: str) -> List[int]:
        """Get accepted users for position"""
        rows = await self.fetchall("SELECT user_id FROM accepted_applicants WHERE position_name = ?", (position_name,))
        return [row["user_id"] for row in rows]
    
    async def add_statistics_message(self, channel_id: int, message_id: int) -> bool:
        """Add statistics message for auto-update"""
        query = "INSERT OR IGNORE INTO statistics_messages (channel_id, message_id) VALUES (?, ?)"
        return await self.execute(query, (channel_id, message_id)) > 0
    
    async def get_statistics_messages(self) -> List[Dict[str, Any]]:
        """Get all statistics messages"""
        return await self.fetchall("SELECT channel_id, message_id FROM statistics_messages")
    
    async def remove_statistics_message(self, message_id: int) -> bool:
        """Remove statistics message"""
        return await self.execute("DELETE FROM statistics_messages WHERE message_id = ?", (message_id,)) > 0
    
    async def get_ticket_statistics(self) -> Dict[str, Any]:
        """Get comprehensive ticket statistics"""
        stats = {}
        
        # Basic counts
        for status in ['open', 'closed', 'resolved']:
            query = "SELECT COUNT(*) as count FROM tickets WHERE status = ? AND type = 'ticket'"
            result = await self.fetchone(query, (status,))
            stats[f"{status}_tickets"] = result["count"] if result else 0
        
        # Category stats
        query = """
            SELECT category, status, COUNT(*) as count 
            FROM tickets 
            WHERE type = 'ticket' AND category IS NOT NULL 
            GROUP BY category, status
        """
        category_rows = await self.fetchall(query)
        category_stats = {}
        for row in category_rows:
            cat = row["category"]
            if cat not in category_stats:
                category_stats[cat] = {"open": 0, "closed": 0, "resolved": 0}
            category_stats[cat][row["status"]] = row["count"]
        stats["category_stats"] = category_stats
        
        # Unique users
        result = await self.fetchone("SELECT COUNT(DISTINCT user_id) as count FROM tickets")
        stats["unique_users_all"] = result["count"] if result else 0
        
        # Past week unique users (SQLite compatible)
        query = "SELECT COUNT(DISTINCT user_id) as count FROM tickets WHERE created_at > datetime('now', '-7 days')"
        result = await self.fetchone(query)
        stats["unique_users_week"] = result["count"] if result else 0
        
        # Top users by tickets
        query = "SELECT user_id, COUNT(*) as count FROM tickets GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 5"
        stats["top_users"] = await self.fetchall(query)
        
        # Top staff by resolved tickets
        query = "SELECT resolved_by, COUNT(*) as count FROM tickets WHERE status = 'resolved' AND resolved_by IS NOT NULL GROUP BY resolved_by ORDER BY COUNT(*) DESC LIMIT 5"
        stats["top_resolvers"] = await self.fetchall(query)
        
        return stats
    
    async def close(self):
        """Close database connections"""
        if self.pool:
            self.pool.close()
            await self.pool.wait_closed()
        if self.sqlite_conn:
            await self.sqlite_conn.close()