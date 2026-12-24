//! Numbers: Mecari's semiotic/japanese_numeric_spans.cc (where the numbers are), japanese_number_verbalization.cc
//! and japanese_populate_numbers.h (how they read), for the readings model (PronType::kReadings).
//! Dates and fractions are in date.rs, times and ratios in time.rs, money in money.rs; base-prefixed digits are left out.

use alloc::string::String;
use alloc::vec::Vec;

pub const MAX_CARDINAL_DIGITS: usize = 20;
const FACTORIZATION: [u8; MAX_CARDINAL_DIGITS] = [3, 2, 1, 16, 3, 2, 1, 12, 3, 2, 1, 8, 3, 2, 1, 4, 3, 2, 1, 0];

pub fn kanji_digit(c: u32) -> i32 {
    match char::from_u32(c).unwrap_or('\0') {
        '零' | '〇' => 0,
        '一' | '壱' => 1,
        '二' | '弐' => 2,
        '三' | '参' => 3,
        '四' => 4,
        '五' => 5,
        '六' => 6,
        '七' => 7,
        '八' => 8,
        '九' => 9,
        _ => -1,
    }
}
pub fn kanji_power(c: u32) -> i32 {
    match char::from_u32(c).unwrap_or('\0') {
        '十' | '拾' => 1,
        '百' => 2,
        '千' => 3,
        '万' | '萬' => 4,
        '億' => 8,
        '兆' => 12,
        '京' => 16,
        _ => -1,
    }
}
pub fn is_arabic(c: u32) -> bool {
    (0x30..=0x39).contains(&c)
}
pub fn digit_ak(c: u32) -> i32 {
    if is_arabic(c) {
        (c - 0x30) as i32
    } else {
        kanji_digit(c)
    }
}
fn is_group_sep(c: u32) -> bool {
    c == ',' as u32 || c == '、' as u32 || c == ' ' as u32
}

/// A reading part: the pronunciation and the spelling it covers.
#[derive(Clone, Debug, PartialEq)]
pub struct P {
    pub pron: &'static str,
    pub spelling: &'static str,
}
const fn p(pron: &'static str, spelling: &'static str) -> P {
    P { pron, spelling }
}

pub const ZERO: P = p("ぜろ", "ゼロ");
pub const ZERO_MARU: P = p("まる", "丸");
pub const ZERO_REI: P = p("れい", "零"); // kZeroReiReading
pub const TWO_LONG: P = p("にー", "二");
pub const TWO_SHORT: P = p("に", "二");
pub const FIVE_LONG: P = p("ごー", "五");
pub const FIVE_SHORT: P = p("ご", "五");
pub const TEN: P = p("じゅう", "十");
pub const DOT: P = p("てん", "点");
const HUNDRED: P = p("ひゃく", "百");
const THOUSAND: P = p("せん", "千");
const TEN_THOUSAND: P = p("まん", "万");
const HUNDRED_MILLION: P = p("おく", "億");
const TRILLION: P = p("ちょう", "兆");
const TEN_QUADRILLION: P = p("けい", "京");

const HUNDREDS: [P; 9] = [
    HUNDRED,
    p("にひゃく", "二百"),
    p("さんびゃく", "三百"),
    p("よんひゃく", "四百"),
    p("ごひゃく", "五百"),
    p("ろっぴゃく", "六百"),
    p("ななひゃく", "七百"),
    p("はっぴゃく", "八百"),
    p("きゅうひゃく", "九百"),
];
const HUNDREDS_SOKUON: [P; 9] = [
    p("ひゃっ", "百"),
    p("にひゃっ", "二百"),
    p("さんびゃっ", "三百"),
    p("よんひゃっ", "四百"),
    p("ごひゃっ", "五百"),
    p("ろっぴゃっ", "六百"),
    p("ななひゃっ", "七百"),
    p("はっぴゃっ", "八百"),
    p("きゅうひゃっ", "九百"),
];
const THOUSANDS: [P; 9] = [
    p("いっせん", "一千"),
    p("にせん", "二千"),
    p("さんぜん", "三千"),
    p("よんせん", "四千"),
    p("ごせん", "五千"),
    p("ろくせん", "六千"),
    p("ななせん", "七千"),
    p("はっせん", "八千"),
    p("きゅうせん", "九千"),
];
const TRILLIONS: [P; 9] = [
    p("いっちょう", "一兆"),
    p("にちょう", "二兆"),
    p("さんちょう", "三兆"),
    p("よんちょう", "四兆"),
    p("ごちょう", "五兆"),
    p("ろくちょう", "六兆"),
    p("ななちょう", "七兆"),
    p("はっちょう", "八兆"),
    p("きゅうちょう", "九兆"),
];
const TEN_QUADRILLIONS: [P; 9] = [
    p("いっけい", "一京"),
    p("にけい", "二京"),
    p("さんけい", "三京"),
    p("よんけい", "四京"),
    p("ごけい", "五京"),
    p("ろっけい", "六京"),
    p("ななけい", "七京"),
    p("はっけい", "八京"),
    p("きゅうけい", "九京"),
];
pub const DIGITS_SHORT: [P; 10] = [
    ZERO,
    p("いち", "一"),
    TWO_SHORT,
    p("さん", "三"),
    p("よん", "四"),
    FIVE_SHORT,
    p("ろく", "六"),
    p("なな", "七"),
    p("はち", "八"),
    p("きゅう", "九"),
];
pub fn digit_long(d: u8) -> P {
    match d {
        2 => TWO_LONG,
        5 => FIVE_LONG,
        _ => DIGITS_SHORT[d as usize].clone(),
    }
}
pub const ENGLISH: [P; 10] = [
    ZERO,
    p("わん", "ワン"),
    p("つー", "ツー"),
    p("すりー", "スリー"),
    p("ふぉー", "フォー"),
    p("ふぁいぶ", "ファイブ"),
    p("しっくす", "シックス"),
    p("せぶん", "セブン"),
    p("えいと", "エイト"),
    p("ないん", "ナイン"),
];

fn power_pron(power: i32) -> Option<P> {
    Some(match power {
        1 => TEN,
        2 => HUNDRED,
        3 => THOUSAND,
        4 => TEN_THOUSAND,
        8 => HUNDRED_MILLION,
        12 => TRILLION,
        16 => TEN_QUADRILLION,
        _ => return None,
    })
}

fn verbalize_factor(digits: &[u8], i: usize, fi: usize, prev_factor: i32, prev_digit: i32, out: &mut Vec<P>) -> bool {
    let digit = digits[i] as usize;
    let factor = FACTORIZATION[fi] as i32;
    if digit == 0 && (factor <= 3 || prev_factor >= 4) {
        return false;
    }
    if factor == 2 {
        out.push(HUNDREDS[digit - 1].clone());
    } else if factor == 3 {
        // 1000 alone is せん, but いっせん after higher digits or before a higher unit (21,000 にまんいっせん)
        if digit == 1 && ((prev_factor == -1 && digits.len() <= i + 4) || !(digits[i + 1] == 0 && digits[i + 2] == 0 && digits[i + 3] == 0)) {
            out.push(THOUSAND);
        } else {
            out.push(THOUSANDS[digit - 1].clone());
        }
    } else if factor == 12 {
        if digit == 0 {
            if prev_factor == 1 {
                *out.last_mut().unwrap() = p("じゅっちょう", "十兆");
            } else {
                out.push(TRILLION);
            }
        } else {
            out.push(TRILLIONS[digit - 1].clone());
        }
    } else if factor == 16 {
        if digit == 0 {
            if prev_factor == 1 {
                *out.last_mut().unwrap() = p("じゅっけい", "十京");
            } else {
                if prev_factor == 2 {
                    *out.last_mut().unwrap() = HUNDREDS_SOKUON[prev_digit as usize - 1].clone();
                }
                out.push(TEN_QUADRILLION);
            }
        } else {
            out.push(TEN_QUADRILLIONS[digit - 1].clone());
        }
    } else {
        if digit != 0 && !(digit == 1 && factor == 1) {
            out.push(DIGITS_SHORT[digit].clone());
        }
        if factor != 0 {
            out.push(power_pron(factor).unwrap());
        }
    }
    true
}

/// UnsafeVerbalizeCardinalFromDigits (at most MAX_CARDINAL_DIGITS digits).
pub fn cardinal(digits: &[u8], zero_rei: bool) -> Vec<P> {
    let mut out = Vec::new();
    if digits.len() == 1 && digits[0] == 0 {
        out.push(if zero_rei { ZERO_REI } else { ZERO });
        return out;
    }
    let mut fi = MAX_CARDINAL_DIGITS - digits.len();
    let (mut pf, mut pd) = (-1, -1);
    for i in 0..digits.len() {
        if verbalize_factor(digits, i, fi, pf, pd, &mut out) {
            pf = FACTORIZATION[fi] as i32;
            pd = digits[i] as i32;
        }
        fi += 1;
    }
    out
}

fn is_empty_or_all_zero(d: &[u8]) -> bool {
    d.iter().all(|&x| x == 0)
}

fn mul10(ip: &mut Vec<u8>, fp: &mut Vec<u8>) {
    if fp.is_empty() {
        if !is_empty_or_all_zero(ip) {
            ip.push(0);
        }
    } else {
        if !(is_empty_or_all_zero(ip) && fp[0] == 0) {
            ip.push(fp[0]);
        }
        fp.remove(0);
    }
}

/// VerbalizeDecimalFromDigits(omit_nil_frac_part = false, omit_trailing_frac_part_zeroes = false).
pub fn decimal(int_part: &[u8], frac_part: &[u8], quantity: &[u32]) -> Option<Vec<P>> {
    decimal_omit(int_part, frac_part, quantity, false, false)
}

/// VerbalizeDecimalFromDigits.
pub fn decimal_omit(int_part: &[u8], frac_part: &[u8], quantity: &[u32], omit_nil_frac: bool, omit_trailing_zeroes: bool) -> Option<Vec<P>> {
    let mut ip: Vec<u8> = int_part.to_vec();
    let mut fp: Vec<u8> = frac_part.to_vec();
    let mut q: Vec<u32> = quantity.to_vec();
    let qs = |s: &str| s.chars().map(|c| c as u32).collect::<Vec<u32>>();
    let normalized = if q == qs("百万") {
        mul10(&mut ip, &mut fp);
        mul10(&mut ip, &mut fp);
        q = qs("万");
        true
    } else if q == qs("千万") {
        mul10(&mut ip, &mut fp);
        mul10(&mut ip, &mut fp);
        mul10(&mut ip, &mut fp);
        q = qs("万");
        true
    } else if q == qs("十億") {
        mul10(&mut ip, &mut fp);
        q = qs("億");
        true
    } else {
        false
    };
    if normalized {
        if is_empty_or_all_zero(&ip) {
            ip = alloc::vec![0];
        }
        if is_empty_or_all_zero(&fp) {
            fp.clear();
        }
    }
    let has_frac_digits = if omit_nil_frac { !is_empty_or_all_zero(&fp) } else { !fp.is_empty() };
    if !has_frac_digits {
        if !q.is_empty() {
            // MultiplyByQuantity
            if is_empty_or_all_zero(&ip) {
                if ip.is_empty() {
                    ip.push(0);
                }
            } else {
                let mut total = 0;
                let mut prev = -1;
                for &c in &q {
                    let pw = kanji_power(c);
                    if pw == -1 || pw <= prev {
                        return None;
                    }
                    prev = pw;
                    total += pw;
                }
                ip.resize(ip.len() + total as usize, 0);
            }
        }
        if ip.len() > MAX_CARDINAL_DIGITS {
            return None;
        }
        return Some(cardinal(&ip, false));
    }
    let mut out = Vec::new();
    let use_zero_rei = is_empty_or_all_zero(&ip);
    if use_zero_rei {
        out.push(ZERO_REI);
    } else {
        if ip.len() > MAX_CARDINAL_DIGITS {
            return None;
        }
        out = cardinal(&ip, false);
        let last = out.last_mut().unwrap();
        match last.pron {
            "いち" => last.pron = "いっ",
            "はち" => last.pron = "はっ",
            "じゅう" => last.pron = "じゅっ",
            "に" => *last = TWO_LONG,
            "ご" => *last = FIVE_LONG,
            _ => {}
        }
    }
    out.push(DOT);
    if omit_trailing_zeroes {
        while fp.len() > 1 && fp[fp.len() - 1] == 0 {
            fp.pop();
        }
    }
    for &d in &fp {
        if d == 0 && use_zero_rei {
            out.push(ZERO_REI);
        } else {
            out.push(digit_long(d));
        }
    }
    if fp.len() == 1 && fp[0] != 0 {
        *out.last_mut().unwrap() = DIGITS_SHORT[fp[0] as usize].clone();
    }
    let last_digit = *fp.last().unwrap_or(&0);
    if !q.is_empty() {
        let hundred = '百' as u32;
        let thousand = '千' as u32;
        if last_digit == 2 || last_digit == 5 {
            *out.last_mut().unwrap() = DIGITS_SHORT[last_digit as usize].clone();
        } else if q[0] == hundred && matches!(last_digit, 3 | 6 | 8) {
            *out.last_mut().unwrap() = HUNDREDS[last_digit as usize - 1].clone();
            q.remove(0);
        } else if q[0] == thousand {
            if last_digit == 0 {
                *out.last_mut().unwrap() = ZERO;
            } else if last_digit == 1 {
                *out.last_mut().unwrap() = THOUSANDS[0].clone();
                q.remove(0);
            } else if last_digit == 3 || last_digit == 8 {
                *out.last_mut().unwrap() = THOUSANDS[last_digit as usize - 1].clone();
                q.remove(0);
            }
        }
        for &c in &q {
            out.push(power_pron(kanji_power(c))?);
        }
    }
    Some(out)
}

/// ParseMixedKanjiCardinal over code points (group separators skipped).
fn parse_mixed_kanji(input: &[u32]) -> Option<Vec<u8>> {
    if input.is_empty() {
        return None;
    }
    if digit_ak(input[0]) == 0 {
        if input.len() != 1 {
            return None;
        }
        return Some(alloc::vec![0]);
    }
    let mut digits: Vec<u8> = Vec::new();
    let mut fi = MAX_CARDINAL_DIGITS;
    let mut kp = -1;
    for &c in input.iter().rev() {
        if is_group_sep(c) {
            continue;
        }
        let d = digit_ak(c);
        if d != -1 {
            if kp != -1 {
                *digits.last_mut().unwrap() = d as u8;
                kp = -1;
            } else {
                if fi == 0 {
                    return None;
                }
                digits.push(d as u8);
                fi -= 1;
            }
        } else {
            let prev = kp;
            kp = kanji_power(c);
            if kp == -1 {
                return None;
            }
            if prev != -1 && prev < 4 {
                *digits.last_mut().unwrap() = 1;
            }
            let mut allowed = false;
            let mut i = fi;
            while i > 0 {
                digits.push(0);
                fi -= 1;
                if FACTORIZATION[i - 1] as i32 == kp {
                    allowed = true;
                    break;
                }
                i -= 1;
            }
            if !allowed {
                return None;
            }
        }
    }
    if kp > 3 || digits.is_empty() {
        return None;
    }
    digits.reverse();
    if digits[0] == 0 {
        digits[0] = 1;
    }
    Some(digits)
}

#[derive(Clone, Debug)]
pub struct NumSpan {
    pub bws: u32,
    pub b: u32,
    pub e: u32,
    pub found: bool,
    pub digits: Vec<u8>,
    pub group_sep: u32,
    pub kdigit: bool,
    pub kpower: bool,
    pub decimal_int: bool,
    pub dq_start: i64,
}

impl NumSpan {
    fn new() -> Self {
        NumSpan { bws: 0, b: 0, e: 0, found: false, digits: Vec::new(), group_sep: 0, kdigit: false, kpower: false, decimal_int: false, dq_start: -1 }
    }
    pub fn has_kanji(&self) -> bool {
        self.kdigit || self.kpower
    }
    pub fn is_decimal_frac(&self) -> bool {
        self.dq_start != -1
    }
    pub fn has_decimal_quantity(&self) -> bool {
        self.is_decimal_frac() && self.dq_start != self.e as i64
    }
    pub fn has_zero(&self) -> bool {
        self.digits.contains(&0)
    }
    pub fn verbalizable_as_cardinal(&self) -> bool {
        !self.digits.is_empty() && self.digits.len() <= MAX_CARDINAL_DIGITS && (self.digits[0] != 0 || self.digits.len() == 1)
    }
    pub fn two_digits_leading_zero(&self) -> bool {
        self.digits.len() == 2 && self.digits[0] == 0
    }
    fn prev_cp(&self, t: &[u32]) -> u32 {
        if self.b == 0 {
            0
        } else {
            t[self.b as usize - 1]
        }
    }
    fn next_cp(&self, t: &[u32]) -> u32 {
        if self.e as usize == t.len() {
            0
        } else {
            t[self.e as usize]
        }
    }
}

fn last_preceding_space(ws: &[bool], pos: u32) -> u32 {
    let mut i = pos as i64 - 1;
    while i >= 0 {
        if !ws[i as usize] {
            return i as u32 + 1;
        }
        i -= 1;
    }
    0
}

fn find_next(t: &[u32], ws: &[bool], from: u32, allow_kanji: bool) -> NumSpan {
    let mut r = NumSpan::new();
    let len = t.len() as u32;
    let mut begin = None;
    for i in from..len {
        let c = t[i as usize];
        if is_arabic(c) || (allow_kanji && kanji_digit(c) != -1) {
            begin = Some(i);
            break;
        } else if allow_kanji {
            let pw = kanji_power(c);
            if pw != -1 && pw < 4 {
                begin = Some(i);
                break;
            }
        }
    }
    let Some(begin) = begin else { return r };
    r.found = true;
    r.b = begin;
    r.bws = last_preceding_space(ws, begin);
    let mut has_arabic = false;
    for i in begin..len {
        let c = t[i as usize];
        if is_arabic(c) {
            if r.kdigit {
                r.e = i;
                return r;
            }
            has_arabic = true;
            continue;
        }
        if allow_kanji && kanji_digit(c) != -1 && (!has_arabic || r.kdigit) {
            r.kdigit = true;
        } else if allow_kanji && kanji_power(c) != -1 {
            r.kpower = true;
        } else {
            r.e = i;
            return r;
        }
    }
    r.e = len;
    r
}

fn consecutive_with_sep(a: &NumSpan, b: &NumSpan) -> bool {
    a.e + 1 == b.b
}

fn group_seps_valid(t: &[u32], spans: &[NumSpan]) -> bool {
    if digit_ak(t[spans[0].b as usize]) == 0 {
        return false;
    }
    let mut prev_kdigit = spans[0].kdigit;
    if spans[0].e - spans[0].b > 4 {
        return false;
    }
    for s in &spans[1..] {
        let size = s.e - s.b;
        if size != 3 && size != 4 {
            return false;
        }
        if prev_kdigit {
            if !s.has_kanji() {
                return false;
            }
        } else {
            prev_kdigit = s.kdigit;
        }
    }
    true
}

fn merge(spans: &[NumSpan]) -> NumSpan {
    let mut r = NumSpan::new();
    r.found = true;
    r.bws = spans[0].bws;
    r.b = spans[0].b;
    r.e = spans[spans.len() - 1].e;
    for s in spans {
        r.kdigit |= s.kdigit;
        r.kpower |= s.kpower;
    }
    r
}

fn sort_spans(spans: &mut [NumSpan]) {
    // std::sort is not stable; spans that compare equal here are duplicates that are removed right after
    spans.sort_by(|a, b| (a.e, a.bws).cmp(&(b.e, b.bws)));
}

fn mark_duplicates(spans: &mut [NumSpan]) {
    for i in 0..spans.len().saturating_sub(1) {
        if spans[i].bws == spans[i + 1].bws && spans[i].e == spans[i + 1].e {
            spans[i].found = false;
        }
    }
}

fn delete_removed(spans: &mut Vec<NumSpan>) {
    spans.retain(|s| s.found);
}

fn analyze_span(t: &[u32], s: &mut NumSpan) {
    if s.has_kanji() {
        for i in s.b..s.e {
            let c = t[i as usize];
            if is_group_sep(c) {
                s.group_sep = c;
                continue;
            }
            let mut d = if is_arabic(c) { (c - 0x30) as i32 } else { -1 };
            if d == -1 {
                d = kanji_digit(c);
                if d != -1 {
                    s.kdigit = true;
                }
            }
            if d == -1 {
                s.kpower = true;
            }
        }
        if let Some(d) = parse_mixed_kanji(&t[s.b as usize..s.e as usize]) {
            s.digits = d;
        }
    } else {
        for i in s.b..s.e {
            let c = t[i as usize];
            if is_group_sep(c) {
                s.group_sep = c;
                continue;
            }
            if is_arabic(c) {
                s.digits.push((c - 0x30) as u8);
            }
        }
    }
}

fn merge_groups(t: &[u32], spans: &mut Vec<NumSpan>) {
    if spans.len() <= 1 {
        return;
    }
    let process = |spans: &mut Vec<NumSpan>, begin: usize, end: usize, sep: u32, prev_sep: u32| {
        if begin + 1 == end {
            return;
        }
        if sep != ' ' as u32 && spans[begin].prev_cp(t) == sep {
            return;
        }
        let sb = spans[begin].b as usize;
        let se = spans[end - 1].e as usize;
        let dash = '-' as u32;
        if sb >= 2 && se + 2 <= t.len() && is_arabic(t[sb - 2]) && t[sb - 1] == dash && t[se] == dash && is_arabic(t[se + 1]) {
            return;
        }
        if !group_seps_valid(t, &spans[begin..end]) {
            return;
        }
        let mut m = merge(&spans[begin..end]);
        analyze_span(t, &mut m);
        if m.digits.is_empty() {
            return;
        }
        if sep == ' ' as u32 || (prev_sep != 0 && prev_sep != ' ' as u32 && prev_sep != sep) {
            let m = merge(&spans[begin..end]);
            spans.push(m);
        } else {
            spans[begin] = merge(&spans[begin..end]);
            for s in &mut spans[begin + 1..end] {
                s.found = false;
            }
        }
    };
    let mut begin = 0;
    let mut sep = spans[0].next_cp(t);
    let mut prev_sep = 0;
    let n = spans.len();
    for end in 1..n {
        let next_sep = spans[end - 1].next_cp(t);
        let consecutive = consecutive_with_sep(&spans[end - 1], &spans[end]);
        if !consecutive || sep != next_sep || !is_group_sep(sep) {
            process(spans, begin, end, sep, prev_sep);
            prev_sep = if consecutive { next_sep } else { 0 };
            begin = end;
            if !consecutive || next_sep != '.' as u32 {
                sep = spans[end].next_cp(t);
            }
        }
    }
    process(spans, begin, n, sep, prev_sep);
    delete_removed(spans);
}

fn validate_decimal_frac(t: &[u32], s: &NumSpan) -> i64 {
    if s.group_sep != 0 {
        return -1;
    }
    if !s.kpower {
        return s.e as i64;
    }
    let (mut fkp, mut fkp_pos) = (-1i32, -1i64);
    let first = t[s.b as usize];
    let arabic = is_arabic(first);
    if arabic || kanji_digit(first) != -1 {
        for i in s.b + 1..s.e {
            let c = t[i as usize];
            let pw = kanji_power(c);
            if pw == -1 {
                let ok = if arabic { is_arabic(c) } else { kanji_digit(c) != -1 };
                if !ok {
                    return -1;
                }
            } else {
                fkp = pw;
                fkp_pos = i as i64;
                break;
            }
        }
    } else {
        return -1;
    }
    if fkp_pos == -1 {
        return s.e as i64;
    }
    if fkp == 1 {
        return -1;
    }
    if fkp_pos == s.e as i64 - 1 || (fkp_pos == s.e as i64 - 2 && kanji_power(t[s.e as usize - 1]) > fkp) {
        return fkp_pos;
    }
    -1
}

fn detect_decimals(t: &[u32], spans: &mut [NumSpan]) {
    if spans.is_empty() {
        return;
    }
    let mut fracs = alloc::vec![-1i64; spans.len()];
    for i in 1..spans.len() {
        let s = &spans[i];
        let q = validate_decimal_frac(t, s);
        let prev = s.prev_cp(t);
        let e = s.e as usize;
        let after_ok = !(e < t.len() && t[e] == prev && e + 1 < t.len() && digit_ak(t[e + 1]) != -1);
        if q != -1 && (prev == '.' as u32 || (prev == '・' as u32 && (s.kdigit || s.next_cp(t) == '%' as u32))) && after_ok {
            fracs[i] = q;
        }
    }
    for i in 0..spans.len() - 1 {
        let is_int = spans[i].verbalizable_as_cardinal()
            && fracs[i] == -1
            && fracs[i + 1] != -1
            && consecutive_with_sep(&spans[i], &spans[i + 1])
            && spans[i].prev_cp(t) != spans[i].next_cp(t);
        if is_int {
            spans[i].decimal_int = true;
            let nx = &mut spans[i + 1];
            nx.dq_start = fracs[i + 1];
            let mut d = Vec::new();
            let mut ok = true;
            for j in nx.b as i64..nx.dq_start {
                let x = digit_ak(t[j as usize]);
                if x == -1 {
                    ok = false;
                    break;
                }
                d.push(x as u8);
            }
            if ok {
                nx.digits = d;
            }
        }
    }
}

fn delete_starting_with_decimal_frac(spans: &mut Vec<NumSpan>) {
    let mut i = 0;
    'outer: while i < spans.len() {
        while spans[i].is_decimal_frac() {
            let (b, e) = (spans[i].bws, spans[i].e);
            loop {
                i += 1;
                if i == spans.len() {
                    break 'outer;
                }
                if spans[i].bws != b || spans[i].e < e {
                    break;
                }
                spans[i].found = false;
            }
        }
        i += 1;
    }
    delete_removed(spans);
}

fn fixup_mixed_kanji(t: &[u32], ws: &[bool], spans: &mut Vec<NumSpan>) {
    let original = spans.len();
    let mut changed = false;
    for i in 0..original {
        if !spans[i].has_kanji() || !spans[i].digits.is_empty() || spans[i].is_decimal_frac() {
            continue;
        }
        let end = spans[i].e as usize;
        let sub = &t[..end];
        let mut cur_end = spans[i].bws;
        loop {
            let cur = find_next(sub, &ws[..end], cur_end, false);
            if !cur.found {
                break;
            }
            cur_end = cur.e;
            if (cur.e as usize) < sub.len() {
                let nx = sub[cur.e as usize];
                if (0x20D0..=0x20F0).contains(&nx) || (0xFE00..=0xFE0F).contains(&nx) {
                    continue;
                }
            }
            spans.push(cur);
        }
        spans[i].found = false;
        changed = true;
    }
    if !changed {
        return;
    }
    sort_spans(spans);
    mark_duplicates(spans);
    delete_removed(spans);
    if spans.is_empty() {
        return;
    }
    merge_groups(t, spans);
    for s in spans.iter_mut() {
        if !s.found || !s.digits.is_empty() {
            continue;
        }
        analyze_span(t, s);
    }
    detect_decimals(t, spans);
    delete_starting_with_decimal_frac(spans);
    sort_spans(spans);
}

fn split_optional(t: &[u32], ws: &[bool], allow_kanji: bool, spans: &mut Vec<NumSpan>) {
    let n = spans.len();
    for i in 0..n {
        if t[spans[i].e as usize - 1] != '京' as u32 {
            continue;
        }
        let end = spans[i].e as usize - 1;
        let mut s = find_next(&t[..end], &ws[..end], spans[i].bws, allow_kanji);
        if !s.found {
            continue;
        }
        analyze_span(t, &mut s);
        spans.push(s);
    }
}

/// FindNumericSpans(allow_kanji_numbers = true): `ws` marks white space.
pub fn find_numeric_spans(t: &[u32], ws: &[bool]) -> Vec<NumSpan> {
    let mut spans = Vec::new();
    let mut from = 0;
    loop {
        let cur = find_next(t, ws, from, true);
        if !cur.found {
            break;
        }
        from = cur.e;
        if (cur.e as usize) < t.len() {
            let nx = t[cur.e as usize];
            if (0x20D0..=0x20F0).contains(&nx) || (0xFE00..=0xFE0F).contains(&nx) {
                continue;
            }
        }
        spans.push(cur);
    }
    if spans.is_empty() {
        return spans;
    }
    merge_groups(t, &mut spans);
    for s in spans.iter_mut() {
        analyze_span(t, s);
    }
    split_optional(t, ws, true, &mut spans);
    sort_spans(&mut spans);
    detect_decimals(t, &mut spans);
    delete_starting_with_decimal_frac(&mut spans);
    fixup_mixed_kanji(t, ws, &mut spans);
    spans
}

/// The semiotic types this core produces, with the strings the features use.
pub const NONE: u8 = 0;
pub const INTEGER: u8 = 1;
pub const DECIMAL: u8 = 2;
pub const DIGITS: u8 = 3;
pub const DIGITS_ZERO_REI: u8 = 4;
pub const DIGITS_ZERO_MARU: u8 = 5;
pub const DIGITS_EN: u8 = 6;
pub const DIGITS_S: u8 = 23;
pub const DIGITS_ZERO_REI_S: u8 = 24;
pub const DIGITS_ZERO_MARU_S: u8 = 25;
pub const DECIMAL_S: u8 = 26;

pub fn type_name(t: u8) -> &'static str {
    match t {
        INTEGER => "INTEGER",
        DECIMAL => "DECIMAL",
        DIGITS => "DIGITS",
        DIGITS_ZERO_REI => "DIGITS_ZERO_REI",
        DIGITS_ZERO_MARU => "DIGITS_ZERO_MARU",
        DIGITS_EN => "DIGITS_EN",
        DIGITS_S => "DIGITS_S",
        DIGITS_ZERO_REI_S => "DIGITS_ZERO_REI_S",
        DIGITS_ZERO_MARU_S => "DIGITS_ZERO_MARU_S",
        DECIMAL_S => "DECIMAL_S",
        _ => crate::money::type_name(t).or(crate::time::type_name(t)).or(crate::date::type_name(t)).unwrap_or("NONE"),
    }
}

/// What PopulateNumbers adds: (type, begin_ws, begin, end, parts), in Mecari's order.
pub type Add = (u8, u32, u32, u32, Vec<P>);

fn with_elongation(out: &mut Vec<Add>, ty: u8, short_ty: u8, s: (u32, u32, u32), mut parts: Vec<P>) {
    out.push((ty, s.0, s.1, s.2, parts.clone()));
    let last = parts.last().unwrap().pron;
    if last == TWO_LONG.pron {
        *parts.last_mut().unwrap() = TWO_SHORT;
        out.push((short_ty, s.0, s.1, s.2, parts));
    } else if last == FIVE_LONG.pron {
        *parts.last_mut().unwrap() = FIVE_SHORT;
        out.push((short_ty, s.0, s.1, s.2, parts));
    }
}

fn digits_parts(digits: &[u8], zero: P) -> Vec<P> {
    digits.iter().map(|&d| if d == 0 { zero.clone() } else { digit_long(d) }).collect()
}

/// NumberPopulator::Populate.
pub fn populate_numbers(t: &[u32], spans: &[NumSpan]) -> Vec<Add> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < spans.len() {
        let s = &spans[i];
        let sp = (s.bws, s.b, s.e);
        if s.decimal_int {
            if i + 1 < spans.len() && spans[i + 1].is_decimal_frac() {
                let f = &spans[i + 1];
                let q = &t[f.dq_start as usize..f.e as usize];
                if let Some(parts) = decimal(&s.digits, &f.digits, q) {
                    with_elongation(&mut out, DECIMAL, DECIMAL_S, (s.bws, s.b, f.e), parts);
                    // (Mecari also marks a "." node read てん for deletion; the dictionary has none)
                    i += 2;
                    continue;
                }
            }
            i += 1;
            continue;
        }
        if !s.digits.is_empty() {
            if s.verbalizable_as_cardinal() || (!s.has_kanji() && s.two_digits_leading_zero()) {
                let d: &[u8] = if s.two_digits_leading_zero() { &s.digits[1..] } else { &s.digits };
                out.push((INTEGER, sp.0, sp.1, sp.2, cardinal(d, false)));
            }
            if !s.kpower && s.group_sep != ' ' as u32 {
                if s.digits.len() > 1 {
                    with_elongation(&mut out, DIGITS, DIGITS_S, sp, digits_parts(&s.digits, ZERO));
                } else if s.digits[0] == 2 {
                    out.push((DIGITS, sp.0, sp.1, sp.2, alloc::vec![TWO_LONG]));
                } else if s.digits[0] == 5 {
                    out.push((DIGITS, sp.0, sp.1, sp.2, alloc::vec![FIVE_LONG]));
                }
                if s.has_zero() {
                    with_elongation(&mut out, DIGITS_ZERO_REI, DIGITS_ZERO_REI_S, sp, digits_parts(&s.digits, ZERO_REI));
                    with_elongation(&mut out, DIGITS_ZERO_MARU, DIGITS_ZERO_MARU_S, sp, digits_parts(&s.digits, ZERO_MARU));
                }
                if !s.kdigit && (s.digits.len() > 1 || s.digits[0] != 0) {
                    out.push((DIGITS_EN, sp.0, sp.1, sp.2, s.digits.iter().map(|&d| ENGLISH[d as usize].clone()).collect()));
                }
            }
        }
        i += 1;
    }
    out
}

/// GetNumDecimalFractionDigits: the digits after the point of a DECIMAL node's text (`t` from the node's begin
/// to one past its end, `node_len` its length).
pub fn decimal_fraction_digits(t: &[u32], ws: &[bool], node_len: u32) -> Option<usize> {
    for s in find_numeric_spans(t, ws) {
        if s.is_decimal_frac() && s.e <= node_len {
            return Some(s.digits.len());
        }
    }
    None
}

pub fn parts_to_string(parts: &[P]) -> String {
    let mut s = String::new();
    for (i, p) in parts.iter().enumerate() {
        if i > 0 {
            s.push(' ');
        }
        s.push_str(p.pron);
    }
    s
}
