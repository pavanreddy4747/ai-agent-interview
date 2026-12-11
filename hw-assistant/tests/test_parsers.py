import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from tools import *

SLOTS = """Memory Device
\tSize: 16384 MB
\tLocator: DIMM A
\tType: DDR4
\tSpeed: 3200 MT/s
\tSerial Number: ABC123

Memory Device
\tSize: No Module Installed
\tLocator: DIMM B
\tType: Unknown
"""
ARRAY = "Physical Memory Array\n\tMaximum Capacity: 64 GB\n\tNumber Of Devices: 2\n"

def test_slots_and_max():
    s = parse_slots(SECRET.sub("", SLOTS)); a = parse_ramarray(ARRAY)
    assert s[0]["size_gb"] == 16 and s[1]["size_gb"] == 0 and a["max_total_gb"] == 64

def test_disks_nvme_vs_sata():
    j = json.dumps({"blockdevices": [{"name": "nvme0n1", "size": "512110190592", "type": "disk", "rota": False, "tran": "nvme", "model": "X"},
                                      {"name": "sda", "size": "1000204886016", "type": "disk", "rota": True, "tran": "sata", "model": "Y"}]})
    d = parse_disks(j); assert d[0]["type"] == "NVMe SSD" and d[1]["type"] == "HDD"

def test_memory():
    assert parse_mem("Mem: 17179869184 4294967296 1 1 1 8589934592")["total_gib"] == 16.0

def test_unknown_tool_refused():
    assert run_tool("rm -rf /")["status"] == "error"

def test_secrets_redacted():
    assert "ABC123" not in SECRET.sub("", SLOTS)
