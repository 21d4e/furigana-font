"""Converts Mecari's readings model (mecari_readings.bin[.xz]) into the file the Rust analyzer reads.

    python3 convert.py mecari_readings.bin tools_dir out.bin

tools_dir holds dump_dict, dump_trie and gen_unicode (build_tools.sh). The output keeps Mecari's node scorer as it is (the
analyzer reads its flatbuffer, Elias-Fano keys and quantized weights directly) and re-encodes the parts the analyzer
would otherwise need marisa-trie, gloop and ICU for:

  FEAT  Mecari's node scorer (JapaneseFeatureExtractorData), byte for byte
  DICT  the dictionary: surfaces sorted by UTF-8, front-coded in blocks of 16, each with a pronunciation list id;
        the lists keep Mecari's encoding (1 between entries, 2 between parts, 3 before a part's spelling, 4..94
        symbols) without the accents
  UNIC  runs of (general category, script, flags) over all code points, from ICU
  NORM  the input normalization of single code points (NFKC for the blocks Mecari normalizes, NFC otherwise,
        and Mecari's replacements)
  COMP  compositions of kana with a following voiced or semi-voiced mark
  SUFX  the counter suffix rules (SuffixWordVerbalizerData), byte for byte
  SALI  the salient context tokens (番号, 丁目, ...), one per line, from the feature extractor's marisa trie
  MONY  the monetary data (JapaneseMonetaryDataBuffer) as text without the accents: a first line with the longest
        symbol in bytes; a line per currency, "C", ISO code, subunit type, eurozone legacy (0/1), then the unit
        pronunciations with and without the country and the subunit pronunciations with and without it ("-" for
        none; parts separated by spaces); then a line per symbol, "F" (from the symbols trie) or "R" (from the
        reverse symbols trie, key turned back), the symbol, its currency's line number and its verbalization type
  TZON  the time zones (TimeZoneDataBuffer) as text without the accents: a line per symbol of the trie (JST, UTC, ...),
        the symbol, then the reading's parts and their spellings, each list separated by spaces ("-" for none)

Layout: b'MRS1', u32 section count, then (4-byte name, u32 offset, u32 length) per section; sections are 8-byte
aligned.
"""
import lzma
import os
import struct
import subprocess
import sys
import tempfile


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def i32(b, o): return struct.unpack_from('<i', b, o)[0]
def root(b, o=0): return o + u32(b, o)


def field(b, t, i):
    vt = t - i32(b, t)
    vl = struct.unpack_from('<H', b, vt)[0]
    if 4 + 2 * i >= vl:
        return None
    off = struct.unpack_from('<H', b, vt + 4 + 2 * i)[0]
    return t + off if off else None


def table(b, t, i):
    p = field(b, t, i)
    return None if p is None else p + u32(b, p)


def vec(b, t, i):
    p = field(b, t, i)
    if p is None:
        return None
    v = p + u32(b, p)
    return v + 4, u32(b, v)


# What the analyzer knows of the model's format: the tables it reads, with how many fields each had when it was written,
# and the feature extractor's version (the features differ from version to version).
FIELDS = {'analyzer': 2, 'lattice populator': 8, 'node scorer': 2, 'feature extractor config': 3}
FEATURE_VERSION = 3


def check_format(tables, version):
    """Stops at a model in a format the analyzer was not written for: it would run, and read wrong."""
    new = []
    for name, (b, t) in tables.items():
        vt = t - i32(b, t)
        n = (struct.unpack_from('<H', b, vt)[0] - 4) // 2
        if n > FIELDS[name]:
            new.append(f'{name} has {n} fields, the analyzer knows {FIELDS[name]}')
    if version != FEATURE_VERSION:
        new.append(f'feature extractor version {version}, the analyzer knows {FEATURE_VERSION}')
    if new:
        raise SystemExit('the model has a new format; the analyzer has to follow it first:\n  ' + '\n  '.join(new))


def uleb(n):
    out = bytearray()
    while True:
        x = n & 0x7f
        n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n:
            return bytes(out)


# Mecari's input normalization: replacements applied after NFKC/NFC (input_normalization.cc).
REPLACEMENTS = {
    0x3378: 'dm²', 0x3379: 'dm³', 0x339F: 'mm²', 0x33A0: 'cm²', 0x33A1: 'm²', 0x33A2: 'km²', 0x33A3: 'mm³',
    0x33A4: 'cm³', 0x33A5: 'm³', 0x33A6: 'km³', 0x33A8: 'm/s²', 0x33AF: 'rad/s²',
    0x200E: '', 0x200F: '', 0x202A: '', 0x202B: '', 0x202C: '', 0x202D: '', 0x202E: '', 0x2066: '', 0x2067: '',
    0x2068: '', 0x2069: '', 0x00B4: "'", 0x2018: "'", 0x2019: "'", 0x201A: "'", 0x201B: "'",
    0x2010: '-', 0x2011: '-', 0x2012: '-', 0x2013: '-', 0x2014: '-', 0x2015: '-', 0x2212: '-', 0x2E3A: '-',
    0x2E3B: '-', 0xFE63: '-', 0xFF0D: '-', 0x00AD: '', 0x2060: '', 0xFA11: '崎',
}


def string(b, t, i):
    f = field(b, t, i)
    if f is None:
        return None
    v = f + u32(b, f)
    return b[v + 4:v + 4 + u32(b, v)].decode()


def monetary(b, mo, tools, tmp):
    def pron(t, i):
        s = string(b, t, i)
        if s is None:
            return '-'
        return ' '.join(part.split('_')[0] for part in s.split(' ') if part)
    def scalar(t, i, fmt):
        f = field(b, t, i)
        return struct.unpack_from(fmt, b, f)[0] if f is not None else 0
    lines = ['%d' % scalar(mo, 5, '<H')]
    cs, cn = vec(b, mo, 0)
    for k in range(cn):
        t = cs + 4 * k
        t += u32(b, t)
        lines.append('\t'.join(['C', string(b, t, 0), str(scalar(t, 1, '<B')), str(scalar(t, 6, '<B'))] +
                               [pron(t, i) for i in (2, 3, 4, 5)]))
    for tag, sym_i, trie_i in (('F', 1, 2), ('R', 3, 4)):
        ss, sn = vec(b, mo, sym_i)
        ts, tn = vec(b, mo, trie_i)
        tp = os.path.join(tmp, 'symbols.trie')
        open(tp, 'wb').write(b[ts:ts + tn])
        keys = subprocess.run([os.path.join(tools, 'dump_trie'), '-i', tp], check=True, capture_output=True).stdout
        for line in keys.split(b'\n'):
            if not line:
                continue
            kid, key = line.split(b'\t', 1)
            if tag == 'R':
                key = key[::-1]
            cur, vt = struct.unpack_from('<HB', b, ss + 4 * int(kid))  # struct CurrencySymbol: u16, u8, padding
            lines.append('%s\t%s\t%d\t%d' % (tag, key.decode(), cur, vt))
    return ('\n'.join(lines) + '\n').encode()


def strings(b, t, i):
    v = vec(b, t, i)
    if v is None:
        return None
    out = []
    for k in range(v[1]):
        p = v[0] + 4 * k
        p += u32(b, p)
        out.append(b[p + 4:p + 4 + u32(b, p)].decode())
    return out


def time_zones(b, tz, tools, tmp):
    es, en = vec(b, tz, 0)
    entries = []
    for k in range(en):
        t = es + 4 * k
        t += u32(b, t)
        verb = [x.split('_')[0] for x in (strings(b, t, 0) or [])]
        spell = strings(b, t, 1) or []
        assert all(' ' not in x and '\t' not in x for x in verb + spell)
        entries.append((' '.join(verb) or '-', ' '.join(spell) or '-'))
    ts, tn = vec(b, tz, 1)
    tp = os.path.join(tmp, 'time_zones.trie')
    open(tp, 'wb').write(b[ts:ts + tn])
    keys = subprocess.run([os.path.join(tools, 'dump_trie'), '-i', tp], check=True, capture_output=True).stdout
    lines = []
    for line in keys.split(b'\n'):
        if line:
            kid, key = line.split(b'\t', 1)
            lines.append('%s\t%s\t%s' % ((key.decode(),) + entries[int(kid)]))
    return ('\n'.join(lines) + '\n').encode()


def main(model_path, tools, out_path):
    b = open(model_path, 'rb').read()
    if b[:6] == b'\xfd7zXZ\x00':
        b = lzma.decompress(b)
    r = root(b)
    lp_s, _ = vec(b, r, 0)
    ns_s, ns_n = vec(b, r, 1)
    lp = root(b, lp_s)
    ns = root(b, ns_s)
    cfg = table(b, ns, 0)
    v = field(b, cfg, 2)
    check_format({'analyzer': (b, r), 'lattice populator': (b, lp), 'node scorer': (b, ns),
                  'feature extractor config': (b, cfg)}, u32(b, v) if v else 0)
    ds, _ = vec(b, lp, 5)
    d = root(b, ds)
    elt, pd = table(b, d, 0), table(b, d, 1)
    sa = table(b, pd, 1)
    parts = [vec(b, elt, 0), vec(b, pd, 0), (field(b, sa, 0), 16), vec(b, sa, 1)]

    # SUFX: the counter suffix rules (lattice populator config field 1, a nested flatbuffer), as they are
    sx_s, sx_n = vec(b, lp, 1)
    sufx_sec = b[sx_s:sx_s + sx_n]
    # the salient context tokens: the feature extractor config's field 1, a marisa trie
    tr_s, tr_n = vec(b, cfg, 1)
    # the monetary data: the lattice populator config's field 3, a nested flatbuffer
    mo_s, _ = vec(b, lp, 3)
    mo = root(b, mo_s)
    # the time zones: the lattice populator config's field 4, a nested flatbuffer
    tz_s, _ = vec(b, lp, 4)
    tz = root(b, tz_s)

    with tempfile.TemporaryDirectory() as tmp:
        tp = os.path.join(tmp, 'salient.trie')
        open(tp, 'wb').write(b[tr_s:tr_s + tr_n])
        sali_sec = subprocess.run([os.path.join(tools, 'dump_trie'), tp], check=True, capture_output=True).stdout
        mony_sec = monetary(b, mo, tools, tmp)
        tzon_sec = time_zones(b, tz, tools, tmp)
        mp, op = os.path.join(tmp, 'model.bin'), os.path.join(tmp, 'offsets.txt')
        open(mp, 'wb').write(b)
        open(op, 'w').write(''.join('%d %d\n' % p for p in parts))
        dump = subprocess.run([os.path.join(tools, 'dump_dict'), mp, op], check=True, capture_output=True).stdout
        subprocess.run([os.path.abspath(os.path.join(tools, 'gen_unicode'))], check=True, cwd=tmp)
        runs = open(os.path.join(tmp, 'runs.tsv')).read().split('\n')
        norm = open(os.path.join(tmp, 'norm.tsv'), encoding='utf-8').read().split('\n')
        comp = open(os.path.join(tmp, 'compose.tsv')).read().split('\n')

    # DICT
    entries = []
    for line in dump.split(b'\n'):
        if line:
            s, h = line.split(b'\t')
            entries.append((s, bytes.fromhex(h.decode())))
    entries.sort()
    list_ids, lists = {}, []
    for _, enc in entries:
        if enc not in list_ids:
            list_ids[enc] = len(lists)
            lists.append(enc)
    keys = bytearray()
    block_offs = []
    for i, (s, enc) in enumerate(entries):
        if i % 16 == 0:
            block_offs.append(len(keys))
            keys += uleb(len(s)) + s
        else:
            prev = entries[i - 1][0]
            n = 0
            while n < min(len(s), len(prev)) and s[n] == prev[n]:
                n += 1
            keys += uleb(n) + uleb(len(s) - n) + s[n:]
        keys += uleb(list_ids[enc])
    block_offs.append(len(keys))
    list_data = bytearray()
    list_offs = []
    for enc in lists:
        list_offs.append(len(list_data))
        list_data += enc
    list_offs.append(len(list_data))
    dict_sec = struct.pack('<III', len(entries), len(block_offs) - 1, len(lists))
    dict_sec += struct.pack('<%dI' % len(block_offs), *block_offs)
    dict_sec += struct.pack('<%dI' % len(list_offs), *list_offs)
    dict_sec += bytes(keys) + bytes(list_data)

    # UNIC
    unic = bytearray()
    for line in runs:
        if line:
            c, g, s, f = map(int, line.split('\t'))
            unic += struct.pack('<IBBBx', c, g, s, f)

    # NORM: code point -> replacement, sorted
    nmap = {}
    for line in norm:
        if line:
            c, rep = line.split('\t', 1) if '\t' in line else (line, '')
            nmap[int(c)] = rep
    for c, rep in REPLACEMENTS.items():
        # the replacements apply to the normalized text; a code point that normalizes to one of them maps on
        nmap[c] = rep
    for c in list(nmap):
        rep = nmap[c]
        if len(rep) == 1 and ord(rep) in REPLACEMENTS:
            nmap[c] = REPLACEMENTS[ord(rep)]
    norm_sec = bytearray(struct.pack('<I', len(nmap)))
    data = bytearray()
    idx = bytearray()
    for c in sorted(nmap):
        rep = nmap[c].encode()
        assert len(data) < 65536
        idx += struct.pack('<IHH', c, len(data), len(rep))
        data += rep
    norm_sec += idx + data

    # COMP
    comp_sec = bytearray()
    for line in comp:
        if line:
            comp_sec += struct.pack('<III', *map(int, line.split('\t')))

    sections = [(b'FEAT', b[ns_s:ns_s + ns_n]), (b'DICT', dict_sec), (b'UNIC', bytes(unic)),
                (b'NORM', bytes(norm_sec)), (b'COMP', bytes(comp_sec)), (b'SUFX', bytes(sufx_sec)),
                (b'SALI', sali_sec), (b'MONY', mony_sec), (b'TZON', tzon_sec)]
    head = 8 + 12 * len(sections)
    off = (head + 7) & ~7
    table_bytes, body = bytearray(), bytearray()
    for name, sec in sections:
        pad = (-(off + len(body))) % 8
        body += b'\0' * pad
        table_bytes += name + struct.pack('<II', off + len(body), len(sec))
        body += sec
    out = b'MRS1' + struct.pack('<I', len(sections)) + table_bytes
    out += b'\0' * (off - len(out)) + body
    open(out_path, 'wb').write(out)
    for name, sec in sections:
        print(name.decode(), len(sec))
    print('total', len(out), 'surfaces', len(entries), 'lists', len(lists))


if __name__ == '__main__':
    main(*sys.argv[1:])
