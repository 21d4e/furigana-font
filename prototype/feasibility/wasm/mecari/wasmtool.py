# Small edits to a Wasm binary, section by section: rename import modules, keep some exports, set the memory's
# initial size, write a u32 into an active data segment. Enough for build.py; not a general tool.
import struct


def leb(b, i):
    r = s = 0
    while True:
        x = b[i]; i += 1; r |= (x & 0x7f) << s; s += 7
        if x < 0x80:
            return r, i


def uleb(n):
    out = bytearray()
    while True:
        x = n & 0x7f; n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n:
            return bytes(out)


def name(b, i):
    n, i = leb(b, i)
    return b[i:i + n].decode(), i + n


def enc_name(s):
    s = s.encode()
    return uleb(len(s)) + s


def limits(b, i):
    fl = b[i]; i += 1
    mn, i = leb(b, i)
    mx = None
    if fl & 1:
        mx, i = leb(b, i)
    return fl, mn, mx, i


def sections(b):
    assert b[:8] == b'\0asm\1\0\0\0'
    i, out = 8, []
    while i < len(b):
        sid = b[i]; sz, j = leb(b, i + 1)
        out.append([sid, b[j:j + sz]]); i = j + sz
    return out


def build(secs):
    return b'\0asm\1\0\0\0' + b''.join(bytes([sid]) + uleb(len(body)) + body for sid, body in secs)


def imports(body):
    """[(module, field, kind, desc_bytes)]"""
    n, i = leb(body, 0); out = []
    for _ in range(n):
        m, i = name(body, i); f, i = name(body, i); k = body[i]; i += 1; s = i
        if k == 0: _, i = leb(body, i)
        elif k == 1: i += 1; _, _, _, i = limits(body, i)
        elif k == 2: _, _, _, i = limits(body, i)
        elif k == 3: i += 2
        elif k == 4: i += 1; _, i = leb(body, i)
        out.append((m, f, k, body[s:i]))
    return out


def enc_imports(lst):
    return uleb(len(lst)) + b''.join(enc_name(m) + enc_name(f) + bytes([k]) + d for m, f, k, d in lst)


def exports(body):
    n, i = leb(body, 0); out = []
    for _ in range(n):
        f, i = name(body, i); k = body[i]; x, i = leb(body, i + 1)
        out.append((f, k, x))
    return out


def enc_exports(lst):
    return uleb(len(lst)) + b''.join(enc_name(f) + bytes([k]) + uleb(x) for f, k, x in lst)


def rename_import_modules(b, mapping):
    secs = sections(b)
    for s in secs:
        if s[0] == 2:
            s[1] = enc_imports([(mapping.get(m, m), f, k, d) for m, f, k, d in imports(s[1])])
    return build(secs)


def keep_exports(b, keep):
    secs = sections(b)
    for s in secs:
        if s[0] == 7:
            s[1] = enc_exports([e for e in exports(s[1]) if e[0] in keep])
    return build(secs)


def export_list(b):
    for sid, body in sections(b):
        if sid == 7:
            return exports(body)
    return []


def import_list(b):
    for sid, body in sections(b):
        if sid == 2:
            return imports(body)
    return []


def global_value(b, export_name):
    """The i32.const initial value of an exported global (defined, not imported)."""
    nimp = sum(1 for m, f, k, d in import_list(b) if k == 3)
    idx = next(x for f, k, x in export_list(b) if f == export_name and k == 3) - nimp
    for sid, body in sections(b):
        if sid == 6:
            n, i = leb(body, 0)
            for g in range(n):
                i += 2  # valtype, mut
                assert body[i] == 0x41
                v, i = leb(body, i + 1)
                assert body[i] == 0x0b; i += 1
                if g == idx:
                    return v
    raise KeyError(export_name)


def set_memory(b, pages, max_pages=None):
    """Sets the memory's initial size (and its maximum, if given), in pages."""
    secs = sections(b)
    for s in secs:
        if s[0] == 5:
            n, i = leb(s[1], 0); assert n == 1
            fl, mn, mx, _ = limits(s[1], i)
            if max_pages is not None:
                fl, mx = fl | 1, max_pages
            s[1] = uleb(1) + bytes([fl]) + uleb(pages) + (uleb(mx) if mx is not None else b'')
    return build(secs)


def memory_limits(b):
    for sid, body in sections(b):
        if sid == 5:
            fl, mn, mx, _ = limits(body, 1)
            return mn, mx


def patch_u32(b, addr, value):
    """Writes value at addr inside an active data segment (memory 0, i32.const offset). Returns the old value."""
    b = bytearray(b)
    i = 8
    while i < len(b):
        sid = b[i]; sz, j = leb(b, i + 1); end = j + sz
        if sid == 11:
            n, k = leb(b, j)
            for _ in range(n):
                fl, k = leb(b, k); assert fl == 0 and b[k] == 0x41
                off, k = leb(b, k + 1); assert b[k] == 0x0b; k += 1
                ln, k = leb(b, k)
                if off <= addr and addr + 4 <= off + ln:
                    old = struct.unpack_from('<I', b, k + addr - off)[0]
                    struct.pack_into('<I', b, k + addr - off, value)
                    return bytes(b), old
                k += ln
        i = end
    raise KeyError(addr)
