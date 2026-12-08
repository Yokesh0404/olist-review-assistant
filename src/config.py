import os
from dotenv import load_dotenv

load_dotenv(override=True)  # reads the .env file into environment variables

class Settings:
    EMBED_MODEL = "intfloat/multilingual-e5-small"
    DATABASE_URL = os.getenv("DATABASE_URL")
    PG_PASSWORD = os.getenv("PG_PASSWORD")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    GUARD_MODEL = os.getenv("GUARD_MODEL", "openai/gpt-oss-20b")
    LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY")
    LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY")
    LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

settings = Settings()
