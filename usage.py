# Local usage log: what the user does with Halo, so it can be improved later.
# Stays on this PC (usage.jsonl next to the code). Nothing is sent anywhere. No media titles are recorded.
import json, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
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
