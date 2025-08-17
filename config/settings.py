from pydantic_settings import BaseSettings
from typing import Optional, List
import os
from functools import lru_cache

class Settings(BaseSettings):
    """Application settings with environment variable support"""
    
    # Application Settings
    app_name: str = "Real-Time Video Call Translator"
    app_version: str = "1.0.0"
    debug: bool = False
    
    # Server Settings
    host: str = "0.0.0.0"
    port: int = 8000
    reload: bool = False
    
    # WebSocket Settings
    websocket_timeout: int = 60
    max_connections_per_room: int = 10
    max_message_size: int = 1024 * 1024  # 1MB
    heartbeat_interval: int = 30
    
    # Audio Processing Settings
    audio_sample_rate: int = 16000
    audio_frame_duration_ms: int = 30
    audio_channels: int = 1
    audio_bit_depth: int = 16
    vad_aggressiveness: int = 2  # Voice Activity Detection level (0-3)
    silence_threshold: float = 0.01
    max_audio_buffer_seconds: int = 10
    
    # Translation Settings
    translation_timeout: int = 30
    max_translation_length: int = 1000
    default_source_language: str = "auto"
    supported_languages: List[str] = [
        "en", "es", "fr", "de", "it", "pt", "ru", "ja", "ko", "zh",
        "hi", "ar", "nl", "sv", "no", "da", "fi", "tr", "el", "pl"
    ]
    
    # Google Translation API (if using premium features)
    google_translate_api_key: Optional[str] = None
    google_cloud_project_id: Optional[str] = None
    
    # Text-to-Speech Settings
    tts_speed: float = 1.0
    tts_voice_timeout: int = 10
    max_tts_length: int = 500
    
    # Security Settings
    cors_origins: List[str] = ["*"]
    cors_methods: List[str] = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    cors_headers: List[str] = ["*"]
    
    # Logging Settings
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    log_file: Optional[str] = None
    
    # File Storage Settings
    upload_directory: str = "uploads"
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    allowed_file_types: List[str] = [".wav", ".mp3", ".m4a", ".flac", ".ogg"]
    
    # Room Management Settings
    room_cleanup_interval: int = 300  # 5 minutes
    inactive_room_timeout: int = 1800  # 30 minutes
    max_room_name_length: int = 50
    min_room_name_length: int = 3
    
    # Performance Settings
    max_concurrent_translations: int = 100
    audio_processing_workers: int = 4
    translation_cache_ttl: int = 3600  # 1 hour
    
    # WebRTC Settings
    webrtc_ice_servers: List[dict] = [
        {"urls": "stun:stun.l.google.com:19302"},
        {"urls": "stun:stun1.l.google.com:19302"}
    ]
    
    # Database Settings (for future extensions)
    database_url: Optional[str] = None
    redis_url: Optional[str] = None
    
    # Monitoring Settings
    enable_metrics: bool = False
    metrics_port: int = 9090
    
    # Development Settings
    mock_translation: bool = False
    disable_audio_processing: bool = False
    test_mode: bool = False

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        
    def get_audio_frame_size(self) -> int:
        """Calculate audio frame size in bytes"""
        return int(
            self.audio_sample_rate * 
            self.audio_frame_duration_ms / 1000 * 
            self.audio_channels * 
            (self.audio_bit_depth // 8)
        )
    
    def is_language_supported(self, language_code: str) -> bool:
        """Check if a language is supported"""
        return language_code in self.supported_languages
    
    def get_cors_config(self) -> dict:
        """Get CORS configuration"""
        return {
            "allow_origins": self.cors_origins,
            "allow_methods": self.cors_methods,
            "allow_headers": self.cors_headers,
            "allow_credentials": True
        }

@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings"""
    return Settings()

# Environment-specific configurations
class DevelopmentSettings(Settings):
    debug: bool = True
    reload: bool = True
    log_level: str = "DEBUG"
    mock_translation: bool = True
    test_mode: bool = True

class ProductionSettings(Settings):
    debug: bool = False
    reload: bool = False
    log_level: str = "WARNING"
    enable_metrics: bool = True
    cors_origins: List[str] = []  # Restrict in production

class TestingSettings(Settings):
    debug: bool = True
    test_mode: bool = True
    disable_audio_processing: bool = True
    mock_translation: bool = True
    database_url: str = "sqlite:///test.db"

# Factory function to get environment-specific settings
def get_environment_settings(env: str = None) -> Settings:
    """Get settings based on environment"""
    if env is None:
        env = os.getenv("APP_ENV", "development").lower()
    
    if env == "production":
        return ProductionSettings()
    elif env == "testing":
        return TestingSettings()
    else:
        return DevelopmentSettings()

# Global settings instance
settings = get_settings()
