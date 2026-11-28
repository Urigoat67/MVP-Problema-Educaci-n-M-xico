from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Aula de Retos API"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    database_url: str = "sqlite:///./aula.db"

    secret_key: str = "cambia-esta-clave-en-produccion"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    seed_admin_username: str = "admin"
    seed_admin_password: str = "AdminAula2026"

    # Reels. False = anonymous access allowed (legacy demo page without login).
    reels_require_auth: bool = True
    media_dir: str = "./media"
    reel_fps: int = 24
    reel_width: int = 720
    reel_height: int = 1280
    reel_min_duration: float = 15.0
    reel_max_duration: float = 30.0
    reel_render_timeout: int = 300
    edge_tts_voice: str = "es-MX-DaliaNeural"
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-chat"

    # Analytics: period assigned to results that do not name one.
    current_period: str = "Corte 2"

    # File storage. The DB only keeps pointers (media_assets); bytes live here.
    storage_backend: str = "local"  # "local" | "s3"
    media_max_image_mb: int = 8
    media_max_video_mb: int = 25
    media_max_doc_mb: int = 10
    media_url_expire_seconds: int = 900
    s3_endpoint_url: str | None = None
    s3_region: str = "auto"
    s3_bucket: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    # Only used for assets with visibility="public" (public bucket / CDN).
    s3_public_base_url: str | None = None
    s3_presigned_expire_seconds: int = 900


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
