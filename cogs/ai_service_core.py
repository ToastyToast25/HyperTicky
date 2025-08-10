import asyncio
import aiohttp
import json
import logging
import hashlib
import base64
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from dataclasses import dataclass
import os
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class AIRequest:
    """AI request data structure"""
    user_id: int
    prompt: str
    context_type: str
    max_tokens: int = 1000
    temperature: float = 0.7
    system_prompt: Optional[str] = None

@dataclass 
class AIResponse:
    """AI response data structure"""
    success: bool
    response: Optional[str] = None
    tokens_used: int = 0
    model: Optional[str] = None
    error: Optional[str] = None
    cost: float = 0.0
    provider: Optional[str] = None

class AIServiceError(Exception):
    """Custom AI service exception"""
    pass

class AIUsageTracker:
    """Track AI usage limits and quotas per user"""
    
    def __init__(self, bot):
        self.bot = bot
        self.cache = {}  # In-memory cache for performance
    
    async def setup_tables(self):
        """Create AI tracking tables"""
        await self.bot.db.execute("""
            CREATE TABLE IF NOT EXISTS ai_usage_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                guild_id INTEGER,
                license_tier TEXT NOT NULL,
                tokens_used INTEGER NOT NULL,
                requests_count INTEGER DEFAULT 1,
                cost REAL DEFAULT 0.0,
                source TEXT NOT NULL,
                context_type TEXT,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                date_only TEXT, -- For daily tracking
                month_only TEXT -- For monthly tracking
            )
        """)
        
        await self.bot.db.execute("""
            CREATE TABLE IF NOT EXISTS ai_revenue_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                license_tier TEXT NOT NULL,
                tokens_used INTEGER NOT NULL,
                revenue REAL NOT NULL,
                cost REAL NOT NULL,
                profit REAL NOT NULL,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        await self.bot.db.execute("""
            CREATE TABLE IF NOT EXISTS user_ai_keys (
                user_id INTEGER PRIMARY KEY,
                service_provider TEXT NOT NULL, -- 'anthropic', 'openai'
                encrypted_api_key TEXT NOT NULL,
                key_nickname TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_used TEXT
            )
        """)
        
        # Create indexes for performance
        await self.bot.db.execute("CREATE INDEX IF NOT EXISTS idx_ai_usage_user_date ON ai_usage_tracking(user_id, date_only)")
        await self.bot.db.execute("CREATE INDEX IF NOT EXISTS idx_ai_usage_month ON ai_usage_tracking(user_id, month_only)")

    async def check_user_limits(self, user_id: int, license_tier: str) -> Dict[str, Any]:
        """Check if user can make AI request based on their license tier"""
        
        # Define quotas per license tier
        quotas = {
            "trial": {"daily_requests": 3, "monthly_tokens": 5000},
            "basic": {"daily_requests": 15, "monthly_tokens": 25000},
            "professional": {"daily_requests": 75, "monthly_tokens": 150000},
            "enterprise": {"daily_requests": 300, "monthly_tokens": 750000}
        }
        
        tier_quotas = quotas.get(license_tier, quotas["trial"])
        
        # Get current date strings
        today = datetime.now().date().isoformat()
        this_month = datetime.now().strftime("%Y-%m")
        
        # Check daily requests
        daily_usage = await self.bot.db.fetchone("""
            SELECT 
                COALESCE(SUM(requests_count), 0) as total_requests,
                COALESCE(SUM(tokens_used), 0) as total_tokens
            FROM ai_usage_tracking 
            WHERE user_id = ? AND date_only = ?
        """, (user_id, today))
        
        # Check monthly tokens
        monthly_usage = await self.bot.db.fetchone("""
            SELECT 
                COALESCE(SUM(requests_count), 0) as total_requests,
                COALESCE(SUM(tokens_used), 0) as total_tokens
            FROM ai_usage_tracking 
            WHERE user_id = ? AND month_only = ?
        """, (user_id, this_month))
        
        daily_requests = daily_usage["total_requests"] if daily_usage else 0
        monthly_tokens = monthly_usage["total_tokens"] if monthly_usage else 0
        
        # Check limits
        if daily_requests >= tier_quotas["daily_requests"]:
            return {
                "allowed": False,
                "reason": "daily_limit_exceeded",
                "message": f"Daily limit reached ({daily_requests}/{tier_quotas['daily_requests']} requests)",
                "reset_time": "tomorrow",
                "upgrade_tier": self._get_next_tier(license_tier)
            }
        
        if monthly_tokens >= tier_quotas["monthly_tokens"]:
            return {
                "allowed": False,
                "reason": "monthly_limit_exceeded", 
                "message": f"Monthly token limit reached ({monthly_tokens:,}/{tier_quotas['monthly_tokens']:,} tokens)",
                "reset_time": "next month",
                "upgrade_tier": self._get_next_tier(license_tier)
            }
        
        return {
            "allowed": True,
            "remaining_daily": tier_quotas["daily_requests"] - daily_requests,
            "remaining_monthly_tokens": tier_quotas["monthly_tokens"] - monthly_tokens,
            "usage_stats": {
                "daily_requests": daily_requests,
                "monthly_tokens": monthly_tokens,
                "daily_limit": tier_quotas["daily_requests"],
                "monthly_limit": tier_quotas["monthly_tokens"]
            }
        }
    
    def _get_next_tier(self, current_tier: str) -> str:
        """Get the next tier for upgrade suggestions"""
        tier_progression = {
            "trial": "basic",
            "basic": "professional", 
            "professional": "enterprise",
            "enterprise": "enterprise"  # Already at top
        }
        return tier_progression.get(current_tier, "professional")
    
    async def track_usage(self, user_id: int, guild_id: int, license_tier: str, 
                         tokens_used: int, cost: float, source: str, context_type: str):
        """Track AI usage for analytics and billing"""
        now = datetime.now()
        
        await self.bot.db.execute("""
            INSERT INTO ai_usage_tracking 
            (user_id, guild_id, license_tier, tokens_used, cost, source, context_type, 
             timestamp, date_only, month_only)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id, guild_id, license_tier, tokens_used, cost, source, context_type,
            now.isoformat(), now.date().isoformat(), now.strftime("%Y-%m")
        ))

class AIProvider:
    """Base class for AI providers"""
    
    def __init__(self, name: str, base_url: str, default_model: str):
        self.name = name
        self.base_url = base_url
        self.default_model = default_model
    
    async def make_request(self, request: AIRequest, api_key: str) -> AIResponse:
        """Make AI request - to be implemented by subclasses"""
        raise NotImplementedError

class AnthropicProvider(AIProvider):
    """Anthropic Claude provider"""
    
    def __init__(self):
        super().__init__(
            name="anthropic",
            base_url="https://api.anthropic.com/v1",
            default_model="claude-3-5-sonnet-20241022"
        )
        self.pricing = {
            "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},  # per 1k tokens
            "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125}
        }
    
    async def make_request(self, request: AIRequest, api_key: str) -> AIResponse:
        """Make request to Anthropic API"""
        headers = {
            "x-api-key": api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01"
        }
        
        payload = {
            "model": self.default_model,
            "max_tokens": min(request.max_tokens, 4000),  # Claude limit
            "temperature": request.temperature,
            "messages": [{"role": "user", "content": request.prompt}]
        }
        
        if request.system_prompt:
            payload["system"] = request.system_prompt
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/messages",
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=45)
                ) as response:
                    
                    data = await response.json()
                    
                    if response.status == 200:
                        usage = data.get("usage", {})
                        input_tokens = usage.get("input_tokens", 0)
                        output_tokens = usage.get("output_tokens", 0)
                        total_tokens = input_tokens + output_tokens
                        
                        # Calculate cost
                        pricing = self.pricing.get(self.default_model, {"input": 0.003, "output": 0.015})
                        cost = (input_tokens * pricing["input"] / 1000) + (output_tokens * pricing["output"] / 1000)
                        
                        return AIResponse(
                            success=True,
                            response=data["content"][0]["text"],
                            tokens_used=total_tokens,
                            model=self.default_model,
                            cost=cost,
                            provider=self.name
                        )
                    else:
                        error_msg = data.get("error", {}).get("message", f"API error: {response.status}")
                        return AIResponse(
                            success=False,
                            error=error_msg,
                            provider=self.name
                        )
                        
        except asyncio.TimeoutError:
            return AIResponse(success=False, error="Request timeout", provider=self.name)
        except Exception as e:
            logger.error(f"Anthropic API error: {e}")
            return AIResponse(success=False, error=f"Connection error: {str(e)}", provider=self.name)

class OpenAIProvider(AIProvider):
    """OpenAI GPT provider"""
    
    def __init__(self):
        super().__init__(
            name="openai",
            base_url="https://api.openai.com/v1",
            default_model="gpt-4-turbo-preview"
        )
        self.pricing = {
            "gpt-4-turbo-preview": {"input": 0.01, "output": 0.03},  # per 1k tokens
            "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015}
        }
    
    async def make_request(self, request: AIRequest, api_key: str) -> AIResponse:
        """Make request to OpenAI API"""
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        
        payload = {
            "model": self.default_model,
            "messages": messages,
            "max_tokens": min(request.max_tokens, 4000),
            "temperature": request.temperature
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=45)
                ) as response:
                    
                    data = await response.json()
                    
                    if response.status == 200:
                        usage = data.get("usage", {})
                        total_tokens = usage.get("total_tokens", 0)
                        prompt_tokens = usage.get("prompt_tokens", 0)
                        completion_tokens = usage.get("completion_tokens", 0)
                        
                        # Calculate cost
                        pricing = self.pricing.get(self.default_model, {"input": 0.01, "output": 0.03})
                        cost = (prompt_tokens * pricing["input"] / 1000) + (completion_tokens * pricing["output"] / 1000)
                        
                        return AIResponse(
                            success=True,
                            response=data["choices"][0]["message"]["content"],
                            tokens_used=total_tokens,
                            model=self.default_model,
                            cost=cost,
                            provider=self.name
                        )
                    else:
                        error_msg = data.get("error", {}).get("message", f"API error: {response.status}")
                        return AIResponse(
                            success=False,
                            error=error_msg,
                            provider=self.name
                        )
                        
        except asyncio.TimeoutError:
            return AIResponse(success=False, error="Request timeout", provider=self.name)
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return AIResponse(success=False, error=f"Connection error: {str(e)}", provider=self.name)

class AIServiceManager:
    """Main AI service manager for HyperTicky Pro"""
    
    def __init__(self, bot):
        self.bot = bot
        self.usage_tracker = AIUsageTracker(bot)
        
        # Initialize providers
        self.providers = {
            "anthropic": AnthropicProvider(),
            "openai": OpenAIProvider()
        }
        
        # Default provider (configurable)
        self.default_provider = "anthropic"
        
        # System prompts for different contexts
        self.system_prompts = {
            "ticket_analysis": """You are an AI assistant for HyperTicky Pro, a professional Discord support ticket system. 
            
Your role is to analyze support tickets and provide actionable insights to staff members. When analyzing a ticket:

1. **Summarize the main issue** clearly and concisely
2. **Identify the priority level** based on impact and urgency
3. **Suggest next actions** for the support team
4. **Estimate resolution time** realistically
5. **Flag any escalation needs** if the issue is complex

Be professional, helpful, and focus on efficient resolution. Keep responses under 300 words.""",

            "response_suggestion": """You are an AI assistant helping support staff craft professional responses for a Discord ticket system.

Your goal is to suggest empathetic, solution-focused responses that:

1. **Acknowledge the user's concern** professionally
2. **Provide clear next steps** or solutions
3. **Maintain a helpful, friendly tone**
4. **Are appropriate for the support context**
5. **Include relevant resources** when helpful

Keep suggestions concise (under 200 words) and always professional. Adapt your tone to match the severity and type of issue.""",

            "faq_generation": """You are helping create FAQ entries for a Discord support system.

Generate clear, helpful FAQ entries that:

1. **Answer common questions** thoroughly
2. **Use simple, user-friendly language**
3. **Provide step-by-step instructions** when needed
4. **Include relevant warnings or tips**
5. **Are easily scannable**

Format answers to be practical and actionable. Focus on solving the user's problem efficiently.""",

            "general": """You are an AI assistant for HyperTicky Pro, a professional Discord support system. 

Provide helpful, accurate assistance while maintaining a professional and friendly tone. Focus on being:
- Clear and concise
- Actionable and practical  
- Professional but approachable
- Solution-oriented

Keep responses focused and relevant to the support context."""
        }
    
    async def initialize(self):
        """Initialize the AI service"""
        await self.usage_tracker.setup_tables()
        logger.info("AI service initialized successfully")
    
    def get_system_prompt(self, context_type: str) -> str:
        """Get appropriate system prompt for context"""
        return self.system_prompts.get(context_type, self.system_prompts["general"])
    
    async def process_request(self, user_id: int, guild_id: int, prompt: str, 
                            context_type: str = "general", max_tokens: int = 1000,
                            temperature: float = 0.7) -> AIResponse:
        """
        Main method to process AI requests with full validation and tracking
        """
        
        # Get user's license tier
        license_tier = self.bot.config.license_manager.get_license_tier()
        
        # Check if AI features are available for this tier
        if not self.bot.config.license_manager.can_use_feature("ai_assistance"):
            return AIResponse(
                success=False,
                error=f"AI assistance requires Professional license or higher. Current tier: {license_tier}"
            )
        
        # Check usage limits
        limit_check = await self.usage_tracker.check_user_limits(user_id, license_tier)
        if not limit_check["allowed"]:
            error_msg = limit_check["message"]
            if limit_check.get("upgrade_tier"):
                error_msg += f"\n\nUpgrade to {limit_check['upgrade_tier'].title()} tier for higher limits."
            
            return AIResponse(
                success=False,
                error=error_msg
            )
        
        # Try user's own API key first (BYOK)
        if self.bot.config.license_manager.can_use_feature("byok_ai"):
            user_api_result = await self._try_user_api_key(user_id, prompt, context_type, max_tokens, temperature)
            if user_api_result and user_api_result.success:
                # Track usage but no cost to us
                await self.usage_tracker.track_usage(
                    user_id, guild_id, license_tier, 
                    user_api_result.tokens_used, 0.0, "user_key", context_type
                )
                return user_api_result
        
        # Fallback to hosted service
        hosted_result = await self._make_hosted_request(prompt, context_type, max_tokens, temperature)
        
        if hosted_result.success:
            # Track usage and cost
            await self.usage_tracker.track_usage(
                user_id, guild_id, license_tier,
                hosted_result.tokens_used, hosted_result.cost, "hosted", context_type
            )
            
            # Track revenue
            await self._track_revenue(license_tier, hosted_result.tokens_used, hosted_result.cost)
        
        return hosted_result
    
    async def _try_user_api_key(self, user_id: int, prompt: str, context_type: str, 
                               max_tokens: int, temperature: float) -> Optional[AIResponse]:
        """Try to use user's own API key"""
        try:
            # Get user's API key
            key_data = await self.bot.db.fetchone(
                "SELECT service_provider, encrypted_api_key FROM user_ai_keys WHERE user_id = ? AND is_active = 1",
                (user_id,)
            )
            
            if not key_data:
                return None
            
            # Decrypt API key (implement proper encryption/decryption)
            api_key = self._decrypt_api_key(key_data["encrypted_api_key"])
            provider_name = key_data["service_provider"]
            
            if provider_name not in self.providers:
                return None
            
            # Make request
            provider = self.providers[provider_name]
            ai_request = AIRequest(
                user_id=user_id,
                prompt=prompt,
                context_type=context_type,
                max_tokens=max_tokens,
                temperature=temperature,
                system_prompt=self.get_system_prompt(context_type)
            )
            
            result = await provider.make_request(ai_request, api_key)
            
            if result.success:
                # Update last used timestamp
                await self.bot.db.execute(
                    "UPDATE user_ai_keys SET last_used = ? WHERE user_id = ?",
                    (datetime.now().isoformat(), user_id)
                )
            
            return result
            
        except Exception as e:
            logger.error(f"Error using user API key: {e}")
            return None
    
    async def _make_hosted_request(self, prompt: str, context_type: str, 
                                 max_tokens: int, temperature: float) -> AIResponse:
        """Make request using hosted service"""
        try:
            # Get service API key
            api_key = self._get_service_api_key()
            if not api_key:
                return AIResponse(
                    success=False,
                    error="AI service temporarily unavailable"
                )
            
            # Use default provider
            provider = self.providers[self.default_provider]
            ai_request = AIRequest(
                user_id=0,  # Service request
                prompt=prompt,
                context_type=context_type,
                max_tokens=max_tokens,
                temperature=temperature,
                system_prompt=self.get_system_prompt(context_type)
            )
            
            return await provider.make_request(ai_request, api_key)
            
        except Exception as e:
            logger.error(f"Hosted AI request failed: {e}")
            return AIResponse(
                success=False,
                error="AI service error occurred"
            )
    
    def _get_service_api_key(self) -> Optional[str]:
        """Get the service API key for hosted requests"""
        # Get from environment variable or config
        return os.getenv("HYPERTICKY_AI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    
    def _encrypt_api_key(self, api_key: str) -> str:
        """Encrypt user API key for storage (implement proper encryption)"""
        # This is a simple base64 encoding - implement proper encryption in production!
        return base64.b64encode(api_key.encode()).decode()
    
    def _decrypt_api_key(self, encrypted_key: str) -> str:
        """Decrypt user API key (implement proper decryption)"""
        # This is a simple base64 decoding - implement proper decryption in production!
        return base64.b64decode(encrypted_key.encode()).decode()
    
    async def _track_revenue(self, license_tier: str, tokens_used: int, cost: float):
        """Track revenue from AI usage"""
        # Calculate markup (you charge more than you pay)
        markup_multipliers = {
            "trial": 2.0,      # 100% markup
            "basic": 2.5,      # 150% markup  
            "professional": 3.0, # 200% markup
            "enterprise": 2.0   # 100% markup (better deal for enterprise)
        }
        
        multiplier = markup_multipliers.get(license_tier, 2.0)
        revenue = cost * multiplier
        profit = revenue - cost
        
        await self.bot.db.execute("""
            INSERT INTO ai_revenue_tracking 
            (license_tier, tokens_used, revenue, cost, profit, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (license_tier, tokens_used, revenue, cost, profit, datetime.now().isoformat()))
    
    async def store_user_api_key(self, user_id: int, provider: str, api_key: str, nickname: str = None) -> bool:
        """Store user's API key securely"""
        try:
            encrypted_key = self._encrypt_api_key(api_key)
            
            await self.bot.db.execute("""
                INSERT OR REPLACE INTO user_ai_keys 
                (user_id, service_provider, encrypted_api_key, key_nickname, is_active)
                VALUES (?, ?, ?, ?, 1)
            """, (user_id, provider, encrypted_key, nickname or f"{provider.title()} API Key"))
            
            return True
        except Exception as e:
            logger.error(f"Error storing user API key: {e}")
            return False
    
    async def remove_user_api_key(self, user_id: int) -> bool:
        """Remove user's stored API key"""
        try:
            await self.bot.db.execute("DELETE FROM user_ai_keys WHERE user_id = ?", (user_id,))
            return True
        except Exception as e:
            logger.error(f"Error removing user API key: {e}")
            return False
    
    async def get_usage_stats(self, user_id: int = None, days: int = 30) -> Dict[str, Any]:
        """Get AI usage statistics"""
        cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()
        
        if user_id:
            # User-specific stats
            usage = await self.bot.db.fetchone("""
                SELECT 
                    COUNT(*) as total_requests,
                    SUM(tokens_used) as total_tokens,
                    SUM(cost) as total_cost,
                    AVG(tokens_used) as avg_tokens_per_request
                FROM ai_usage_tracking 
                WHERE user_id = ? AND timestamp > ?
            """, (user_id, cutoff_date))
        else:
            # Global stats
            usage = await self.bot.db.fetchone("""
                SELECT 
                    COUNT(*) as total_requests,
                    SUM(tokens_used) as total_tokens,
                    SUM(cost) as total_cost,
                    AVG(tokens_used) as avg_tokens_per_request,
                    COUNT(DISTINCT user_id) as unique_users
                FROM ai_usage_tracking 
                WHERE timestamp > ?
            """, (cutoff_date,))
        
        return dict(usage) if usage else {}
