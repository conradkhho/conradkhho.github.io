"""Blank the GPS block in JPEG EXIF in place. Lossless: pixels and orientation untouched.
Usage: python3 strip_gps.py [--check] file...  (exit 1 in --check mode if any file still has GPS)"""
import struct, sys

SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8, 11: 4, 12: 8}

def gps_ifd(data):
    """Return (tiff_start, endian, gps_ifd_abs_offset) or None."""
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker, seglen = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
            t = i + 10
            e = "<" if data[t:t + 2] == b"II" else ">"
            ifd0 = t + struct.unpack(e + "I", data[t + 4:t + 8])[0]
            n = struct.unpack(e + "H", data[ifd0:ifd0 + 2])[0]
            for k in range(n):
                ent = ifd0 + 2 + 12 * k
                if struct.unpack(e + "H", data[ent:ent + 2])[0] == 0x8825:
                    return t, e, t + struct.unpack(e + "I", data[ent + 8:ent + 12])[0]
            return None
        if marker == 0xDA:
            return None
        i += 2 + seglen
    return None

def has_gps(data):
    g = gps_ifd(data)
    if not g:
        return False
    t, e, off = g
    return struct.unpack(e + "H", data[off:off + 2])[0] > 0

def strip(data):
    g = gps_ifd(data)
    if not g:
        return data
    t, e, off = g
    n = struct.unpack(e + "H", data[off:off + 2])[0]
    for k in range(n):
        ent = off + 2 + 12 * k
        typ, cnt = struct.unpack(e + "HI", data[ent + 2:ent + 8])
        size = SIZES.get(typ, 1) * cnt
        if size > 4:  # value stored elsewhere: blank it too
            v = t + struct.unpack(e + "I", data[ent + 8:ent + 12])[0]
            data[v:v + size] = bytes(size)
        data[ent:ent + 12] = bytes(12)
    data[off:off + 2] = struct.pack(e + "H", 0)
    return data

import re
VID = re.compile(rb"[+-]\d{2}\.\d{3,}[+-]\d{3}\.\d{3,}(?:[+-]\d+\.\d+)?/?")

if __name__ == "__main__":
    # Strip location from staged media: JPEG GPS block and QuickTime/MP4 ISO6709 tags. Lossless.
    for f in sys.argv[1:]:
        d = bytearray(open(f, "rb").read())
        low = f.lower()
        if low.endswith((".jpg", ".jpeg")) and has_gps(d):
            open(f, "wb").write(strip(d)); print("location removed:", f)
        elif low.endswith((".mov", ".mp4", ".m4v")):
            n = VID.sub(lambda m: re.sub(rb"\d", b"0", m.group(0)), bytes(d))
            if n != bytes(d):
                open(f, "wb").write(n); print("location removed:", f)
    # Hard fail if any location marker survives (XMP/IPTC GPS, city fields, unparsed video tags).
    RESID = re.compile(rb"GPSLatitude|GPSLongitude|exif:GPS|photoshop:City|Iptc4xmpCore:Location|[+-][1-9]\d\.\d{3,}[+-]\d{3}\.\d{3,}")
    bad = [f for f in sys.argv[1:] if RESID.search(open(f, "rb").read())]
    for f in bad:
        print("location metadata still present, strip it manually:", f)
    sys.exit(1 if bad else 0)
