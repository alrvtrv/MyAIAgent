import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = ROOT / "shop.db"  # or DATA_DIR / "shop.db"
AI_URL = os.getenv("AI_URL")
AI_TOKEN = os.getenv("AI_TOKEN")
MODEL = os.getenv("AI_MODEL", "qwen3.6-27b")
TODAY = "2026-12-15"