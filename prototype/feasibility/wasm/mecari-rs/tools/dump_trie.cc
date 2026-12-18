// Prints the keys of a marisa trie (Mecari's salient_dash_tokens_trie), one per line.
#include <marisa.h>

#include <cstdio>
#include <vector>

int main(int argc, char** argv) {
  if (argc != 2) return 2;
  FILE* f = std::fopen(argv[1], "rb");
  if (f == nullptr) return 1;
  std::vector<char> b(1 << 22);
  const size_t n = std::fread(b.data(), 1, b.size(), f);
  std::fclose(f);
  marisa::Trie t;
  t.map(b.data(), n);
  marisa::Agent a;
  a.set_query("");
  while (t.predictive_search(a)) {
    std::fwrite(a.key().ptr(), 1, a.key().length(), stdout);
    std::putchar('\n');
  }
  return 0;
}
