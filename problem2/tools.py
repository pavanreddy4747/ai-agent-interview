"""Allow-listed, read-only system inspection tools. No shell, no free-form args."""
import json, re, shutil, subprocess, os
from datetime import datetime, timezone

# name -> (argv, needs_root, parser_name, description)
TOOLS = {
 "get_cpu":       (["lscpu", "-J"], False, "cpu", "CPU model, cores, threads, max MHz"),
 "get_memory":    (["free", "-b"], False, "mem", "Installed RAM total/used/available in bytes"),
 "get_disks":     (["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,ROTA,TRAN,MODEL"], False, "disks", "Disks: size, SSD/HDD, NVMe/SATA"),
 "get_gpu":       (["lspci", "-mm"], False, "gpu", "Graphics adapters (integrated/discrete)"),
 "get_ram_slots": (["dmidecode", "-t", "17"], True, "slots", "Per-slot RAM size, type, speed (needs root)"),
 "get_ram_max":   (["dmidecode", "-t", "16"], True, "ramarray", "Max RAM capacity and slot count (needs root)"),
}
SECRET = re.compile(r"(Serial Number|Asset Tag|UUID)\s*:.*", re.I)

def envelope(status, source, data=None, hint=None):
    return {"status": status, "source": source, "data": data, "hint": hint,
            "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

def run_tool(name):
    if name not in TOOLS:                      # allow-list: unknown tool names never run
        return envelope("error", name, hint="unknown tool")
    argv, root, parser, _ = TOOLS[name]
    src = " ".join(argv)
    if not shutil.which(argv[0]) and not os.path.exists("/usr/sbin/" + argv[0]):
        return envelope("not_installed", src, hint=f"install the package providing '{argv[0]}'")
    cmd = argv
    if root and os.geteuid() != 0:
        cmd = ["sudo", "-n"] + argv            # exact-match sudoers rule, never a password prompt
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=5, shell=False,
                           env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return envelope("error", src, hint="timed out")
    if p.returncode != 0:
        denied = "password" in p.stderr or "denied" in p.stderr.lower() or "root" in p.stderr
        return envelope("permission_denied" if denied else "error", src,
                        hint="needs root; add a sudoers rule for this exact command" if denied else p.stderr[:200])
    try:
        return envelope("ok", src, PARSERS[parser](SECRET.sub("", p.stdout)))
    except Exception as e:
        return envelope("error", src, hint=f"parse failure: {e}")

# ---- parsers: raw text -> structured data -------------------------------------------------
def parse_cpu(out):
    f = {x["field"].rstrip(":"): x["data"] for x in json.loads(out)["lscpu"]}
    return {"model": f.get("Model name"), "sockets": f.get("Socket(s)"), "cores_per_socket": f.get("Core(s) per socket"),
            "threads_total": f.get("CPU(s)"), "max_mhz": f.get("CPU max MHz")}

def parse_mem(out):
    for l in out.splitlines():
        if l.startswith("Mem:"):
            t, u, _, _, _, a = [int(x) for x in l.split()[1:7]]
            return {"total_gib": round(t / 2**30, 1), "used_gib": round(u / 2**30, 1), "available_gib": round(a / 2**30, 1)}
    raise ValueError("no Mem line")

def parse_disks(out):
    res = []
    for d in json.loads(out)["blockdevices"]:
        if d["type"] != "disk" or d["name"].startswith(("loop", "zram")):
            continue
        nvme = d["name"].startswith("nvme") or d.get("tran") == "nvme"
        kind = "NVMe SSD" if nvme else ("HDD" if str(d.get("rota")) in ("1", "True", "true") else "SSD")
        res.append({"name": d["name"], "size_gb": round(int(d["size"]) / 1e9), "type": kind,
                    "transport": d.get("tran"), "model": (d.get("model") or "").strip()})
    return res

def parse_gpu(out):
    res = []
    for l in out.splitlines():
        parts = re.findall(r'"([^"]*)"', l)
        if parts and any(k in parts[0] for k in ("VGA", "3D", "Display")):
            res.append({"class": parts[0], "vendor": parts[1], "device": parts[2]})
    return res

def _blocks(out):
    return [dict(re.findall(r"^\s*([^:\n]+):\s*(.*)$", b, re.M)) for b in out.split("\n\n") if ":" in b]

def parse_slots(out):
    slots = []
    for b in _blocks(out):
        if "Size" in b:
            m = re.match(r"(\d+)\s*(MB|GB)", b["Size"])
            gb = (int(m[1]) / (1024 if m[2] == "MB" else 1)) if m else 0
            slots.append({"locator": b.get("Locator"), "size_gb": gb, "type": b.get("Type"), "speed": b.get("Speed")})
    return slots

def parse_ramarray(out):
    for b in _blocks(out):
        if "Maximum Capacity" in b:
            m = re.match(r"(\d+)\s*(GB|TB|MB)", b["Maximum Capacity"])
            mult = {"MB": 1 / 1024, "GB": 1, "TB": 1024}[m[2]]
            return {"max_total_gb": int(m[1]) * mult, "slot_count": int(b.get("Number Of Devices", 0))}
    raise ValueError("no Maximum Capacity")

PARSERS = {"cpu": parse_cpu, "mem": parse_mem, "disks": parse_disks, "gpu": parse_gpu,
           "slots": parse_slots, "ramarray": parse_ramarray}

def ram_upgrade():
    """Arithmetic done in code, never by the LLM."""
    s, a = run_tool("get_ram_slots"), run_tool("get_ram_max")
    if s["status"] != "ok" or a["status"] != "ok":
        bad = s if s["status"] != "ok" else a
        return envelope(bad["status"], "ram_upgrade", hint=bad["hint"])
    used = [x for x in s["data"] if x["size_gb"] > 0]
    installed = sum(x["size_gb"] for x in used)
    free = len(s["data"]) - len(used)
    headroom = max(0, a["data"]["max_total_gb"] - installed)
    return envelope("ok", "dmidecode -t 16,17", {
        "installed_gb": installed, "slots_total": len(s["data"]), "slots_used": len(used), "slots_free": free,
        "board_max_gb": a["data"]["max_total_gb"], "max_addable_gb": headroom if free else 0,
        "caveat": "firmware-reported maximum can be inaccurate on some boards"})

LOCAL = {"get_ram_upgrade": ram_upgrade}
