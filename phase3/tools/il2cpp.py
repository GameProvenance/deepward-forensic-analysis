"""Extract the IL2CPP v39 records and map method tokens to native PE addresses."""
import csv
import json
from pathlib import Path
import struct
import sys

root = Path(sys.argv[1])
out = Path(sys.argv[2])
data = (next(root.glob("DEEPWARD*_Data")) / "il2cpp_data/Metadata/global-metadata.dat").read_bytes()
magic, version = struct.unpack_from("<II", data)
assert (magic, version) == (0xfab11baf, 39)
labels = """stringLiteral stringLiteralData string events properties methods
    parameterDefaultValues fieldDefaultValues fieldAndParameterDefaultValueData
    fieldMarshaledSizes parameters fields genericParameters genericParameterConstraints
    genericContainers nestedTypes interfaces vtableMethods interfaceOffsets
    typeDefinitions images assemblies fieldRefs referencedAssemblies attributeData
    attributeDataRange unresolvedVirtualCallParameterTypes unresolvedVirtualCallParameterRanges
    windowsRuntimeTypeNames windowsRuntimeStrings exportedTypeDefinitions""".split()
sections = {name: struct.unpack_from("<III", data, 8 + 12 * i) for i, name in enumerate(labels)}
assert sections[labels[0]][0] == 8 + 12 * len(labels)
end = 8 + 12 * len(labels)
for offset, size, count in sections.values():
    assert end <= offset <= offset + size <= len(data)
    end = offset + size

def table(name, fmt):
    offset, size, count = sections[name]
    assert struct.calcsize(fmt) * count == size, name
    return list(struct.iter_unpack(fmt, data[offset:offset + size]))

def width(count):
    return "B" if count < 255 else "H" if count < 65535 else "I"

def name(index):
    assert 0 <= index < names_size
    start = names_start + index
    assert data[start - 1] == 0 or index == 0
    stop = data.index(0, start, names_start + names_size)
    return data[start:stop].decode("utf-8")

def writer(filename, header):
    stream = (out / filename).open("w", newline="")
    output = csv.writer(stream, delimiter="\t")
    output.writerow(header.split())
    return stream, output

names_start, names_size, _ = sections["string"]
typedef_index = width(sections["typeDefinitions"][2])
generic_index = width(sections["genericContainers"][2])
parameter_index = width(sections["parameters"][2])
_, interface_size, interface_count = sections["interfaceOffsets"]
type_index = {1: "B", 2: "H", 4: "I"}[interface_size // interface_count - 4]
type_format = f"<II{type_index * 3}{generic_index}I8i8HII"
method_format = f"<I{typedef_index}{type_index}I{parameter_index}{generic_index}I4H"
image_format = f"<Ii{typedef_index}I{typedef_index}IiIiI"
type_rows = table("typeDefinitions", type_format)
method_rows = table("methods", method_format)
image_rows = table("images", image_format)
field_rows = table("fields", f"<I{type_index}I")

binary = (root / "GameAssembly.dll").read_bytes()
pe = struct.unpack_from("<I", binary, 0x3c)[0]
assert binary[pe:pe + 4] == b"PE\0\0"
section_count = struct.unpack_from("<H", binary, pe + 6)[0]
optional_size = struct.unpack_from("<H", binary, pe + 20)[0]
optional = pe + 24
assert struct.unpack_from("<H", binary, optional)[0] == 0x20b
base = struct.unpack_from("<Q", binary, optional + 24)[0]
pe_sections = {}
for index in range(section_count):
    row = optional + optional_size + 40 * index
    section = binary[row:row + 8].rstrip(b"\0").decode("ascii")
    _, vaddr, size, start = struct.unpack_from("<IIII", binary, row + 8)
    pe_sections[section] = (base + vaddr, size, start)

def raw(address):
    for start, size, offset in pe_sections.values():
        if start <= address < start + size:
            return offset + address - start
    return None

def find_module(assembly, max_token):
    sec, size, offset = pe_sections[".rdata"]
    code_ranges = [(start, start + length) for start, length, _ in
                   (pe_sections[".text"], pe_sections["il2cpp"])]
    search = assembly.encode() + b"\0"
    candidates = set()
    position = binary.find(search, offset, offset + size)
    while position >= 0:
        address = sec + position - offset
        key = struct.pack("<Q", address)
        for _, section_size, section_offset in (pe_sections[s] for s in (".rdata", ".data")):
            stop = section_offset + section_size
            ref = binary.find(key, section_offset, stop)
            while ref >= 0:
                if ref % 8 == 0 and ref + 24 <= stop:
                    _, count, table_pointer = struct.unpack_from("<QQQ", binary, ref)
                    table_offset = raw(table_pointer)
                    if max_token <= count <= 250000 and table_offset is not None:
                        if raw(table_pointer + 8 * count - 1) == table_offset + 8 * count - 1:
                            pointers = struct.unpack_from(f"<{count}Q", binary, table_offset)
                            if any(pointers) and all(not p or any(lo <= p < hi for lo, hi in code_ranges)
                                                     for p in pointers):
                                candidates.add((ref, table_offset, pointers))
                ref = binary.find(key, ref + 1, stop)
        position = binary.find(search, position + 1, offset + size)
    if len(candidates) == 1:
        return candidates.pop()
    return None, None, ()

targets = {"Assembly-CSharp.dll", "Assembly-CSharp-firstpass.dll"}
seen_types = set()
seen_methods = set()
files = [writer(filename, header) for filename, header in [
    ("assemblies.tsv", "assembly image_offset type_count method_count module_offset pointer_table_offset pointer_count mapped_methods"),
    ("types.tsv", "assembly namespace type type_index metadata_offset token method_count field_count"),
    ("methods.tsv", "assembly namespace type method metadata_offset token parameter_count native_va native_file_offset"),
    ("project-fields.tsv", "assembly namespace type field metadata_offset token"),
]]
assembly_writer, type_writer, method_writer, field_writer = (item[1] for item in files)
for image_index, image in enumerate(image_rows):
    name_index, assembly_index, first_type, type_count, *_ = image
    assert assembly_index == image_index
    assembly = name(name_index)
    method_ids = []
    type_ids = range(first_type, first_type + type_count)
    assert not seen_types.intersection(type_ids)
    seen_types.update(type_ids)
    for type_id in type_ids:
        row = type_rows[type_id]
        first_method = row[8]
        method_count = row[15]
        method_ids.extend(range(first_method, first_method + method_count))
    max_token = max((method_rows[i][6] & 0xffffff for i in method_ids), default=0)
    project = assembly in targets or assembly.startswith("Deepward.")
    module, table_offset, pointers = find_module(assembly, max_token) if project and max_token else (None, None, ())
    matches = 0
    for type_id in type_ids:
        row = type_rows[type_id]
        type_name, namespace = map(name, row[:2])
        first_field, first_method = row[7:9]
        method_count, _, field_count = row[15:18]
        token = row[-1]
        assert token >> 24 == 2
        type_writer.writerow([assembly, namespace, type_name, type_id,
                              hex(sections["typeDefinitions"][0] + type_id * struct.calcsize(type_format)),
                              hex(token), method_count, field_count])
        for method_id in range(first_method, first_method + method_count):
            method = method_rows[method_id]
            assert method[1] == type_id and method_id not in seen_methods
            seen_methods.add(method_id)
            token = method[6]
            assert token >> 24 == 6 and (token & 0xffffff) > 0
            pointer = pointers[(token & 0xffffff) - 1] if pointers else 0
            matches += bool(pointer)
            method_writer.writerow([assembly, namespace, type_name, name(method[0]),
                                    hex(sections["methods"][0] + method_id * struct.calcsize(method_format)),
                                    hex(token), method[-1], hex(pointer) if pointer else "",
                                    hex(raw(pointer)) if pointer else ""])
        if project:
            for field_id in range(first_field, first_field + field_count):
                field_name, _, field_token = field_rows[field_id]
                assert field_token >> 24 == 4
                field_writer.writerow([assembly, namespace, type_name, name(field_name),
                                       hex(sections["fields"][0] + field_id * struct.calcsize(f"<I{type_index}I")),
                                       hex(field_token)])
    assembly_writer.writerow([assembly, hex(sections["images"][0] + image_index * struct.calcsize(image_format)),
                              type_count, len(method_ids), hex(module) if module else "",
                              hex(table_offset) if table_offset else "", len(pointers), matches])
assert len(seen_types) == len(type_rows) and len(seen_methods) == len(method_rows)
for stream, _ in files:
    stream.close()

literal_base, literal_size, _ = sections["stringLiteralData"]
literal_offsets = [row[0] for row in table("stringLiteral", "<I")]
assert literal_offsets == sorted(literal_offsets) and literal_offsets[-1] <= literal_size
with (out / "managed-literals.jsonl").open("w") as stream:
    for index, (start, end) in enumerate(zip(literal_offsets, literal_offsets[1:] + [literal_size])):
        literal = data[literal_base + start:literal_base + end].decode("utf-8", errors="replace")
        print(json.dumps([index, hex(literal_base + start), literal], ensure_ascii=False), file=stream)

print(json.dumps({"version": version, "metadata_sections": sections,
                  "preferred_image_base": hex(base), "pe_sections_va_size_offset": pe_sections}, indent=2))
