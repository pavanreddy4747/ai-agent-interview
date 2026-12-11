"""Chat CLI. Local LLM via Ollama tool-calling; --offline uses a keyword router (no model needed)."""
import json, re, sys, time, urllib.request
from tools import TOOLS, run_tool, LOCAL

MODEL = "qwen2.5:7b"
SYSTEM = ("You answer questions about THIS computer's hardware. Use only data returned by tools. "
          "If a tool status is not 'ok', say what could not be determined and why, and never guess. "
          "Quote numbers exactly as tool data gives them. Keep answers short and plain.")
SCHEMA = [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": {}}}}
          for n, (_, _, _, d) in TOOLS.items()]
SCHEMA.append({"type": "function", "function": {"name": "get_ram_upgrade",
    "description": "Can RAM be added, and how much (computed from slots and board maximum)", "parameters": {"type": "object", "properties": {}}}})
CACHE, TTL = {}, 30  # per-session tool-result cache so follow-ups stay fast

def call(name):
    if name in CACHE and time.time() - CACHE[name][0] < TTL:
        return CACHE[name][1]
    r = LOCAL[name]() if name in LOCAL else run_tool(name)   # unknown names -> run_tool returns error
    CACHE[name] = (time.time(), r)
    return r

def chat(messages):
    req = urllib.request.Request("http://localhost:11434/api/chat", method="POST",
        data=json.dumps({"model": MODEL, "messages": messages, "tools": SCHEMA, "stream": False}).encode())
    return json.load(urllib.request.urlopen(req, timeout=120))["message"]

def ask_llm(history, q):
    history.append({"role": "user", "content": q})
    for _ in range(4):                                       # bounded tool loop
        m = chat([{"role": "system", "content": SYSTEM}] + history)
        history.append(m)
        if not m.get("tool_calls"):
            return grounded(m["content"], history)
        for tc in m["tool_calls"]:
            res = call(tc["function"]["name"])
            history.append({"role": "tool", "content": json.dumps(res)})
    return "I could not finish gathering the data."

def grounded(answer, history):
    """Cheap post-check: every number in the answer must appear in some tool output."""
    blob = " ".join(h["content"] for h in history if h.get("role") == "tool")
    bad = [n for n in re.findall(r"\d+(?:\.\d+)?", answer) if n not in blob and float(n) > 1]
    return answer + (f"\n[note: could not verify numbers {bad} against tool data]" if bad else "")

ROUTES = [(r"ram|memory|slot", "get_ram_upgrade" ), (r"cpu|processor|core", "get_cpu"), (r"ssd|nvme|disk|drive|storage", "get_disks"),
          (r"gpu|graphics|video", "get_gpu")]
def ask_offline(history, q):
    for pat, tool in ROUTES:
        if re.search(pat, q.lower()):
            r = call(tool)
            return json.dumps(r, indent=1) if r["status"] == "ok" else f"Could not determine: {r['status']} ({r['hint']})"
    return "I don't know which hardware that refers to. Try CPU, RAM, disks or GPU."

def main():
    offline = "--offline" in sys.argv
    history = []
    print("Hardware assistant. Read-only, allow-listed tools. Ctrl-D to exit.")
    while True:
        try:
            q = input("> ").strip()
        except EOFError:
            break
        if q:
            try:
                print((ask_offline if offline else ask_llm)(history, q))
            except OSError:
                print("Local model not reachable. Start Ollama or run with --offline.")

if __name__ == "__main__":
    main()
