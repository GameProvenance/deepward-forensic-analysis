"""Record direct native calls in selected project routines and Unity wrappers."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

root, phase = map(Path, sys.argv[1:])
out = phase / "evidence"
p1 = phase.parent / "evidence"
path = root / "GameAssembly.dll"
data = path.read_bytes()
layouts = json.loads((p1 / "il2cpp-layout.json").read_text())
base = int(layouts["preferred_image_base"], 16)
sections = layouts["pe_sections_va_size_offset"]

def raw(address):
    for start, size, offset in sections.values():
        if start <= address < start + size:
            return offset + address - start
    return None

def pe_unwind():
    va, raw_size, section_offset = sections[".pdata"]
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    rva, size = struct.unpack_from("<II", data, pe + 24 + 112 + 3 * 8)
    offset = section_offset + base + rva - va
    assert section_offset <= offset < offset + size <= section_offset + raw_size
    return {base + begin: base + end for begin, end, _ in
            struct.iter_unpack("<III", data[offset:offset + size]) if begin and end > begin}

def module_pointers(module):
    section_va, size, start = sections[".rdata"]
    code_ranges = [(va, va + length) for va, length, _ in [sections[".text"], sections["il2cpp"]]]
    candidates = {}
    key = module.encode() + b"\0"
    found = data.find(key, start, start + size)
    while found >= 0:
        if found > start and data[found - 1] != 0:
            found = data.find(key, found + 1, start + size)
            continue
        pointer = struct.pack("<Q", section_va + found - start)
        for section in (".rdata", ".data"):
            _, limit, section_offset = sections[section]
            pos = data.find(pointer, section_offset, section_offset + limit)
            while pos >= 0:
                if pos % 8 == 0:
                    _, count, table = struct.unpack_from("<QQQ", data, pos)
                    offset = raw(table)
                    if (0 < count <= 30000 and offset is not None and
                            raw(table + count * 8 - 1) == offset + count * 8 - 1):
                        entries = struct.unpack_from(f"<{count}Q", data, offset)
                        if any(entries) and all(not p or any(a <= p < b for a, b in code_ranges)
                                                for p in entries):
                            candidates[pos] = entries
                pos = data.find(pointer, pos + 1, section_offset + limit)
        found = data.find(key, found + 1, start + size)
    assert len(candidates) == 1, (module, list(candidates))
    return next(iter(candidates.items()))

wanted = {
    "SettingsManager": {"GetSettings", "Load", "LoadCategory_Internal"},
    "SpawnZone": {"Initialize", "Spawn", "SpawnScheme", "SpawnAllSpawnPoints"},
    "SpawnManager": {"SpawnEnemy", "GetOrCreateAgent", "InitializeAgent", "InitializeSpawnPoints"},
    "WeaponsManager": {"CreateObject"},
    "ComponentGadgets": {"CreateGadget", "GetOrCreateGadget", "GenerateEquipment", "OnInputAbility"},
    "HUDActivableItemsPanel": {"OnInitialize", "SetItems", "AddItem", "UpdateControls", "OnPlayerEquipChanged"},
    "HUDActivableItemControl": {"ReadyEffect", "UpdateCooldown"},
    "ComponentFootSteps": {"PlayFootstepSound"},
    "SlowTimeGadget": {"OnToggleOn", "OnToggleOff", "Deactivate"},
    "StompGadget": {"OnSpawned", "Knockback"},
    "GadgetBase": {"PlaySound"},
    "Enemy": {"OnKilled", "OnInjured", "PlayInjurySound", "PlayDeathSound"},
    "WeaponMelee": {"ProcessHit", "OnHit", "PlayHitSound"},
    "TauntState": {"PlaySound"},
}
unity_modules = {"UnityEngine.CoreModule.dll", "UnityEngine.AudioModule.dll"}
pointers = {module: module_pointers(module)[1] for module in unity_modules}
with (p1 / "methods.tsv").open() as file:
    rows = list(csv.DictReader(file, delimiter="\t"))
unwind = pe_unwind()
by_address = defaultdict(list)
targets = []
for row in rows:
    asm = row["assembly"]
    address = int(row["native_va"], 16) if row["native_va"] else 0
    if asm in unity_modules:
        token_index = (int(row["token"], 16) & 0xffffff) - 1
        assert 0 <= token_index < len(pointers[asm])
        address = pointers[asm][token_index]
    if address:
        by_address[address].append(row["type"] + "." + row["method"])
    if asm == "Assembly-CSharp.dll" and address and row["method"] in wanted.get(row["type"], set()):
        targets.append((address, row))
offsets = sorted(by_address)
with (out / "native-audio-routes.txt").open("w") as stream, (out / "native-direct-calls.tsv").open("w", newline="") as calls:
    writer = csv.writer(calls, delimiter="\t")
    writer.writerow(["source_symbol", "source_va", "callsite_va", "callsite_raw_offset", "target_va", "possible_target_symbols"])
    for address, row in targets:
        name = row["type"] + "." + row["method"]
        bound = min((other for other in offsets if other > address), default=address + 64)
        end = unwind.get(address, min(address + 64, bound))
        print(f"{name} {row['token']} {hex(address)}–{hex(end)}, raw {hex(raw(address))}", file=stream)
        src = subprocess.check_output(["xcrun", "llvm-objdump", "-d", "--x86-asm-syntax=intel",
                                       f"--start-address={hex(address)}", f"--stop-address={hex(end)}", str(path)], text=True)
        for line in src.splitlines():
            branch = re.search(r"^([0-9a-f]+):.*?\b(?:call|jmp)\s+(0x[0-9a-f]+)", line)
            if branch:
                callsite, destination = map(lambda text: int(text, 16), branch.groups())
                names = by_address[destination]
                if names:
                    writer.writerow([name, hex(address), hex(callsite), hex(raw(callsite)), hex(destination),
                                     " | ".join(names)])
                    line += "  ; mapped " + " | ".join(names[:8])
            print(line, file=stream)
        print(file=stream)
print(len(targets))
