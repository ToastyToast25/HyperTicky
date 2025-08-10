import asyncio
import base64
import hashlib
import hmac
import json
import os
import platform
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, Optional
import aiohttp
import psutil
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.exceptions import InvalidSignature
import functools
import inspect

# 🚀 DEVELOPMENT MODE CONFIGURATION
DEVELOPMENT_MODE = True  # Set to False for production
DEV_LICENSE_TIER = "enterprise"  # Change this to test different tiers: trial, basic, professional, enterprise
DEV_SIMULATE_EXPIRY = False  # Set to True to test license expiry
DEV_DAYS_UNTIL_EXPIRY = 30  # Days until expiry in dev mode

class HardwareFingerprint:
    """Generate unique hardware fingerprint for license binding"""
    
    @staticmethod
    def get_cpu_id():
        """Get CPU identifier"""
        if DEVELOPMENT_MODE:
            return "DEV_CPU_ID_12345"
            
        try:
            if platform.system() == "Windows":
                import wmi
                c = wmi.WMI()
                for processor in c.Win32_Processor():
                    return processor.ProcessorId
            else:
                # Linux/Mac fallback
                with open('/proc/cpuinfo', 'r') as f:
                    for line in f:
                        if 'Serial' in line:
                            return line.split(':')[1].strip()
        except:
            pass
        return platform.processor()
    
    @staticmethod
    def get_mac_address():
        """Get primary MAC address"""
        if DEVELOPMENT_MODE:
            return "00:11:22:33:44:55"
            
        try:
            mac = uuid.getnode()
            return ':'.join(['{:02x}'.format((mac >> elements) & 0xff) 
                           for elements in range(0, 2*6, 2)][::-1])
        except:
            return "unknown"
    
    @staticmethod
    def get_disk_serial():
        """Get primary disk serial"""
        if DEVELOPMENT_MODE:
            return "DEV_DISK_SERIAL_67890"
            
        try:
            if platform.system() == "Windows":
                import wmi
                c = wmi.WMI()
                for disk in c.Win32_DiskDrive():
                    if disk.SerialNumber:
                        return disk.SerialNumber.strip()
            else:
                # Linux fallback
                try:
                    result = os.popen("lsblk -d -o serial").read()
                    lines = result.strip().split('\n')
                    if len(lines) > 1:
                        return lines[1].strip()
                except:
                    pass
        except:
            pass
        return "unknown"
    
    @staticmethod
    def get_motherboard_serial():
        """Get motherboard serial"""
        if DEVELOPMENT_MODE:
            return "DEV_MOBO_SERIAL_ABCDE"
            
        try:
            if platform.system() == "Windows":
                import wmi
                c = wmi.WMI()
                for board in c.Win32_BaseBoard():
                    return board.SerialNumber
            else:
                try:
                    with open('/sys/class/dmi/id/board_serial', 'r') as f:
                        return f.read().strip()
                except:
                    pass
        except:
            pass
        return "unknown"
    
    @classmethod
    def generate_fingerprint(cls):
        """Generate combined hardware fingerprint"""
        if DEVELOPMENT_MODE:
            return "DEV_HARDWARE_FINGERPRINT_123456"
            
        components = [
            cls.get_cpu_id(),
            cls.get_mac_address(),
            cls.get_disk_serial(),
            cls.get_motherboard_serial(),
            platform.system(),
            platform.machine()
        ]
        
        # Combine all components
        combined = '|'.join(str(comp) for comp in components)
        
        # Create SHA256 hash
        fingerprint = hashlib.sha256(combined.encode()).hexdigest()
        
        return fingerprint[:32]  # Use first 32 characters

class LicenseEncryption:
    """Handle license encryption and signature verification"""
    
    # This would be the actual public key in production (obfuscated)
    PUBLIC_KEY_PEM = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA2Y7QvK7Y9mJ4eD8nC1vR
8jN5zL3fE6gH9iB2kM8oP7qT4uV1wX2yA3sD5fG6hI7jK8lM9nO0pQ1rS2tU3vW4
xY5zZ0aB1cD2eF3gH4iJ5kL6mN7oP8qR9sT0uV1wX2yA3sD4fE5gF6hG7iH8jI9k
J0kL1mM2nN3oO4pP5qQ6rR7sS8tT9uU0vV1wW2xX3yY4zA0aA1bB2cC3dD4eE5f
F6gG7hH8iI9jJ0kK1lL2mM3nN4oO5pP6qQ7rR8sS9tT0uU1vV2wW3xX4yY5zA6a
-----END PUBLIC KEY-----"""
    
    @classmethod
    def verify_license_signature(cls, license_data: str, signature: str) -> bool:
        """Verify license signature using RSA public key"""
        if DEVELOPMENT_MODE:
            print("🚀 DEV MODE: Skipping signature verification")
            return True
            
        try:
            # Load public key
            public_key = serialization.load_pem_public_key(
                cls.PUBLIC_KEY_PEM.encode()
            )
            
            # Decode signature
            signature_bytes = base64.b64decode(signature)
            
            # Verify signature
            public_key.verify(
                signature_bytes,
                license_data.encode(),
                padding.PSS(
                    mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.MAX_LENGTH
                ),
                hashes.SHA256()
            )
            return True
            
        except InvalidSignature:
            return False
        except Exception as e:
            print(f"Signature verification error: {e}")
            return False

class AntiDebugProtection:
    """Anti-debugging and tamper detection"""
    
    @staticmethod
    def detect_debugger():
        """Detect if debugger is attached"""
        if DEVELOPMENT_MODE:
            return False  # Always allow debugging in dev mode
            
        try:
            # Check for common debugger processes
            debugger_processes = [
                'ida.exe', 'ida64.exe', 'idag.exe', 'idag64.exe',
                'idaw.exe', 'idaw64.exe', 'idaq.exe', 'idaq64.exe',
                'ollydbg.exe', 'x32dbg.exe', 'x64dbg.exe',
                'windbg.exe', 'gdb', 'lldb', 'radare2'
            ]
            
            for proc in psutil.process_iter(['name']):
                if proc.info['name'].lower() in debugger_processes:
                    return True
            
            # Check for debugging flags
            if hasattr(sys, 'gettrace') and sys.gettrace() is not None:
                return True
                
        except:
            pass
        
        return False
    
    @staticmethod
    def check_vm_environment():
        """Check if running in virtual machine"""
        if DEVELOPMENT_MODE:
            return False  # Always allow VMs in dev mode
            
        vm_indicators = [
            'VMware', 'VirtualBox', 'QEMU', 'Xen', 'Hyper-V',
            'Parallels', 'Virtual PC', 'VMWare'
        ]
        
        try:
            # Check system info
            system_info = platform.platform().lower()
            for indicator in vm_indicators:
                if indicator.lower() in system_info:
                    return True
            
            # Check manufacturer
            if platform.system() == "Windows":
                import wmi
                c = wmi.WMI()
                for computer in c.Win32_ComputerSystem():
                    manufacturer = computer.Manufacturer.lower()
                    model = computer.Model.lower()
                    for indicator in vm_indicators:
                        if indicator.lower() in manufacturer or indicator.lower() in model:
                            return True
        except:
            pass
        
        return False
    
    @staticmethod
    def integrity_check():
        """Basic integrity check of critical files"""
        if DEVELOPMENT_MODE:
            return True  # Always pass integrity check in dev mode
            
        try:
            # Check if main script has been modified
            main_file = Path(__file__).parent / "main.py"
            if main_file.exists():
                # Simple file size check (in production, use proper hash)
                stat = main_file.stat()
                if stat.st_size < 1000:  # Suspiciously small
                    return False
            
            return True
        except:
            return False

class LicenseManager:
    """Advanced license management with protection"""
    
    def __init__(self):
        self.hardware_id = HardwareFingerprint.generate_fingerprint()
        self.license_key = os.getenv('HYPERTICKY_LICENSE_KEY', 'DEV_LICENSE_KEY_12345')
        self.license_data = None
        self.last_validation = None
        self.validation_interval = 3600  # 1 hour
        self.licensing_server = "https://licensing.hyperticky.com/api/v1"
        self.offline_grace_period = 7 * 24 * 3600  # 7 days
        
        # Development mode setup
        if DEVELOPMENT_MODE:
            print("🚀 DEVELOPMENT MODE ENABLED")
            print(f"📜 DEV License Tier: {DEV_LICENSE_TIER.upper()}")
            print(f"🔧 Hardware ID: {self.hardware_id}")
            print(f"🔑 License Key: {self.license_key}")
            if DEV_SIMULATE_EXPIRY:
                print(f"⏰ Simulated Expiry: {DEV_DAYS_UNTIL_EXPIRY} days")
            else:
                print("♾️ Perpetual License (No Expiry)")
            
            # Set up development license data
            self._setup_development_license()
        
        # Protection checks (disabled in dev mode)
        self._run_protection_checks()
    
    def _setup_development_license(self):
        """Setup development license data"""
        if not DEVELOPMENT_MODE:
            return
            
        # Create mock license data for development
        expires_at = None
        if DEV_SIMULATE_EXPIRY:
            expires_at = (datetime.utcnow() + timedelta(days=DEV_DAYS_UNTIL_EXPIRY)).isoformat() + "Z"
        
        self.license_data = {
            'valid': True,
            'tier': DEV_LICENSE_TIER,
            'features': self._get_dev_features_for_tier(DEV_LICENSE_TIER),
            'expires_at': expires_at,
            'hardware_id': self.hardware_id,
            'license_key': self.license_key,
            'offline_mode': False,
            'dev_mode': True
        }
        self.last_validation = time.time()
        
        print(f"✅ Development license configured: {len(self.license_data['features'])} features available")
    
    def _get_dev_features_for_tier(self, tier: str) -> list:
        """Get features available for development tier"""
        feature_matrix = {
            'trial': [
                'tickets', 'basic_stats', 'categories', 'priorities'
            ],
            'basic': [
                'tickets', 'reports', 'basic_stats', 'categories', 'priorities',
                'canned_responses', 'auto_close'
            ],
            'professional': [
                'tickets', 'reports', 'applications', 'suggestions',
                'basic_stats', 'advanced_stats', 'categories', 'priorities',
                'canned_responses', 'auto_close', 'multi_guild', 'faq_system',
                'satisfaction_survey', 'custom_branding', 'ticket_templates',
                'auto_updates', 'advanced_search', 'auto_responses'
            ],
            'enterprise': [
                'tickets', 'reports', 'applications', 'suggestions',
                'basic_stats', 'advanced_stats', 'categories', 'priorities',
                'canned_responses', 'auto_close', 'multi_guild', 'faq_system',
                'satisfaction_survey', 'custom_branding', 'white_label',
                'api_access', 'advanced_analytics', 'sla_monitoring',
                'priority_support', 'custom_integrations', 'ticket_templates',
                'auto_updates', 'advanced_search', 'auto_responses',
                'enterprise_analytics', 'bulk_operations', 'auto_assignment',
                'auto_escalation'
            ]
        }
        return feature_matrix.get(tier, [])
    
    def _run_protection_checks(self):
        """Run anti-piracy protection checks"""
        if DEVELOPMENT_MODE:
            print("🚀 DEV MODE: Skipping protection checks")
            return
            
        # Check for debugger
        if AntiDebugProtection.detect_debugger():
            print("Development environment detected.")
            # In production, this would terminate
            # sys.exit(1)
        
        # Check for VM (allow in development)
        if AntiDebugProtection.check_vm_environment():
            print("Virtual environment detected.")
        
        # Integrity check
        if not AntiDebugProtection.integrity_check():
            print("Integrity check failed.")
            # sys.exit(1)
    
    async def validate_license(self) -> Dict[str, Any]:
        """Validate license with comprehensive checks"""
        if DEVELOPMENT_MODE:
            print("🚀 DEV MODE: Using development license")
            return self.license_data
            
        # Check if recent validation exists
        if (self.last_validation and 
            time.time() - self.last_validation < self.validation_interval):
            if self.license_data and self.license_data.get('valid'):
                return self.license_data
        
        # Try online validation first
        online_result = await self._validate_online()
        if online_result.get('valid'):
            self.license_data = online_result
            self.last_validation = time.time()
            await self._cache_license_data()
            return online_result
        
        # Fallback to offline validation
        offline_result = await self._validate_offline()
        if offline_result.get('valid'):
            self.license_data = offline_result
            return offline_result
        
        # License validation failed
        return {
            'valid': False,
            'error': 'License validation failed',
            'tier': 'invalid'
        }
    
    async def _validate_online(self) -> Dict[str, Any]:
        """Online license validation"""
        if DEVELOPMENT_MODE:
            print("🚀 DEV MODE: Skipping online validation")
            return self.license_data
            
        if not self.license_key:
            return {'valid': False, 'error': 'No license key provided'}
        
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    'license_key': self.license_key,
                    'hardware_id': self.hardware_id,
                    'version': '2.0.0',
                    'timestamp': datetime.utcnow().isoformat(),
                    'checksum': self._generate_request_checksum()
                }
                
                async with session.post(
                    f"{self.licensing_server}/validate",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                    headers={'User-Agent': 'HyperTicky-Bot/2.0'}
                ) as response:
                    
                    if response.status == 200:
                        data = await response.json()
                        
                        # Verify response signature
                        if self._verify_response_signature(data):
                            return data
                        else:
                            return {'valid': False, 'error': 'Invalid response signature'}
                    
                    elif response.status == 401:
                        return {'valid': False, 'error': 'Invalid license key'}
                    elif response.status == 403:
                        return {'valid': False, 'error': 'License expired or suspended'}
                    elif response.status == 429:
                        return {'valid': False, 'error': 'Rate limited'}
                    else:
                        return {'valid': False, 'error': f'Server error: {response.status}'}
                        
        except asyncio.TimeoutError:
            return {'valid': False, 'error': 'License server timeout'}
        except Exception as e:
            return {'valid': False, 'error': f'Validation failed: {str(e)}'}
    
    async def _validate_offline(self) -> Dict[str, Any]:
        """Offline license validation using cached data"""
        if DEVELOPMENT_MODE:
            return self.license_data
            
        cached_data = await self._load_cached_license_data()
        if not cached_data:
            return {'valid': False, 'error': 'No offline license data'}
        
        # Check if cache is too old
        cache_time = cached_data.get('cached_at', 0)
        if time.time() - cache_time > self.offline_grace_period:
            return {'valid': False, 'error': 'Offline grace period expired'}
        
        # Verify hardware binding
        if cached_data.get('hardware_id') != self.hardware_id:
            return {'valid': False, 'error': 'Hardware mismatch'}
        
        # Check expiration
        expires_at = cached_data.get('expires_at')
        if expires_at:
            expiry_date = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
            if datetime.utcnow() > expiry_date:
                return {'valid': False, 'error': 'License expired'}
        
        return {
            'valid': True,
            'tier': cached_data.get('tier', 'basic'),
            'features': cached_data.get('features', []),
            'expires_at': cached_data.get('expires_at'),
            'offline_mode': True
        }
    
    def _generate_request_checksum(self) -> str:
        """Generate request checksum for integrity"""
        data = f"{self.license_key}:{self.hardware_id}:{time.time()}"
        return hashlib.sha256(data.encode()).hexdigest()
    
    def _verify_response_signature(self, response_data: Dict[str, Any]) -> bool:
        """Verify response signature from server"""
        if DEVELOPMENT_MODE:
            return True
            
        try:
            signature = response_data.pop('signature', '')
            if not signature:
                return False
            
            # Create data string for verification
            data_str = json.dumps(response_data, sort_keys=True)
            
            return LicenseEncryption.verify_license_signature(data_str, signature)
        except:
            return False
    
    async def _cache_license_data(self):
        """Cache license data for offline validation"""
        if DEVELOPMENT_MODE:
            print("🚀 DEV MODE: Skipping license caching")
            return
            
        if not self.license_data:
            return
        
        cache_data = {
            **self.license_data,
            'hardware_id': self.hardware_id,
            'cached_at': time.time()
        }
        
        try:
            cache_file = Path.home() / ".hyperticky" / "license.cache"
            cache_file.parent.mkdir(exist_ok=True)
            
            # Encrypt cache data
            encrypted_data = self._encrypt_cache_data(cache_data)
            
            with open(cache_file, 'wb') as f:
                f.write(encrypted_data)
                
        except Exception as e:
            print(f"Failed to cache license data: {e}")
    
    async def _load_cached_license_data(self) -> Optional[Dict[str, Any]]:
        """Load cached license data"""
        if DEVELOPMENT_MODE:
            return self.license_data
            
        try:
            cache_file = Path.home() / ".hyperticky" / "license.cache"
            if not cache_file.exists():
                return None
            
            with open(cache_file, 'rb') as f:
                encrypted_data = f.read()
            
            return self._decrypt_cache_data(encrypted_data)
            
        except Exception as e:
            print(f"Failed to load cached license data: {e}")
            return None
    
    def _encrypt_cache_data(self, data: Dict[str, Any]) -> bytes:
        """Encrypt cache data"""
        try:
            from cryptography.fernet import Fernet
            
            # Use hardware ID as encryption key
            key = base64.urlsafe_b64encode(
                hashlib.sha256(self.hardware_id.encode()).digest()
            )
            fernet = Fernet(key)
            
            json_data = json.dumps(data).encode()
            return fernet.encrypt(json_data)
            
        except Exception:
            # Fallback to base64 encoding
            return base64.b64encode(json.dumps(data).encode())
    
    def _decrypt_cache_data(self, encrypted_data: bytes) -> Dict[str, Any]:
        """Decrypt cache data"""
        try:
            from cryptography.fernet import Fernet
            
            key = base64.urlsafe_b64encode(
                hashlib.sha256(self.hardware_id.encode()).digest()
            )
            fernet = Fernet(key)
            
            decrypted_data = fernet.decrypt(encrypted_data)
            return json.loads(decrypted_data.decode())
            
        except Exception:
            # Fallback to base64 decoding
            try:
                decoded_data = base64.b64decode(encrypted_data)
                return json.loads(decoded_data.decode())
            except:
                return {}
    
    def get_license_tier(self) -> str:
        """Get current license tier"""
        if DEVELOPMENT_MODE:
            return DEV_LICENSE_TIER
            
        if not self.license_data or not self.license_data.get('valid'):
            return 'trial'
        return self.license_data.get('tier', 'basic')
    
    def can_use_feature(self, feature: str) -> bool:
        """Check if license allows specific feature"""
        if DEVELOPMENT_MODE:
            # In dev mode, allow all features for the configured tier
            tier = DEV_LICENSE_TIER
            allowed_features = self._get_dev_features_for_tier(tier)
            result = feature in allowed_features
            if not result:
                print(f"🚀 DEV MODE: Feature '{feature}' not available in {tier} tier")
            return result
            
        if not self.license_data or not self.license_data.get('valid'):
            # Allow basic features in trial mode
            trial_features = ['tickets', 'basic_stats', 'categories']
            return feature in trial_features
        
        tier = self.get_license_tier()
        features = self.license_data.get('features', [])
        
        # Feature matrix based on tier
        feature_matrix = {
            'trial': [
                'tickets', 'basic_stats', 'categories', 'priorities'
            ],
            'basic': [
                'tickets', 'reports', 'basic_stats', 'categories', 'priorities',
                'canned_responses', 'auto_close'
            ],
            'professional': [
                'tickets', 'reports', 'applications', 'suggestions',
                'basic_stats', 'advanced_stats', 'categories', 'priorities',
                'canned_responses', 'auto_close', 'multi_guild', 'faq_system',
                'satisfaction_survey', 'custom_branding', 'ticket_templates',
                'auto_updates', 'advanced_search', 'auto_responses'
            ],
            'enterprise': [
                'tickets', 'reports', 'applications', 'suggestions',
                'basic_stats', 'advanced_stats', 'categories', 'priorities',
                'canned_responses', 'auto_close', 'multi_guild', 'faq_system',
                'satisfaction_survey', 'custom_branding', 'white_label',
                'api_access', 'advanced_analytics', 'sla_monitoring',
                'priority_support', 'custom_integrations', 'ticket_templates',
                'auto_updates', 'advanced_search', 'auto_responses',
                'enterprise_analytics', 'bulk_operations', 'auto_assignment',
                'auto_escalation'
            ]
        }
        
        allowed_features = feature_matrix.get(tier, [])
        return feature in allowed_features
    
    def get_guild_limit(self) -> int:
        """Get maximum guilds allowed"""
        tier = self.get_license_tier()
        limits = {
            'trial': 1,
            'basic': 1,
            'professional': 5,
            'enterprise': 999999
        }
        return limits.get(tier, 1)
    
    def is_license_expired(self) -> bool:
        """Check if license is expired"""
        if DEVELOPMENT_MODE and not DEV_SIMULATE_EXPIRY:
            return False  # Never expired in dev mode unless simulating
            
        if not self.license_data:
            return True
        
        expires_at = self.license_data.get('expires_at')
        if not expires_at:
            return False  # Perpetual license
        
        try:
            expiry_date = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
            return datetime.utcnow() > expiry_date
        except:
            return True
    
    def get_days_until_expiry(self) -> int:
        """Get days until license expires"""
        if DEVELOPMENT_MODE and not DEV_SIMULATE_EXPIRY:
            return 999999  # Perpetual in dev mode
            
        if DEVELOPMENT_MODE and DEV_SIMULATE_EXPIRY:
            return DEV_DAYS_UNTIL_EXPIRY
            
        if not self.license_data:
            return 0
        
        expires_at = self.license_data.get('expires_at')
        if not expires_at:
            return 999999  # Perpetual
        
        try:
            expiry_date = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
            delta = expiry_date - datetime.utcnow()
            return max(0, delta.days)
        except:
            return 0
    
    def get_license_info(self) -> Dict[str, Any]:
        """Get comprehensive license information"""
        info = {
            'tier': self.get_license_tier(),
            'valid': self.license_data.get('valid', False) if self.license_data else False,
            'expired': self.is_license_expired(),
            'expires_in_days': self.get_days_until_expiry(),
            'guild_limit': self.get_guild_limit(),
            'hardware_id': self.hardware_id,
            'offline_mode': self.license_data.get('offline_mode', False) if self.license_data else False,
            'last_validation': datetime.fromtimestamp(self.last_validation) if self.last_validation else None
        }
        
        if DEVELOPMENT_MODE:
            info['development_mode'] = True
            info['dev_tier'] = DEV_LICENSE_TIER
            info['simulate_expiry'] = DEV_SIMULATE_EXPIRY
        
        return info
    
    async def report_usage(self, action: str, metadata: Dict[str, Any] = None):
        """Report usage statistics to licensing server"""
        if DEVELOPMENT_MODE:
            print(f"🚀 DEV MODE: Usage reported - {action}: {metadata}")
            return
            
        if not self.license_data or not self.license_data.get('valid'):
            return
        
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    'license_key': self.license_key,
                    'hardware_id': self.hardware_id,
                    'action': action,
                    'metadata': metadata or {},
                    'timestamp': datetime.utcnow().isoformat()
                }
                
                await session.post(
                    f"{self.licensing_server}/usage",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=5)
                )
        except:
            # Usage reporting is non-critical
            pass

class LicenseValidator:
    """Decorator and utility functions for license validation"""
    
    @staticmethod
    def require_feature(feature: str):
        """Decorator to require specific feature license - Fixed version"""
        def decorator(func):
            # Use functools.wraps to preserve function metadata
            @functools.wraps(func)
            async def wrapper(*args, **kwargs):
                # Get bot instance
                bot = None
                for arg in args:
                    if hasattr(arg, 'bot'):
                        bot = arg.bot
                        break
                    elif hasattr(arg, 'client'):
                        bot = arg.client
                        break
                
                if not bot or not hasattr(bot.config, 'license_manager'):
                    raise RuntimeError("License manager not available")
                
                if not bot.config.license_manager.can_use_feature(feature):
                    tier = bot.config.license_manager.get_license_tier()
                    if DEVELOPMENT_MODE:
                        print(f"🚀 DEV MODE: Feature '{feature}' blocked for {tier} tier")
                    raise PermissionError(f"Feature '{feature}' requires higher license tier (current: {tier})")
                
                return await func(*args, **kwargs)
            
            # Preserve the original function's signature for discord.py
            wrapper.__signature__ = inspect.signature(func)
            return wrapper
        return decorator
    
    @staticmethod
    def require_license_tier(min_tier: str):
        """Decorator to require minimum license tier - Fixed version"""
        tier_levels = {'trial': 0, 'basic': 1, 'professional': 2, 'enterprise': 3}
        
        def decorator(func):
            @functools.wraps(func)
            async def wrapper(*args, **kwargs):
                bot = None
                for arg in args:
                    if hasattr(arg, 'bot'):
                        bot = arg.bot
                        break
                
                if not bot or not hasattr(bot.config, 'license_manager'):
                    raise RuntimeError("License manager not available")
                
                current_tier = bot.config.license_manager.get_license_tier()
                current_level = tier_levels.get(current_tier, 0)
                min_level = tier_levels.get(min_tier, 99)
                
                if current_level < min_level:
                    if DEVELOPMENT_MODE:
                        print(f"🚀 DEV MODE: Tier '{current_tier}' insufficient for minimum '{min_tier}'")
                    raise PermissionError(f"Requires {min_tier} license or higher (current: {current_tier})")
                
                return await func(*args, **kwargs)
            
            # Preserve the original function's signature for discord.py
            wrapper.__signature__ = inspect.signature(func)
            return wrapper
        return decorator

# Trial mode limitations
class TrialLimitations:
    """Enforce trial mode limitations"""
    
    def __init__(self, license_manager: LicenseManager):
        self.license_manager = license_manager
        self.trial_limits = {
            'max_tickets_per_day': 10,
            'max_total_tickets': 50,
            'max_guilds': 1,
            'trial_duration_days': 14
        }
        
        # Development mode adjustments
        if DEVELOPMENT_MODE and DEV_LICENSE_TIER == 'trial':
            print(f"🚀 DEV MODE: Trial limits - {self.trial_limits}")
    
    async def check_ticket_limit(self, bot) -> bool:
        """Check if trial ticket limit exceeded"""
        if DEVELOPMENT_MODE and DEV_LICENSE_TIER != 'trial':
            return True  # No limits for non-trial tiers in dev mode
            
        if self.license_manager.get_license_tier() != 'trial':
            return True
        
        # Check daily limit
        today = datetime.now().date().isoformat()
        daily_count = await bot.db.fetchone(
            "SELECT COUNT(*) as count FROM tickets WHERE DATE(created_at) = ?",
            (today,)
        )
        
        if daily_count and daily_count['count'] >= self.trial_limits['max_tickets_per_day']:
            if DEVELOPMENT_MODE:
                print(f"🚀 DEV MODE: Daily ticket limit reached ({daily_count['count']}/{self.trial_limits['max_tickets_per_day']})")
            return False
        
        # Check total limit
        total_count = await bot.db.fetchone("SELECT COUNT(*) as count FROM tickets")
        if total_count and total_count['count'] >= self.trial_limits['max_total_tickets']:
            if DEVELOPMENT_MODE:
                print(f"🚀 DEV MODE: Total ticket limit reached ({total_count['count']}/{self.trial_limits['max_total_tickets']})")
            return False
        
        return True
    
    def get_trial_status(self) -> Dict[str, Any]:
        """Get trial status information"""
        if self.license_manager.get_license_tier() != 'trial':
            return {'is_trial': False}
        
        status = {
            'is_trial': True,
            'limits': self.trial_limits,
            'days_remaining': max(0, self.trial_limits['trial_duration_days'] - 
                                self.license_manager.get_days_until_expiry())
        }
        
        if DEVELOPMENT_MODE:
            status['development_mode'] = True
            if DEV_SIMULATE_EXPIRY:
                status['days_remaining'] = DEV_DAYS_UNTIL_EXPIRY
            else:
                status['days_remaining'] = 999999  # Perpetual in dev mode
        
        return status

# 🚀 DEVELOPMENT MODE UTILITIES
class DevModeController:
    """Utilities for managing development mode"""
    
    @staticmethod
    def print_startup_banner():
        """Print development mode startup banner"""
        if not DEVELOPMENT_MODE:
            return
            
        print("\n" + "="*60)
        print("🚀 HYPERTICKY PRO - DEVELOPMENT MODE")
        print("="*60)
        print(f"📜 License Tier: {DEV_LICENSE_TIER.upper()}")
        print(f"🔑 License Key: DEV_LICENSE_KEY_12345")
        print(f"🔧 Hardware ID: DEV_HARDWARE_FINGERPRINT_123456")
        
        if DEV_SIMULATE_EXPIRY:
            print(f"⏰ Expires In: {DEV_DAYS_UNTIL_EXPIRY} days (simulated)")
        else:
            print("♾️ License: Perpetual (no expiry)")
        
        # Show available features
        license_manager = LicenseManager()
        features = license_manager._get_dev_features_for_tier(DEV_LICENSE_TIER)
        print(f"✨ Features: {len(features)} available")
        
        print("\n🔧 Development Controls:")
        print("• Edit DEVELOPMENT_MODE = False to enable production mode")
        print("• Edit DEV_LICENSE_TIER to test different tiers")
        print("• Edit DEV_SIMULATE_EXPIRY to test license expiry")
        print("• Edit DEV_DAYS_UNTIL_EXPIRY to change expiry date")
        
        print("\n🎯 Available License Tiers:")
        print("• trial - Basic features, limited usage")
        print("• basic - Standard features")
        print("• professional - Advanced features, auto-updates")
        print("• enterprise - All features, analytics, bulk operations")
        
        print("="*60)
        print(f"🚀 Starting HyperTicky Pro in DEVELOPMENT MODE...")
        print("="*60 + "\n")
    
    @staticmethod
    def switch_tier(new_tier: str):
        """Switch development license tier (for runtime testing)"""
        global DEV_LICENSE_TIER
        if new_tier in ['trial', 'basic', 'professional', 'enterprise']:
            DEV_LICENSE_TIER = new_tier
            print(f"🚀 DEV MODE: Switched to {new_tier.upper()} tier")
            return True
        return False
    
    @staticmethod
    def simulate_expiry(days: int):
        """Simulate license expiry (for runtime testing)"""
        global DEV_SIMULATE_EXPIRY, DEV_DAYS_UNTIL_EXPIRY
        DEV_SIMULATE_EXPIRY = True
        DEV_DAYS_UNTIL_EXPIRY = days
        print(f"🚀 DEV MODE: Simulating expiry in {days} days")
    
    @staticmethod
    def remove_expiry():
        """Remove expiry simulation (for runtime testing)"""
        global DEV_SIMULATE_EXPIRY
        DEV_SIMULATE_EXPIRY = False
        print("🚀 DEV MODE: Removed expiry simulation - perpetual license")

# Print startup banner when module is imported
if DEVELOPMENT_MODE:
    DevModeController.print_startup_banner()