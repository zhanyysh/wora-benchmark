"""Generate the 40 deterministic 192x192 PNG images used by both apps."""
import pathlib, struct, sys, zlib
N = 192
def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
def png(seed):
    state, rows = seed * 7919 + 1, bytearray()
    for y in range(N):
        rows.append(0)
        for x in range(N):
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            n = (state >> 16) & 31
            rows += bytes(((x + seed * 37 + n) & 255, (y + seed * 53 + n) & 255, ((x ^ y) + seed * 11 + n) & 255))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
for i in range(40):
    (out / f"img_{i:02d}.png").write_bytes(png(i))
