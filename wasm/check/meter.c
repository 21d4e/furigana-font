/* Runs the font's module (mecari_hb.wasm) in wasm-micro-runtime as HarfBuzz would (interpreter, 32 KiB stack,
 * the tables in the runtime's heap), with stand-ins for HarfBuzz's functions: the buffer holds one glyph per
 * character (its code point, advance 1000), and shape_with leaves it as it is. Calls shape() once per line and
 * prints the readings it put above the text, as JSON lines: {"t": line, "r": [[begin, end, kana], ...]}.
 * On stderr: each call's time, instruction count and HarfBuzz's allowance for it (2^27 + 2^22 per character).
 * usage: meter mecari_hb.wasm mecari-rs.bin lines.txt
 * The count needs the counting runtime that build_runtime.sh makes. */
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
static int *left;
#define BIG 2000000000
static void find_counter(void) {
  wasm_runtime_set_instruction_count_limit(env, 123456789);
  for (int *p = (int *)env, i = 0; i < 1024; i++) if (p[i] == 123456789) { left = p + i; break; }
  if (!left) { fprintf(stderr, "no instruction counter found\n"); exit(1); }
}

/* The model and the ruby map, as face_copy_table hands them out; the text of the current call. */
static unsigned char *model, *rby; static unsigned model_n, rby_n;
static uint32_t cps[1 << 16], ncp;
/* What the module set as the buffer after the call. */
typedef struct { uint32_t codepoint, mask, cluster, var1, var2; } info_t;
typedef struct { int32_t x_advance, y_advance, x_offset, y_offset; uint32_t var; } pos_t;
static info_t out_info[1 << 17]; static pos_t out_pos[1 << 17]; static uint32_t nout;

static void *nat(uint32_t off) { return wasm_runtime_addr_app_to_native(inst, off); }
static uint32_t heap_copy(const void *b, unsigned n) {
  void *p; uint64_t off = wasm_runtime_module_malloc(inst, n ? n : 1, &p);
  if (!off) { fprintf(stderr, "no room for %u bytes\n", n); exit(1); }
  memcpy(p, b, n); return (uint32_t)off;
}
static int buffer_copy_contents(wasm_exec_env_t e, uint32_t buf, uint32_t c) {
  uint32_t *o = nat(c);
  info_t *info = malloc(sizeof(info_t) * (ncp + 1)); pos_t *pos = malloc(sizeof(pos_t) * (ncp + 1));
  for (uint32_t i = 0; i < ncp; i++) { info[i] = (info_t){cps[i], 0, i, 0, 0}; pos[i] = (pos_t){1000, 0, 0, 0, 0}; }
  o[0] = ncp; o[1] = heap_copy(info, sizeof(info_t) * ncp); o[2] = heap_copy(pos, sizeof(pos_t) * ncp);
  free(info); free(pos); return 1;
}
static int buffer_set_contents(wasm_exec_env_t e, uint32_t buf, uint32_t c) {
  uint32_t *o = nat(c);
  nout = o[0];
  memcpy(out_info, nat(o[1]), sizeof(info_t) * nout); memcpy(out_pos, nat(o[2]), sizeof(pos_t) * nout);
  return 1;
}
static void buffer_contents_free(wasm_exec_env_t e, uint32_t c) {
  uint32_t *o = nat(c);
  if (o[1]) wasm_runtime_module_free(inst, o[1]);
  if (o[2]) wasm_runtime_module_free(inst, o[2]);
  o[0] = o[1] = o[2] = 0;
}
static int shape_with(wasm_exec_env_t e, uint32_t font, uint32_t buf, uint32_t f, uint32_t n, uint32_t shaper) { return 1; }
static uint32_t font_get_face(wasm_exec_env_t e, uint32_t font) { return 1; }
static int face_copy_table(wasm_exec_env_t e, uint32_t face, uint32_t tag, uint32_t blob) {
  uint32_t *o = nat(blob);
  if (tag == 0x4D727320) { o[0] = model_n; o[1] = heap_copy(model, model_n); return 1; }  /* 'Mrs ' */
  if (tag == 0x52627920) { o[0] = rby_n; o[1] = heap_copy(rby, rby_n); return 1; }        /* 'Rby ' */
  return 0;
}
static int font_get_glyph_h_advance(wasm_exec_env_t e, uint32_t font, uint32_t g) { return 500; }

static void font_get_scale(wasm_exec_env_t e, uint32_t font, uint32_t x, uint32_t y) { *(int *)nat(x) = *(int *)nat(y) = 1000; }

static NativeSymbol natives[] = {
  {"buffer_copy_contents", buffer_copy_contents, "(ii)i", NULL},
  {"buffer_set_contents", buffer_set_contents, "(ii)i", NULL},
  {"buffer_contents_free", buffer_contents_free, "(i)", NULL},
  {"shape_with", shape_with, "(iiiii)i", NULL},
  {"font_get_face", font_get_face, "(i)i", NULL},
  {"face_copy_table", face_copy_table, "(iii)i", NULL},
  {"font_get_glyph_h_advance", font_get_glyph_h_advance, "(ii)i", NULL},
  {"font_get_scale", font_get_scale, "(iii)", NULL},
};

static void put_utf8(uint32_t c) {
  if (c < 0x80) putchar(c);
  else if (c < 0x800) { putchar(0xC0 | c >> 6); putchar(0x80 | (c & 63)); }
  else if (c < 0x10000) { putchar(0xE0 | c >> 12); putchar(0x80 | (c >> 6 & 63)); putchar(0x80 | (c & 63)); }
  else { putchar(0xF0 | c >> 18); putchar(0x80 | (c >> 12 & 63)); putchar(0x80 | (c >> 6 & 63)); putchar(0x80 | (c & 63)); }
}

int main(int argc, char **argv) {
  unsigned wn, tn;
  unsigned char *wasm = slurp(argv[1], &wn), *txt;
  model = slurp(argv[2], &model_n); txt = slurp(argv[3], &tn);
  /* a ruby map for every hiragana in one width (100%), glyph = code point */
  const uint32_t head[10] = {0x56, 1, 5000, 1250, 2500, 625, 1875, 16000, 8000, 10000};  /* make_font.py: counts, rules, widths */
  rby_n = sizeof head + 8 * 0x56; rby = malloc(rby_n);
  memcpy(rby, head, sizeof head);
  uint32_t *rec = (uint32_t *)(rby + sizeof head);
  for (uint32_t i = 0; i < 0x56; i++) rec[2 * i] = rec[2 * i + 1] = 0x3041 + i;

  RuntimeInitArgs init; memset(&init, 0, sizeof init);
  init.mem_alloc_type = Alloc_With_System_Allocator;
  init.native_module_name = "env"; init.native_symbols = natives; init.n_native_symbols = sizeof natives / sizeof *natives;
  if (!wasm_runtime_full_init(&init)) return 1;
  char err[256];
  wasm_module_t mod = wasm_runtime_load(wasm, wn, err, sizeof err); if (!mod) { puts(err); return 1; }
  inst = wasm_runtime_instantiate(mod, 32 * 1024, model_n + (8 << 20), err, sizeof err); if (!inst) { puts(err); return 1; }
  wasm_runtime_set_running_mode(inst, Mode_Interp);
  env = wasm_runtime_create_exec_env(inst, 32 * 1024);
  find_counter();
  wasm_function_inst_t shape = wasm_runtime_lookup_function(inst, "shape");
  if (!shape) { fprintf(stderr, "no shape\n"); return 1; }

  long total_ins = 0, total_chars = 0; double total_ms = 0; int first = 1;
  for (char *line = (char *)txt, *nl; *line; line = nl + 1) {
    nl = strchr(line, '\n'); if (!nl) nl = line + strlen(line);
    ncp = 0;
    for (unsigned char *p = (unsigned char *)line; p < (unsigned char *)nl;) {
      uint32_t c = *p++;
      if (c >= 0xF0) { c = (c & 7) << 18 | (p[0] & 63) << 12 | (p[1] & 63) << 6 | (p[2] & 63); p += 3; }
      else if (c >= 0xE0) { c = (c & 15) << 12 | (p[0] & 63) << 6 | (p[1] & 63); p += 2; }
      else if (c >= 0xC0) { c = (c & 31) << 6 | (p[0] & 63); p += 1; }
      cps[ncp++] = c;
    }
    if (ncp) {
      uint32_t a[5] = {0, 0, 0, 0, 0};
      nout = 0;
      wasm_runtime_set_instruction_count_limit(env, BIG);
      double t0 = now();
      int ok = wasm_runtime_call_wasm(env, shape, 5, a);
      double ms = now() - t0;
      long ins = BIG - (long)*left;
      if (!ok) { fprintf(stderr, "shape failed: %s\n", wasm_runtime_get_exception(inst)); return 1; }
      long allow = (1L << 27) + (1L << 22) * ncp;
      if (first || getenv("PERLINE"))
        fprintf(stderr, "%s chars=%u instructions=%ld (%.0f per char; allowance %ld, %.1f%%) %.1f ms\n", first ? "first call" : "call",
                ncp, ins, (double)ins / ncp, allow, 100.0 * ins / allow, ms);
      if (!first) { total_ins += ins; total_chars += ncp; total_ms += ms; }
      first = 0;
      /* the readings: runs of ruby glyphs (cluster = the base's first character; base = the glyphs since the last run) */
      fputs("{\"t\": \"", stdout); fwrite(line, 1, nl - line, stdout); fputs("\", \"r\": [", stdout);
      int nr = 0; uint32_t base_begin = 0;
      for (uint32_t i = 0; i < nout;) {
        if (out_pos[i].x_advance) { i++; continue; }
        uint32_t b = out_info[i].cluster, e = i ? out_info[i - 1].cluster + 1 : 0;
        printf("%s[%u, %u, \"", nr++ ? ", " : "", b, e);
        while (i < nout && !out_pos[i].x_advance) put_utf8(out_info[i++].codepoint);
        putchar('"'); putchar(']');
        (void)base_begin;
      }
      fputs("]}\n", stdout);
    }
    if (!*nl) break;
  }
  if (total_chars)
    fprintf(stderr, "after the first call: %ld chars, %.0f instructions per char, %.1f us per char\n", total_chars,
            (double)total_ins / total_chars, 1e3 * total_ms / total_chars);
  return 0;
}
