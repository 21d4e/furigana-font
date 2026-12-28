//! The analyzer: Mecari's JapaneseAnalyzerWithLinearNodeScorer for the readings model, with numbers, counter
//! suffixes, money, times, ratios, dates and fractions, without the parts this core leaves out (base-prefixed
//! numbers, URLs, transliteration of foreign words; README.md).
//!
//! Sources followed: japanese_lattice_populator.{h,cc} (nodes), japanese_feature_extractor.h (features),
//! base_japanese_lattice.h and subako_nlp's text_lattice (longest nodes, constraints, deletion), viterbi_decoder.h,
//! semiotic/japanese_semiotic_populator.h (AddOrUpdate, Finish), counter_suffix/japanese_apply_number_suffix.h.

use crate::dict::{Dict, Part};
use crate::model::Scorer;
use crate::semiotic as sm;
use crate::suffix::Verbalizer;
use crate::unicode::*;
use alloc::string::String;
use alloc::vec;
use alloc::vec::Vec;
use core::fmt::Write;

pub struct Node {
    /// Code point offsets: `begin` includes leading white space (Mecari's begin()), `sbegin` is where the surface
    /// starts, `end` is exclusive.
    pub begin: u32,
    pub sbegin: u32,
    pub end: u32,
    pub parts: Vec<Part>,
    pub unk: bool,
    pub lseq: bool,
    /// Mecari's prev_constraints: if not empty (and not as many as the nodes ending at `begin`), the only nodes
    /// that may precede this one.
    pub cons: Vec<u32>,
    /// The semiotic type (semiotic::NONE for none).
    pub sem: u8,
    /// Mecari's COUNTER_SANDHI_NUM / COUNTER_SANDHI_SUF attributes.
    pub cnt_num: bool,
    pub cnt_suf: bool,
    /// Deleted from the lattice.
    pub dead: bool,
    pub score: f32,
    back: f32,
    prev: i32, // -1: none (unreachable), -2: BOS
}

pub struct Token {
    pub surface: String,
    pub parts: Vec<Part>,
    /// Where the word is in the input, in characters: the surface is normalized (and white space between words
    /// is dropped), so it may not be the input's characters one for one.
    pub begin: u32,
    pub end: u32,
}

struct Text {
    cps: Vec<u32>,
    s: String,
    off: Vec<usize>,
    cats: Vec<u8>, // Mecari's categories, plus a General_Other sentinel at n
    props: Vec<Props>,
}

impl Text {
    fn n(&self) -> u32 {
        self.cps.len() as u32
    }
    fn slice(&self, a: u32, b: u32) -> &str {
        &self.s[self.off[a as usize]..self.off[b as usize]]
    }
    fn is_ws(&self, i: u32) -> bool {
        self.cats[i as usize] == CAT_WHITE_SPACE
    }
    fn skip_ws(&self, mut i: u32) -> u32 {
        while i < self.n() && self.is_ws(i) {
            i += 1;
        }
        i
    }
    fn last_preceding_space(&self, pos: u32) -> u32 {
        let mut i = pos as i64 - 1;
        while i >= 0 {
            if !self.is_ws(i as u32) {
                return i as u32 + 1;
            }
            i -= 1;
        }
        0
    }
}

struct Lattice {
    nodes: Vec<Node>,
    begin_nodes: Vec<Vec<u32>>,
    end_nodes: Vec<Vec<u32>>,
    longest_begin: Vec<i32>,
    longest_end: Vec<i32>,
}

impl Lattice {
    fn new(n: u32) -> Self {
        let m = n as usize + 1;
        Lattice {
            nodes: Vec::new(),
            begin_nodes: vec![Vec::new(); m],
            end_nodes: vec![Vec::new(); m],
            longest_begin: vec![-1; m],
            longest_end: vec![-1; m],
        }
    }
    fn insert(&mut self, begin: u32, sbegin: u32, end: u32, parts: Vec<Part>) -> u32 {
        let id = self.nodes.len() as u32;
        self.nodes.push(Node {
            begin,
            sbegin,
            end,
            parts,
            unk: false,
            lseq: false,
            cons: Vec::new(),
            sem: 0,
            cnt_num: false,
            cnt_suf: false,
            dead: false,
            score: 0.0,
            back: 0.0,
            prev: -1,
        });
        self.begin_nodes[begin as usize].push(id);
        self.end_nodes[end as usize].push(id);
        let lb = self.longest_begin[begin as usize];
        if lb < 0 || self.nodes[lb as usize].end < end {
            self.longest_begin[begin as usize] = id as i32;
        }
        let le = self.longest_end[end as usize];
        if le < 0 || self.nodes[le as usize].begin > begin {
            self.longest_end[end as usize] = id as i32;
        }
        id
    }
    /// CloneNode: the same span, surface, attributes, semiotic type and parts; no constraints.
    fn clone_node(&mut self, id: u32) -> u32 {
        let o = &self.nodes[id as usize];
        let (b, sb, e, parts) = (o.begin, o.sbegin, o.end, o.parts.clone());
        let (unk, lseq, sem, cn, cs) = (o.unk, o.lseq, o.sem, o.cnt_num, o.cnt_suf);
        let c = self.insert(b, sb, e, parts);
        let n = &mut self.nodes[c as usize];
        n.unk = unk;
        n.lseq = lseq;
        n.sem = sem;
        n.cnt_num = cn;
        n.cnt_suf = cs;
        c
    }
    fn fully_connected(&self, id: u32) -> bool {
        let n = &self.nodes[id as usize];
        n.cons.is_empty() || n.cons.len() == self.end_nodes[n.begin as usize].len()
    }
    /// prev_nodes: the nodes that have an edge into `id` (without BOS).
    fn prev_nodes(&self, id: u32) -> Vec<u32> {
        if self.fully_connected(id) {
            self.end_nodes[self.nodes[id as usize].begin as usize].clone()
        } else {
            self.nodes[id as usize].cons.clone()
        }
    }
    fn has_edge(&self, l: u32, r: u32) -> bool {
        self.fully_connected(r) || self.nodes[r as usize].cons.contains(&l)
    }
    /// has_prev_node, with BOS ending at 0.
    fn has_prev(&self, id: u32) -> bool {
        let n = &self.nodes[id as usize];
        !n.cons.is_empty() || n.begin == 0 || !self.end_nodes[n.begin as usize].is_empty()
    }
    /// has_next_node, with EOS beginning at the end of the text.
    fn has_next(&self, id: u32) -> bool {
        let e = self.nodes[id as usize].end as usize;
        e + 1 == self.begin_nodes.len() || self.begin_nodes[e].iter().any(|&r| self.has_edge(id, r))
    }
    fn add_constraint(&mut self, l: u32, r: u32) {
        let c = &mut self.nodes[r as usize].cons;
        if !c.contains(&l) {
            c.push(l);
        }
    }
    fn optimize_constraints(&mut self, r: u32) {
        let b = self.nodes[r as usize].begin as usize;
        if self.nodes[r as usize].cons.len() == self.end_nodes[b].len() {
            self.nodes[r as usize].cons.clear();
        }
    }
    /// DeleteNodes, with Mecari's updates of the longest nodes: the first node with the largest end at a begin,
    /// and the first node with the largest begin (the shortest) at an end.
    fn delete(&mut self, ids: &[u32]) {
        if ids.is_empty() {
            return;
        }
        let mut begins = Vec::new();
        let mut ends = Vec::new();
        for &id in ids {
            let n = &mut self.nodes[id as usize];
            n.dead = true;
            if !begins.contains(&n.begin) {
                begins.push(n.begin);
            }
            if !ends.contains(&n.end) {
                ends.push(n.end);
            }
        }
        for b in begins {
            let v = core::mem::take(&mut self.begin_nodes[b as usize]);
            let v: Vec<u32> = v.into_iter().filter(|&x| !self.nodes[x as usize].dead).collect();
            let mut best = -1i32;
            for &x in &v {
                if best < 0 || self.nodes[x as usize].end > self.nodes[best as usize].end {
                    best = x as i32;
                }
            }
            self.longest_begin[b as usize] = best;
            self.begin_nodes[b as usize] = v;
        }
        for e in ends {
            let v = core::mem::take(&mut self.end_nodes[e as usize]);
            let v: Vec<u32> = v.into_iter().filter(|&x| !self.nodes[x as usize].dead).collect();
            let mut best = -1i32;
            for &x in &v {
                if best < 0 || self.nodes[x as usize].begin > self.nodes[best as usize].begin {
                    best = x as i32;
                }
            }
            self.longest_end[e as usize] = best;
            self.end_nodes[e as usize] = v;
        }
    }
}

fn is_special_pron(p: &str) -> bool {
    p == "∅" || p == "*" || p.starts_with("sil-")
}

fn concat_pron(parts: &[Part]) -> String {
    let mut s = String::new();
    for p in parts {
        s.push_str(&p.pron);
    }
    s
}

/// The pronunciation Mecari's features use: the single part's, or the parts joined by spaces.
fn pron_for_features(parts: &[Part]) -> String {
    if parts.len() == 1 {
        return parts[0].pron.clone();
    }
    let mut s = String::new();
    for (i, p) in parts.iter().enumerate() {
        if i > 0 {
            s.push(' ');
        }
        s.push_str(&p.pron);
    }
    s
}

fn is_kana_cp(c: u32, p: Props) -> bool {
    c == 'ー' as u32 || p.script == SC_KATAKANA || p.script == SC_HIRAGANA
}

/// Mecari's KanaToHiraganaReading (japanese_util.cc).
fn kana_to_hiragana_reading(s: &str) -> String {
    let mut t = String::from(s);
    for (a, b) in [
        ("ㇰ", "く"), ("ㇱ", "し"), ("ㇲ", "す"), ("ㇳ", "と"), ("ㇴ", "ぬ"), ("ㇵ", "は"), ("ㇶ", "ひ"), ("ㇷ゚", "ぷ"),
        ("ㇷ", "ふ"), ("ㇸ", "へ"), ("ㇹ", "ほ"), ("ㇺ", "む"), ("ㇻ", "ら"), ("ㇼ", "り"), ("ㇽ", "る"), ("ㇾ", "れ"),
        ("ㇿ", "ろ"), ("ヵ", "か"), ("セ゚", "せ"), ("ツ゚", "とぅ"), ("ト゚", "とぅ"), ("ヶ", "か"), ("ゕ", "か"),
        ("ゖ", "け"),
    ] {
        if t.contains(a) {
            t = t.replace(a, b);
        }
    }
    t.chars()
        .map(|c| {
            let u = c as u32;
            if (0x30A1..=0x30F6).contains(&u) {
                char::from_u32(u - 0x60).unwrap()
            } else {
                c
            }
        })
        .collect()
}

fn kana_boundary_allowed(c1: u32, c2: u32) -> bool {
    let ch = |c: char| c as u32;
    let invalid_kana = |w: u32| {
        [ch('ぁ'), ch('ぃ'), ch('ぅ'), ch('ぇ'), ch('ぉ'), ch('ゃ'), ch('ゅ'), ch('ょ'), ch('ゎ'), ch('ー')].contains(&w)
    };
    let invalid_kata = |w: u32| {
        [ch('ァ'), ch('ィ'), ch('ゥ'), ch('ェ'), ch('ォ'), ch('ャ'), ch('ュ'), ch('ョ'), ch('ヮ'), ch('ー')].contains(&w)
    };
    let is_kana = |w: u32| (ch('ぁ')..=ch('ゖ')).contains(&w) || w == ch('ー');
    let is_kata = |w: u32| (ch('ァ')..=ch('ヺ')).contains(&w) || w == ch('ー');
    !((is_kana(c1) && invalid_kana(c2)) || (is_kata(c1) && invalid_kata(c2)))
}

fn non_space_segmented(s: u8) -> bool {
    matches!(s, SC_HAN | SC_HIRAGANA | SC_JAPANESE | SC_KATAKANA | SC_KATAKANA_OR_HIRAGANA | SC_THAI | SC_LAO | SC_KHMER | SC_MYANMAR)
}

fn lower_then_upper(c1: u8, c2: u8) -> bool {
    c1 == GC_LL && (c2 == GC_LU || c2 == GC_LT)
}

/// Mecari's IsLatticeBoundaryAllowed && IsJapaneseKanaBoundaryAllowed.
fn boundary_allowed(c1: u32, c2: u32, p1: Props, p2: Props) -> bool {
    if (p1.gc == p2.gc || (is_letter_gc(p1.gc) && is_letter_gc(p2.gc)))
        && p1.script == p2.script
        && (p1.gc == GC_ND
            || (p1.script != SC_COMMON
                && p1.script != SC_INHERITED
                && !non_space_segmented(p1.script)
                && !lower_then_upper(p1.gc, p2.gc)))
    {
        return false;
    }
    if c1 == 0x200D || c2 == 0x200D {
        return false;
    }
    if (0x20D0..=0x20F0).contains(&c2)
        || (0xFE00..=0xFE0F).contains(&c2)
        || (0x1F3FB..=0x1F3FF).contains(&c2)
        || (0xE0020..=0xE007F).contains(&c2)
    {
        return false;
    }
    kana_boundary_allowed(c1, c2)
}

/// Mecari's MatchUnknown, without its emoji alternative: the end of the match at `from`, if any.
fn match_unknown(t: &Text, from: u32) -> Option<u32> {
    let n = t.n();
    let p = |i: u32| t.props[i as usize];
    let c = |i: u32| t.cps[i as usize];
    let is_number = |i: u32| matches!(p(i).gc, GC_ND | GC_NL | GC_NO);
    // numbers
    let mut i = from;
    while i < n && is_number(i) {
        i += 1;
    }
    if i > from {
        return Some(i);
    }
    // katakana
    let kata = |i: u32| p(i).flags & F_KATAKANA_BLOCK != 0 && c(i) != '・' as u32;
    let invalid_starter = |i: u32| {
        ['ァ', 'ィ', 'ゥ', 'ェ', 'ォ', 'ャ', 'ュ', 'ョ', 'ゎ', 'ー'].iter().any(|&x| x as u32 == c(i))
    };
    if from < n && kata(from) && !invalid_starter(from) {
        let mut i = from + 1;
        while i < n && kata(i) {
            i += 1;
        }
        return Some(i);
    }
    // Latin, with apostrophes, not splitting a lower case letter from a following capital
    let latin = |i: u32| p(i).flags & F_HAS_LATIN != 0;
    if from < n && latin(from) {
        let mut prev = p(from).gc;
        let mut i = from + 1;
        loop {
            let mut j = i;
            if j < n && c(j) == '\'' as u32 {
                j += 1;
            }
            if j < n && latin(j) && !lower_then_upper(prev, p(j).gc) {
                prev = p(j).gc;
                i = j + 1;
            } else {
                break;
            }
        }
        return Some(i);
    }
    // a sequence of a foreign script
    if from < n {
        let s = p(from).script;
        let native = matches!(s, SC_HAN | SC_HIRAGANA | SC_JAPANESE | SC_KATAKANA | SC_KATAKANA_OR_HIRAGANA);
        if s != SC_COMMON && s != SC_INHERITED && !native {
            let mut prev = p(from).gc;
            let mut i = from + 1;
            while i < n && (p(i).script == SC_INHERITED || p(i).script == s) && !lower_then_upper(prev, p(i).gc) {
                prev = p(i).gc;
                i += 1;
            }
            if i > from + 1 {
                return Some(i);
            }
        }
    }
    None
}

/// Mecari's VerbalizeAsciiLetter: the reading of a letter spelled out.
pub(crate) fn ascii_letter_pron(c: u8) -> &'static str {
    const P: [&str; 26] = [
        "えー", "びー", "しー", "でぃー", "いー", "えふ", "じー", "えいち", "あい", "じぇー", "けー", "える", "えむ",
        "えぬ", "おー", "ぴー", "きゅー", "あーる", "えす", "てぃー", "ゆー", "ぶい", "だぶりゅー", "えっくす",
        "わい", "ぜっと",
    ];
    P[(c.to_ascii_lowercase() - b'a') as usize]
}

fn lseq_candidate(s: &str) -> bool {
    if !s.bytes().all(|b| b.is_ascii_alphabetic()) {
        return false;
    }
    if s.len() <= 4 {
        return true;
    }
    let vowel = |b: u8| matches!(b.to_ascii_lowercase(), b'a' | b'e' | b'i' | b'o' | b'u');
    let has_v = s.bytes().any(vowel);
    let has_c = s.bytes().any(|b| !vowel(b));
    if !has_v || !has_c {
        return true;
    }
    let upper = s.bytes().filter(|b| b.is_ascii_uppercase()).count();
    s.len() - upper <= 1
}

struct Features<'s, 'a> {
    scorer: &'s Scorer<'a>,
    key: String,
    score: f32,
    debug: Option<Vec<(String, f32, u32)>>,
}

impl<'s, 'a> Features<'s, 'a> {
    fn add_key(&mut self, w: f32) {
        if let Some(id) = self.scorer.id(self.key.as_bytes()) {
            self.score += self.scorer.weight(id) * w;
            if let Some(d) = self.debug.as_mut() {
                d.push((self.key.clone(), w, id));
            }
        }
    }
    /// FeatureAdder::Add(w, name, args...): name ':' args joined by '/'.
    fn add(&mut self, w: f32, name: &str, args: &[&str]) {
        self.key.clear();
        self.key.push_str(name);
        self.key.push(':');
        for (i, a) in args.iter().enumerate() {
            if i > 0 {
                self.key.push('/');
            }
            self.key.push_str(a);
        }
        self.add_key(w);
    }
    /// FeatureAdder::Add(w, key) / AddRaw: the key as it is.
    fn raw(&mut self, w: f32, key: &str) {
        self.key.clear();
        self.key.push_str(key);
        self.add_key(w);
    }
}

pub struct Analyzer<'a> {
    pub scorer: Scorer<'a>,
    pub dict: Dict<'a>,
    pub uni: Unicode<'a>,
    /// The counter suffix rules (section SUFX), if the model has them.
    pub suffix: Option<Verbalizer<'a>>,
    /// The salient context tokens (section SALI: 番号, 丁目, ...), in the trie's order.
    pub salient: Vec<&'a str>,
    /// The currencies and their symbols (section MONY), if the model has them.
    pub money: Option<crate::money::MonetaryData<'a>>,
    /// The time zones (section TZON), if the model has them.
    pub time_zones: Option<crate::time::TimeZones<'a>>,
    /// When set, analyze() records every node's features in `debug_out`.
    pub debug: bool,
    pub debug_out: core::cell::RefCell<Vec<DebugNode>>,
}

pub struct DebugNode {
    pub begin: u32,
    pub end: u32,
    pub surface: String,
    pub pron: String,
    pub score: f32,
    pub features: Vec<(String, f32, u32)>,
}

impl<'a> Analyzer<'a> {
    pub fn new(file: &'a [u8]) -> Option<Self> {
        let sec = |n: &[u8; 4]| crate::model::section(file, n);
        Some(Analyzer {
            scorer: Scorer::new(sec(b"FEAT")?)?,
            dict: Dict::new(sec(b"DICT")?),
            uni: Unicode::new(sec(b"UNIC")?, sec(b"NORM")?, sec(b"COMP")?),
            suffix: sec(b"SUFX").and_then(Verbalizer::new),
            salient: sec(b"SALI")
                .and_then(|b| core::str::from_utf8(b).ok())
                .map(|s| s.split('\n').filter(|x| !x.is_empty()).collect())
                .unwrap_or_default(),
            money: sec(b"MONY").and_then(crate::money::MonetaryData::new),
            time_zones: sec(b"TZON").and_then(crate::time::TimeZones::new),
            debug: false,
            debug_out: core::cell::RefCell::new(Vec::new()),
        })
    }

    pub fn analyze(&self, input: &str) -> Vec<Token> {
        let (cps, map) = self.uni.normalize_mapped(input);
        if cps.is_empty() {
            return Vec::new();
        }
        let mut s = String::new();
        let mut off = Vec::with_capacity(cps.len() + 1);
        for &c in &cps {
            off.push(s.len());
            push_utf8(&mut s, c);
        }
        off.push(s.len());
        let props: Vec<Props> = cps.iter().map(|&c| self.uni.props(c)).collect();
        let mut cats: Vec<u8> = cps.iter().map(|&c| self.uni.category(c)).collect();
        cats.push(CAT_OTHER);
        let t = Text { cps, s, off, cats, props };
        let n = t.n();

        // valid boundaries
        let mut valid = vec![false; n as usize + 1];
        valid[0] = true;
        valid[n as usize] = true;
        for i in 1..n as usize {
            valid[i] = boundary_allowed(t.cps[i - 1], t.cps[i], t.props[i - 1], t.props[i]);
        }
        let valid_node = |b: u32, e: u32| valid[b as usize] && valid[e as usize];

        let mut lat = Lattice::new(n);
        let mut buf = Vec::new();
        let mut hits = Vec::new();
        let mut cuts = Vec::new();

        // dictionary matches
        let mut begin = 0;
        while begin < n {
            let bws = begin;
            let b = t.skip_ws(begin);
            if b == n {
                break;
            }
            let base = t.off[b as usize];
            cuts.clear();
            for k in (b + 1)..=core::cmp::min(n, b + 64) {
                cuts.push(t.off[k as usize] - base);
            }
            self.dict.prefix_search(&t.s.as_bytes()[base..], &cuts, &mut hits, &mut buf);
            for &(len, id) in &hits {
                let end = b + 1 + cuts.iter().position(|&x| x == len).unwrap() as u32;
                if !valid_node(bws, end) {
                    continue;
                }
                for parts in self.dict.entries(id) {
                    lat.insert(bws, b, end, parts);
                }
            }
            begin = b + 1;
        }

        // numbers (PopulateNumbers through SemioticLatticePopulator::AddOrUpdate)
        let ws: Vec<bool> = (0..n).map(|i| t.is_ws(i)).collect();
        let mut sem_spans: Vec<(u32, u32)> = Vec::new();
        let spans = sm::find_numeric_spans(&t.cps, &ws);
        for (ty, bws, b, e, parts) in sm::populate_numbers(&t.cps, &spans) {
            let parts: Vec<Part> = parts.iter().map(|p| Part { pron: String::from(p.pron), spelling: String::from(p.spelling) }).collect();
            add_or_update(&mut lat, ty, bws, b, e, parts, &mut sem_spans);
        }
        // fractions, ratios, times of day and dates (PopulateFractions, PopulateRatios, PopulateTimes, PopulateDates;
        // Mecari's base-prefixed digits are left out)
        let latin: Vec<bool> = (0..n as usize).map(|i| t.props[i].script == SC_LATIN).collect();
        let number: Vec<bool> = (0..n as usize).map(|i| matches!(t.props[i].gc, GC_ND | GC_NL | GC_NO)).collect();
        let tt = crate::time::Text { cps: &t.cps, s: &t.s, off: &t.off, ws: &ws, cats: &t.cats, latin: &latin, number: &number };
        let mut adds = crate::date::populate_fractions(&tt, &spans);
        adds.extend(crate::time::populate_ratios(&tt, &spans));
        adds.extend(crate::time::populate(&tt, self.time_zones.as_ref(), &spans));
        adds.extend(crate::date::populate_dates(&tt, &spans));
        for (ty, bws, b, e, parts) in adds {
            add_or_update(&mut lat, ty, bws, b, e, parts, &mut sem_spans);
        }
        // money (PopulateMoney)
        if let Some(md) = &self.money {
            let boundary: Vec<bool> = (0..n as usize)
                .map(|i| ws[i] || !matches!(t.cats[i], CAT_LATIN_L | CAT_CYRILLIC_L | CAT_GREEK_L))
                .collect();
            let mt = crate::money::Text { cps: &t.cps, s: &t.s, off: &t.off, ws: &ws, boundary: &boundary };
            for (ty, bws, b, e, parts) in crate::money::populate(&mt, md, &spans) {
                add_or_update(&mut lat, ty, bws, b, e, parts, &mut sem_spans);
            }
        }

        // iteration mark
        for i in 1..n {
            if t.cps[i as usize] != '々' as u32 {
                continue;
            }
            let ends: Vec<u32> = lat.end_nodes[i as usize].clone();
            for id in ends {
                let nd = &lat.nodes[id as usize];
                if nd.begin != i - 1 || nd.parts.len() != 1 || is_special_pron(&nd.parts[0].pron) {
                    continue;
                }
                let pron = nd.parts[0].pron.clone();
                let ins = lat.insert(i, i, i + 1, vec![Part { pron, spelling: String::from("々") }]);
                lat.add_constraint(id, ins);
            }
        }

        // unknown words
        let mut cur_end = 0u32;
        loop {
            let mut found = None;
            for i in cur_end..n {
                if let Some(e) = match_unknown(&t, i) {
                    found = Some((t.last_preceding_space(i), i, e));
                    break;
                }
            }
            let Some((bws, b, e)) = found else { break };
            let lb = lat.longest_begin[bws as usize];
            if lb >= 0 {
                let lbe = lat.nodes[lb as usize].end;
                if lbe >= e {
                    cur_end = lbe;
                    continue;
                }
                if lbe + 2 == e {
                    let ln = lat.longest_begin[lbe as usize];
                    if ln >= 0 && t.slice(lat.nodes[ln as usize].sbegin, lat.nodes[ln as usize].end) == "'s" {
                        cur_end = lat.nodes[ln as usize].end;
                        continue;
                    }
                }
            }
            // no unknown words for semiotic tokens
            let mut sem_end = None;
            for &x in &lat.begin_nodes[bws as usize] {
                let nx = &lat.nodes[x as usize];
                if nx.sem != 0 && sem_end.map_or(true, |m| m < nx.end) {
                    sem_end = Some(nx.end);
                }
            }
            if let Some(m) = sem_end {
                cur_end = core::cmp::max(e, m);
                continue;
            }
            if lat.end_nodes[e as usize].iter().any(|&x| lat.nodes[x as usize].sem != 0) {
                cur_end = e;
                continue;
            }
            let mut allow_oov = lat.begin_nodes[bws as usize].is_empty();
            let pb = t.props[b as usize];
            if !allow_oov && matches!(pb.gc, GC_LU | GC_LL | GC_LT) {
                let surf = t.slice(b, e);
                if let Some(q) = surf.find('\'') {
                    allow_oov = q != surf.len() - 1;
                }
            }
            // Not Obama's in one: where 's is a word, the fallback adds the stem by itself.
            if allow_oov && e - b >= 4 && t.slice(b, e).find('\'').is_some_and(|q| &t.slice(b, e)[q..] == "'s") {
                allow_oov = !lat.begin_nodes[e as usize - 2].iter().any(|&x| lat.nodes[x as usize].end == e);
            }
            if valid_node(bws, e) {
                self.populate_unknown(&t, &mut lat, bws, b, e, allow_oov, &mut buf);
            }
            cur_end = e;
        }

        // fallback
        loop {
            let mut inserted = false;
            let mut pos = 0u32;
            while pos < n {
                let has_right = !lat.begin_nodes[pos as usize].is_empty();
                let has_left = pos == 0 || !lat.end_nodes[pos as usize].is_empty();
                let b = t.skip_ws(pos);
                if !has_left && has_right {
                    let (mut bws, mut sb) = (pos, pos);
                    while bws > 0 {
                        bws = t.last_preceding_space(bws - 1);
                        sb = t.skip_ws(bws);
                        if pos > sb && valid_node(bws, pos) {
                            self.populate_unknown(&t, &mut lat, bws, sb, pos, true, &mut buf);
                            inserted = true;
                            break;
                        }
                        if bws == pos {
                            break;
                        }
                    }
                    let _ = sb;
                } else if has_left && !has_right {
                    let mut e = b + 1;
                    while e <= n {
                        if e > b && valid_node(pos, e) {
                            self.populate_unknown(&t, &mut lat, pos, b, e, true, &mut buf);
                            inserted = true;
                            break;
                        }
                        e += 1;
                    }
                }
                pos = b + 1;
            }
            if !inserted {
                break;
            }
        }

        // SemioticLatticePopulator::Finish: delete "*" nodes inside semiotic spans, then the nodes there that
        // cannot be on a path
        let mut star = Vec::new();
        for &(b, e) in &sem_spans {
            for i in b..e {
                for &x in &lat.begin_nodes[i as usize] {
                    let nx = &lat.nodes[x as usize];
                    if nx.end <= e && nx.parts.len() == 1 && nx.parts[0].pron == "*" && !star.contains(&x) {
                        star.push(x);
                    }
                }
            }
        }
        lat.delete(&star);
        for &(b, e) in &sem_spans {
            let del = |lat: &mut Lattice, i: u32| {
                let v: Vec<u32> = lat.begin_nodes[i as usize]
                    .iter()
                    .copied()
                    .filter(|&x| {
                        let nx = &lat.nodes[x as usize];
                        !(nx.begin == b && nx.end == e) && nx.end <= e && (!lat.has_prev(x) || !lat.has_next(x))
                    })
                    .collect();
                lat.delete(&v);
            };
            for i in b..e {
                del(&mut lat, i);
            }
            for i in (b..e).rev() {
                del(&mut lat, i);
            }
        }

        // ApplyNumberSuffix
        if let Some(v) = &self.suffix {
            for bd in 1..n {
                self.apply_number_suffix(&t, &mut lat, v, bd);
            }
        }

        // scores
        let nearest = Nearest::new(&t);
        let sal = Salient::new(&t, &self.salient);
        for id in 0..lat.nodes.len() {
            if lat.nodes[id].dead {
                continue;
            }
            let sc = self.node_score(&t, &lat, id, &nearest, &sal);
            lat.nodes[id].score = sc;
        }

        // Viterbi: nodes in order of their end, each end's nodes in insertion order
        for pos in 1..=n as usize {
            for k in 0..lat.end_nodes[pos].len() {
                let r = lat.end_nodes[pos][k] as usize;
                let rb = lat.nodes[r].begin as usize;
                let (mut best, mut best_score) = (-1i32, 0f32);
                let cands: Vec<i32> = if rb == 0 {
                    vec![-2]
                } else {
                    lat.prev_nodes(r as u32).iter().map(|&x| x as i32).collect()
                };
                for l in cands {
                    let lback = if l == -2 {
                        0.0
                    } else {
                        let ln = &lat.nodes[l as usize];
                        if ln.prev == -1 {
                            continue;
                        }
                        ln.back
                    };
                    let sc = lback + lat.nodes[r].score;
                    if best == -1 || sc > best_score {
                        best = l;
                        best_score = sc;
                    }
                }
                lat.nodes[r].prev = best;
                lat.nodes[r].back = best_score;
            }
        }
        let (mut best, mut best_score) = (-1i32, 0f32);
        for &l in &lat.end_nodes[n as usize] {
            let ln = &lat.nodes[l as usize];
            if ln.prev == -1 {
                continue;
            }
            if best == -1 || ln.back > best_score {
                best = l as i32;
                best_score = ln.back;
            }
        }
        let mut path = Vec::new();
        while best >= 0 {
            path.push(best as usize);
            best = lat.nodes[best as usize].prev;
        }
        path.reverse();
        path.into_iter()
            .map(|id| {
                let nd = &lat.nodes[id];
                Token {
                    surface: String::from(t.slice(nd.sbegin, nd.end)),
                    parts: nd.parts.clone(),
                    begin: map[nd.sbegin as usize],
                    end: map[nd.end as usize],
                }
            })
            .collect()
    }

    /// ApplyNumberSuffix at one boundary: FindAllSandhiAtBoundary, then ApplySandhiAtBoundary.
    fn apply_number_suffix(&self, t: &Text, lat: &mut Lattice, v: &Verbalizer, bd: u32) {
        struct Info {
            ex_l: Option<u32>,
            ex_r: Option<u32>,
            num_pron: String,
            suf_pron: String,
        }
        let surf = |lat: &Lattice, x: u32| -> String {
            let nx = &lat.nodes[x as usize];
            String::from(t.slice(nx.sbegin, nx.end))
        };
        let is_num = |lat: &Lattice, x: u32| {
            let nx = &lat.nodes[x as usize];
            if nx.parts.is_empty() {
                return false;
            }
            let s = t.slice(nx.sbegin, nx.end);
            nx.sem == sm::INTEGER
                || nx.sem == crate::date::FRACTION
                || nx.sem == sm::DECIMAL
                || (s == "何" && nx.parts.len() == 1 && (nx.parts[0].pron == "なに" || nx.parts[0].pron == "なん"))
                || s.contains('数')
                || s.contains("いく")
        };
        let script_of = |c: u32| self.uni.props(c).script;
        // FindExistingSandhiNode
        let find_existing = |lat: &Lattice, target: u32, last: &str| -> Option<u32> {
            let tg = &lat.nodes[target as usize];
            for &x in &lat.begin_nodes[tg.begin as usize] {
                let nx = &lat.nodes[x as usize];
                if nx.end == tg.end
                    && lat.fully_connected(x)
                    && nx.parts.last().map(|p| p.pron.as_str()) == Some(last)
                    && nx.parts.len() == tg.parts.len()
                    && (0..tg.parts.len() - 1).all(|i| tg.parts[i].pron == nx.parts[i].pron)
                {
                    return Some(x);
                }
            }
            None
        };
        let mut l_r: Vec<(u32, Vec<(u32, Info)>)> = Vec::new();
        let lnodes: Vec<u32> = lat.end_nodes[bd as usize].clone();
        let rnodes: Vec<u32> = lat.begin_nodes[bd as usize].clone();
        for &l in &lnodes {
            if !is_num(lat, l) {
                continue;
            }
            let mut list = Vec::new();
            for &r in &rnodes {
                let rn = &lat.nodes[r as usize];
                if rn.sem != 0 || rn.parts.len() != 1 || !lat.fully_connected(r) {
                    continue;
                }
                let r_surf = surf(lat, r);
                if !v.is_counter_suffix(&r_surf, &rn.parts[0].pron) {
                    continue;
                }
                let ln = &lat.nodes[l as usize];
                let frac = if ln.sem == sm::DECIMAL {
                    let end = if ln.end < t.n() { ln.end + 1 } else { ln.end };
                    sm::decimal_fraction_digits(&t.cps[ln.begin as usize..end as usize], &ws_slice(t, ln.begin, end), ln.end - ln.begin)
                        .unwrap_or(0)
                } else {
                    0
                };
                let before = if ln.begin == 0 { "" } else { t.slice(ln.begin - 1, ln.begin) };
                let num_last = ln.parts.last().unwrap().pron.clone();
                let suf_first = rn.parts[0].pron.clone();
                let Some((no, so)) = v.verbalize(&surf(lat, l), &r_surf, &num_last, &suf_first, frac, before, &script_of)
                else {
                    continue;
                };
                let mut info = Info { ex_l: None, ex_r: None, num_pron: String::new(), suf_pron: String::new() };
                if no != num_last {
                    info.ex_l = find_existing(lat, l, &no);
                    if let Some(x) = info.ex_l {
                        lat.nodes[x as usize].cnt_num = true;
                    }
                    info.num_pron = no;
                } else {
                    info.ex_l = Some(l);
                    info.num_pron = num_last;
                }
                if so != suf_first {
                    info.ex_r = find_existing(lat, r, &so);
                    if let Some(x) = info.ex_r {
                        let rs = lat.nodes[r as usize].sem;
                        let nx = &mut lat.nodes[x as usize];
                        nx.cnt_suf = true;
                        nx.sem = rs;
                    }
                    info.suf_pron = so;
                } else {
                    info.ex_r = Some(r);
                    info.suf_pron = suf_first;
                }
                list.push((r, info));
            }
            if !list.is_empty() {
                l_r.push((l, list));
            }
        }
        if l_r.is_empty() {
            return;
        }
        // ApplySandhiAtBoundary
        let lorig = lat.end_nodes[bd as usize].len();
        let rorig = lat.begin_nodes[bd as usize].len();
        let full_pron = |lat: &Lattice, x: u32, last: &str| -> String {
            let p = &lat.nodes[x as usize].parts;
            let mut s = String::new();
            for (i, q) in p[..p.len() - 1].iter().enumerate() {
                if i > 0 {
                    s.push(' ');
                }
                s.push_str(&q.pron);
            }
            s.push_str(last);
            s
        };
        let mut ins_l: Vec<(String, u32)> = Vec::new();
        let mut ins_r: Vec<(String, u32)> = Vec::new();
        let mut pairs: Vec<(String, String)> = Vec::new();
        for (l, list) in &l_r {
            for (r, info) in list {
                let lsem = lat.nodes[*l as usize].sem;
                if lsem != 0 {
                    if let Some(x) = info.ex_l {
                        lat.nodes[x as usize].sem = lsem;
                    }
                }
                let fl = full_pron(lat, *l, &info.num_pron);
                let fr = full_pron(lat, *r, &info.suf_pron);
                if pairs.iter().any(|(a, b)| *a == fl && *b == fr) {
                    continue;
                }
                pairs.push((fl.clone(), fr.clone()));
                let lt = match info.ex_l.or_else(|| ins_l.iter().find(|(k, _)| *k == fl).map(|x| x.1)) {
                    Some(x) => x,
                    None => {
                        let c = lat.clone_node(*l);
                        lat.nodes[c as usize].parts.last_mut().unwrap().pron = info.num_pron.clone();
                        ins_l.push((fl, c));
                        c
                    }
                };
                let rt = match info.ex_r.or_else(|| ins_r.iter().find(|(k, _)| *k == fr).map(|x| x.1)) {
                    Some(x) => x,
                    None => {
                        let c = lat.clone_node(*r);
                        lat.nodes[c as usize].parts = vec![Part { pron: info.suf_pron.clone(), spelling: String::new() }];
                        ins_r.push((fr, c));
                        c
                    }
                };
                lat.add_constraint(lt, rt);
            }
        }
        let lnodes: Vec<u32> = lat.end_nodes[bd as usize].clone();
        let rnodes: Vec<u32> = lat.begin_nodes[bd as usize].clone();
        for &r in &rnodes[..rorig] {
            for &l in &lnodes[..lorig] {
                lat.add_constraint(l, r);
            }
            lat.optimize_constraints(r);
        }
        for &l in &lnodes[lorig..] {
            lat.nodes[l as usize].cnt_num = true;
        }
        for &r in &rnodes[rorig..] {
            lat.nodes[r as usize].cnt_suf = true;
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn populate_unknown(&self, t: &Text, lat: &mut Lattice, bws: u32, b: u32, e: u32, allow_oov: bool, buf: &mut Vec<u8>) {
        let prefix = t.slice(b, e);
        // a case-folded form in the dictionary
        let folded: String = prefix.chars().flat_map(|c| c.to_lowercase()).collect();
        if folded != prefix {
            if let (Some(id), _) = self.dict.lookup(folded.as_bytes(), buf) {
                let entries = self.dict.entries(id);
                if !entries.is_empty() {
                    for parts in entries {
                        lat.insert(bws, b, e, parts);
                    }
                    return;
                }
            }
        }
        if !allow_oov {
            return;
        }
        let id = lat.insert(bws, b, e, Vec::new()) as usize;
        lat.nodes[id].unk = true;
        // PopulateOovPron
        let all_kana = (b..e).all(|i| is_kana_cp(t.cps[i as usize], t.props[i as usize]));
        let pron = |p: String| vec![Part { pron: p, spelling: String::new() }];
        if all_kana {
            lat.nodes[id].parts = pron(kana_to_hiragana_reading(prefix));
            return;
        }
        let any_letter = (bws..e).any(|i| is_letter_cat(t.cats[i as usize]));
        if any_letter && lseq_candidate(prefix) {
            lat.nodes[id].parts = prefix
                .bytes()
                .map(|c| Part { pron: String::from(ascii_letter_pron(c)), spelling: String::from(c as char) })
                .collect();
            lat.nodes[id].lseq = true;
            return;
        }
        lat.nodes[id].parts = pron(String::from("*"));
    }

    fn node_score(&self, t: &Text, lat: &Lattice, id: usize, nearest: &Nearest, sal: &Salient) -> f32 {
        let nd = &lat.nodes[id];
        let mut f = Features { scorer: &self.scorer, key: String::new(), score: 0.0, debug: if self.debug { Some(Vec::new()) } else { None } };
        let surface = t.slice(nd.sbegin, nd.end);
        let cat_str = |a: u32, b: u32| -> String { t.cats[a as usize..b as usize].iter().map(|&c| (b'A' + c) as char).collect() };
        let mut num = String::new();
        let ncp = (nd.end - nd.begin) as i32;
        f.add(1.0, "W", &[surface]);
        f.add(1.0, "C", &[&cat_str(nd.begin, nd.end)]);
        let _ = write!(num, "{}", ncp);
        f.add(1.0, "WL", &[&num]);
        f.raw(libm_sqrt(ncp as f64) as f32, "SQL");
        f.raw((0.5 * ncp as f64) as f32, "LL");
        let pron = pron_for_features(&nd.parts);
        if nd.parts.len() == 1 || nd.sem == 0 {
            f.add(1.0, "R", &[&pron]);
            f.add(1.0, "WR", &[surface, &pron]);
            let pl = pron.len() as f64 / 3.0;
            f.raw(libm_sqrt(pl) as f32, "SQRL");
            f.raw((0.5 * pron.len() as f64 / 3.0) as f32, "LRL");
        }
        let size = t.n() as i64; // lattice->size(): code points
        let lcw = self.scorer.left_context_width as i64;
        let nb = nd.begin as i64;
        let mut k = String::new();
        // Mecari compares the int loop variable with the unsigned node->begin(): when node->begin() is below the
        // left context width, the start is negative, compares as a huge unsigned value, and the loop never runs.
        let b_range = if nb >= lcw { (nb - lcw)..=nb } else { 1..=0 };
        for begin in b_range {
            for end in (begin + 1)..=(begin + 3) {
                if begin < 0 || end >= size {
                    continue;
                }
                let ss = t.slice(begin as u32, end as u32);
                let cs = cat_str(begin as u32, end as u32);
                k.clear();
                let _ = write!(k, "BSS{}_{}:{}", begin - nb, end - begin, ss);
                f.raw(0.1, &k);
                k.clear();
                let _ = write!(k, "BCS{}_{}:{}", begin - nb, end - begin, cs);
                f.raw(0.1, &k);
            }
        }
        let ne = nd.end as i64;
        // (the same for node->end() below 2)
        let e_range = if ne >= 2 { (ne - 2)..=ne } else { 1..=0 };
        for begin in e_range {
            for end in (begin + 1)..=(begin + 3) {
                if begin < 0 || end >= size {
                    continue;
                }
                let ss = t.slice(begin as u32, end as u32);
                let cs = cat_str(begin as u32, end as u32);
                k.clear();
                let _ = write!(k, "ESS{}_{}:{}", begin - ne, end - begin, ss);
                f.raw(0.1, &k);
                k.clear();
                let _ = write!(k, "ECS{}_{}:{}", begin - ne, end - begin, cs);
                f.raw(0.1, &k);
            }
        }
        // context nodes: the longest nodes before and after
        let mut left: [Option<usize>; 2] = [None, None];
        let mut cur = id;
        for i in (0..2).rev() {
            let le = lat.longest_end[lat.nodes[cur].begin as usize];
            if le < 0 {
                break;
            }
            left[i] = Some(le as usize);
            cur = le as usize;
        }
        let mut right: [Option<usize>; 3] = [None, None, None];
        let mut cur = id;
        for r in right.iter_mut() {
            let e = lat.nodes[cur].end;
            if e == t.n() {
                break;
            }
            let lb = lat.longest_begin[e as usize];
            if lb < 0 {
                break;
            }
            *r = Some(lb as usize);
            cur = lb as usize;
        }
        // a neighbour's identity: its semiotic type if it has one and is not a single part, else its surface
        let ident = |x: Option<usize>| {
            x.map(|i| {
                let ni = &lat.nodes[i];
                if ni.sem != 0 && ni.parts.len() != 1 {
                    sem_type_string(t, ni)
                } else {
                    t.slice(ni.sbegin, ni.end)
                }
            })
            .unwrap_or("")
        };
        let cats_of = |x: Option<usize>| x.map(|i| cat_str(lat.nodes[i].begin, lat.nodes[i].end)).unwrap_or_default();
        let (l2, l1) = (ident(left[0]), ident(left[1]));
        let cl1 = cats_of(left[1]);
        let (r1, r2, r3) = (ident(right[0]), ident(right[1]), ident(right[2]));
        let cr1 = cats_of(right[0]);
        let ctx = |f: &mut Features, id_s: &str| {
            if !l1.is_empty() {
                f.add(0.5, "W-1", &[id_s, l1]);
                f.add(0.5, "C-1", &[id_s, &cl1]);
            }
            if !r1.is_empty() {
                f.add(0.5, "W+1", &[id_s, r1]);
                f.add(0.5, "C+1", &[id_s, &cr1]);
            }
            if !l2.is_empty() {
                f.add(0.5, "W2-1", &[id_s, l2, l1]);
            }
            if !r2.is_empty() {
                f.add(0.5, "W2+1", &[id_s, r1, r2]);
            }
            if !r3.is_empty() {
                f.add(0.5, "W3+1", &[id_s, r1, r2, r3]);
            }
            if !l1.is_empty() && !r1.is_empty() {
                f.add(0.5, "W2+0", &[id_s, l1, r1]);
            }
        };
        let sem_s = if nd.sem != 0 { sem_type_string(t, nd) } else { "" };
        if nd.sem != 0 {
            ctx(&mut f, sem_s);
            ctx(&mut f, &alloc::format!("{}+{}", surface, sem_s));
            if nd.cnt_num {
                ctx(&mut f, &alloc::format!("{}+S", sem_s));
                ctx(&mut f, &alloc::format!("{}+{}+S", surface, sem_s));
            }
        } else if !pron.is_empty() {
            ctx(&mut f, &alloc::format!("{}+{}", surface, pron));
        } else {
            ctx(&mut f, surface);
        }
        if nd.sem != 0 {
            f.add(1.0, "S", &[sem_s]);
            salient_features(&mut f, sal, t.skip_ws(nd.begin), sem_s);
        }
        let before1 = |x: &Node| t.slice(x.begin.saturating_sub(1), x.begin);
        let after1 = |x: &Node| t.slice(x.end, core::cmp::min(x.end + 1, t.n()));
        // PopulateCounterSandhiFeatures
        if nd.cnt_num {
            let last = nd.parts.last().map(|p| p.pron.as_str()).unwrap_or("");
            f.raw(1.0, "CNT_S_NUM");
            f.add(1.0, "CNT_S_NUM_S", &[surface]);
            f.add(1.0, "CNT_S_NUM_PN", &[last]);
            f.raw(1.0, &alloc::format!("CNT_S_NUM_L1+PN:{}+{}", before1(nd), last));
            f.raw(1.0, &alloc::format!("CNT_S_NUM_PN+R1:{}+{}", last, after1(nd)));
            f.raw(1.0, &alloc::format!("CNT_S_NUM_L1+SPN+R1:{}+{}/{}+{}", before1(nd), surface, last, after1(nd)));
        } else if nd.cnt_suf {
            f.raw(1.0, "CNT_S_SUF");
            let cp = concat_pron(&nd.parts);
            f.add(1.0, "CNT_S_SUF_SP", &[surface, &cp]);
            let ra = after1(nd);
            if !ra.is_empty() {
                f.raw(1.0, &alloc::format!("CNT_S_SUF_SP+R1:{}/{}+{}", surface, cp, ra));
            }
            // LongestPrevIntegerNode
            let mut num: Option<&Node> = None;
            for x in lat.prev_nodes(id as u32) {
                let nx = &lat.nodes[x as usize];
                if nx.sem == sm::INTEGER && num.map_or(true, |m| m.begin > nx.begin) {
                    num = Some(nx);
                }
            }
            if let Some(m) = num {
                f.raw(1.0, &alloc::format!("CNT_S_SUF_L1+SP:{}+{}/{}", t.slice(m.sbegin, m.end), surface, cp));
                let lb = before1(m);
                if !lb.is_empty() {
                    f.raw(1.0, &alloc::format!("CNT_S_SUF_L2+SP:{}+{}/{}", lb, surface, cp));
                    if !ra.is_empty() {
                        f.raw(1.0, &alloc::format!("CNT_S_SUF_L2+SP+R1:{}+{}/{}+{}", lb, surface, cp, ra));
                    }
                }
            }
        }
        // PopulateContextSemioticFeatures: the shortest and longest semiotic nodes on either side
        let sem_or_surface = |x: &Node| -> String {
            if x.sem != 0 {
                String::from(sem_type_string(t, x))
            } else {
                alloc::format!("{}/{}", t.slice(x.sbegin, x.end), concat_pron(&x.parts))
            }
        };
        let (mut ls, mut ll): (Option<&Node>, Option<&Node>) = (None, None);
        if nd.begin > 0 {
            for x in lat.prev_nodes(id as u32) {
                let nx = &lat.nodes[x as usize];
                if nx.sem == 0 {
                    continue;
                }
                match (ls, ll) {
                    (None, _) => {
                        ls = Some(nx);
                        ll = Some(nx);
                    }
                    (Some(s0), Some(l0)) => {
                        if s0.begin < nx.begin {
                            ls = Some(nx);
                        } else if l0.begin > nx.begin {
                            ll = Some(nx);
                        }
                    }
                    _ => {}
                }
            }
        }
        let (mut rs, mut rl): (Option<&Node>, Option<&Node>) = (None, None);
        if nd.end < t.n() {
            for &x in &lat.begin_nodes[nd.end as usize] {
                let nx = &lat.nodes[x as usize];
                if !lat.has_edge(id as u32, x) || nx.sem == 0 {
                    continue;
                }
                match (rs, rl) {
                    (None, _) => {
                        rs = Some(nx);
                        rl = Some(nx);
                    }
                    (Some(s0), Some(l0)) => {
                        if s0.end > nx.end {
                            rs = Some(nx);
                        } else if l0.end < nx.end {
                            rl = Some(nx);
                        }
                    }
                    _ => {}
                }
            }
        }
        if ls.is_some() || rs.is_some() {
            let idn = sem_or_surface(nd);
            if let (Some(a), Some(b)) = (ls, ll) {
                f.raw(1.0, &alloc::format!("{}:LS_MIN:{}", idn, sem_type_string(t, a)));
                f.raw(0.5, &alloc::format!("{}:LS_MAX:{}", idn, sem_type_string(t, b)));
                f.raw(1.0, &alloc::format!("{}:LS_MIN-1:{}", idn, before1(a)));
                f.raw(0.5, &alloc::format!("{}:LS_MAX-1:{}", idn, before1(b)));
            }
            if let (Some(a), Some(b)) = (rs, rl) {
                f.raw(1.0, &alloc::format!("{}:RS_MIN:{}", idn, sem_type_string(t, a)));
                f.raw(0.5, &alloc::format!("{}:RS_MAX:{}", idn, sem_type_string(t, b)));
                f.raw(1.0, &alloc::format!("{}:RS_MIN+1:{}", idn, after1(a)));
                f.raw(0.5, &alloc::format!("{}:RS_MAX+1:{}", idn, after1(b)));
            }
        }
        if nd.lseq {
            self.lseq_features(&mut f, surface);
        }
        // context letters
        let mut pre = None;
        if nd.begin > 0 {
            if let Some(d) = nearest.left[nd.begin as usize - 1] {
                let d = d + 1;
                if d <= 20 {
                    pre = Some(d);
                }
            }
        }
        let mut fol = None;
        if let Some(d) = nearest.right[nd.end as usize] {
            let d = d + 1;
            if d <= 20 {
                fol = Some(d);
            }
        }
        if pre.is_some() || fol.is_some() {
            let ident2 = sem_or_surface(nd);
            let first = t.cats[nd.sbegin as usize];
            let populate_letter = nd.sem != 0 || is_punct_cat(first) || is_symbol_cat(first);
            let mut tmp = String::new();
            if let Some(d) = pre {
                let i = nd.begin - d;
                if populate_letter || d != 1 {
                    tmp.clear();
                    push_utf8(&mut tmp, t.cps[i as usize]);
                    f.add(1.0, "LEFT_LETTER", &[&tmp, &ident2]);
                }
                tmp.clear();
                tmp.push((b'A' + t.cats[i as usize]) as char);
                f.add(1.0, "LEFT_LETTER_CATEGORY", &[&tmp, &ident2]);
            }
            if let Some(d) = fol {
                let i = nd.end + d - 1;
                if populate_letter || d != 1 {
                    tmp.clear();
                    push_utf8(&mut tmp, t.cps[i as usize]);
                    f.add(1.0, "RIGHT_LETTER", &[&tmp, &ident2]);
                }
                tmp.clear();
                tmp.push((b'A' + t.cats[i as usize]) as char);
                f.add(1.0, "RIGHT_LETTER_CATEGORY", &[&tmp, &ident2]);
            }
        }
        // PopulateDashFeatures
        if (surface == "-" || surface == "・")
            && nd.begin != 0
            && nd.end != t.n()
            && t.cats[nd.begin as usize - 1] == CAT_ND
            && t.cats[t.skip_ws(nd.end) as usize] == CAT_ND
        {
            let idn = alloc::format!("{}/{}", surface, concat_pron(&nd.parts));
            salient_features(&mut f, sal, t.skip_ws(nd.begin), &idn);
        }
        if let Some(d) = f.debug.take() {
            self.debug_out.borrow_mut().push(DebugNode {
                begin: nd.begin,
                end: nd.end,
                surface: String::from(surface),
                pron: pron.clone(),
                score: f.score,
                features: d,
            });
        }
        f.score
    }

    fn lseq_features(&self, f: &mut Features, surface: &str) {
        let ty = "LSEQ";
        f.raw(1.0, ty);
        let vowel = |c: u8| matches!(c.to_ascii_uppercase(), b'A' | b'E' | b'I' | b'O' | b'U' | b'Y');
        let (mut nv, mut nc, mut mcc, mut mcv, mut cc, mut cv) = (0usize, 0usize, 0usize, 0usize, 0usize, 0usize);
        for c in surface.bytes() {
            if !c.is_ascii() {
                mcc = mcc.max(cc);
                cc = 0;
                mcv = mcv.max(cv);
                cv = 0;
            } else if vowel(c) {
                nv += 1;
                cv += 1;
                mcc = mcc.max(cc);
                cc = 0;
            } else {
                nc += 1;
                cc += 1;
                mcv = mcv.max(cv);
                cv = 0;
            }
        }
        mcc = mcc.max(cc);
        mcv = mcv.max(cv);
        if mcc > 0 {
            let b = if mcc >= 4 { String::from(">=4") } else { alloc::format!("{}", mcc) };
            f.raw(1.0, &alloc::format!("{}:MAX_CONSECUTIVE_CONSONANTS:{}", ty, b));
        }
        if mcv > 0 {
            let b = if mcv >= 3 { String::from(">=3") } else { alloc::format!("{}", mcv) };
            f.raw(1.0, &alloc::format!("{}:MAX_CONSECUTIVE_VOWELS:{}", ty, b));
        }
        if nv != 0 || nc != 0 {
            let bucket = if nv == 0 {
                String::from("0")
            } else if nc == 0 {
                String::from("inf")
            } else if nc == nv {
                String::from("1")
            } else {
                let (mut num, mut den) = (nv, nc);
                let mut b = String::new();
                if num > den {
                    core::mem::swap(&mut num, &mut den);
                    b.push_str("1 + ");
                }
                b.push_str(if num * 6 <= den {
                    "(0, 1/6]"
                } else if num * 5 <= den {
                    "(1/6, 1/5]"
                } else if num * 4 <= den {
                    "(1/5, 1/4]"
                } else if num * 3 <= den {
                    "(1/4, 1/3]"
                } else if num * 2 <= den {
                    "(1/3, 1/2]"
                } else if num * 3 <= 2 * den {
                    "(1/2, 2/3]"
                } else if num * 4 <= 3 * den {
                    "(2/3, 3/4]"
                } else if num * 5 <= 4 * den {
                    "(3/4, 4/5]"
                } else if num * 6 <= 5 * den {
                    "(4/5, 5/6]"
                } else {
                    "(5/6, 1]"
                });
                b
            };
            f.raw(1.0, &alloc::format!("{}:VOWEL_TO_CONSONANT_RATIO:{}", ty, bucket));
        }
        let len = surface.len();
        let l = if len >= 6 { String::from("6+") } else { alloc::format!("{}", len) };
        f.raw(1.0, &alloc::format!("{}:LEN{}", ty, l));
    }
}

/// GetSemioticTypeString (model version 3).
fn sem_type_string<'x>(t: &Text, x: &Node) -> &'x str {
    if x.sem == sm::INTEGER && x.end - x.sbegin == 1 && sm::digit_ak(t.cps[x.sbegin as usize]) >= 0 {
        return "INTEGER_OR_DIGIT";
    }
    sm::type_name(x.sem)
}

/// PopulateSalientContextFeatures.
fn salient_features(f: &mut Features, sal: &Salient, index: u32, identity: &str) {
    for (tok, idx) in &sal.subs {
        // preceding: the last start at or before `index`; following: the first start at or after it
        let p = idx.partition_point(|&x| x <= index);
        if p > 0 && index - idx[p - 1] <= 32 {
            f.raw(1.0, &alloc::format!("SALIENT:>=-32:{}:{}", tok, identity));
        }
        let q = idx.partition_point(|&x| x < index);
        if q < idx.len() && idx[q] - index <= 16 {
            f.raw(1.0, &alloc::format!("SALIENT:<=16:{}:{}", tok, identity));
        }
    }
}

fn ws_slice(t: &Text, a: u32, b: u32) -> Vec<bool> {
    (a..b).map(|i| t.is_ws(i)).collect()
}

/// SemioticLatticePopulator::PronsEqIgnoreSegmentation: the same readings, however they are split.
fn prons_eq(parts: &[Part], new: &[Part]) -> bool {
    let a: usize = parts.iter().map(|p| p.pron.len()).sum();
    let b: usize = new.iter().map(|p| p.pron.len()).sum();
    if a != b {
        return false;
    }
    if parts.is_empty() && new.is_empty() {
        return true;
    }
    if parts.is_empty() || new.is_empty() {
        return false;
    }
    let (ls, lp) = (parts.len() - 1, new.len() - 1);
    let (mut cs, mut cp) = (0usize, 0usize);
    let mut sp: &str = &parts[0].pron;
    let mut pp: &str = &new[0].pron;
    loop {
        if sp.len() == pp.len() {
            if sp != pp {
                return false;
            }
            if cp == lp || cs == ls {
                return cp == lp && cs == ls;
            }
            cp += 1;
            cs += 1;
            pp = &new[cp].pron;
            sp = &parts[cs].pron;
        } else if sp.len() > pp.len() {
            match sp.strip_prefix(pp) {
                Some(r) => sp = r,
                None => return false,
            }
            if cp == lp {
                return false;
            }
            cp += 1;
            pp = &new[cp].pron;
        } else {
            match pp.strip_prefix(sp) {
                Some(r) => pp = r,
                None => return false,
            }
            if cs == ls {
                return false;
            }
            cs += 1;
            sp = &parts[cs].pron;
        }
    }
}

/// SemioticLatticePopulator::AddOrUpdate.
fn add_or_update(lat: &mut Lattice, ty: u8, bws: u32, b: u32, e: u32, new: Vec<Part>, spans: &mut Vec<(u32, u32)>) {
    let to_parts = || new.clone();
    let mut found = false;
    for k in 0..lat.begin_nodes[bws as usize].len() {
        let x = lat.begin_nodes[bws as usize][k] as usize;
        if lat.nodes[x].end == e && prons_eq(&lat.nodes[x].parts, &new) && lat.nodes[x].sem == 0 {
            lat.nodes[x].parts = to_parts();
            lat.nodes[x].sem = ty;
            if !spans.contains(&(bws, e)) {
                spans.push((bws, e));
            }
            found = true;
        }
    }
    if !found {
        let x = lat.insert(bws, b, e, to_parts()) as usize;
        lat.nodes[x].sem = ty;
        lat.nodes[x].unk = true;
        if !spans.contains(&(bws, e)) {
            spans.push((bws, e));
        }
    }
}

/// SubstringDistances for the salient tokens: where each token starts, in the order of first occurrence.
struct Salient<'t> {
    subs: Vec<(&'t str, Vec<u32>)>,
}

impl<'t> Salient<'t> {
    fn new(t: &Text, tokens: &[&'t str]) -> Self {
        let mut subs: Vec<(&'t str, Vec<u32>)> = Vec::new();
        if tokens.is_empty() {
            return Salient { subs };
        }
        // a common prefix search returns the shorter tokens first
        let mut by_len: Vec<&'t str> = tokens.to_vec();
        by_len.sort_by_key(|x| x.len());
        for i in 0..t.n() {
            let rest = &t.s[t.off[i as usize]..];
            for &tok in &by_len {
                if rest.starts_with(tok) {
                    match subs.iter_mut().find(|(k, _)| *k == tok) {
                        Some((_, v)) => v.push(i),
                        None => subs.push((tok, vec![i])),
                    }
                }
            }
        }
        Salient { subs }
    }
}

/// Mecari's CodePointDistances for letters: distances to the nearest letter at or before / at or after.
struct Nearest {
    left: Vec<Option<u32>>,
    right: Vec<Option<u32>>,
}

impl Nearest {
    fn new(t: &Text) -> Self {
        let n = t.cps.len();
        let pred = |i: usize| is_letter_cat(t.cats[i]);
        let mut left = vec![None; n + 1];
        let mut right = vec![None; n + 1];
        let Some(first) = (0..n).find(|&i| pred(i)) else { return Nearest { left, right } };
        for (i, r) in right.iter_mut().enumerate().take(first) {
            *r = Some((first - i) as u32);
        }
        left[first] = Some(0);
        right[first] = Some(0);
        let mut m = first;
        for (i, l) in left.iter_mut().enumerate().take(n).skip(first + 1) {
            if pred(i) {
                m = i;
            }
            *l = Some((i - m) as u32);
        }
        left[n] = Some((n - m) as u32);
        for r in right.iter_mut().skip(m) {
            *r = None;
        }
        right[m] = Some(0);
        for i in (0..m).rev() {
            if pred(i) {
                m = i;
            }
            right[i] = Some((m - i) as u32);
        }
        Nearest { left, right }
    }
}

/// sqrt without std (Newton's method; exact for the perfect squares and close otherwise).
fn libm_sqrt(x: f64) -> f64 {
    if x <= 0.0 {
        return 0.0;
    }
    let mut r = if x >= 1.0 { x } else { 1.0 };
    for _ in 0..64 {
        let nr = 0.5 * (r + x / r);
        if nr == r {
            break;
        }
        r = nr;
    }
    r
}
