//! Mecari's money (semiotic/japanese_populate_money.cc, japanese_monetary_verbalization.cc and
//! japanese_monetary_data): amounts with a currency symbol before or after them (100円, ＄5, 3.5億ドル, 5千～1万円),
//! read with the unit and, for decimals, the subunit.
//!
//! The data is section MONY of the converted model (tools/convert.py). The symbol tries become plain lists: the
//! symbols are few (758), and a lookup runs once per number.

use crate::dict::Part;
use crate::semiotic::{self as sm, NumSpan, P};
use alloc::string::String;
use alloc::vec::Vec;

pub const MONEY: u8 = 19;
pub const MONEY_AS_DECIMAL: u8 = 20;
pub const MONEY_WITH_COUNTRY: u8 = 21;
pub const MONEY_WITH_COUNTRY_AS_DECIMAL: u8 = 22;

pub fn type_name(t: u8) -> Option<&'static str> {
    Some(match t {
        MONEY => "MONEY",
        MONEY_AS_DECIMAL => "MONEY_AS_DECIMAL",
        MONEY_WITH_COUNTRY => "MONEY_WITH_COUNTRY",
        MONEY_WITH_COUNTRY_AS_DECIMAL => "MONEY_WITH_COUNTRY_AS_DECIMAL",
        _ => return None,
    })
}

// CurrencySubunitsType
const HUNDRED: u8 = 0;
const THOUSAND: u8 = 1;
// CurrencyUnitCountryVerbalizationType (ANY is 0)
const WITH_COUNTRY: u8 = 1;
const WITHOUT_COUNTRY: u8 = 2;

struct Currency<'a> {
    code: &'a str,
    subunit_type: u8,
    eurozone_legacy: bool,
    unit_with: Option<&'a str>,
    unit_without: Option<&'a str>,
    sub_with: Option<&'a str>,
    sub_without: Option<&'a str>,
}

#[derive(Clone, Copy)]
struct Symbol<'a> {
    text: &'a str,
    currency: u16,
    vt: u8,
}

pub struct MonetaryData<'a> {
    max_symbol_len: usize,
    currencies: Vec<Currency<'a>>,
    symbols: Vec<Symbol<'a>>,
    reverse: Vec<Symbol<'a>>,
}

impl<'a> MonetaryData<'a> {
    pub fn new(sec: &'a [u8]) -> Option<Self> {
        let text = core::str::from_utf8(sec).ok()?;
        let mut lines = text.split('\n').filter(|l| !l.is_empty());
        let max_symbol_len = lines.next()?.parse().ok()?;
        let mut d = MonetaryData { max_symbol_len, currencies: Vec::new(), symbols: Vec::new(), reverse: Vec::new() };
        let opt = |s: &'a str| if s == "-" { None } else { Some(s) };
        for l in lines {
            let f: Vec<&'a str> = l.split('\t').collect();
            match f[0] {
                "C" if f.len() == 8 => d.currencies.push(Currency {
                    code: f[1],
                    subunit_type: f[2].parse().ok()?,
                    eurozone_legacy: f[3] == "1",
                    unit_with: opt(f[4]),
                    unit_without: opt(f[5]),
                    sub_with: opt(f[6]),
                    sub_without: opt(f[7]),
                }),
                "F" | "R" if f.len() == 4 => {
                    let s = Symbol { text: f[1], currency: f[2].parse().ok()?, vt: f[3].parse().ok()? };
                    if s.currency as usize >= d.currencies.len() {
                        return None;
                    }
                    if f[0] == "F" { d.symbols.push(s) } else { d.reverse.push(s) }
                }
                _ => return None,
            }
        }
        Some(d)
    }

    /// LongestSymbolPrefix.
    fn longest_prefix(&self, s: &[u8]) -> Option<Symbol<'a>> {
        let mut best: Option<Symbol<'a>> = None;
        for sym in &self.symbols {
            if s.starts_with(sym.text.as_bytes()) && best.map_or(true, |b| sym.text.len() > b.text.len()) {
                best = Some(*sym);
            }
        }
        best
    }

    /// LongestSymbolSuffix (the reverse trie: a byte-wise match on the last `max_symbol_len` bytes).
    fn longest_suffix(&self, s: &[u8]) -> Option<Symbol<'a>> {
        let s = if s.len() > self.max_symbol_len { &s[s.len() - self.max_symbol_len..] } else { s };
        let mut best: Option<Symbol<'a>> = None;
        for sym in &self.reverse {
            if s.ends_with(sym.text.as_bytes()) && best.map_or(true, |b| sym.text.len() > b.text.len()) {
                best = Some(*sym);
            }
        }
        best
    }
}

/// The text the populator works on.
pub struct Text<'t> {
    pub cps: &'t [u32],
    pub s: &'t str,
    /// The byte offset of each code point, and one past the end.
    pub off: &'t [usize],
    pub ws: &'t [bool],
    /// IsValidCurrencyBoundary: whitespace, or a category other than Latin_L, Cyrillic_L and Greek_L.
    pub boundary: &'t [bool],
}

impl Text<'_> {
    fn len(&self) -> u32 {
        self.cps.len() as u32
    }
    fn cp_index(&self, byte: usize) -> u32 {
        self.off.partition_point(|&o| o < byte) as u32
    }
    /// Matches `alts` (strings, first match wins) at `pos`; returns the end.
    fn match_any(&self, pos: u32, alts: &[&str]) -> Option<u32> {
        for a in alts {
            let mut p = pos;
            let mut ok = true;
            for c in a.chars() {
                if p < self.len() && self.cps[p as usize] == c as u32 {
                    p += 1;
                } else {
                    ok = false;
                    break;
                }
            }
            if ok {
                return Some(p);
            }
        }
        None
    }
    fn last_preceding_space(&self, pos: u32) -> u32 {
        let mut i = pos;
        while i > 0 && self.ws[i as usize - 1] {
            i -= 1;
        }
        i
    }
}

#[derive(Clone, Copy)]
struct Span {
    bws: u32,
    b: u32,
    e: u32,
}

fn merge(a: Span, b: Span) -> Span {
    Span { bws: a.bws, b: a.b, e: b.e }
}

#[derive(Clone)]
struct Amount<'s> {
    span: Span,
    int_part: &'s [u8],
    frac_part: &'s [u8],
    quantity: Vec<u32>,
}

fn qty(s: &str) -> Vec<u32> {
    s.chars().map(|c| c as u32).collect()
}

/// MatchQuantity: k, M, B, T and their spellings after the number.
fn match_quantity(t: &Text, end: &mut u32) -> Vec<u32> {
    let mut pos = *end;
    while pos < t.len() && t.ws[pos as usize] {
        pos += 1;
    }
    if pos == t.len() {
        return Vec::new();
    }
    let seq = |head: &[&str], tail: &[&str]| t.match_any(pos, head).map(|p| t.match_any(p, tail).unwrap_or(p));
    let (p, q) = if let Some(p) = t.match_any(pos, &["k", "THOUSAND", "Thousand", "thousand"]) {
        (p, "千")
    } else if let Some(p) = seq(&["M", "m"], &["illion", "ILLION"]) {
        (p, "百万")
    } else if let Some(p) = seq(&["B", "b"], &["n", "N", "illion", "ILLION"]) {
        (p, "十億")
    } else if let Some(p) = seq(&["T", "t"], &["n", "N", "rillion", "RILLION"]) {
        (p, "兆")
    } else {
        return Vec::new();
    };
    if p < t.len() && !t.boundary[p as usize] {
        return Vec::new();
    }
    *end = p;
    qty(q)
}

/// MatchMoneyAmount (with MatchDecimalMoneyAmount).
fn match_amount<'s>(t: &Text, spans: &'s [NumSpan], i: usize) -> Amount<'s> {
    let s = &spans[i];
    if s.decimal_int && i + 1 < spans.len() && spans[i + 1].is_decimal_frac() {
        let f = &spans[i + 1];
        let mut end = f.e;
        let quantity = if f.has_decimal_quantity() {
            t.cps[f.dq_start as usize..f.e as usize].to_vec()
        } else {
            match_quantity(t, &mut end)
        };
        return Amount { span: Span { bws: s.bws, b: s.b, e: end }, int_part: &s.digits, frac_part: &f.digits, quantity };
    }
    let mut end = s.e;
    let quantity = match_quantity(t, &mut end);
    Amount { span: Span { bws: s.bws, b: s.b, e: end }, int_part: &s.digits, frac_part: &[], quantity }
}

fn find_symbol_after<'a>(t: &Text, d: &MonetaryData<'a>, span: Span) -> Option<(Symbol<'a>, Span)> {
    if span.e == t.len() {
        return None;
    }
    let rest = t.s[t.off[span.e as usize]..].trim_start_matches(|c: char| c.is_ascii_whitespace());
    let sym = d.longest_prefix(rest.as_bytes())?;
    let begin = t.s.len() - rest.len();
    let s = Span { bws: span.e, b: t.cp_index(begin), e: t.cp_index(begin + sym.text.len()) };
    if s.e < t.len() && !t.boundary[s.e as usize] {
        return None;
    }
    Some((sym, s))
}

fn find_symbol_before<'a>(t: &Text, d: &MonetaryData<'a>, span: Span) -> Option<(Symbol<'a>, Span)> {
    if span.bws == 0 {
        return None;
    }
    let head = &t.s.as_bytes()[..t.off[span.bws as usize]];
    let sym = d.longest_suffix(head)?;
    let b = t.cp_index(head.len() - sym.text.len());
    let s = Span { bws: t.last_preceding_space(b), b, e: span.bws };
    if b > 0 && !t.boundary[b as usize - 1] {
        return None;
    }
    Some((sym, s))
}

fn is_empty_or_all_zero(d: &[u8]) -> bool {
    d.iter().all(|&x| x == 0)
}

fn remove_leading_zeroes(mut d: &[u8]) -> &[u8] {
    while d.len() > 1 && d[0] == 0 {
        d = &d[1..];
    }
    d
}

fn remove_zeroes_tail(mut d: &[u8]) -> &[u8] {
    while d.len() > 1 && d[d.len() - 1] == 0 {
        d = &d[..d.len() - 1];
    }
    d
}

/// GetAsSubunits.
fn as_subunits(c: &Currency, frac: &[u8]) -> Option<Vec<u8>> {
    let n = match c.subunit_type {
        HUNDRED => 2,
        THOUSAND => 3,
        _ => return None,
    };
    let d = remove_zeroes_tail(frac);
    if d.len() > n {
        return None;
    }
    let mut r = d.to_vec();
    r.resize(n, 0);
    let first = r.iter().position(|&x| x != 0).unwrap_or(r.len());
    Some(r[first..].to_vec())
}

struct Options {
    ty: u8,
    vt: u8,
    allow_subunits: bool,
}

fn options(a: &Amount, c: &Currency, vt: u8, allow_subunits: bool) -> Vec<Options> {
    let mut r = Vec::new();
    let mut has_int = !is_empty_or_all_zero(a.int_part);
    let has_frac = !is_empty_or_all_zero(a.frac_part);
    if !has_int && !has_frac {
        has_int = true;
    }
    let has_subunits = allow_subunits && has_frac && a.quantity.is_empty() && as_subunits(c, a.frac_part).is_some();
    let unit_country = c.unit_with.is_some();
    let sub_country = c.sub_with.is_some();
    if vt != WITH_COUNTRY || !unit_country {
        if has_subunits || !has_frac {
            r.push(Options { ty: MONEY, vt: WITHOUT_COUNTRY, allow_subunits: true });
        }
        if has_frac {
            r.push(Options { ty: MONEY_AS_DECIMAL, vt: WITHOUT_COUNTRY, allow_subunits: false });
        }
    }
    if vt != WITHOUT_COUNTRY {
        if (has_subunits && (if has_int { unit_country } else { sub_country })) || (!has_frac && unit_country) {
            r.push(Options { ty: MONEY_WITH_COUNTRY, vt: WITH_COUNTRY, allow_subunits: true });
        }
        if unit_country && has_frac {
            r.push(Options { ty: MONEY_WITH_COUNTRY_AS_DECIMAL, vt: WITH_COUNTRY, allow_subunits: false });
        }
    }
    r
}

fn part(pron: &str, spelling: &str) -> Part {
    Part { pron: String::from(pron), spelling: String::from(spelling) }
}

fn from_p(ps: &[P]) -> Vec<Part> {
    ps.iter().map(|p| part(p.pron, p.spelling)).collect()
}

fn split(s: &str) -> Vec<Part> {
    s.split(' ').filter(|x| !x.is_empty()).map(|x| part(x, "")).collect()
}

/// VerbalizeUnit with SetUnitSpelling.
fn unit(c: &Currency, country: bool) -> Option<Vec<Part>> {
    let pron = if country { c.unit_with.or(c.unit_without) } else { c.unit_without.or(c.unit_with) };
    let Some(pron) = pron else {
        // the ISO code spelt out, if it is all letters (an error otherwise)
        if !c.code.bytes().all(|x| x.is_ascii_alphabetic()) {
            return None;
        }
        return Some(c.code.bytes().map(|x| part(crate::analyze::ascii_letter_pron(x), "")).collect());
    };
    let mut r = split(pron);
    if r.len() == 1 {
        let sp = if c.code == "JPY" {
            match r[0].pron.as_str() {
                "にほんえん" => "日本円",
                "えん" => "円",
                _ => "",
            }
        } else {
            match r[0].pron.as_str() {
                "どる" => "ドル",
                "ぽんど" => "ポンド",
                "ゆーろ" => "ユーロ",
                _ => "",
            }
        };
        if !sp.is_empty() {
            r[0].spelling = String::from(sp);
        }
    }
    Some(r)
}

/// VerbalizeSubunit with SetSubunitSpelling.
fn subunit(c: &Currency, country: bool) -> Vec<Part> {
    let pron = if country { c.sub_with.or(c.sub_without) } else { c.sub_without.or(c.sub_with) };
    let mut r = split(pron.unwrap_or(""));
    if r.len() == 1 {
        if c.code == "JPY" {
            r[0].spelling = String::from("銭");
        } else if r[0].pron == "せんと" {
            r[0].spelling = String::from("セント");
        } else if r[0].pron == "ぺんす" {
            r[0].spelling = String::from("ペンス");
        }
    }
    r
}

fn cardinal(d: &[u8]) -> Option<Vec<Part>> {
    if d.len() > sm::MAX_CARDINAL_DIGITS {
        return None;
    }
    Some(from_p(&sm::cardinal(d, false)))
}

/// AppendUnit (ApplyUnitSandhi on the number's last part).
fn append_unit(c: &Currency, country: bool, out: &mut Vec<Part>) -> Option<()> {
    let words = unit(c, country)?;
    if let (Some(last), Some(first)) = (out.last_mut(), words.first()) {
        if first.pron == "えん" && last.pron == "よん" {
            last.pron = String::from("よ");
        } else if first.pron == "ぽんど" && last.pron == "じゅー" {
            last.pron = String::from("じゅっ");
        }
    }
    out.extend(words);
    Some(())
}

/// AppendSubunitWithAmount (ApplySubunitSandhi).
fn append_subunit(digits: &[u8], c: &Currency, country: bool, out: &mut Vec<Part>) -> Option<()> {
    out.extend(cardinal(digits)?);
    let mut sub = subunit(c, country);
    if let (Some(last), Some(first)) = (out.last_mut(), sub.first_mut()) {
        if digits == [1] && first.pron == "ぺんす" {
            first.pron = String::from("ぺにー");
            first.spelling = String::from("ペニー");
        } else if first.pron == "せん" || first.pron == "せんと" {
            let to = match last.pron.as_str() {
                "いち" => "いっ",
                "はち" => "はっ",
                "じゅー" => "じゅっ",
                _ => "",
            };
            if !to.is_empty() {
                last.pron = String::from(to);
            }
        }
    }
    out.extend(sub);
    Some(())
}

/// VerbalizeMonetary (allow_non_country_standalone_subunits = true, as the populator calls it).
fn verbalize(c: &Currency, vt: u8, int_part: &[u8], frac: &[u8], quantity: &[u32], mut allow_subunits: bool) -> Option<Vec<Part>> {
    let mut out = Vec::new();
    let country = vt == WITH_COUNTRY;
    if c.sub_with.is_none() && c.sub_without.is_none() {
        allow_subunits = false;
    }
    if allow_subunits && !is_empty_or_all_zero(frac) && quantity.is_empty() {
        if let Some(sub) = as_subunits(c, frac) {
            if !is_empty_or_all_zero(int_part) {
                out.extend(cardinal(int_part)?);
                append_unit(c, country, &mut out)?;
            }
            append_subunit(&sub, c, country, &mut out)?;
            return Some(out);
        }
    }
    out.extend(from_p(&sm::decimal_omit(int_part, frac, quantity, true, true)?));
    append_unit(c, country, &mut out)?;
    Some(out)
}

/// What PopulateMoney adds: (type, begin_ws, begin, end, parts), in Mecari's order.
pub type Add = (u8, u32, u32, u32, Vec<Part>);

fn populate_one(out: &mut Vec<Add>, span: Span, a: &Amount, c: &Currency, vt: u8) {
    for o in options(a, c, vt, true) {
        if let Some(parts) = verbalize(c, o.vt, remove_leading_zeroes(a.int_part), a.frac_part, &a.quantity, o.allow_subunits) {
            out.push((o.ty, span.bws, span.b, span.e, parts));
        }
    }
}

/// PopulateRange: 5千〜1万円 (the symbol before the first amount) read as one span with から.
fn populate_range(out: &mut Vec<Add>, t: &Text, spans: &[NumSpan], i: usize, mut first: Amount, sym: Symbol, sym_span: Span, c: &Currency) {
    if first.span.e == t.len() {
        return;
    }
    let next = if first.frac_part.is_empty() { i + 1 } else { i + 2 };
    if next >= spans.len() {
        return;
    }
    let mut p = first.span.e;
    if p < t.len() && t.cps[p as usize] == ' ' as u32 {
        p += 1;
    }
    let Some(mut p) = t.match_any(p, &["-", "~", "〜"]) else { return };
    if p < t.len() && t.cps[p as usize] == ' ' as u32 {
        p += 1;
    }
    if spans[next].b != p {
        return;
    }
    let last = match_amount(t, spans, next);
    let span = merge(sym_span, last.span);
    if !last.quantity.is_empty() && first.quantity.is_empty() {
        first.quantity = last.quantity.clone();
    }
    let Some(head) = sm::decimal_omit(first.int_part, first.frac_part, &first.quantity, false, false) else { return };
    for o in options(&last, c, sym.vt, false) {
        let mut parts = from_p(&head);
        parts.push(part("から", ""));
        if let Some(rest) = verbalize(c, o.vt, remove_leading_zeroes(last.int_part), last.frac_part, &last.quantity, o.allow_subunits) {
            parts.extend(rest);
            out.push((o.ty, span.bws, span.b, span.e, parts));
        }
    }
}

/// MoneyPopulator::Populate.
pub fn populate(t: &Text, d: &MonetaryData, spans: &[NumSpan]) -> Vec<Add> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < spans.len() {
        if spans[i].is_decimal_frac() {
            i += 1;
            continue;
        }
        let a = match_amount(t, spans, i);
        if let Some((sym, s)) = find_symbol_after(t, d, a.span) {
            populate_one(&mut out, merge(a.span, s), &a, &d.currencies[sym.currency as usize], sym.vt);
        }
        if let Some((sym, s)) = find_symbol_before(t, d, a.span) {
            let c = &d.currencies[sym.currency as usize];
            if !c.eurozone_legacy {
                populate_one(&mut out, merge(s, a.span), &a, c, sym.vt);
                populate_range(&mut out, t, spans, i, a.clone(), sym, s, c);
            }
        }
        if !a.frac_part.is_empty() {
            i += 1;
        }
        i += 1;
    }
    out
}
