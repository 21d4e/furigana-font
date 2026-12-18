//! Reads lines from a file and prints one JSON line per input line, in the port's token format:
//! {"t": line, "s": [[surface, pronunciation parts joined by spaces, 1], ...]}.
use mecari_rs::Analyzer;
use std::io::Write;

fn json_str(out: &mut String, s: &str) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let model = std::fs::read(&args[1]).expect("model");
    let text = std::fs::read_to_string(&args[2]).expect("text");
    let t0 = std::time::Instant::now();
    let mut an = Analyzer::new(&model).expect("bad model");
    an.debug = std::env::var("DEBUG").is_ok();
    eprintln!("load {:.1} ms", t0.elapsed().as_secs_f64() * 1e3);
    let t1 = std::time::Instant::now();
    let mut chars = 0usize;
    let stdout = std::io::stdout();
    let mut o = stdout.lock();
    for line in text.lines() {
        if line.is_empty() {
            continue;
        }
        chars += line.chars().count();
        let toks = an.analyze(line);
        if an.debug {
            for d in an.debug_out.borrow_mut().drain(..) {
                println!("NODE\t{}\t{}\t{}\t{}\t{:.4}", d.begin, d.end, d.surface, d.pron, d.score);
                for (k, w, id) in d.features {
                    println!("F\t{}\t{}\t{}", k, w, id);
                }
            }
        }
        let mut s = String::from("{\"t\": ");
        json_str(&mut s, line);
        s.push_str(", \"s\": [");
        for (i, t) in toks.iter().enumerate() {
            if i > 0 {
                s.push_str(", ");
            }
            s.push('[');
            json_str(&mut s, &t.surface);
            s.push_str(", ");
            let pron: Vec<&str> = t.parts.iter().map(|p| p.pron.as_str()).collect();
            json_str(&mut s, &pron.join(" "));
            s.push_str(", 1]");
        }
        s.push_str("]}\n");
        o.write_all(s.as_bytes()).unwrap();
    }
    let dt = t1.elapsed().as_secs_f64();
    eprintln!("chars={} time={:.1}ms ({:.1} us/char)", chars, dt * 1e3, dt * 1e6 / chars.max(1) as f64);
}
