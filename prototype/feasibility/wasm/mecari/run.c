/* Runs mecari.wasm (build.py) in wasm-micro-runtime, as HarfBuzz would (interpreter, 32 KiB stack), with no HarfBuzz:
 * loads the model, then analyzes each line of a text file and prints the pieces as JSON lines
 * ({"t": line, "s": [[base, reading, w], ...]}, the teacher's format).
 * usage: run mecari.wasm model.bin.xz pron_aligner.bin lines.txt [limit step]
 *   limit step: run loading step `step` under `limit` instructions and stop (to bisect what a step needs).
 * Prints each loading step's and analysis's time, and instruction count, on stderr. The count needs a runtime that
 * writes the instructions left back to the exec env when a call returns: wasm-micro-runtime 2.4.3 keeps them in a
 * local of the interpreter. One line in wasm_interp_fast.c, where `return_func` returns to native code:
 *   exec_env->instructions_to_execute = instructions_left;
 * Linked with an unchanged libiwasm, the counts read 0. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "wasm_export.h"

static unsigned char *slurp(const char *p, unsigned *n) {
  FILE *f = fopen(p, "rb"); if (!f) { perror(p); exit(1); }
  fseek(f, 0, SEEK_END); *n = ftell(f); fseek(f, 0, SEEK_SET);
  unsigned char *b = malloc(*n + 1); if (fread(b, 1, *n, f) != *n) exit(1); fclose(f); b[*n] = 0; return b;
}
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static wasm_module_inst_t inst; static wasm_exec_env_t env;
/* The runtime counts down the instructions left in a field of the exec env; the API only sets it. Find the field
 * by setting a known limit, so that a call's count can be read back (limit - what is left) without bisecting. */
static int *left;
static void find_counter(void) {
  wasm_runtime_set_instruction_count_limit(env, 123456789);
  for (int *p = (int *)env, i = 0; i < 1024; i++) if (p[i] == 123456789) { left = p + i; break; }
  if (!left) { fprintf(stderr, "no instruction counter found\n"); exit(1); }
}
#define BIG 2000000000
static long used(void) { return BIG - (long)*left; }
static unsigned call(const char *name, int argc, uint32_t *a) {
  wasm_function_inst_t f = wasm_runtime_lookup_function(inst, name);
  if (!f) { fprintf(stderr, "no %s\n", name); exit(1); }
  if (!wasm_runtime_call_wasm(env, f, argc, a)) return 0;
  return 1;
}
static void dump_log(void) {
  wasm_runtime_clear_exception(inst); wasm_runtime_set_instruction_count_limit(env, -1);
  uint32_t a[1];
  call("mecari_log_len", 0, a); unsigned n = a[0] > 4096 ? 4096 : a[0];
  call("mecari_log", 0, a); fwrite(wasm_runtime_addr_app_to_native(inst, a[0]), 1, n, stderr); fputc('\n', stderr);
}
/* Into the runtime's heap, as HarfBuzz puts a font table (face_copy_table): not the module's own heap. */
static uint32_t put_heap(const unsigned char *b, unsigned n) {
  void *p; uint64_t off = wasm_runtime_module_malloc(inst, n, &p);
  if (!off) { fprintf(stderr, "no room for %u bytes\n", n); exit(1); }
  memcpy(p, b, n); return (uint32_t)off;
}
static uint32_t put(const unsigned char *b, unsigned n) {
  uint32_t a[1] = {n};
  if (!call("mecari_alloc", 1, a) || !a[0]) { fprintf(stderr, "alloc %u failed\n", n); exit(1); }
  memcpy(wasm_runtime_addr_app_to_native(inst, a[0]), b, n);
  return a[0];
}
static void json_str(const char *p, unsigned n) {
  putchar('"');
  for (unsigned i = 0; i < n; i++) {
    if (p[i] == '"' || p[i] == '\\') putchar('\\');
    if ((unsigned char)p[i] < 0x20) printf("\\u%04x", p[i]); else putchar(p[i]);
  }
  putchar('"');
}
int main(int argc, char **argv) {
  unsigned wn, xn, an, tn;
  unsigned char *wasm = slurp(argv[1], &wn), *xz = slurp(argv[2], &xn), *al = slurp(argv[3], &an), *txt = slurp(argv[4], &tn);
  long load_limit = argc > 5 ? atol(argv[5]) : -1;
  RuntimeInitArgs init; memset(&init, 0, sizeof init);
  init.mem_alloc_type = Alloc_With_System_Allocator;
  if (!wasm_runtime_full_init(&init)) return 1;
  char err[256];
  wasm_module_t mod = wasm_runtime_load(wasm, wn, err, sizeof err); if (!mod) { puts(err); return 1; }
  inst = wasm_runtime_instantiate(mod, 32 * 1024, xn + an + (1 << 20), err, sizeof err); if (!inst) { puts(err); return 1; }
  wasm_runtime_set_running_mode(inst, Mode_Interp);
  env = wasm_runtime_create_exec_env(inst, 32 * 1024);
  find_counter();
  uint32_t xp = put_heap(xz, xn), ap = put_heap(al, an);
  uint32_t a[4];
  /* load step by step; with load_limit, the step `limit_step` runs under that many instructions */
  int limit_step = argc > 6 ? atoi(argv[6]) : -1;
  for (int st = 0;; st++) {
    a[0] = xp; a[1] = xn; a[2] = ap; a[3] = an;
    wasm_runtime_set_instruction_count_limit(env, st == limit_step ? (int)load_limit : BIG);
    double t0 = now();
    unsigned okk = call("mecari_load_step", 4, a);
    unsigned r = a[0];
    fprintf(stderr, "load step %d: %s in %.0f ms, %ld instructions\n", st, !okk ? "trapped" : r == 2 ? "failed" : "ok",
            now() - t0, st == limit_step ? 0 : used());
    if (!okk || r == 2) { const char *e = wasm_runtime_get_exception(inst); fprintf(stderr, "%s\n", e ? e : ""); dump_log(); return 2; }
    if (st == limit_step) return 0;
    if (r == 1) break;
  }
  uint64_t ms, me; wasm_runtime_get_app_addr_range(inst, 0, &ms, &me);
  fprintf(stderr, "memory: %llu bytes\n", (unsigned long long)me);
  char *line = (char *)txt, *nl;
  unsigned long long tot_ins = 0, tot_chars = 0; double tot_ms = 0;
  if (getenv("TOKENS")) { a[0] = 1; call("mecari_token_mode", 1, a); }
  if (getenv("LATTICE")) { a[0] = 1; call("mecari_lattice_mode", 1, a); }
  for (; *line; line = nl + 1) {
    nl = strchr(line, '\n'); if (!nl) nl = line + strlen(line);
    unsigned n = nl - line; if (!n) { if (!*nl) break; continue; }
    unsigned chars = 0; for (unsigned i = 0; i < n; i++) chars += ((unsigned char)line[i] & 0xC0) != 0x80;
    uint32_t tp = put((unsigned char *)line, n);
    a[0] = tp; a[1] = n;
    wasm_runtime_set_instruction_count_limit(env, BIG);
    double t1 = now();
    if (!call("mecari_analyze", 2, a) || !a[0]) { fprintf(stderr, "analyze failed: %s\n", wasm_runtime_get_exception(inst)); dump_log(); return 3; }
    double dt = now() - t1;
    long ins = used();
    if (getenv("PERLINE")) fprintf(stderr, "chars=%u instructions=%ld (%.0f per char, limit %.0f) %.1f ms\n", chars, ins,
                                   (double)ins / chars, 134217728.0 + 4194304.0 * chars, dt);
    tot_ins += ins;
    uint32_t op = a[0]; call("mecari_out_len", 0, a);
    const char *o = wasm_runtime_addr_app_to_native(inst, op); unsigned on = a[0];
    if (getenv("LATTICE")) { fwrite(o, 1, on, stdout); putchar('\n'); a[0] = 0; continue; }
    printf("{\"t\": "); json_str(line, n); printf(", \"s\": [");
    for (unsigned i = 0, first = 1; i < on;) {           /* base \t reading \t w \n */
      const char *b = o + i, *t1p = memchr(b, '\t', on - i), *t2p = memchr(t1p + 1, '\t', o + on - t1p - 1), *e = memchr(t2p, '\n', o + on - t2p);
      if (!first) printf(", "); first = 0;
      putchar('['); json_str(b, t1p - b); printf(", "); json_str(t1p + 1, t2p - t1p - 1); printf(", %c]", t2p[1]);
      i = e - o + 1;
    }
    printf("]}\n");
    tot_chars += chars; tot_ms += dt;
    a[0] = 0;
  }
  fprintf(stderr, "chars=%llu time=%.1fms (%.1f us/char)", tot_chars, tot_ms, 1e3 * tot_ms / tot_chars);
  if (tot_ins) fprintf(stderr, " instructions=%llu (%.0f per char)", tot_ins, (double)tot_ins / tot_chars);
  fputc('\n', stderr);
  if (getenv("LOG")) dump_log();
  return 0;
}
