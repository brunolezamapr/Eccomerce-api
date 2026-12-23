import os


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./ecommerce.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "qfC$Utg<gqOjv#EA")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    STRIPE_SECRET_KEY: str =  os.getenv("STRIPE_SECRET_KEY","")
    STRIPE_WEBHOOK_SECRET: str = os.getenv("STRIPE_WEBHOOK_SECRET","")
    REDIS_URL: str = os.getenv("REDIS_URL","redis://localhost:6379/0")


settings = Settings()
