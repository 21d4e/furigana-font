// Dumps Mecari's dictionary: one line per (surface, entry): surface \t parts
// where parts = pron[|spelling] joined by ' '.  Built once at conversion time.
#include <marisa.h>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include "gloop/util/coding/shrunk-array.h"
static std::string Sym(uint8_t c) {
  if (c == 4) return "\xe2\x88\x85";  // ∅
  if (c == 5) return "sil-s"; if (c == 6) return "sil-m"; if (c == 7) return "sil-l";
  if (c == 8) return "\xe3\x83\xbc";  // ー
  uint32_t cp = c <= 71 ? 0x3041 + (c - 9) : 0x3080 + (c - 72);
  std::string s; s += char(0xE0 | (cp >> 12)); s += char(0x80 | ((cp >> 6) & 0x3F)); s += char(0x80 | (cp & 0x3F));
  return s;
}
int main(int argc, char** argv) {
  std::ifstream f(argv[1], std::ios::binary); std::stringstream ss; ss << f.rdbuf(); std::string b = ss.str();
  std::ifstream o(argv[2]); size_t off[4], len[4];
  for (int i = 0; i < 4; ++i) o >> off[i] >> len[i];
  // marisa map() needs aligned memory: copy into aligned buffers.
  auto aligned = [&](int i) { auto* p = new uint64_t[len[i] / 8 + 1]; memcpy(p, b.data() + off[i], len[i]); return (const char*)p; };
  marisa::Trie surf, pron; surf.map(aligned(0), len[0]); pron.map(aligned(1), len[1]);
  uint64_t key[2]; memcpy(key, b.data() + off[2], 16);
  const char* arr = aligned(3);
  auto* rd = ShrunkArray::UnalignedLittleEndianReader::New();
  rd->Bind(arr, key);
  marisa::Agent a; a.set_query("");
  long n = 0;
  while (surf.predictive_search(a)) {
    std::string s(a.key().ptr(), a.key().length());
    uint64_t pi = rd->SharedGet(a.key().id());
    marisa::Agent r; r.set_query(pi); pron.reverse_lookup(r);
    std::string enc(r.key().ptr(), r.key().length());
    // raw mode: the encoded list with accents dropped (codes > 94 before a spelling separator), as hex
    std::string raw; int mode = 0;  // 0 pron/accents, 2 spelling
    for (uint8_t c : enc) {
      if (c == 1 || c == 2) { raw += char(c); mode = 0; continue; }
      if (c == 3) { raw += char(c); mode = 2; continue; }
      if (mode == 2 || c <= 94) raw += char(c);
    }
    std::string line = s + "\t";
    static const char* hx = "0123456789abcdef";
    for (uint8_t c : raw) { line += hx[c >> 4]; line += hx[c & 15]; }
    printf("%s\n", line.c_str()); ++n;
  }
  fprintf(stderr, "%ld surfaces\n", n);
}
