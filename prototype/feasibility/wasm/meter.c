/* Count the interpreter instructions of lattice.wasm's work() exactly: bisect the smallest limit that lets it finish.
 * usage: meter lattice-meter.wasm dic.bin mdl.bin text.txt feats len [len ...]
 * Uses the same libiwasm (instruction metering on) that HarfBuzz uses. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "wasm_export.h"
static unsigned char *slurp(const char *p, unsigned *n) {
  FILE *f = fopen(p, "rb"); if (!f) { perror(p); exit(1); }
  fseek(f, 0, SEEK_END); *n = ftell(f); fseek(f, 0, SEEK_SET);
  unsigned char *b = malloc(*n + 1); fread(b, 1, *n, f); fclose(f); b[*n] = 0; return b;
}
static unsigned utf8(const unsigned char *s, unsigned *out, unsigned max) {
  unsigned n = 0;
  while (*s && n < max) {
    unsigned c = *s++;
    if (c == '\n' || c == '\r') continue;
    if (c >= 0xF0) { c = (c & 7) << 18 | (s[0] & 63) << 12 | (s[1] & 63) << 6 | (s[2] & 63); s += 3; }
    else if (c >= 0xE0) { c = (c & 15) << 12 | (s[0] & 63) << 6 | (s[1] & 63); s += 2; }
    else if (c >= 0xC0) { c = (c & 31) << 6 | (s[0] & 63); s += 1; }
    out[n++] = c;
  }
  return n;
}
int main(int argc, char **argv) {
  unsigned wn, dn, mn, tn;
  unsigned char *wasm = slurp(argv[1], &wn), *dic = slurp(argv[2], &dn), *mdl = slurp(argv[3], &mn), *txt = slurp(argv[4], &tn);
  unsigned feats = atoi(argv[5]);
  static unsigned text[1 << 20];
  unsigned total = utf8(txt, text, 1 << 20);
  RuntimeInitArgs init; memset(&init, 0, sizeof init);
  init.mem_alloc_type = Alloc_With_System_Allocator;
  if (!wasm_runtime_full_init(&init)) return 1;
  char err[256];
  wasm_module_t mod = wasm_runtime_load(wasm, wn, err, sizeof err); if (!mod) { puts(err); return 1; }
  wasm_module_inst_t inst = wasm_runtime_instantiate(mod, 32 * 1024, dn + mn + (1 << 20), err, sizeof err); if (!inst) { puts(err); return 1; }
  wasm_exec_env_t env = wasm_runtime_create_exec_env(inst, 32 * 1024);
  void *dp, *mp;
  uint64_t doff = wasm_runtime_module_malloc(inst, dn, &dp), moff = wasm_runtime_module_malloc(inst, mn, &mp);
  if (!doff || !moff) { puts("no room for the tables"); return 1; }
  memcpy(dp, dic, dn); memcpy(mp, mdl, mn); ((unsigned *)mp)[0] = feats;
  wasm_function_inst_t work = wasm_runtime_lookup_function(inst, "work"), tp = wasm_runtime_lookup_function(inst, "text_ptr");
  uint32_t a[3];
  wasm_runtime_call_wasm(env, tp, 0, a);
  unsigned *wtext = wasm_runtime_addr_app_to_native(inst, a[0]);
  for (int k = 6; k < argc; k++) {
    unsigned n = atoi(argv[k]); if (n > total) n = total;
    memcpy(wtext, text, n * 4); wtext[n] = 0;
    long lo = 1, hi;  /* smallest limit that works lies in (lo, hi] */
    hi = 2147483647;
    a[0] = doff; a[1] = moff; a[2] = n;
    wasm_runtime_set_instruction_count_limit(env, -1);
    struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
    if (!wasm_runtime_call_wasm(env, work, 3, a)) { printf("failed: %s\n", wasm_runtime_get_exception(inst)); return 1; }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double ms = (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6;
    while (hi - lo > 1) {
      long mid = lo + (hi - lo) / 2;
      wasm_runtime_set_instruction_count_limit(env, (int)mid);
      a[0] = doff; a[1] = moff; a[2] = n;
      if (wasm_runtime_call_wasm(env, work, 3, a)) hi = mid; else { wasm_runtime_clear_exception(inst); lo = mid; }
    }
    double limit = 134217728.0 + 4194304.0 * n; if (limit > 2147483647.0) limit = 2147483647.0;  /* HarfBuzz clamps to INT_MAX */
    printf("feats=%u chars=%u instructions=%ld per_char=%.0f limit=%.0f used=%.1f%% time=%.2fms (%.1f us/char)\n",
           feats, n, hi, (double)hi / n, limit, 100.0 * hi / limit, ms, 1e3 * ms / n);
  }
  return 0;
}
