"""Case-insensitive ASCII and UTF-16LE byte search using ripgrep."""
import json
import mmap
from pathlib import Path
import re
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2])
terms = list(dict.fromkeys(Path(__file__).with_name("indicators.txt").read_text().splitlines()))
patterns = ("|".join("".join(f"\\x{byte:02x}" for byte in term.encode(encoding))
                     for term in terms) for encoding in ("utf-8", "utf-16-le"))
arguments = ["rg", "--no-config", "--no-unicode", "--no-messages", "-aoiHb", "-j", "4",
             "--hidden", "--no-ignore", "--color", "never"]
# Byte windows stay bounded even if a raw binary has no line breaks.
with output.open("w") as destination:
    command = arguments + [item for pattern in patterns for item in ("-e", pattern)] + ["."]
    process = subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE)
    for line in process.stdout:
        path, position, match = line.rstrip(b"\n").split(b":", 2)
        path = path.decode()
        offset = int(position)
        wide = b"\x00" in match
        encoding = "utf-16-le" if wide else "utf-8"
        with (root / path).open("rb") as stream:
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as content:
                assert content[offset:offset + len(match)] == match
                lo = max(offset % 2 if wide else 0, offset - (160 if wide else 100))
                hi = min(len(content), offset + len(match) + (200 if wide else 120))
                excerpt = content[lo:hi].decode(encoding, errors="replace")
                excerpt = re.sub(r"[^\x20-\x7e\u0080-\ufffd]+", " | ", excerpt)
                print(json.dumps([path.removeprefix("./"), hex(offset), encoding,
                                  match.decode(encoding), excerpt]), file=destination)
    if process.wait() not in (0, 1):
        raise SystemExit("ripgrep failed")
