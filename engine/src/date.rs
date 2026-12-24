//! Mecari's fractions (semiotic/japanese_populate_fractions.cc, japanese_fraction_verbalization.cc and
//! vulgar_fraction_data.cc: 1/2 に ぶん の いち, 1 1/2 いち と に ぶん の いち, ½) and dates
//! (japanese_populate_dates.cc and japanese_date_verbalization.cc: 1/2 いちがつ ふつか, 2026/12/18,
//! H31.4.30 へいせい さんじゅういちねん しがつ さんじゅうにち, and lists of years like 1990、2000).
//!
//! "1/2" gets both a fraction and a date; which one is read is left to the scorer, as in Mecari.

use crate::dict::Part;
use crate::semiotic::{self as sm, NumSpan};
use crate::time::{Add, Text};
use alloc::string::String;
use alloc::vec::Vec;

pub const FRACTION: u8 = 7;
pub const DATE_DM: u8 = 10;
pub const DATE_MD: u8 = 11;
pub const DATE_MY: u8 = 12;
pub const DATE_YM: u8 = 13;
pub const DATE_YMD: u8 = 14;
pub const DATE_DMY: u8 = 15;
pub const DATE_MDY: u8 = 16;
pub const DATE_RYMD: u8 = 17;
pub const YEARS_LIST: u8 = 28;

pub fn type_name(t: u8) -> Option<&'static str> {
    Some(match t {
        FRACTION => "FRACTION",
        DATE_DM => "DATE_DM",
        DATE_MD => "DATE_MD",
        DATE_MY => "DATE_MY",
        DATE_YM => "DATE_YM",
        DATE_YMD => "DATE_YMD",
        DATE_DMY => "DATE_DMY",
        DATE_MDY => "DATE_MDY",
        DATE_RYMD => "DATE_RYMD",
        YEARS_LIST => "YEARS_LIST",
        _ => return None,
    })
}

fn part(pron: &str, spelling: &str) -> Part {
    Part { pron: String::from(pron), spelling: String::from(spelling) }
}

fn cardinal_digits(d: &[u8]) -> Option<Vec<Part>> {
    if d.is_empty() || d.len() > sm::MAX_CARDINAL_DIGITS {
        return None;
    }
    Some(sm::cardinal(d, false).iter().map(|p| part(p.pron, p.spelling)).collect())
}

fn digits_of(n: u32) -> Vec<u8> {
    let mut d: Vec<u8> = Vec::new();
    let mut x = n;
    loop {
        d.insert(0, (x % 10) as u8);
        x /= 10;
        if x == 0 {
            break;
        }
    }
    d
}

fn cardinal(n: u32) -> Vec<Part> {
    cardinal_digits(&digits_of(n)).unwrap()
}

fn as_int(s: &NumSpan) -> u32 {
    s.digits.iter().fold(0u32, |a, &d| a.saturating_mul(10).saturating_add(d as u32))
}

fn is_arabic_cardinal(s: &NumSpan) -> bool {
    !s.has_kanji() && !s.decimal_int && !s.is_decimal_frac() && s.verbalizable_as_cardinal()
}

fn at(t: &Text, i: u32, c: char) -> bool {
    (i as usize) < t.cps.len() && t.cps[i as usize] == c as u32
}

fn last_preceding_space(t: &Text, pos: u32) -> u32 {
    let mut i = pos;
    while i > 0 && t.ws[i as usize - 1] {
        i -= 1;
    }
    i
}

// ---------------------------------------------------------------------------------------------------------------
// fractions

fn is_frac_sep(t: &Text, i: u32) -> bool {
    at(t, i, '/') || at(t, i, '\u{2044}')
}

/// GetVulgarFractionValue: (numerator, denominator).
fn vulgar(c: u32) -> Option<(u8, u8)> {
    const LATIN1: [(u8, u8); 3] = [(1, 4), (1, 2), (3, 4)];
    const FORMS: [(u8, u8); 15] =
        [(1, 7), (1, 9), (1, 10), (1, 3), (2, 3), (1, 5), (2, 5), (3, 5), (4, 5), (1, 6), (5, 6), (1, 8), (3, 8), (5, 8), (7, 8)];
    match c {
        0xBC..=0xBE => Some(LATIN1[(c - 0xBC) as usize]),
        0x2150..=0x215E => Some(FORMS[(c - 0x2150) as usize]),
        _ => None,
    }
}

/// VerbalizeFraction: (int と) denominator ぶん の numerator.
fn verbalize_fraction(int_part: &[u8], num: &[u8], den: &[u8]) -> Option<Vec<Part>> {
    let n = cardinal_digits(num)?;
    let d = cardinal_digits(den)?;
    let mut r = Vec::new();
    if !int_part.is_empty() {
        r.extend(cardinal_digits(int_part)?);
        r.push(part("と", ""));
    }
    r.extend(d);
    r.push(part("ぶん", "分"));
    r.push(part("の", ""));
    r.extend(n);
    Some(r)
}

/// FractionPopulator::IsValidIntPart.
fn valid_int_part(t: &Text, s: &NumSpan, frac_begin: u32) -> bool {
    if !is_arabic_cardinal(s) {
        return false;
    }
    let p = if at(t, s.e, ' ') { s.e + 1 } else { s.e };
    p == frac_begin && !(s.b > 0 && is_frac_sep(t, s.b - 1))
}

/// FractionPopulator::IsValidNumeratorDenominator.
fn valid_num_den(t: &Text, n: &NumSpan, d: &NumSpan) -> bool {
    if !is_arabic_cardinal(n) || !is_arabic_cardinal(d) {
        return false;
    }
    let sep_end = if is_frac_sep(t, n.e) {
        Some(n.e + 1)
    } else if at(t, n.e, ' ') && is_frac_sep(t, n.e + 1) && at(t, n.e + 2, ' ') {
        Some(n.e + 3)
    } else {
        None
    };
    if sep_end != Some(d.b) {
        return false;
    }
    if n.bws > 0 && is_frac_sep(t, n.bws - 1) {
        return false;
    }
    let p = if at(t, d.e, ' ') { d.e + 1 } else { d.e };
    !is_frac_sep(t, p)
}

/// FractionPopulator::Populate.
pub fn populate_fractions(t: &Text, spans: &[NumSpan]) -> Vec<Add> {
    let mut out = Vec::new();
    // vulgar fractions (½, 1½)
    let mut cur = 0usize;
    for i in 0..t.cps.len() as u32 {
        let Some((num, den)) = vulgar(t.cps[i as usize]) else { continue };
        let mut int_part: Option<&NumSpan> = None;
        while cur < spans.len() {
            let s = &spans[cur];
            if s.e > i {
                break;
            }
            if valid_int_part(t, s, i) {
                int_part = Some(s);
                break;
            }
            cur += 1;
        }
        let (bws, b) = match int_part {
            Some(s) => (s.bws, s.b),
            None => (last_preceding_space(t, i), i),
        };
        let den: Vec<u8> = if den == 10 { alloc::vec![1, 0] } else { alloc::vec![den] };
        let ip: &[u8] = int_part.map(|s| &s.digits[..]).unwrap_or(&[]);
        if let Some(parts) = verbalize_fraction(ip, &[num], &den) {
            out.push((FRACTION, bws, b, i + 1, parts));
        }
    }
    // the others (1/2, 1 1/2)
    if spans.is_empty() {
        return out;
    }
    let mut i = 0usize;
    while i + 1 < spans.len() {
        let (ip, n, d);
        if i + 2 < spans.len() && valid_int_part(t, &spans[i], spans[i + 1].b) && valid_num_den(t, &spans[i + 1], &spans[i + 2]) {
            ip = Some(&spans[i]);
            n = &spans[i + 1];
            d = &spans[i + 2];
            i += 2;
        } else if valid_num_den(t, &spans[i], &spans[i + 1]) {
            ip = None;
            n = &spans[i];
            d = &spans[i + 1];
            i += 1;
        } else {
            i += 1;
            continue;
        }
        let first = ip.unwrap_or(n);
        let ipd: &[u8] = ip.map(|s| &s.digits[..]).unwrap_or(&[]);
        if let Some(parts) = verbalize_fraction(ipd, &n.digits, &d.digits) {
            out.push((FRACTION, first.bws, first.b, d.e, parts));
        }
        i += 1;
    }
    out
}

// ---------------------------------------------------------------------------------------------------------------
// dates

const DAY: u8 = 1;
const MONTH: u8 = 2;
const YEAR: u8 = 4;

/// Analyze: which parts of a date the number can be.
fn analyze(s: &NumSpan) -> u8 {
    let d = &s.digits;
    if d.is_empty() || s.has_decimal_quantity() {
        return 0;
    }
    let mut r = 0;
    if d[0] == 0 {
        if d.len() == 2 && d[1] != 0 {
            r = DAY | MONTH | YEAR;
        }
    } else if d.len() < 5 {
        if d.len() >= 2 {
            r |= YEAR;
        }
        if d.len() <= 2 && as_int(s) <= 31 {
            r |= DAY;
            if as_int(s) <= 12 {
                r |= MONTH;
            }
        }
    }
    r
}

#[derive(Clone, Copy, PartialEq)]
enum Era {
    None,
    Meiji,
    Taisho,
    Showa,
    Heisei,
    Reiwa,
}

fn era_latin(c: u32) -> Era {
    match char::from_u32(c).unwrap_or('\0') {
        'm' | 'M' => Era::Meiji,
        't' | 'T' => Era::Taisho,
        's' | 'S' => Era::Showa,
        'h' | 'H' => Era::Heisei,
        'r' | 'R' => Era::Reiwa,
        _ => Era::None,
    }
}

fn era_japanese(c: u32) -> Era {
    match char::from_u32(c).unwrap_or('\0') {
        '明' => Era::Meiji,
        '大' => Era::Taisho,
        '昭' => Era::Showa,
        '平' => Era::Heisei,
        '令' => Era::Reiwa,
        _ => Era::None,
    }
}

/// ParseRegnalEra: the era letter or kanji just before the year.
fn parse_era(t: &Text, year: &NumSpan) -> Era {
    if year.digits.len() > 2 {
        return Era::None;
    }
    let era_cp = if year.b == 0 { 0 } else { t.cps[year.b as usize - 1] };
    let e = era_latin(era_cp);
    if e != Era::None {
        if year.b >= 2 {
            let k = year.b as usize - 2;
            if t.cats[k] == crate::unicode::CAT_ND || t.latin[k] {
                return Era::None;
            }
        }
        return e;
    }
    era_japanese(era_cp)
}

fn era_parts(e: Era) -> Vec<Part> {
    let (p, s) = match e {
        Era::Meiji => ("めいじ", "明治"),
        Era::Taisho => ("たいしょう", "大正"),
        Era::Showa => ("しょうわ", "昭和"),
        Era::Heisei => ("へいせい", "平成"),
        Era::Reiwa => ("れいわ", "令和"),
        Era::None => return Vec::new(),
    };
    alloc::vec![part(p, s)]
}

/// VerbalizeYear.
fn year_parts(year: u32) -> Vec<Part> {
    let mut r = cardinal(year);
    if r.last().map(|p| p.pron == "よん").unwrap_or(false) {
        *r.last_mut().unwrap() = part("よ", "");
    }
    r.push(part("ねん", "年"));
    r
}

/// VerbalizeMonth.
fn month_parts(month: u32) -> Vec<Part> {
    let mut r = match month {
        4 => alloc::vec![part("し", "四")],
        7 => alloc::vec![part("しち", "七")],
        9 => alloc::vec![part("く", "九")],
        _ => cardinal(month),
    };
    r.push(part("がつ", "月"));
    r
}

/// VerbalizeMonthDay (the readings).
fn day_parts(day: u32) -> Vec<Part> {
    let ka = part("か", "日");
    let nichi = part("にち", "日");
    let ju = || part("じゅう", "十");
    let ones = |d: u32| -> Part {
        match d {
            1 => part("いち", "一"),
            2 => part("に", "二"),
            3 => part("さん", "三"),
            4 => part("よっ", "四"),
            5 => part("ご", "五"),
            6 => part("ろく", "六"),
            7 => part("しち", "七"),
            8 => part("はち", "八"),
            _ => part("く", "九"),
        }
    };
    match day {
        1 => alloc::vec![part("ついたち", "一日")],
        2 => alloc::vec![part("ふつ", "二"), ka],
        3 => alloc::vec![part("みっ", "三"), ka],
        4 => alloc::vec![part("よっ", "四"), ka],
        5 => alloc::vec![part("いつ", "五"), ka],
        6 => alloc::vec![part("むい", "六"), ka],
        7 => alloc::vec![part("なの", "七"), ka],
        8 => alloc::vec![part("よう", "八"), ka],
        9 => alloc::vec![part("ここの", "九"), ka],
        10 => alloc::vec![part("とう", "十"), ka],
        20 => alloc::vec![part("はつか", "二十日")],
        30 => alloc::vec![part("さん", "三"), ju(), nichi],
        11..=19 | 21..=29 | 31 => {
            let mut r = Vec::new();
            if day > 20 {
                r.push(ones(day / 10));
            }
            r.push(ju());
            let o = day % 10;
            r.push(ones(o));
            r.push(if o == 4 { ka } else { nichi });
            r
        }
        _ => Vec::new(),
    }
}

fn month_day(month: u32, day: u32) -> Option<Vec<Part>> {
    if !(1..=12).contains(&month) || !(1..=31).contains(&day) {
        return None;
    }
    let mut r = month_parts(month);
    r.extend(day_parts(day));
    Some(r)
}

fn year_month(year: u32, month: u32) -> Option<Vec<Part>> {
    if !(1..=12).contains(&month) {
        return None;
    }
    let mut r = year_parts(year);
    r.extend(month_parts(month));
    Some(r)
}

fn full_date(year: u32, month: u32, day: u32) -> Option<Vec<Part>> {
    let mut r = year_parts(year);
    r.extend(month_day(month, day)?);
    Some(r)
}

fn is_date_sep(t: &Text, i: u32) -> bool {
    at(t, i, '/') || at(t, i, '-') || at(t, i, '.')
}

/// AdjacentWithSeparator with a one-character separator; returns it.
fn adjacent_sep(t: &Text, a: &NumSpan, b: &NumSpan) -> Option<u32> {
    if a.e + 1 == b.b && is_date_sep(t, a.e) {
        Some(t.cps[a.e as usize])
    } else {
        None
    }
}

/// DatePopulator::IsValidContext: no "digit + separator" just before and no "separator + digit" just after.
fn valid_context(t: &Text, b: u32, e: u32, sep: u32) -> bool {
    let disallowed = |i: u32| (i as usize) < t.cps.len() && {
        let c = t.cps[i as usize];
        c == sep || c == '/' as u32 || c == ':' as u32
    };
    let digit = |i: u32| (i as usize) < t.cps.len() && (b'0' as u32..=b'9' as u32).contains(&t.cps[i as usize]);
    let before = b >= 2 && disallowed(b - 1) && digit(b - 2);
    let after = disallowed(e) && digit(e + 1);
    !before && !after
}

fn two_part(t: &Text, a: &NumSpan, b: &NumSpan, out: &mut Vec<Add>) {
    let Some(sep) = adjacent_sep(t, a, b) else { return };
    if !valid_context(t, a.b, b.e, sep) {
        return;
    }
    let (pa, pb) = (analyze(a), analyze(b));
    let (x, y) = (as_int(a), as_int(b));
    let mut push = |ty: u8, parts: Option<Vec<Part>>| {
        if let Some(p) = parts {
            out.push((ty, a.bws, a.b, b.e, p));
        }
    };
    if pa & MONTH != 0 && pb & DAY != 0 {
        push(DATE_MD, month_day(x, y));
    }
    if a.digits.len() == 1 && b.digits.len() == 1 {
        return;
    }
    if pa & DAY != 0 && pb & MONTH != 0 {
        push(DATE_DM, month_day(y, x));
    }
    if pa & MONTH != 0 && pb & YEAR != 0 {
        push(DATE_MY, year_month(y, x));
    }
    if pa & YEAR != 0 && a.digits.len() > 2 && pb & MONTH != 0 {
        push(DATE_YM, year_month(x, y));
    }
}

fn three_part(t: &Text, a: &NumSpan, b: &NumSpan, c: &NumSpan, out: &mut Vec<Add>) {
    let Some(sep) = adjacent_sep(t, a, b) else { return };
    if !(b.e + 1 == c.b && (b.e as usize) < t.cps.len() && t.cps[b.e as usize] == sep) {
        return;
    }
    if !valid_context(t, a.b, c.e, sep) {
        return;
    }
    let (pa, pb, pc) = (analyze(a), analyze(b), analyze(c));
    let (x, y, z) = (as_int(a), as_int(b), as_int(c));
    let era = parse_era(t, a);
    if era == Era::None && a.digits.len() <= 1 && b.digits.len() <= 1 && c.digits.len() <= 1 {
        return;
    }
    if era != Era::None && pb & MONTH != 0 && pc & DAY != 0 && sep != '/' as u32 {
        let begin = a.b - 1;
        if let Some(d) = full_date(x, y, z) {
            let mut parts = era_parts(era);
            parts.extend(d);
            out.push((DATE_RYMD, last_preceding_space(t, begin), begin, c.e, parts));
        }
    }
    if pa & YEAR != 0 && pb & MONTH != 0 && pc & DAY != 0 {
        if let Some(p) = full_date(x, y, z) {
            out.push((DATE_YMD, a.bws, a.b, c.e, p));
        }
    }
    if pa & DAY != 0 && pb & MONTH != 0 && pc & YEAR != 0 {
        if let Some(p) = full_date(z, y, x) {
            out.push((DATE_DMY, a.bws, a.b, c.e, p));
        }
    }
    if pa & MONTH != 0 && pb & DAY != 0 && pc & YEAR != 0 {
        if let Some(p) = full_date(z, x, y) {
            out.push((DATE_MDY, a.bws, a.b, c.e, p));
        }
    }
}

/// IsYearLikeSequence: 1990、2000 (digits in fours, each starting with 1 or 2, grouped by 、).
fn year_like(s: &NumSpan) -> bool {
    if s.group_sep != '、' as u32 || s.digits.len() % 4 != 0 || s.has_decimal_quantity() || s.has_kanji() || s.decimal_int || s.is_decimal_frac() {
        return false;
    }
    s.digits.chunks(4).all(|c| c[0] == 1 || c[0] == 2)
}

/// DatePopulator::Populate.
pub fn populate_dates(t: &Text, spans: &[NumSpan]) -> Vec<Add> {
    let mut out = Vec::new();
    for i in 0..spans.len().saturating_sub(2) {
        three_part(t, &spans[i], &spans[i + 1], &spans[i + 2], &mut out);
    }
    for i in 0..spans.len().saturating_sub(1) {
        two_part(t, &spans[i], &spans[i + 1], &mut out);
    }
    for s in spans {
        if !year_like(s) {
            continue;
        }
        let mut parts = Vec::new();
        for (k, c) in s.digits.chunks(4).enumerate() {
            if k > 0 {
                parts.push(part("sil-s", ""));
            }
            parts.extend(cardinal_digits(c).unwrap_or_default());
        }
        out.push((YEARS_LIST, s.bws, s.b, s.e, parts));
    }
    out
}
