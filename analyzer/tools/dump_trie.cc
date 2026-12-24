// Prints the keys of a marisa trie, one per line (Mecari's salient_dash_tokens_trie); with -i, each key's id, a
// tab and the key (the monetary data's symbol tries, whose ids index its symbol tables).
#include <marisa.h>

#include <cstdio>
#include <string>
#include <vector>

int main(int argc, char** argv) {
  const bool ids = argc == 3 && std::string(argv[1]) == "-i";
  if (argc != 2 && !ids) return 2;
  FILE* f = std::fopen(argv[argc - 1], "rb");
  if (f == nullptr) return 1;
  std::vector<char> b(1 << 22);
  const size_t n = std::fread(b.data(), 1, b.size(), f);
  std::fclose(f);
  marisa::Trie t;
  t.map(b.data(), n);
  marisa::Agent a;
  a.set_query("");
  while (t.predictive_search(a)) {
    if (ids) std::printf("%zu\t", a.key().id());
    std::fwrite(a.key().ptr(), 1, a.key().length(), stdout);
    std::putchar('\n');
  }
  return 0;
}
