from datetime import datetime, timezone

def now_utc():
    return datetime.now(timezone.utc)

def iso_now():
    return now_utc().isoformat()