# Summary of usage.jsonl: run  .venv\Scripts\python usage_report.py
import collections, json, os
from usage import PATH

rows = []
for path in (PATH.replace("usage.jsonl", "usage.1.jsonl"), PATH):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            rows += [json.loads(line) for line in f if line.strip()]
if not rows:
    raise SystemExit("No usage recorded yet.")

events = collections.Counter(r["event"] for r in rows)
clicks = collections.Counter(r.get("button") for r in rows if r["event"] == "click")
popups = collections.Counter(r.get("kind") for r in rows if r["event"] == "popup")
alerts = collections.Counter(r.get("action") for r in rows if r["event"] == "alert_action")
cleans = [r for r in rows if r["event"] == "clean_done"]
opens = [r.get("seconds", 0) for r in rows if r["event"] == "collapse"]
closed = collections.Counter(a for r in cleans for a in r.get("apps", []))
devices = collections.Counter(r.get("text") for r in rows if r["event"] == "popup" and r.get("kind") == "device")

print(f"From {rows[0]['ts']} to {rows[-1]['ts']}  ({len(rows)} events, {events['start']} starts)\n")
print(f"Opened by hover: {events['hover_open']} times, avg {sum(opens) / max(1, len(opens)):.1f} s open")
print("Top buttons:", ", ".join(f"{k} ×{v}" for k, v in clicks.most_common(8)) or "-")
print("Popups:", ", ".join(f"{k} ×{v}" for k, v in popups.most_common()) or "-")
print("Noisiest devices:", ", ".join(f"{k} ×{v}" for k, v in devices.most_common(5)) or "-")
print(f"RAM alerts: {events['alert_shown']} shown →", ", ".join(f"{k} ×{v}" for k, v in alerts.items()) or "-")
print(f"Cleanups: {len(cleans)}, freed {sum(r.get('gb', 0) for r in cleans):.1f} GB total")
print("Most closed apps:", ", ".join(f"{k} ×{v}" for k, v in closed.most_common(8)) or "-")
