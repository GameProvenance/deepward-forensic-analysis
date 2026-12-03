"""Search game-specific IL2CPP definitions and shipped runtime strings."""
import csv
import json
from pathlib import Path
import re
import sys

phase = Path(sys.argv[1])
out = phase / "evidence"
p1 = Path(sys.argv[2])

explicit = re.compile(
    r"chat[ _.-]?gpt|open[ _.-]?ai|anthropic|claude(?:[._ -](?:code|opus|sonnet|haiku|md)|\.ai)|"
    r"copilot|github[./ _-]copilot|windsurf|codeium|tabnine|cursor\.(?:com|sh|ai)|\.cursor[/\\]"
    r"|cursor[ _-]rules|\.cursorrules|\.clinerules|cline[ _-]mcp|claude\.md|agents\.md|"
    r"(?:^|\b)codex(?:[ _-]cli|[./\\])|gemini[ _-](?:cli|api|pro|flash)|"
    r"generativelanguage\.googleapis\.com|deepseek|comfy[ _-]?ui|krita|"
    r"stable[ _-]?diffusion|midjourney|dall[. -]?e|hugging[ _-]?face|ollama|langchain|"
    r"eleven[ _.-]*labs|elven[ _.-]*labs|eleven_text_to_sound|/v1/sound-generation|"
    r"unity\.(?:ai\.assistant|ai\.generator|muse)|(?:^|\b)gpt[-_.]?[0-9]|"
    r"api\.(?:openai|anthropic|elevenlabs)|(?:^|[/\\])\.github[/\\]copilot|"
    r"(?:as an AI language model|you are (?:ChatGPT|Claude|an AI assistant)|"
    r"co-authored-by|AI[ _-]assisted|AI[ _-]generated|generated (?:by|with) (?:AI|ChatGPT|Claude|Copilot)|"
    r"negative[ _-]prompt|positive[ _-]prompt|system[ _-]prompt|"
    r"<\|(?:im_start|im_end|assistant|system)\|>|\[/?INST\])", re.I)
controls = re.compile(r"prompt|generat(?:ed|ion)|NavMesh|UnityWebRequest|RuntimeLogConsole|"
                      r"CompilerGeneratedAttribute|GeneratedCodeAttribute|full rectangle|Hidden/Internal", re.I)
url = re.compile(r"https?://[A-Za-z0-9_.-]+", re.I)

def tsv(path):
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

project = lambda name: name in ("Assembly-CSharp.dll", "Assembly-CSharp-firstpass.dll") or name.startswith("Deepward.")
sources = (
    ("type", "types.tsv", "type"),
    ("method", "methods.tsv", "method"),
    ("field", "project-fields.tsv", "field"),
)
candidates = []
counts = {}
scope_counts = {}
for kind, file, name_key in sources:
    rows = tsv(p1 / file)
    scope_counts[kind] = sum(project(r["assembly"]) for r in rows)
    matched_control = []
    for row in rows:
        if not project(row["assembly"]):
            continue
        value = ".".join(dict.fromkeys(part for part in
                         (row["assembly"], row["namespace"], row["type"], row[name_key]) if part))
        for label, pattern in (("explicit", explicit), ("context_control", controls)):
            hit = pattern.search(value)
            if hit:
                entry = [label, kind, row["assembly"], row["metadata_offset"], row.get("native_va", ""),
                         hit[0], value]
                if label == "explicit":
                    candidates.append(entry)
                else:
                    matched_control.append(entry)
    counts[kind] = len(matched_control)
    candidates.extend(matched_control)

urls = set()
literal_rows = 0
with (p1 / "managed-literals.jsonl").open() as stream:
    for line in stream:
        index, offset, value = json.loads(line)
        literal_rows += 1
        hit = explicit.search(value)
        if hit:
            candidates.append(["explicit", "literal", "shared metadata pool", offset, "", hit[0], value])
        for match in url.finditer(value):
            urls.add((match[0], index, offset, value[:250]))
scope_counts["literals_all_assemblies"] = literal_rows

with (out / "itch-il2cpp-marker-review.tsv").open("w", newline="") as stream:
    writer = csv.writer(stream, delimiter="\t")
    writer.writerow("match_class kind assembly raw_metadata_offset native_va term symbol_or_literal".split())
    writer.writerows(candidates)
with (out / "itch-il2cpp-literal-url-review.tsv").open("w", newline="") as stream:
    writer = csv.writer(stream, delimiter="\t")
    writer.writerow("url_base literal_index raw_metadata_offset excerpt".split())
    writer.writerows(sorted(urls))
with (out / "itch-il2cpp-search-expressions.txt").open("w") as stream:
    for name, pattern in (("explicit", explicit), ("context controls", controls), ("HTTP(S) URLs", url)):
        print(f"{name}\t{pattern.pattern}", file=stream)
print(json.dumps({"rows_reviewed": scope_counts, "context_control_counts": counts,
                  "explicit_matches": [r for r in candidates if r[0]=="explicit"],
                  "literal_urls": len(urls)}, indent=2))
