import requests, time, sys

BASE = "http://localhost:8000"
r = requests.post(BASE + "/api/conversation/start", json={"customer_name": "SpeedTest"})
key = r.json()["session_key"]
print(f"Session: {key}")

msgs = [
    "I want wireless earbuds under 3000 rupees",
    "Add the cheapest one to my cart",
]
total = 0
for msg in msgs:
    t0 = time.time()
    resp = requests.post(
        BASE + "/api/conversation/" + key + "/message",
        json={"content": msg}, timeout=60
    )
    elapsed = time.time() - t0
    total += elapsed
    d = resp.json()
    tools = [tc["tool_name"] for tc in d.get("tool_calls", [])]
    provider = d.get("provider", "unknown")
    reply_len = len(d.get("reply", ""))
    sys.stdout.buffer.write(
        f"  {elapsed:.2f}s | model={provider} | tools={tools} | reply_chars={reply_len}\n".encode("utf-8")
    )

sys.stdout.buffer.write(
    f"Total: {total:.2f}s  avg: {total/len(msgs):.2f}s/turn\n".encode("utf-8")
)
