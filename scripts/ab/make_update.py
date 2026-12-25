#!/usr/bin/env python3
"""Turns a slot image (the pedal's root file system, ext4) into a full system update the pedal can fetch in parts:

    NAME.idx   what the image is made of: a hash of every 4 KiB block (first 8 bytes of SHA-256) and where each
               256 KiB chunk sits in the pack; zlib-compressed
    NAME.pack.000, .001, ...
               the pack: the chunks, each xz-compressed on its own (an all-zero chunk isn't stored, a repeated one
               once), cut into parts of 1 GiB (GitHub takes files under 2 GB). The pedal reads the parts as one file.
    NAME.json  the manifest (format, version, image size and SHA-256, the files' sizes and SHA-256, the updater)

The pedal (pso-sysupdate) builds the new system in its other slot from blocks it already has (the running slot
holds most of them, wherever they sit) and downloads only the chunks with something new, with HTTP range requests.
Every block is checked against its hash and the whole slot against the image's SHA-256 before it is started.

    make_update.py IMAGE OUTDIR --name pso-system-rt --run N --variant rt --version v0.2.N --updater FILE
                   [--part-size BYTES]
The manifest is signed afterwards (CI: openssl pkeyutl, NAME.json.sig), like the quick updates.
"""
import argparse
import hashlib
import json
import lzma
import os
import struct
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor

BLOCK = 4096
CHUNK_BLOCKS = 64
CHUNK = BLOCK * CHUNK_BLOCKS
MAGIC = b"PSOIDX1\0"
FORMAT = 2                  # 2: the pack in parts (format 1 had one NAME.pack)
PART_SIZE = 1 << 30


class Parts:
    """Writes one long stream into NAME.pack.000, .001, ... of PART_SIZE bytes each (the last one shorter)."""

    def __init__(self, outdir, name, part_size):
        self.outdir, self.name, self.part_size = outdir, name, part_size
        self.parts, self.f, self.total = [], None, 0
        self.whole = hashlib.sha256()

    def _open(self):
        path = os.path.join(self.outdir, "%s.pack.%03d" % (self.name, len(self.parts)))
        self.f = open(path, "wb")
        self.parts.append({"name": os.path.basename(path), "size": 0, "h": hashlib.sha256()})

    def write(self, blob):
        self.whole.update(blob)
        self.total += len(blob)
        while blob:
            if self.f is None or self.parts[-1]["size"] >= self.part_size:
                if self.f:
                    self.f.close()
                self._open()
            room = self.part_size - self.parts[-1]["size"]
            piece, blob = blob[:room], blob[room:]
            self.f.write(piece)
            self.parts[-1]["size"] += len(piece)
            self.parts[-1]["h"].update(piece)

    def close(self):
        if self.f:
            self.f.close()
        if not self.parts:                     # an image of zeros only: one empty part, so there is a pack
            self._open()
            self.f.close()
        return {"size": self.total, "sha256": self.whole.hexdigest(), "part_size": self.part_size,
                "parts": [{"name": p["name"], "size": p["size"], "sha256": p["h"].hexdigest()} for p in self.parts]}


def block_hash(b):
    return hashlib.sha256(b).digest()[:8]


def _compress(data):
    return lzma.compress(data, preset=6)


def build(image, outdir, name, workers=None, part_size=PART_SIZE):
    size = os.path.getsize(image)
    if size % BLOCK:
        sys.exit("the image size is not a multiple of 4 KiB")
    nblocks = size // BLOCK
    nchunks = (nblocks + CHUNK_BLOCKS - 1) // CHUNK_BLOCKS
    hashes = bytearray()
    table = []                 # (pack offset, length) per chunk; length 0 = all zeros
    seen = {}                  # chunk content hash -> (offset, length)
    whole = hashlib.sha256()
    zero = bytes(CHUNK)
    offset = 0
    pack = Parts(outdir, name, part_size)
    with open(image, "rb") as src, ProcessPoolExecutor(workers) as pool:
        pending = []

        def flush():
            nonlocal offset
            for key, fut in pending:
                if fut is None:
                    table.append(seen[key])
                    continue
                blob = fut.result()
                pack.write(blob)
                seen[key] = (offset, len(blob))
                table.append(seen[key])
                offset += len(blob)
            pending.clear()

        queued = set()
        for c in range(nchunks):
            data = src.read(CHUNK)
            whole.update(data)
            for i in range(0, len(data), BLOCK):
                hashes += block_hash(data[i:i + BLOCK])
            if data == zero[:len(data)]:
                pending.append((b"zero", None))
                seen.setdefault(b"zero", (0, 0))
                continue
            key = hashlib.sha256(data).digest()
            if key in seen or key in queued:
                pending.append((key, None))
                continue
            queued.add(key)
            pending.append((key, pool.submit(_compress, data)))
            if len(pending) >= 256:
                flush()
                queued.clear()
        flush()
    pack_info = pack.close()
    head = MAGIC + struct.pack("<IIQII", BLOCK, CHUNK_BLOCKS, size, nchunks, nblocks)
    body = b"".join(struct.pack("<QI", o, n) for o, n in table) + bytes(hashes)
    idx = zlib.compress(head + body, 9)
    idx_path = os.path.join(outdir, name + ".idx")
    with open(idx_path, "wb") as f:
        f.write(idx)
    return {"image_size": size, "image_sha256": whole.hexdigest(),
            "index": file_entry(idx_path), "pack": pack_info,
            "chunks": nchunks}


def file_entry(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return {"name": os.path.basename(path), "size": os.path.getsize(path), "sha256": h.hexdigest()}


def parse_index(raw):
    """(block size, chunk blocks, image size, [(offset, length)], block hashes as bytes). Shared with the pedal."""
    data = zlib.decompress(raw)
    if data[:8] != MAGIC:
        raise ValueError("not a piStompOrange update index")
    block, cblocks, size, nchunks, nblocks = struct.unpack_from("<IIQII", data, 8)
    pos = 8 + struct.calcsize("<IIQII")
    table = [struct.unpack_from("<QI", data, pos + 12 * i) for i in range(nchunks)]
    pos += 12 * nchunks
    hashes = data[pos:pos + 8 * nblocks]
    if len(hashes) != 8 * nblocks or nblocks != size // block:
        raise ValueError("the update index is cut short")
    return block, cblocks, size, table, hashes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("outdir")
    ap.add_argument("--name", required=True)
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--commit", default="")
    ap.add_argument("--updater", required=True, help="pso-sysupdate, which the pedal runs to install this")
    ap.add_argument("--min-slot", type=int, default=0, help="smallest slot (bytes) the image fits")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--part-size", type=int, default=PART_SIZE, help="bytes a pack part (the tests use small ones)")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    for f in os.listdir(a.outdir):             # parts from an earlier, bigger build would be left behind
        if f.startswith(a.name + ".pack"):
            os.remove(os.path.join(a.outdir, f))
    info = build(a.image, a.outdir, a.name, a.workers, a.part_size)
    upd = os.path.join(a.outdir, "pso-sysupdate")
    if os.path.abspath(a.updater) != os.path.abspath(upd):
        with open(a.updater, "rb") as s, open(upd, "wb") as d:
            d.write(s.read())
    manifest = {"format": FORMAT, "kind": "system", "variant": a.variant, "run": a.run, "version": a.version,
                "commit": a.commit, "block": BLOCK, "chunk_blocks": CHUNK_BLOCKS,
                "image_size": info["image_size"], "image_sha256": info["image_sha256"],
                "min_slot": max(a.min_slot, info["image_size"]),
                "index": info["index"], "pack": info["pack"], "updater": file_entry(upd)}
    with open(os.path.join(a.outdir, a.name + ".json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    print(json.dumps({"pack_mb": round(info["pack"]["size"] / 1e6, 1), "parts": len(info["pack"]["parts"]),
                      "index_kb": round(info["index"]["size"] / 1e3),
                      "image_mb": round(info["image_size"] / 1e6, 1)}))


if __name__ == "__main__":
    main()
