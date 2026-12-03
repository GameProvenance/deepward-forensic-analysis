"""Reread extracted files and verify the comparison manifests."""
import csv
import hashlib
import json
from pathlib import Path
import stat
import struct
import sys

from assets import SerializedFile

phase = Path(sys.argv[1])
out = phase / "evidence"
root = phase / "work" / "itch-build"

def rows(name):
    with (out/name).open() as stream:
        return list(csv.DictReader(stream,delimiter="\t"))

members = rows("itch-extracted-inventory.tsv")
with (out/"itch-extracted-sha256-check.tsv").open("w",newline="") as f:
    w=csv.writer(f,delimiter="\t")
    w.writerow(["relative_path","expected_sha256","status","no_execute_bits"])
    for row in members:
        path=root/row["member"]
        if row["kind"]!="file":
            assert path.is_dir() and not path.is_symlink()
            continue
        assert path.is_file() and not path.is_symlink()
        with path.open("rb") as source:
            value=hashlib.file_digest(source,"sha256").hexdigest()
        no_exec=not(path.stat().st_mode & (stat.S_IXUSR|stat.S_IXGRP|stat.S_IXOTH))
        assert value==row["sha256"] and no_exec
        w.writerow([row["member"],value,"OK",no_exec])

gg = SerializedFile(root/"DEEPWARD_Beta_Data"/"globalgamemanagers")
player = next(obj for obj in gg.in_order if obj.classid==129)
pos = gg.content.find(b"v0.1.3",player.offset,player.offset+player.size)
assert pos>=player.offset and struct.unpack_from("<I",gg.content,pos-4)[0]==len(b"v0.1.3")
with (out/"itch-serialized-version.json").open("w") as f:
    json.dump({"file":"DEEPWARD_Beta_Data/globalgamemanagers","player_settings_path_id":player.pathid,
               "player_settings_class_id":129,"player_settings_offset":hex(player.offset),
               "version_offset":hex(pos),"serialized_version":gg.content[pos:pos+6].decode(),
               "length_prefix_and_text_hex":gg.content[pos-4:pos+6].hex(" ")},f,indent=2)

current = {b:rows(f"{b}-all-audio.tsv") for b in ("itch","steam")}
contacts = rows("per-asset-comparison.tsv")
assert len(contacts)==len(current["itch"])+len(current["steam"])==848
assert len({(c["build"],c["key"]) for c in contacts})==848
tagged = rows("labelled-best-waveform-candidates.tsv")
assert len(tagged)==28*5 and len(set(x["steam_key"] for x in tagged))==28
assert len((out/"steam-integrity-phase3.txt").read_text().splitlines())==82
assert all(x.endswith(": OK") for x in (out/"steam-integrity-phase3.txt").read_text().splitlines())
print("70 extracted file hashes match, no executable bits; 82 Steam file checks match; 848 distinct AudioClip rows and 28 tracked Steam labels.")
