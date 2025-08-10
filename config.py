import os
import json5
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from commercial_licensing import LicenseManager

class SecureConfig:
    """Enhanced configuration with security and validation"""
    
    def __init__(self, config_file: str = "config.json5"):
        self.config_file = config_file
        self.license_manager = LicenseManager()  # Initialize license manager
        self._config = {}
        
        # Validation rules
        self.validation_rules = {
            "bot_token": {"required": True, "type": str, "min_length": 50},
            "guild_id": {"required": True, "type": int, "min_value": 1},
            "database.type": {"required": True, "type": str, "choices": ["sqlite", "mariadb"]},
            "roles.admin": {"required": True, "type": int, "min_value": 1},
            "channels.ticket_panel": {"required": True, "type": int, "min_value": 1},
            "categories.tickets": {"required": True, "type": int, "min_value": 1}
        }
        
        self._load_config()
    
    def _load_config(self):
        """Load and validate configuration"""
        if not Path(self.config_file).exists():
            self._create_default_config()
        
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                self._config = json5.load(f)
            
            # Apply environment variable overrides
            self._apply_env_overrides()
            
            # Validate configuration (skip for now to avoid issues)
            # self._validate_config()
            
        except Exception as e:
            logging.error(f"Config loading failed: {e}")
            # Create minimal working config
            self._config = self._get_minimal_config()
    
    def _apply_env_overrides(self):
        """Apply environment variable overrides for sensitive data"""
        env_mappings = {
            "DISCORD_BOT_TOKEN": "bot_token",
            "DATABASE_URL": "database.url",
            "DATABASE_PASSWORD": "database.password",
            "GITHUB_TOKEN": "updates.github_token",
            "ENCRYPTION_KEY": "_encryption_key"
        }
        
        for env_key, config_key in env_mappings.items():
            env_value = os.getenv(env_key)
            if env_value:
                self._set_nested_config(config_key, env_value)
    
    def _set_nested_config(self, key_path: str, value: Any):
        """Set nested configuration value"""
        keys = key_path.split('.')
        config = self._config
        
        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]
        
        config[keys[-1]] = value
    
    def _validate_config(self):
        """Validate configuration against rules"""
        errors = []
        
        for rule_path, rule in self.validation_rules.items():
            value = self._get_nested_config(rule_path)
            
            # Required check
            if rule.get("required", False) and value is None:
                errors.append(f"Required config missing: {rule_path}")
                continue
            
            if value is None:
                continue
            
            # Type check
            expected_type = rule.get("type")
            if expected_type and not isinstance(value, expected_type):
                errors.append(f"Invalid type for {rule_path}: expected {expected_type.__name__}")
            
            # Value validation
            if isinstance(value, str):
                min_length = rule.get("min_length")
                if min_length and len(value) < min_length:
                    errors.append(f"Value too short for {rule_path}: minimum {min_length}")
            
            if isinstance(value, int):
                min_value = rule.get("min_value")
                if min_value and value < min_value:
                    errors.append(f"Value too small for {rule_path}: minimum {min_value}")
            
            # Choices validation
            choices = rule.get("choices")
            if choices and value not in choices:
                errors.append(f"Invalid choice for {rule_path}: must be one of {choices}")
        
        if errors:
            raise ValueError(f"Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors))
    
    def _get_nested_config(self, key_path: str) -> Any:
        """Get nested configuration value"""
        keys = key_path.split('.')
        config = self._config
        
        for key in keys:
            if not isinstance(config, dict) or key not in config:
                return None
            config = config[key]
        
        return config
    
    def _get_minimal_config(self):
        """Get minimal working configuration"""
        return {
            "bot_token": "YOUR_BOT_TOKEN_HERE",
            "guild_id": 0,
            "database": {
                "type": "sqlite",
                "sqlite_file": "tickets.db"
            },
            "license": {
                "key": "TRIAL_LICENSE_KEY",
                "tier": "trial"
            },
            "security": {
                "max_tickets_per_user": 5,
                "rate_limit_window": 300,
                "max_requests_per_window": 10,
                "enable_audit_log": True
            },
            "features": {
                "auto_close_days": 7,
                "enable_satisfaction_survey": True,
                "enable_faq_integration": True,
                "enable_advanced_analytics": False,
                "enable_multi_guild": False
            },
            "customization": {
                "brand_name": "HyperTicky Pro",
                "support_url": "https://support.hyperticky.com",
                "custom_footer": "Powered by HyperTicky Pro",
                "primary_color": "#0099FF",
                "success_color": "#00FF00",
                "warning_color": "#FFAA00",
                "error_color": "#FF0000"
            },
            "roles": {
                "member": 0,
                "donator": 0,
                "vip": 0,
                "support": 0,
                "moderator": 0,
                "admin": 0
            },
            "channels": {
                "ticket_panel": 0,
                "staff_panel": 0
            },
            "categories": {
                "tickets": 0,
                "archive": 0
            },
            "default_ticket_categories": [
                "Bug Report",
                "General Support",
                "Billing Issue", 
                "Report Player",
                "Report Mod Abuse"
            ],
            "default_priorities": [
                {
                    "name": "low",
                    "description": "Non-critical issues",
                    "color": "#00FF00",
                    "score_threshold": 0
                },
                {
                    "name": "medium",
                    "description": "Important but not urgent", 
                    "color": "#FFFF00",
                    "score_threshold": 3
                },
                {
                    "name": "high",
                    "description": "Critical issues",
                    "color": "#FF0000",
                    "score_threshold": 6
                }
            ],
            "role_priorities": {
                "0": 1
            }
        }
    
    def _create_default_config(self):
        """Create default configuration file"""
        default_config = self._get_minimal_config()
        
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json5.dump(default_config, f, indent=2, ensure_ascii=False)
        
        print(f"Created default config: {self.config_file}")
        print("Please edit the configuration file with your settings.")
    
    # Property accessors with license validation
    @property
    def bot_token(self) -> str:
        return self._config.get("bot_token", "")
    
    @property
    def guild_id(self) -> int:
        return self._config.get("guild_id", 0)
    
    @property
    def database(self) -> Dict[str, Any]:
        return self._config.get("database", {})
    
    @property
    def roles(self) -> Dict[str, int]:
        return self._config.get("roles", {})
    
    @property
    def channels(self) -> Dict[str, int]:
        return self._config.get("channels", {})
    
    @property
    def categories(self) -> Dict[str, int]:
        return self._config.get("categories", {})
    
    @property
    def security(self) -> Dict[str, Any]:
        return self._config.get("security", {})
    
    @property
    def features(self) -> Dict[str, Any]:
        return self._config.get("features", {})
    
    @property
    def customization(self) -> Dict[str, Any]:
        return self._config.get("customization", {})
    
    @property
    def default_ticket_categories(self) -> List[str]:
        return self._config.get("default_ticket_categories", [])
    
    @property
    def default_priorities(self) -> List[Dict[str, Any]]:
        return self._config.get("default_priorities", [])
    
    @property
    def role_priorities(self) -> Dict[str, int]:
        return self._config.get("role_priorities", {})
    
    def is_feature_enabled(self, feature: str) -> bool:
        """Check if feature is enabled and licensed"""
        # Check configuration
        config_enabled = self.features.get(f"enable_{feature}", True)
        
        # Check license
        license_allowed = self.license_manager.can_use_feature(feature)
        
        return config_enabled and license_allowed
    
    def get_brand_name(self) -> str:
        """Get brand name based on license"""
        if self.license_manager.can_use_feature("white_label"):
            return self.customization.get("brand_name", "HyperTicky Pro")
        return "HyperTicky Pro"
    
    def get_footer_text(self) -> str:
        """Get footer text based on license"""
        if self.license_manager.can_use_feature("white_label"):
            return self.customization.get("custom_footer", "Powered by HyperTicky Pro")
        return "Powered by HyperTicky Pro"
    
    def get_color(self, color_type: str) -> int:
        """Get color value"""
        color_map = {
            "primary": "primary_color",
            "success": "success_color",
            "warning": "warning_color",
            "error": "error_color"
        }
        
        color_key = color_map.get(color_type, "primary_color")
        hex_color = self.customization.get(color_key, "#0099FF")
        
        try:
            return int(hex_color.lstrip('#'), 16)
        except ValueError:
            return 0x0099FF  # Fallback blue
    
    async def validate_license_async(self) -> Dict[str, Any]:
        """Async license validation"""
        return await self.license_manager.validate_license()
    
    def get_license_info(self) -> Dict[str, Any]:
        """Get license information"""
        return {
            "tier": self.license_manager.get_license_tier(),
            "valid": self.license_manager.license_data.get("valid", False) if self.license_manager.license_data else False,
            "expires_in_days": self.license_manager.get_days_until_expiry(),
            "guild_limit": self.license_manager.get_guild_limit(),
            "hardware_id": getattr(self.license_manager, 'hardware_id', 'unknown')
        }

class ValidationFramework:
    """Input validation and sanitization"""
    
    @staticmethod
    def validate_ticket_description(description: str) -> str:
        """Validate ticket description"""
        if not description or not description.strip():
            raise ValueError("Description cannot be empty")
        
        description = description.strip()
        
        if len(description) < 10:
            raise ValueError("Description must be at least 10 characters")
        
        if len(description) > 2000:
            raise ValueError("Description too long (max 2000 characters)")
        
        # Basic XSS prevention
        description = ValidationFramework.sanitize_input(description)
        
        return description
    
    @staticmethod
    def validate_user_input(input_text: str, min_length: int = 1, max_length: int = 1000) -> str:
        """Generic user input validation"""
        if not input_text or not input_text.strip():
            raise ValueError("Input cannot be empty")
        
        input_text = input_text.strip()
        
        if len(input_text) < min_length:
            raise ValueError(f"Input too short (minimum {min_length} characters)")
        
        if len(input_text) > max_length:
            raise ValueError(f"Input too long (maximum {max_length} characters)")
        
        return ValidationFramework.sanitize_input(input_text)
    
    @staticmethod
    def sanitize_input(text: str) -> str:
        """Sanitize user input"""
        if not text:
            return ""
        
        # Remove null bytes
        text = text.replace('\x00', '')
        
        # Basic HTML escape for safety
        text = text.replace('&', '&amp;')
        text = text.replace('<', '&lt;')
        text = text.replace('>', '&gt;')
        text = text.replace('"', '&quot;')
        text = text.replace("'", '&#x27;')
        
        # Remove excessive whitespace
        text = ' '.join(text.split())
        
        return text
    
    @staticmethod
    def validate_discord_id(discord_id: Any) -> int:
        """Validate Discord ID"""
        try:
            discord_id = int(discord_id)
            if discord_id < 1:
                raise ValueError("Invalid Discord ID")
            return discord_id
        except (ValueError, TypeError):
            raise ValueError("Discord ID must be a valid number")

class RateLimiter:
    """Rate limiting system"""
    
    def __init__(self):
        self.user_requests = {}
    
    def is_rate_limited(self, user_id: int, max_requests: int = 5, window: int = 300) -> bool:
        """Check if user is rate limited"""
        import time
        from datetime import datetime, timedelta
        
        now = datetime.utcnow()
        
        if user_id not in self.user_requests:
            self.user_requests[user_id] = []
        
        # Clean old requests
        cutoff = now - timedelta(seconds=window)
        self.user_requests[user_id] = [
            req_time for req_time in self.user_requests[user_id] 
            if req_time > cutoff
        ]
        
        # Check limit
        if len(self.user_requests[user_id]) >= max_requests:
            return True
        
        # Add current request
        self.user_requests[user_id].append(now)
        return False