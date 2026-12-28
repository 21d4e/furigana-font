//! tiny-cli model.bin [one] < lines: what each character shows, as the fonts' checks name it, tab-separated ("" for no kanji)
use mecari_rs::{Analyzer, Label};
use std::io::{BufRead, BufWriter, Write};
fn main() {
    let file = std::fs::read(std::env::args().nth(1).unwrap()).unwrap();
    let a = Analyzer::new(&file).unwrap();
    let mut out = BufWriter::new(std::io::stdout().lock());
    if std::env::args().nth(2).as_deref() == Some("one") {
        // each line: the kanji, then what stands around it, as numbers with spaces between
        for line in std::io::stdin().lock().lines() {
            let v: Vec<u32> = line.unwrap().split(' ').map(|x| x.parse().unwrap()).collect();
            let (kana, span, sure) = a.one(v[0], &v[1..]);
            writeln!(out, "{kana}\t{span}\t{sure}").unwrap();
        }
        return;
    }
    for line in std::io::stdin().lock().lines() {
        let text: Vec<u32> = line.unwrap().chars().map(|c| c as u32).collect();
        let s: Vec<String> = a.labels(&text).iter().map(|l| match l {
            Label::None => String::new(),
            Label::Bare => "?".into(),
            Label::Under => "~".into(),
            Label::Read(p, 1) => a.kana(*p).into(),
            Label::Read(p, n) => format!("{}/{}", a.kana(*p), n),
        }).collect();
        writeln!(out, "{}", s.join("\t")).unwrap();
    }
}
