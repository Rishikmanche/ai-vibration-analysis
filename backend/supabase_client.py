import os
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables from backend/.env or root .env
backend_env = Path(__file__).resolve().parent / ".env"
root_env = Path(__file__).resolve().parent.parent / ".env"

if backend_env.exists():
    load_dotenv(backend_env)
if root_env.exists():
    load_dotenv(root_env)
load_dotenv()  # Fallback to current working directory

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase: Client = None
if SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as e:
        print(f"Warning: Failed to connect to Supabase: {e}")
        supabase = None
else:
    print("Warning: SUPABASE_URL or SUPABASE_KEY not found in environment.")


# ── Reports ──────────────────────────────────────────
def get_reports(limit=50, offset=0, structure_type=None, threat_level=None):
    if not supabase:
        return []
    try:
        q = supabase.table("reports").select("*").order("timestamp", desc=True)
        if structure_type and structure_type != "All":
            q = q.eq("structure_id", structure_type)
        if threat_level:
            q = q.eq("threat_level", threat_level)
        q = q.range(offset, offset + limit - 1)
        return q.execute().data
    except Exception as e:
        print(f"Error fetching reports: {e}")
        return []


def insert_report(data: dict):
    if not supabase:
        return None
    try:
        return supabase.table("reports").insert(data).execute().data
    except Exception as e:
        print(f"Error inserting report: {e}")
        return None


# ── Alerts ───────────────────────────────────────────
def get_alerts(limit=100):
    if not supabase:
        return []
    try:
        return (supabase.table("alerts")
                .select("*")
                .order("timestamp", desc=True)
                .limit(limit)
                .execute().data)
    except Exception as e:
        print(f"Error fetching alerts: {e}")
        return []


def insert_alert(data: dict):
    if not supabase:
        return None
    try:
        return supabase.table("alerts").insert(data).execute().data
    except Exception as e:
        print(f"Error inserting alert: {e}")
        return None


# ── Contacts ─────────────────────────────────────────
def get_contacts():
    if not supabase:
        return []
    try:
        return (supabase.table("contacts")
                .select("*")
                .order("name")
                .execute().data)
    except Exception as e:
        print(f"Error fetching contacts: {e}")
        return []


def upsert_contact(data: dict):
    if not supabase:
        return None
    try:
        return supabase.table("contacts").upsert(data).execute().data
    except Exception as e:
        print(f"Error upserting contact: {e}")
        return None


def delete_contact(contact_id: str):
    if not supabase:
        return None
    try:
        return (supabase.table("contacts")
                .delete()
                .eq("id", contact_id)
                .execute().data)
    except Exception as e:
        print(f"Error deleting contact: {e}")
        return None


# ── Settings ─────────────────────────────────────────
def get_settings():
    if not supabase:
        return {}
    try:
        rows = supabase.table("settings").select("*").execute().data
        return {r["key"]: r["value"] for r in rows}
    except Exception as e:
        print(f"Error fetching settings: {e}")
        return {}


def save_setting(key: str, value: str):
    if not supabase:
        return None
    try:
        return (supabase.table("settings")
                .upsert({"key": key, "value": value}, on_conflict="key")
                .execute().data)
    except Exception as e:
        print(f"Error saving setting: {e}")
        return None


# ── Storage ──────────────────────────────────────────
def upload_snapshot(filename: str, file_bytes: bytes):
    """Upload danger snapshot to Supabase storage and return public URL."""
    if not supabase:
        return None
    try:
        bucket = supabase.storage.from_("snapshots")
        bucket.upload(filename, file_bytes, {"content-type": "image/jpeg"})
        return f"{SUPABASE_URL}/storage/v1/object/public/snapshots/{filename}"
    except Exception as e:
        print(f"Storage upload failed: {e}")
        return None
