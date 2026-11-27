# Local usage log: what the user does with Halo, so it can be improved later.
# Stays on this PC (usage.jsonl next to the code). Nothing is sent anywhere. No media titles are recorded.
import json, os, sys, threading, time

# same place as settings.DATA: next to the code from source, %LOCALAPPDATA%\Halo for Halo.exe
HERE = (os.path.join(os.environ["LOCALAPPDATA"], "Halo") if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__)))
os.makedirs(HERE, exist_ok=True)
PATH = os.path.join(HERE, "usage.jsonl")
MAX_BYTES = 5 * 1024 * 1024  # rotate at 5 MB (keeps one old file: usage.1.jsonl)


class Usage:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.lock = threading.Lock()

    def log(self, event, **data):
        if not self.enabled:
            return
        row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **data}
        try:
            with self.lock:
                if os.path.exists(PATH) and os.path.getsize(PATH) > MAX_BYTES:
                    os.replace(PATH, os.path.join(HERE, "usage.1.jsonl"))
                with open(PATH, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except Exception:
            pass  # logging must never break Halo


def rows():
    """All logged events (old file first), each with an extra 't' (epoch seconds)."""
    out = []
    for path in (os.path.join(HERE, "usage.1.jsonl"), PATH):
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    r["t"] = time.mktime(time.strptime(r["ts"], "%Y-%m-%dT%H:%M:%S"))
                    out.append(r)
                except Exception:
                    pass
    return out


def summary(since):
    """What Halo did since `since` (epoch): opens, cleanups, GB freed, popups, RAM alerts."""
    r = [x for x in rows() if x["t"] >= since]
    cleans = [x for x in r if x["event"] == "clean_done"]
    return {
        "events": len(r),
        "opens": sum(x["event"] == "hover_open" for x in r),
        "cleanups": len(cleans),
        "gb": round(sum(x.get("gb", 0) for x in cleans), 2),
        "popups": sum(x["event"] == "popup" for x in r),
        "alerts": sum(x["event"] == "alert_shown" for x in r),
    }
