"""Supabase access (server only, service_role key).

Step 3 adds the client and a health ping. Data functions are added in step 5.
"""

from functools import lru_cache

from supabase import Client, create_client

from config import settings


@lru_cache(maxsize=1)
def get_client() -> Client:
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def ping() -> bool:
    """True if the database answers a trivial query."""
    if not settings.supabase_configured:
        return False
    try:
        get_client().table("employees").select("id").limit(1).execute()
        return True
    except Exception:
        return False
