import os
from pathlib import Path
from dotenv import load_dotenv
import sqlite3

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "shop.db" 
AI_URL = os.getenv("AI_URL")
AI_TOKEN = os.getenv("AI_TOKEN")
MODEL = os.getenv("AI_MODEL", "qwen3.6-27b")
TODAY = "2026-12-15"

def reset_db():
    # Функиця для пересоздания базы, чтобы сликшом сильно проверками не сломать ее =)))
    con = sqlite3.connect(DB_PATH)
    tables = con.execute(
        "select name from sqlite_master where type='table'"
    ).fetchall()
    for (name,) in tables:
        con.execute(f"drop table if exists {name}")
    con.commit()
    con.executescript((DATA_DIR / "shop.sql").read_text(encoding="utf-8"))
    con.commit()
    con.close()
    return DB_PATH