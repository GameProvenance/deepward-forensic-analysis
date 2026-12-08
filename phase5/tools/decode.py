"""Run the Phase 3 decoder on December with all outputs redirected to Phase 5."""
import json
from pathlib import Path
import sys

workspace, depot, phase = (Path(v).resolve() for v in sys.argv[1:4])
label = sys.argv[4] if len(sys.argv) > 4 else "december"
source = workspace / "phase3/tools/decode_audio.py"
original = source.read_text()
original, separator, _ = original.partition('\nsummary = {label: inventory_audio')
assert separator
before = 'phase, itch_root, steam_root = map(Path, sys.argv[1:])'
assert original.count(before) == 1
original = original.replace(before, "phase = phase5")
assert original.count('phase / "work" / "vorbis_') == 2
original = original.replace('phase / "work" / "vorbis_', 'prior / "work" / "vorbis_')
sys.path.insert(0, str(source.parent))
decoder = {"phase5": phase, "prior": workspace / "phase3"}
exec(compile(original, str(source), "exec"), decoder)
print(json.dumps(decoder["inventory_audio"](label, depot), indent=2))
