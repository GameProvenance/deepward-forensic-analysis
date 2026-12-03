"""Summarize exact bank and decoded-sample comparisons and waveform candidates."""
from collections import defaultdict, Counter
import csv
import json
from pathlib import Path
import sys

phase = Path(sys.argv[1])
out = phase / "evidence"

def read(path):
    with path.open() as stream:
        yield from csv.DictReader(stream, delimiter="\t")

def table(name, columns, values):
    with (out / name).open("w", newline="") as stream:
        w = csv.writer(stream, delimiter="\t")
        w.writerow(columns.split())
        w.writerows(values)

audio = {b:{r["key"]:r for r in read(out / f"{b}-all-audio.tsv")} for b in ("itch","steam")}
labels = {r["key"] for r in audio["steam"].values() if r["name_provenance_candidate"]}
assert len(labels)==28

def record_key(row, attr):
    if attr=="pcm_s16le_sha256":
        return (row[attr],row["rate"],row["channels"],row["pcm_frames"])
    if attr=="encoded_frames_sha256":
        return (row[attr],row["rate"],row["channels"],row["codec"],row["vorbis_setup_id"],row["fsb_frames"])
    return row[attr]

attributes = ("bank_sha256","encoded_frames_sha256","pcm_s16le_sha256","unity_name")
indexes={b:{a:defaultdict(list) for a in attributes} for b in audio}
for b, mapping in audio.items():
    for key,row in mapping.items():
        for a in attributes:
            indexes[b][a][record_key(row,a)].append(key)

exact_stats={}
for a in attributes:
    x,y=(indexes[b][a] for b in ("itch","steam"))
    same=x.keys()&y.keys()
    exact_stats[a]={"shared_groups":len(same),"itch_records_with_match":sum(len(x[k]) for k in same),
                    "steam_records_with_match":sum(len(y[k]) for k in same),
                    "steam_labelled_records_with_match":sum(j in labels for k in same for j in y[k])}

fields = ("forward_window_r","forward_full_r","forward_overlap","forward_lag_ms",
          "reverse_window_r","reverse_full_r","reverse_overlap","reverse_lag_ms","query_window_ms")
waves={}
top_labels=defaultdict(list)
candidates=[]
positive=[]
matrix_count=0
for row in read(phase/"work"/"all-waveform-pairs.tsv"):
    i,s=row["itch_key"],row["steam_key"]
    assert (i,s) not in waves
    waves[i,s]=(row["query_build"],*[float(row[k]) for k in fields])
    a,b=audio["itch"][i],audio["steam"][s]
    matrix_count+=1
    duration_ratio=min(float(a["duration_s"]),float(b["duration_s"]))/max(float(a["duration_s"]),float(b["duration_s"]))
    for direction in ("forward","reverse"):
        peak=abs(float(row[f"{direction}_window_r"]))
        full=abs(float(row[f"{direction}_full_r"]))
        coverage=float(row[f"{direction}_overlap"])
        if s in labels:
            top_labels[s].append((full*coverage*duration_ratio**0.4, i, direction,full,peak,coverage,coverage*duration_ratio,
                                  float(row[f"{direction}_lag_ms"])))
        if direction=="forward" and record_key(a,"pcm_s16le_sha256")==record_key(b,"pcm_s16le_sha256"):
            positive.append([i,s,peak,full,coverage])
        if record_key(a,"pcm_s16le_sha256")!=record_key(b,"pcm_s16le_sha256") and full>=.85 and coverage>=.85:
            candidates.append([i,a["unity_name"],s,b["unity_name"],direction,round(coverage*duration_ratio,6),full,
                               row[f"{direction}_window_r"],row[f"{direction}_lag_ms"],row["query_window_ms"],
                               a["codec"],b["codec"],a["duration_s"],b["duration_s"],
                               a["unity_name"]==b["unity_name"]])
assert matrix_count==len(audio["itch"])*len(audio["steam"])
table("waveform-nonexact-candidates.tsv","itch_key itch_name steam_key steam_name direction longer_overlap abs_full_r signed_window_r lag_ms query_window_ms itch_codec steam_codec itch_seconds steam_seconds same_name",
      sorted(candidates,key=lambda r:(r[14],-r[6],r[0],r[2])))
table("waveform-positive-controls.tsv","itch_key steam_key absolute_window_r absolute_full_r overlap_shorter",positive)

pair_rows=[]
same_names=set()
for i,a in audio["itch"].items():
    hits={s for attr in attributes for s in indexes["steam"][attr].get(record_key(a,attr),[])}
    for s in sorted(hits):
        b=audio["steam"][s]
        bank,encoded,pcm,name=(record_key(a,attr)==record_key(b,attr) for attr in attributes)
        query,peak,coef,cov,lag,rev_peak,rev_coef,rev_cov,rev_lag,window=waves[i,s]
        duration_diff=abs(float(a["duration_s"])-float(b["duration_s"]))
        duration_tol=max(.02, .012*max(float(a["duration_s"]),float(b["duration_s"])))
        if bank:
            quality="identical_bank"
        elif pcm:
            quality="identical_decoded_samples"
        elif encoded:
            quality="identical_encoded_audio"
        elif name and abs(coef)>=.97 and cov>=.97 and duration_diff<=duration_tol and a["codec"]!=b["codec"]:
            quality="probable_reencoding"
        elif name and abs(coef)>=.85 and cov>=.85:
            quality="same_name_similar_waveform"
        else:
            quality="same_name_different_or_unresolved_audio"
        if name:
            same_names.add((i,s))
        pair_rows.append([i,a["unity_name"],s,b["unity_name"],bank,encoded,pcm,name,quality,
                          a["codec"],b["codec"],a["duration_s"],b["duration_s"],query,peak,coef,cov,lag,window])
table("audio-exact-and-same-name-pairs.tsv",
      "itch_key itch_name steam_key steam_name identical_bank identical_encoded_frames identical_decoded_pcm same_name classification itch_codec steam_codec itch_duration_s steam_duration_s query_build forward_window_r forward_full_r overlap_shorter lag_ms query_window_ms",
      pair_rows)

rank={"identical_bank":0,"identical_decoded_samples":1,"identical_encoded_audio":2,
      "probable_reencoding":3,"same_name_similar_waveform":4,"same_name_different_or_unresolved_audio":5}
best={}
for row in pair_rows:
    i,j=row[0],row[2]
    for key in ("itch",i),("steam",j):
        records=best.setdefault(key,[])
        records.append(row)
coverage_rows=[]
name_only={}
statuses={}
for build,mapping in audio.items():
    other="itch" if build=="steam" else "steam"
    counts=Counter()
    name_only[build]=[]
    for key,row in mapping.items():
        options=best.get((build,key),[])
        matched=sorted(options,key=lambda r:(rank[r[8]],not r[7],-abs(r[15]),r[0],r[2]))
        name_missing=not bool(indexes[other]["unity_name"].get(row["unity_name"]))
        status=matched[0][8] if matched else "no_exact_or_same_name_match"
        counts[status]+=1
        if name_missing:
            name_only[build].append([key,row["unity_name"]])
        partner=matched[0][2 if build=="itch" else 0] if matched else ""
        coverage_rows.append([build,key,row["unity_name"],row["codec"],name_missing,status,partner,
                              audio[other][partner]["unity_name"] if partner else "",
                              sum(x[4] for x in options),sum(x[6] for x in options)])
    statuses[build]=dict(counts)
table("per-asset-comparison.tsv","build key unity_name codec name_missing_from_other_build strongest_exact_or_same_name_state selected_other_key selected_other_name identical_bank_pairs decoded_pcm_equal_pairs",coverage_rows)

tophits=[]
for s in sorted(labels):
    row=audio["steam"][s]
    scores=sorted(top_labels[s],reverse=True)
    seen=set()
    group=[]
    for weighted,i,direction,full,peak,short,longer,lag in scores:
        if i in seen:continue
        seen.add(i)
        a=audio["itch"][i]
        group.append([s,row["unity_name"],i,a["unity_name"],direction,round(weighted,6),full,peak,short,round(longer,6),lag])
        if len(group)==5:break
    tophits.extend(group)
table("labelled-best-waveform-candidates.tsv","steam_key steam_label itch_key itch_name direction score abs_full_r abs_window_r shorter_overlap longer_overlap lag_ms",tophits)

speed_rows=list(read(out/"labelled-speed-screen.tsv"))
summary={"exact_stats":exact_stats,"strongest_per_asset_state":statuses,
         "names_absent_in_other_build":name_only,
         "explicit_label_comparisons":{"steam_labels":len(labels),"exact_name":exact_stats["unity_name"]["steam_labelled_records_with_match"],
                                      "exact_bank":exact_stats["bank_sha256"]["steam_labelled_records_with_match"],
                                      "exact_decoded":exact_stats["pcm_s16le_sha256"]["steam_labelled_records_with_match"],
                                      "baseline_waveform_context_weighted_max":max(x[5] for x in tophits),
                                      "baseline_waveform_pairs_abs_r_85_overlap_85":sum(v[2] in labels for v in candidates),
                                      "speed_waveform_pairs_abs_r_85_overlap_both_85":sum(
                                          abs(float(r["full_r"]))>=.85 and float(r["longer_overlap"])>=.85 for r in speed_rows)},
         "matrix_pairs":matrix_count,"matrix_control_pairs":len(positive),
         "waveform_nonexact_flagged_pairs":len(candidates),
         "pairs_with_bank_pcm_or_name":len(pair_rows),
         "exact_bank_pairs_across_different_names":sum(not x[7] and x[4] for x in pair_rows),
         "exact_pcm_pairs_across_different_names":sum(not x[7] and x[6] for x in pair_rows)}
print(json.dumps(summary,indent=2))
