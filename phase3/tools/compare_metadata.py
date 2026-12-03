"""Compare build identity, shipped files, and IL2CPP metadata without running a game."""
from bisect import bisect_right
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

phase, itch, steam = map(Path, sys.argv[1:])
o = phase / "evidence"
baseline = phase.parent / "evidence"
metadata_sources = {"itch": phase / "work" / "itch-metadata", "steam": baseline}
data_roots = {name: next(root.glob("DEEPWARD*_Data")) for name, root in (("itch",itch), ("steam",steam))}

def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))

def table(file, header, values):
    with (o / file).open("w",newline="") as f:
        w=csv.writer(f,delimiter="\t")
        w.writerow(header.split())
        w.writerows(values)

def timedate(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()

def pe_values(path):
    with path.open("rb") as stream:
        pe_header=stream.read(4096)
    p=struct.unpack_from("<I",pe_header,0x3c)[0]
    assert pe_header[p:p+4]==b"PE\0\0"
    machine=struct.unpack_from("<H",pe_header,p+4)[0]
    epoch=struct.unpack_from("<I",pe_header,p+8)[0]
    opt=struct.unpack_from("<H",pe_header,p+24)[0]
    assert opt==0x20b
    clr=struct.unpack_from("<II",pe_header,p+24+112+14*8)
    return {"machine":hex(machine),"pe_optional_header":hex(opt),"timestamp_offset":hex(p+8),
            "timestamp_raw":epoch,"timestamp_utc":timedate(epoch),"clr_header":list(clr)}

def capture_dates_and_versions():
    record = {}
    for label, root in (("itch",itch), ("steam",steam)):
        data = data_roots[label]
        exe = root / (data.name.removesuffix("_Data") + ".exe")
        gg = data / "globalgamemanagers"
        with gg.open("rb") as g:
            prefix=g.read(96)
        meta = data / "il2cpp_data/Metadata/global-metadata.dat"
        with meta.open("rb") as g:
            inter = g.read(8)
        version = prefix[48:].split(b"\0")[0].decode()
        record[label] = {"app_info": (data/"app.info").read_text().splitlines(),"unity_version":version,
                         "unity_version_offset":"0x30","metadata_header_hex":inter.hex(" "),
                         "metadata_version":struct.unpack_from("<I",inter,4)[0],
                         "boot_config":(data/"boot.config").read_text().splitlines(),
                         "pe_identity":{p.name:pe_values(p) for p in (exe,root/"GameAssembly.dll",root/"UnityPlayer.dll")}}
        b=(root/"GameAssembly.dll").read_bytes()
        match=next(re.finditer(rb"RSDS.{20}([ -~]{3,260}\.pdb)\x00",b,re.S|re.I),None)
        if match:
            record[label]["game_assembly_codeview_pdb"]={"raw_offset":hex(match.start(1)),"recorded_path":match[1].decode()}
    readme = itch/"README.txt"
    record["itch"]["readme_sha256"] = hashlib.sha256(readme.read_bytes()).hexdigest()
    record["itch"]["readme_title_at_0x0"] = readme.read_text().splitlines()[0]
    zip_timestamps = {}
    for row in rows(o/"itch-extracted-inventory.tsv"):
        if row["member"] not in {"GameAssembly.dll","README.txt","DEEPWARD_Beta_Data/globalgamemanagers","DEEPWARD_Beta.exe"}:continue
        extra = bytes.fromhex(row["central_directory_extra_hex"])
        offset=0
        fields={}
        while offset+4<=len(extra):
            key,size=struct.unpack_from("<HH",extra,offset)
            fields[key]=extra[offset+4:offset+4+size]
            offset+=4+size
        u=fields.get(0x5455,b"")
        zip_timestamps[row["member"]]={"zip_dos_timestamp_with_unspecified_zone":row["dos_timestamp_local_unspecified"],
                                      "zip_extended_utc_timestamp":timedate(int.from_bytes(u[1:5],"little"))
                                      if len(u)>=5 and u[0]&1 else None}
    record["itch"]["member_dates"] = zip_timestamps
    (o/"build-identity.json").write_text(json.dumps(record,indent=2)+"\n")

def attr_rows(label):
    md=metadata_sources[label]
    meta=data_roots[label]/"il2cpp_data/Metadata/global-metadata.dat"
    content=meta.read_bytes()
    layout=json.loads((md/"il2cpp-layout.json").read_text())["metadata_sections"]
    end_data=layout["attributeData"][0]
    offset,size,_=layout["attributeDataRange"]
    ranges=list(struct.iter_unpack("<II",content[offset:offset+size]))
    starts=[end_data+x[1] for x in ranges]
    methods=rows(md/"methods.tsv")
    ctor=next(row for row in methods if row["type"]=="InternalsVisibleToAttribute" and row["method"]==".ctor")
    ctor_number=(int(ctor["metadata_offset"],16)-layout["methods"][0])//30
    images=[]
    for a in rows(md/"assemblies.tsv"):
        start,count=struct.unpack_from("<iI",content,int(a["image_offset"],16)+28)
        images.append((a["assembly"],start,start+count))
    for term in (b"Unity.AI.Assistant.Editor",b"Unity.AI.Assistant.Bridge.Editor"):
        pos=content.index(term)
        index=bisect_right(starts,pos)-1
        left,right=starts[index:index+2]
        assert ranges[index][0]==0x20000001
        attribute_count=content[left]
        width=1
        if attribute_count>=0x80:
            attribute_count=((attribute_count&0x7f)<<8)|content[left+1]
            width=2
        constructors=struct.unpack_from(f"<{attribute_count}I",content,left+width)
        pos_arg=pos-5
        through_end=0
        while pos_arg<right:
            assert content[pos_arg:pos_arg+4]==b"\x01\0\0\x0e"
            size=content[pos_arg+4]
            assert size<128 and size%2==0
            pos_arg+=5+size//2
            through_end+=1
        assert pos_arg==right and constructors[-through_end]==ctor_number
        owner=next(a for a,l,r in images if l<=index<r)
        yield [label,str(meta.relative_to(data_roots[label].parent)),hex(pos),term.decode(),owner,hex(left),hex(right),
               hex(ranges[index][0]),ctor_number,ctor["metadata_offset"]]

def project(assembly):
    return assembly in {"Assembly-CSharp.dll","Assembly-CSharp-firstpass.dll"} or assembly.startswith("Deepward.")

def compare_structure():
    asm_keys = {name:{r["assembly"]:r for r in rows(p/"assemblies.tsv")} for name,p in metadata_sources.items()}
    union = sorted(asm_keys["itch"].keys()|asm_keys["steam"].keys())
    values=[]
    for a in union:
        i,s=asm_keys["itch"].get(a),asm_keys["steam"].get(a)
        values.append([a,bool(i),bool(s),i["type_count"] if i else "",s["type_count"] if s else "",
                       i["method_count"] if i else "",s["method_count"] if s else ""])
    table("assembly-comparison.tsv","assembly itch_present steam_present itch_types steam_types itch_methods steam_methods",values)
    stats = {}
    for fname, ident in [("types.tsv",["assembly","namespace","type"]),
                         ("methods.tsv",["assembly","namespace","type","method","parameter_count"]),
                         ("project-fields.tsv",["assembly","namespace","type","field"])]:
        maps={name:Counter(tuple(r[k] for k in ident) for r in rows(p/fname) if project(r["assembly"]))
              for name,p in metadata_sources.items()}
        i,s=maps["itch"],maps["steam"]
        stats[fname]={"itch_rows":i.total(),"steam_rows":s.total(),
                      "common_rows_by_name_key":(i&s).total(),"itch_only_rows_by_name_key":(i-s).total(),
                      "steam_only_rows_by_name_key":(s-i).total()}
        delta=[]
        for key in sorted(i.keys()|s.keys()):
            if i[key]!=s[key]:delta.append([*key,i[key],s[key]])
        table("project-delta-"+fname," ".join(ident)+" itch_records steam_records",delta)
    return stats

def same_file_paths():
    i={r["member"]:r["sha256"] for r in rows(o/"itch-extracted-inventory.tsv") if r["kind"]=="file"}
    s={r["depot_relative_path"]:r["sha256"] for r in rows(baseline/"inventory.tsv")}
    def normalize(path,data):
        first,*rest=path.split("/",1)
        return "/".join(["<Data>",*rest]) if first==data.name else "<Player>.exe" if first==data.name.removesuffix("_Data")+".exe" else path
    a={normalize(p,data_roots["itch"]):(p,v) for p,v in i.items()}
    b={normalize(p,data_roots["steam"]):(p,v) for p,v in s.items()}
    result=[]
    for key in sorted(a.keys()|b.keys()):
        left,sha_a=a.get(key,("",""))
        right,sha_b=b.get(key,("",""))
        status="identical" if sha_a==sha_b else "different_bytes" if sha_a and sha_b else "itch_only" if sha_a else "steam_only"
        result.append([key,left,right,sha_a,sha_b,status])
    table("file-path-comparison.tsv","comparison_key itch_path steam_path itch_sha256 steam_sha256 status",result)
    return dict(Counter(row[-1] for row in result))

capture_dates_and_versions()
table("ai-assistant-attribute-comparison.tsv","build metadata_file string_offset text owning_assembly attributes_start attributes_end assembly_token constructor_index constructor_metadata_offset",
      [row for name in metadata_sources for row in attr_rows(name)])
print(json.dumps({"file_path_comparison":same_file_paths(),"project_structure":compare_structure()},indent=2))
