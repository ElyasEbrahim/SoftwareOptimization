#!/usr/bin/env python3
"""Extract contiguous datasets from an ann-benchmarks HDF5 file using only the standard library.

Each dataset becomes a file holding <uint32 rows><uint32 cols> followed by little-endian values.
Float datasets get a .fbin suffix and integer datasets get .ibin. A manifest records each
dataset's shape, element type, and SHA-256.

Usage: python3 -I convert_hdf5.py <input.hdf5> <output_dir>
"""
import hashlib
import json
import os
import struct
import sys

SIGNATURE = b"\x89HDF\r\n\x1a\n"
MSG_DATASPACE, MSG_DATATYPE, MSG_LAYOUT = 0x01, 0x03, 0x08
MSG_CONTINUATION, MSG_SYMBOL_TABLE = 0x10, 0x11
CLASS_INT, CLASS_FLOAT = 0, 1
COPY_CHUNK = 16 * 1024 * 1024


class Reader:
    def __init__(self, path):
        self.file = open(path, "rb")
        self.size = os.fstat(self.file.fileno()).st_size

    def read(self, offset, count):
        self.file.seek(offset)
        data = self.file.read(count)
        if len(data) != count:
            raise ValueError(f"short read at offset {offset}")
        return data

    def uint(self, offset, count):
        return int.from_bytes(self.read(offset, count), "little")


def root_object_header(reader):
    head = reader.read(0, 96)
    if head[:8] != SIGNATURE:
        raise ValueError("not an HDF5 file")
    version = head[8]
    if version not in (0, 1):
        raise ValueError(f"unsupported superblock version {version}")
    if head[13] != 8 or head[14] != 8:
        raise ValueError("only 8-byte offsets and lengths are supported")
    addresses = 24 if version == 0 else 28
    root_entry = addresses + 32  # base, free-space, end-of-file, and driver addresses
    return struct.unpack_from("<Q", head, root_entry + 8)[0]


def messages(reader, address):
    """Yield (type, data_offset, size) from a version 1 object header."""
    if reader.uint(address, 1) != 1:
        raise ValueError("only version 1 object headers are supported")
    total = reader.uint(address + 2, 2)
    blocks = [(address + 16, reader.uint(address + 8, 4))]
    seen = 0
    while blocks and seen < total:
        start, length = blocks.pop(0)
        position, end = start, start + length
        while position + 8 <= end and seen < total:
            kind = reader.uint(position, 2)
            size = reader.uint(position + 2, 2)
            data = position + 8
            seen += 1
            if kind == MSG_CONTINUATION:
                blocks.append((reader.uint(data, 8), reader.uint(data + 8, 8)))
            elif kind != 0:
                yield kind, data, size
            position = data + size


def list_group(reader, address):
    """Return {name: object header address} for an old-style group."""
    table = next(((d, s) for k, d, s in messages(reader, address) if k == MSG_SYMBOL_TABLE), None)
    if table is None:
        raise ValueError("group has no symbol table")
    btree = reader.uint(table[0], 8)
    heap = reader.uint(table[0] + 8, 8)
    if reader.read(heap, 4) != b"HEAP":
        raise ValueError("bad local heap")
    heap_data = reader.uint(heap + 24, 8)
    entries = {}

    def name_at(offset):
        chars = bytearray()
        position = heap_data + offset
        while True:
            byte = reader.read(position, 1)
            if byte == b"\0":
                return chars.decode()
            chars += byte
            position += 1

    def read_symbol_node(address):
        if reader.read(address, 4) != b"SNOD":
            raise ValueError("bad symbol table node")
        for index in range(reader.uint(address + 6, 2)):
            entry = address + 8 + index * 40
            entries[name_at(reader.uint(entry, 8))] = reader.uint(entry + 8, 8)

    def walk(node):
        if reader.read(node, 4) != b"TREE" or reader.uint(node + 4, 1) != 0:
            raise ValueError("bad group B-tree node")
        level = reader.uint(node + 5, 1)
        for index in range(reader.uint(node + 6, 2)):
            child = reader.uint(node + 24 + index * 16 + 8, 8)
            if level > 0:
                walk(child)
            else:
                read_symbol_node(child)

    walk(btree)
    return entries


def describe_dataset(reader, address):
    shape, element, layout = None, None, None
    for kind, data, _size in messages(reader, address):
        if kind == MSG_DATASPACE:
            version, rank = reader.uint(data, 1), reader.uint(data + 1, 1)
            dims = data + (8 if version == 1 else 4)
            shape = [reader.uint(dims + 8 * i, 8) for i in range(rank)]
        elif kind == MSG_DATATYPE:
            type_class = reader.uint(data, 1) & 0x0F
            bits = reader.uint(data + 1, 1)
            element = {
                "class": type_class,
                "size": reader.uint(data + 4, 4),
                "big_endian": bool(bits & 1),
                "signed": bool(bits & 8) if type_class == CLASS_INT else None,
            }
        elif kind == MSG_LAYOUT:
            if reader.uint(data, 1) != 3 or reader.uint(data + 1, 1) != 1:
                raise ValueError("only contiguous version 3 layouts are supported")
            layout = (reader.uint(data + 2, 8), reader.uint(data + 10, 8))
    if shape is None or element is None or layout is None:
        return None
    return {"shape": shape, "element": element, "address": layout[0], "bytes": layout[1]}


def extract(reader, name, info, output_dir):
    shape, element = info["shape"], info["element"]
    if len(shape) != 2:
        raise ValueError(f"{name}: expected a 2-D dataset, found shape {shape}")
    if element["big_endian"] or element["size"] != 4:
        raise ValueError(f"{name}: expected little-endian 4-byte elements")
    if element["class"] not in (CLASS_INT, CLASS_FLOAT):
        raise ValueError(f"{name}: unsupported element class {element['class']}")
    expected = shape[0] * shape[1] * element["size"]
    if info["bytes"] != expected or info["address"] + expected > reader.size:
        raise ValueError(f"{name}: storage does not match its shape")

    suffix = "fbin" if element["class"] == CLASS_FLOAT else "ibin"
    path = os.path.join(output_dir, f"{name}.{suffix}")
    digest = hashlib.sha256()
    with open(path, "wb") as output:
        header = struct.pack("<II", shape[0], shape[1])
        output.write(header)
        digest.update(header)
        reader.file.seek(info["address"])
        remaining = expected
        while remaining:
            chunk = reader.file.read(min(COPY_CHUNK, remaining))
            if not chunk:
                raise ValueError(f"{name}: truncated data")
            output.write(chunk)
            digest.update(chunk)
            remaining -= len(chunk)
    return {
        "file": os.path.basename(path),
        "rows": shape[0],
        "cols": shape[1],
        "type": ("float32" if suffix == "fbin" else ("int32" if element["signed"] else "uint32")),
        "sha256": digest.hexdigest(),
    }


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, output_dir = sys.argv[1], sys.argv[2]
    os.makedirs(output_dir, exist_ok=True)
    reader = Reader(source)
    manifest = {"source": os.path.basename(source), "datasets": {}}
    for name, address in sorted(list_group(reader, root_object_header(reader)).items()):
        info = describe_dataset(reader, address)
        if info is None:
            print(f"skipping {name}: not a dataset")
            continue
        manifest["datasets"][name] = extract(reader, name, info, output_dir)
        entry = manifest["datasets"][name]
        print(f"{name}: {entry['rows']} x {entry['cols']} {entry['type']} -> {entry['file']}")
    with open(os.path.join(output_dir, "manifest.json"), "w") as output:
        json.dump(manifest, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
