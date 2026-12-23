# Packs a file (plain, or an .xz) as an .xz with no compression: LZMA2 "uncompressed" chunks, a 4 KiB dictionary, no check.
# The demo only reads models through its xz decompressor; this one costs little more than a copy to read, and
# needs no 64 MiB dictionary. usage: python3 store_xz.py in out.xz
import lzma, struct, sys, zlib


def vli(n):
    out = bytearray()
    while True:
        x = n & 0x7f; n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n:
            return bytes(out)


def crc(b):
    return struct.pack('<I', zlib.crc32(b) & 0xffffffff)


raw = open(sys.argv[1], 'rb').read()
if raw[:6] == b'\xfd7zXZ\0':
    raw = lzma.decompress(raw)
flags = b'\0\0'                                      # check: none
out = bytearray(b'\xfd7zXZ\0' + flags + crc(flags))
hdr = bytes([2, 0x00, 0x21, 0x01, 0x00]) + b'\0\0\0'  # 12 bytes: one filter, LZMA2, dictionary 4 KiB
hdr += crc(hdr)
data = bytearray()
for k in range(0, len(raw), 65536):
    chunk = raw[k:k + 65536]
    data += bytes([1 if k == 0 else 2]) + struct.pack('>H', len(chunk) - 1) + chunk
data += b'\0'
block = hdr + data
unpadded = len(block)
block += b'\0' * (-len(block) % 4)
out += block
index = b'\0' + vli(1) + vli(unpadded) + vli(len(raw))
index += b'\0' * (-len(index) % 4)
index += crc(index)
out += index
back = struct.pack('<I', len(index) // 4 - 1) + flags
out += crc(back) + back + b'YZ'
assert lzma.decompress(bytes(out)) == raw
open(sys.argv[2], 'wb').write(out)
print(f'{sys.argv[2]}: {len(out)} bytes ({len(raw)} uncompressed)')
