from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://suliang@localhost:5432/mesh_edu"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT
    JWT_SECRET_KEY: str = "dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 8

    # App
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    CORS_ORIGINS: list[str] = ["http://localhost:5174"]

    # Dashboard cache TTL
    DASHBOARD_CACHE_TTL: int = 300

    # WeChat miniprogram
    WX_APPID: str = ""
    WX_SECRET: str = ""

    # LLM (OpenAI-compatible，当前接入 DeepSeek)
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_MODEL: str = "deepseek-flash"
    LLM_MAX_TOKENS: int = 8192
    # 识别图片用的模型（需支持视觉，如 qwen-vl / gpt-4o / claude 等 OpenAI 兼容接口）；留空则沿用上面的 LLM_*。
    # 当前默认模型不支持图片，错题本「拍照录入」需要配置这三项；文字录入不受影响
    LLM_VISION_API_KEY: str = ""
    LLM_VISION_BASE_URL: str = ""
    LLM_VISION_MODEL: str = ""


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
