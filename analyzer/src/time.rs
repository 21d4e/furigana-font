//! Mecari's times of day (semiotic/japanese_populate_times.cc, japanese_time_verbalization.cc and
//! time_zone_data): 14:30, 9:05:30, 10:30 a.m., 18:00 JST, 9:00 UTC+9, read on the 24-hour clock (じゅうよじ
//! さんじゅっぷん) and on the 12-hour one (ごご によじ さんじゅっぷん).
//!
//! Ratios (semiotic/japanese_populate_ratios.cc: 3:1 さん たい いち), which Mecari finds just before the times and
//! which take the "number:number" the times leave, are here too.
//!
//! The time zones are section TZON of the converted model (tools/convert.py), a plain list in place of the trie.

use crate::dict::Part;
use crate::semiotic::{self as sm, NumSpan, P};
use alloc::string::String;
use alloc::vec::Vec;

pub const TIME_OF_DAY_24: u8 = 8;
pub const TIME_OF_DAY_12: u8 = 9;
pub const RATIO: u8 = 18;

pub fn type_name(t: u8) -> Option<&'static str> {
    Some(match t {
        TIME_OF_DAY_24 => "TIME_OF_DAY_24",
        TIME_OF_DAY_12 => "TIME_OF_DAY_12",
        RATIO => "RATIO",
        _ => return None,
    })
}

const MAX_TIME_HOUR: u32 = 32;

struct Zone<'a> {
    symbol: &'a str,
    prons: Vec<&'a str>,
    spellings: Vec<&'a str>,
}

pub struct TimeZones<'a> {
    zones: Vec<Zone<'a>>,
}

impl<'a> TimeZones<'a> {
    pub fn new(sec: &'a [u8]) -> Option<Self> {
        let text = core::str::from_utf8(sec).ok()?;
        let mut zones = Vec::new();
        let list = |s: &'a str| if s == "-" { Vec::new() } else { s.split(' ').collect() };
        for l in text.split('\n').filter(|l| !l.is_empty()) {
            let f: Vec<&'a str> = l.split('\t').collect();
            if f.len() != 3 {
                return None;
            }
            zones.push(Zone { symbol: f[0], prons: list(f[1]), spellings: list(f[2]) });
        }
        Some(TimeZones { zones })
    }

    fn longest_prefix(&self, s: &[u8]) -> Option<&Zone<'a>> {
        let mut best: Option<&Zone<'a>> = None;
        for z in &self.zones {
            if s.starts_with(z.symbol.as_bytes()) && best.map_or(true, |b| z.symbol.len() > b.symbol.len()) {
                best = Some(z);
            }
        }
        best
    }
}

struct UtcOffset {
    positive: bool,
    hour: u32,
    minute: Option<u32>,
}

struct ZoneMatch<'z, 'a> {
    zone: &'z Zone<'a>,
    /// The bytes matched: the symbol, then an offset (UTC+9) and a Z, if any.
    len: usize,
    offset: Option<UtcOffset>,
}

fn alnum_at(s: &[u8], i: usize) -> bool {
    i < s.len() && s[i].is_ascii_alphanumeric()
}

fn skip_ascii_ws(s: &[u8], mut i: usize) -> usize {
    while i < s.len() && s[i].is_ascii_whitespace() {
        i += 1;
    }
    i
}

/// MatchUtcOffset: +9, -05, +5:30 (returns the offset and its length).
fn match_utc_offset(s: &[u8]) -> Option<(UtcOffset, usize)> {
    let positive = match s.first()? {
        b'+' => true,
        b'-' => false,
        _ => return None,
    };
    let mut i = 1;
    if !s.get(i)?.is_ascii_digit() {
        return None;
    }
    let hour;
    if s.get(i + 1).map_or(false, |c| c.is_ascii_digit()) {
        hour = ((s[i] - b'0') * 10 + (s[i + 1] - b'0')) as u32;
        if hour > 14 {
            return None;
        }
        i += 2;
    } else {
        hour = (s[i] - b'0') as u32;
        i += 1;
    }
    if s.get(i).map_or(false, |c| c.is_ascii_digit()) {
        return None;
    }
    let mut minute = None;
    for (m, v) in [(&b":00"[..], 0), (&b":30"[..], 30), (&b":45"[..], 45)] {
        if s[i..].starts_with(m) {
            minute = Some(v);
            i += 3;
            break;
        }
    }
    if s.get(i).map_or(false, |c| c.is_ascii_digit()) {
        return None;
    }
    Some((UtcOffset { positive, hour, minute }, i))
}

/// TimeZoneData::MatchPrefix.
fn match_zone<'z, 'a>(tz: &'z TimeZones<'a>, s: &[u8]) -> Option<ZoneMatch<'z, 'a>> {
    let zone = tz.longest_prefix(s)?;
    let mut m = ZoneMatch { zone, len: zone.symbol.len(), offset: None };
    let mut rest = skip_ascii_ws(s, m.len);
    if rest == s.len() {
        return Some(m);
    }
    if s[rest].is_ascii_alphanumeric() {
        return None;
    }
    if zone.symbol == "UTC" || zone.symbol == "GMT" {
        if let Some((off, n)) = match_utc_offset(&s[rest..]) {
            rest += n;
            m.len = rest;
            m.offset = Some(off);
        }
    }
    if rest == s.len() {
        return Some(m);
    }
    for z in [&b".Z"[..], &b"Z"[..]] {
        if s[rest..].starts_with(z) {
            if !alnum_at(s, rest + z.len()) {
                m.len = rest + z.len();
            }
            break;
        }
    }
    Some(m)
}

pub struct Text<'t> {
    pub cps: &'t [u32],
    pub s: &'t str,
    pub off: &'t [usize],
    pub ws: &'t [bool],
    /// The general category of each code point (Mecari's, as `analyze` computes it).
    pub cats: &'t [u8],
    /// Whether each code point is in the Latin script.
    pub latin: &'t [bool],
    /// Whether each code point is a number (general category Nd, Nl or No).
    pub number: &'t [bool],
}

impl Text<'_> {
    fn len(&self) -> u32 {
        self.cps.len() as u32
    }
    fn is(&self, i: u32, c: char) -> bool {
        i < self.len() && self.cps[i as usize] == c as u32
    }
    fn cp_index(&self, byte: usize) -> u32 {
        self.off.partition_point(|&o| o < byte) as u32
    }
    fn last_preceding_space(&self, pos: u32) -> u32 {
        let mut i = pos;
        while i > 0 && self.ws[i as usize - 1] {
            i -= 1;
        }
        i
    }
    /// kLatinAM or kLatinPM (`letter` a or p) from `pos` with nothing Latin after it: returns the end.
    fn am_pm_from(&self, pos: u32, letter: char) -> Option<u32> {
        let mut p = pos;
        while self.is(p, ' ') {
            p += 1;
        }
        let m = if self.is(p, letter) {
            'm'
        } else if self.is(p, letter.to_ascii_uppercase()) {
            'M'
        } else {
            return None;
        };
        p += 1;
        if self.is(p, '.') {
            p += 1;
        }
        if self.is(p, ' ') {
            p += 1;
        }
        if !self.is(p, m) {
            return None;
        }
        p += 1;
        if self.is(p, '.') {
            p += 1;
        }
        if p < self.len() && self.latin[p as usize] {
            return None;
        }
        Some(p)
    }
    /// kLatinAM or kLatinPM ending at `pos`, matched backwards, with nothing Latin before it: returns the start.
    fn am_pm_before(&self, pos: u32, letter: char) -> Option<u32> {
        let at = |p: u32, c: char| p > 0 && self.is(p - 1, c);
        for (a, m) in [(letter, 'm'), (letter.to_ascii_uppercase(), 'M')] {
            let mut p = pos;
            if at(p, '.') {
                p -= 1;
            }
            if !at(p, m) {
                continue;
            }
            p -= 1;
            if at(p, ' ') {
                p -= 1;
            }
            if at(p, '.') {
                p -= 1;
            }
            if !at(p, a) {
                continue;
            }
            p -= 1;
            if p > 0 && self.latin[p as usize - 1] {
                return None;
            }
            return Some(p);
        }
        None
    }
    fn ends_with_at(&self, pos: u32, s: &str) -> bool {
        self.s[..self.off[pos as usize]].ends_with(s)
    }
}

fn part(pron: &str, spelling: &str) -> Part {
    Part { pron: String::from(pron), spelling: String::from(spelling) }
}

fn from_p(ps: &[P]) -> Vec<Part> {
    ps.iter().map(|p| part(p.pron, p.spelling)).collect()
}

fn cardinal(n: u32) -> Vec<Part> {
    let mut d: Vec<u8> = Vec::new();
    let mut x = n;
    loop {
        d.insert(0, (x % 10) as u8);
        x /= 10;
        if x == 0 {
            break;
        }
    }
    from_p(&sm::cardinal(&d, false))
}

/// VerbalizeHours.
fn hours_parts(hours: u32) -> Vec<Part> {
    let mut r = if hours == 0 {
        alloc::vec![part(sm::ZERO_REI.pron, sm::ZERO_REI.spelling)]
    } else {
        let mut v = cardinal(hours);
        let last = v.last_mut().unwrap();
        match hours % 10 {
            4 => *last = part("よ", "四"),
            7 => *last = part("しち", "七"),
            9 => *last = part("く", "九"),
            _ => {}
        }
        v
    };
    r.push(part("じ", "時"));
    r
}

/// VerbalizeMinutes0To60.
fn minutes_parts(minutes: u32) -> Vec<Part> {
    let fun = part("ふん", "分");
    let pun = part("ぷん", "分");
    if minutes == 0 {
        return alloc::vec![part(sm::ZERO_REI.pron, sm::ZERO_REI.spelling), fun];
    }
    let short = |d: u32| {
        let p = &sm::DIGITS_SHORT[d as usize];
        part(p.pron, p.spelling)
    };
    let (first, last) = (minutes / 10, minutes % 10);
    let mut r = Vec::new();
    if minutes >= 10 {
        if first != 1 {
            r.push(short(first));
        }
        if last == 0 {
            r.push(part("じゅっ", "十"));
            r.push(pun);
            return r;
        }
        r.push(part(sm::TEN.pron, sm::TEN.spelling));
    }
    match last {
        1 => r.extend([part("いっ", "一"), pun]),
        3 | 4 => r.extend([short(last), pun]),
        6 => r.extend([part("ろっ", "六"), pun]),
        8 => r.extend([part("はっ", "八"), pun]),
        _ => r.extend([short(last), fun]),
    }
    r
}

/// VerbalizeTime (hours at most 32, minutes and seconds at most 60, as the populator checks).
fn verbalize(mut hours: u32, minutes: u32, seconds: Option<u32>, twelve: bool) -> Vec<Part> {
    let mut r = Vec::new();
    if twelve {
        hours %= 24;
        r.push(if hours < 13 { part("ごぜん", "午前") } else { part("ごご", "午後") });
        if hours == 0 {
            hours = 12;
        } else if hours > 12 {
            hours -= 12;
        }
    }
    r.extend(hours_parts(hours));
    if minutes > 0 {
        r.extend(minutes_parts(minutes));
    }
    if let Some(s) = seconds {
        r.extend(cardinal(s));
        r.push(part("びょう", "秒"));
    }
    r
}

/// VerbalizeUtcOffset.
fn utc_offset_parts(o: &UtcOffset) -> Vec<Part> {
    let mut r = alloc::vec![if o.positive { part("ぷらす", "プラス") } else { part("まいなす", "マイナス") }];
    match o.minute {
        Some(m) if m != 0 => {
            r.extend(hours_parts(o.hour));
            if m == 30 {
                r.push(part("はん", "半"));
            } else {
                r.extend(minutes_parts(m));
            }
        }
        _ => r.extend(cardinal(o.hour)),
    }
    r
}

fn as_int(s: &NumSpan) -> u32 {
    s.digits.iter().fold(0u32, |a, &d| a.saturating_mul(10).saturating_add(d as u32))
}

/// What PopulateTimes adds: (type, begin_ws, begin, end, parts), in Mecari's order.
pub type Add = (u8, u32, u32, u32, Vec<Part>);

fn adjacent(t: &Text, a: &NumSpan, b: &NumSpan, seps: &[char]) -> bool {
    a.e + 1 == b.b && seps.iter().any(|&c| t.is(a.e, c))
}

fn is_ratio_sep(t: &Text, i: u32) -> bool {
    t.is(i, ':') || t.is(i, '∶') || t.is(i, '-')
}

/// RatioPopulator::IsValidNumeratorDenominator.
fn is_ratio(t: &Text, a: &NumSpan, b: &NumSpan) -> bool {
    let cardinal = |s: &NumSpan| !s.has_kanji() && !s.decimal_int && !s.is_decimal_frac() && s.verbalizable_as_cardinal();
    if !cardinal(a) || !cardinal(b) {
        return false;
    }
    // a separator right after the numerator, or one between single spaces
    let sep_end = if is_ratio_sep(t, a.e) {
        Some(a.e + 1)
    } else if t.is(a.e, ' ') && is_ratio_sep(t, a.e + 1) && t.is(a.e + 2, ' ') {
        Some(a.e + 3)
    } else {
        None
    };
    if sep_end != Some(b.b) {
        return false;
    }
    if a.bws > 0 && is_ratio_sep(t, a.bws - 1) {
        return false;
    }
    let mut p = b.e;
    if t.is(p, ' ') {
        p += 1;
    }
    !(is_ratio_sep(t, p) || (t.is(p, '.') && p + 1 < t.len() && t.number[p as usize + 1]))
}

/// RatioPopulator::Populate.
pub fn populate_ratios(t: &Text, spans: &[NumSpan]) -> Vec<Add> {
    let mut out = Vec::new();
    let mut i = 0;
    while i + 1 < spans.len() {
        let (a, b) = (&spans[i], &spans[i + 1]);
        if !is_ratio(t, a, b) {
            i += 1;
            continue;
        }
        if a.digits.len() <= sm::MAX_CARDINAL_DIGITS && b.digits.len() <= sm::MAX_CARDINAL_DIGITS {
            let mut parts = from_p(&sm::cardinal(&a.digits, true));
            // ApplyTaiSokuon compares with the pronunciations' いち and じゅー; the readings' じゅう stays
            if let Some(last) = parts.last_mut() {
                if last.pron == "いち" {
                    last.pron = String::from("いっ");
                } else if last.pron == "じゅー" {
                    last.pron = String::from("じゅっ");
                }
            }
            parts.push(part("たい", "対"));
            parts.extend(from_p(&sm::cardinal(&b.digits, true)));
            out.push((RATIO, a.bws, a.b, b.e, parts));
        }
        i += 2;
    }
    out
}

/// TimesPopulator::Populate.
pub fn populate(t: &Text, tz: Option<&TimeZones>, spans: &[NumSpan]) -> Vec<Add> {
    let mut out = Vec::new();
    let mut i = 1;
    while i < spans.len() {
        let (h, m) = (&spans[i - 1], &spans[i]);
        let is_time = !h.has_kanji()
            && !m.has_kanji()
            && adjacent(t, h, m, &[':'])
            && !(h.b >= 2 && t.is(h.b - 1, ':') && t.cats[h.b as usize - 2] == crate::unicode::CAT_ND)
            && h.digits.len() <= 2
            && m.digits.len() == 2;
        if !is_time {
            i += 1;
            continue;
        }
        let (hours, minutes) = (as_int(h), as_int(m));
        if hours > MAX_TIME_HOUR || minutes >= 60 {
            i += 1;
            continue;
        }
        let (mut bws, mut b, mut e) = (h.bws, h.b, m.e);
        let mut seconds = None;
        if i + 1 < spans.len() && adjacent(t, m, &spans[i + 1], &[':', '.']) && !spans[i + 1].has_kanji() {
            let s = &spans[i + 1];
            if s.digits.len() > 2 || as_int(s) > 60 {
                i += 1;
                continue;
            }
            seconds = Some(as_int(s));
            e = s.e;
        }
        let am_before = t.am_pm_before(h.bws, 'a');
        let pm_before = t.am_pm_before(h.bws, 'p');
        let am_after = t.am_pm_from(m.e, 'a');
        let pm_after = t.am_pm_from(m.e, 'p');
        if let Some(p) = am_before.or(pm_before) {
            b = p;
            bws = t.last_preceding_space(p);
        } else if let Some(p) = am_after.or(pm_after) {
            e = p;
        }
        let affix = am_before.is_some() || pm_before.is_some() || am_after.is_some() || pm_after.is_some();
        let mut zone = None;
        if !affix && e != t.len() {
            if let Some(tz) = tz {
                let start = skip_ascii_ws(t.s.as_bytes(), t.off[e as usize]);
                if let Some(zm) = match_zone(tz, &t.s.as_bytes()[start..]) {
                    e = t.cp_index(start + zm.len);
                    zone = Some(zm);
                }
            }
        }
        if !affix {
            let mut parts = Vec::new();
            let mut has_zone_parts = false;
            if let Some(zm) = &zone {
                for (k, p) in zm.zone.prons.iter().enumerate() {
                    parts.push(part(p, zm.zone.spellings.get(k).copied().unwrap_or("")));
                }
                has_zone_parts = !zm.zone.prons.is_empty();
                if let Some(o) = &zm.offset {
                    parts.extend(utc_offset_parts(o));
                }
            }
            parts.extend(verbalize(hours, minutes, seconds, false));
            if let Some(zm) = &zone {
                if !has_zone_parts {
                    for c in zm.zone.symbol.bytes().filter(|c| c.is_ascii_alphabetic()) {
                        let up = [c.to_ascii_uppercase()];
                        parts.push(part(crate::analyze::ascii_letter_pron(c), core::str::from_utf8(&up).unwrap()));
                    }
                }
            }
            out.push((TIME_OF_DAY_24, bws, b, e, parts));
        }
        let japanese_period = t.ends_with_at(h.bws, "ごぜん") || t.ends_with_at(h.bws, "ごご");
        if !japanese_period && zone.is_none() {
            let pm = pm_before.is_some() || pm_after.is_some();
            let hh = if pm && hours < 12 { hours + 12 } else { hours };
            out.push((TIME_OF_DAY_12, bws, b, e, verbalize(hh, minutes, seconds, true)));
        }
        i += if seconds.is_some() { 3 } else { 2 };
    }
    out
}
