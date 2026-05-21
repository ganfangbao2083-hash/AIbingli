"""应用配置"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 应用
    app_name: str = "AI\u75c5\u5386\u725b\u9a6c"
    app_version: str = "0.1.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000

    # 数据库 — 默认 SQLite（零依赖），生产环境设 PostgreSQL
    database_url: str = "sqlite+aiosqlite:///./aibingli.db"

    # Redis（可选，不配置则自动跳过缓存）
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret: str = "change-me-to-a-random-string-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # DeepSeek API
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # 上传
    upload_dir: str = "uploads"
    max_upload_size: int = 10 * 1024 * 1024

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()

# 生产环境启动时检查 JWT 密钥是否仍为默认值
if not settings.debug and settings.jwt_secret == "change-me-to-a-random-string-at-least-32-chars":
    raise ValueError(
        "JWT_SECRET must be changed in production. "
        "Set the JWT_SECRET environment variable to a random string at least 32 characters long."
    )
