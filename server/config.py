from typing import Annotated
from urllib.parse import quote_plus

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "campusswap"

    jwt_secret: str = "change-me-to-a-long-random-string"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    # 智能找物模型（OpenAI 兼容接口）；不配 key 时走 SQL 规则降级
    ai_api_base: str = ""
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 3.0

    # NoDecode 是必需的，不加会让服务起不来：
    # pydantic-settings 2.x 对 list[str] 类型的字段，会先把 env 里的值当 JSON 解析，
    # 解析失败再抛 SettingsError。而 .env 里写的是逗号分隔的
    # `CORS_ORIGINS=http://localhost:5173`，不是合法 JSON（缺引号和方括号），
    # 于是 import config 这一步就炸，uvicorn 根本没机会启动。
    # NoDecode 关掉这层自动解码，把原始字符串交给下面的 validator 切分。
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value):
        # 两种写法都支持：逗号分隔（.env 里用）、JSON 数组（程序里用）
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                import json

                return json.loads(text)
            return [item.strip() for item in text.split(",") if item.strip()]
        return value

    @property
    def db_url(self) -> str:
        # 密码/账号含 @、:、/ 等特殊字符时必须 URL 编码，否则连接串会解析错
        user = quote_plus(self.db_user)
        pwd = quote_plus(self.db_password)
        return (
            f"mysql+pymysql://{user}:{pwd}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


settings = Settings()
