//! The dictionary section (tools/convert.py): surfaces sorted by UTF-8, front-coded in blocks of 16, each with
//! the id of its pronunciation list. Lists keep Mecari's encoding without the accents.

use crate::model::rd_u32;
use alloc::string::String;
use alloc::vec::Vec;

pub struct Dict<'a> {
    n_blocks: usize,
    blocks: &'a [u8],
    lists: &'a [u8],
    keys: &'a [u8],
    list_data: &'a [u8],
}

fn uleb(b: &[u8], o: &mut usize) -> usize {
    let (mut r, mut s) = (0usize, 0);
    loop {
        let x = b[*o];
        *o += 1;
        r |= ((x & 0x7f) as usize) << s;
        s += 7;
        if x < 0x80 {
            return r;
        }
    }
}

/// One part of an entry's pronunciation: the pronunciation, and the spelling it covers (may be empty).
#[derive(Clone, Debug, PartialEq)]
pub struct Part {
    pub pron: String,
    pub spelling: String,
}

fn symbol(out: &mut String, c: u8) {
    match c {
        4 => out.push('∅'),
        5 => out.push_str("sil-s"),
        6 => out.push_str("sil-m"),
        7 => out.push_str("sil-l"),
        8 => out.push('ー'),
        9..=71 => out.push(char::from_u32(0x3041 + (c as u32 - 9)).unwrap()),
        72..=94 => out.push(char::from_u32(0x3080 + (c as u32 - 72)).unwrap()),
        _ => {}
    }
}

impl<'a> Dict<'a> {
    pub fn new(b: &'a [u8]) -> Self {
        let n_blocks = rd_u32(b, 4) as usize;
        let n_lists = rd_u32(b, 8) as usize;
        let blocks = &b[12..12 + 4 * (n_blocks + 1)];
        let lists_at = 12 + 4 * (n_blocks + 1);
        let lists = &b[lists_at..lists_at + 4 * (n_lists + 1)];
        let keys_at = lists_at + 4 * (n_lists + 1);
        let key_len = rd_u32(blocks, 4 * n_blocks) as usize;
        let keys = &b[keys_at..keys_at + key_len];
        let list_data = &b[keys_at + key_len..];
        Dict { n_blocks, blocks, lists, keys, list_data }
    }

    fn block_first(&self, i: usize) -> &'a [u8] {
        let mut o = rd_u32(self.blocks, 4 * i) as usize;
        let n = uleb(self.keys, &mut o);
        &self.keys[o..o + n]
    }

    /// Calls `f(key, list_id)` for the keys of block `i`, in order, until it returns false.
    fn scan_block(&self, i: usize, buf: &mut Vec<u8>, mut f: impl FnMut(&[u8], usize) -> bool) {
        let mut o = rd_u32(self.blocks, 4 * i) as usize;
        let end = rd_u32(self.blocks, 4 * (i + 1)) as usize;
        buf.clear();
        let mut first = true;
        while o < end {
            if first {
                let n = uleb(self.keys, &mut o);
                buf.extend_from_slice(&self.keys[o..o + n]);
                o += n;
                first = false;
            } else {
                let shared = uleb(self.keys, &mut o);
                let n = uleb(self.keys, &mut o);
                buf.truncate(shared);
                buf.extend_from_slice(&self.keys[o..o + n]);
                o += n;
            }
            let id = uleb(self.keys, &mut o);
            if !f(buf, id) {
                return;
            }
        }
    }

    /// The last block whose first key is <= `q` (0 if none).
    fn block_for(&self, q: &[u8]) -> usize {
        let (mut lo, mut hi) = (0, self.n_blocks);
        while hi - lo > 1 {
            let mid = (lo + hi) / 2;
            if self.block_first(mid) <= q {
                lo = mid;
            } else {
                hi = mid;
            }
        }
        lo
    }

    /// Looks `q` up: Some(list id) if it is a key. Also says whether some key starts with `q`.
    pub fn lookup(&self, q: &[u8], buf: &mut Vec<u8>) -> (Option<usize>, bool) {
        let mut found = None;
        let mut has_prefix = false;
        let mut b = self.block_for(q);
        loop {
            let mut done = false;
            self.scan_block(b, buf, |k, id| {
                if k < q {
                    return true;
                }
                if k == q {
                    found = Some(id);
                    return true;
                }
                has_prefix = k.starts_with(q);
                done = true;
                false
            });
            if done || b + 1 >= self.n_blocks {
                break;
            }
            b += 1;
        }
        (found, has_prefix || found.is_some())
    }

    /// The keys that are prefixes of `text`, shortest first, as (byte length, list id). `cuts` are the byte
    /// offsets of the code point boundaries of `text` (after the first code point), so keys end on code points.
    pub fn prefix_search(&self, text: &[u8], cuts: &[usize], out: &mut Vec<(usize, usize)>, buf: &mut Vec<u8>) {
        out.clear();
        for &n in cuts {
            let (found, more) = self.lookup(&text[..n], buf);
            if let Some(id) = found {
                out.push((n, id));
            }
            if !more {
                break;
            }
        }
    }

    /// The entries of a list: each entry is its parts.
    pub fn entries(&self, id: usize) -> Vec<Vec<Part>> {
        let a = rd_u32(self.lists, 4 * id) as usize;
        let b = rd_u32(self.lists, 4 * (id + 1)) as usize;
        let enc = &self.list_data[a..b];
        let mut entries: Vec<Vec<Part>> = Vec::new();
        let mut parts: Vec<Part> = Vec::new();
        let mut cur = Part { pron: String::new(), spelling: String::new() };
        let mut spell: Vec<u8> = Vec::new();
        let mut in_spelling = false;
        let finish_part = |cur: &mut Part, spell: &mut Vec<u8>, parts: &mut Vec<Part>| {
            cur.spelling = String::from_utf8(core::mem::take(spell)).unwrap_or_default();
            parts.push(core::mem::replace(cur, Part { pron: String::new(), spelling: String::new() }));
        };
        for &c in enc {
            if c == 1 {
                finish_part(&mut cur, &mut spell, &mut parts);
                entries.push(core::mem::take(&mut parts));
                in_spelling = false;
            } else if c == 2 {
                finish_part(&mut cur, &mut spell, &mut parts);
                in_spelling = false;
            } else if c == 3 {
                in_spelling = true;
            } else if in_spelling {
                spell.push(c);
            } else {
                symbol(&mut cur.pron, c);
            }
        }
        if !enc.is_empty() {
            finish_part(&mut cur, &mut spell, &mut parts);
            entries.push(parts);
        }
        entries
    }
}
