//! A reimplementation of the core of Mecari (github.com/google/mecari), Google's Japanese reading analyzer, in
//! no_std Rust. It reads a converted Mecari model (tools/convert.py): Mecari's node scorer as it is, and its
//! dictionary and Unicode tables re-encoded. See README.md for what the core leaves out.
#![no_std]
extern crate alloc;

pub mod analyze;
pub mod date;
pub mod dict;
pub mod model;
pub mod money;
pub mod semiotic;
pub mod suffix;
pub mod time;
pub mod unicode;

pub use analyze::{Analyzer, Token};
