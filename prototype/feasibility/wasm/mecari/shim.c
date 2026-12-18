/* The JavaScript side of the public Mecari demo (google.github.io/mecari), done in Wasm, so that the demo's own
 * mecari_wasm_wrapper.wasm runs with no JavaScript: in wasm-micro-runtime, and in HarfBuzz's Wasm shaper.
 *
 * wasm-merge links this module with the demo's: every import of the demo ("env" and WASI) is a function here, and
 * this module uses the demo's memory, table and allocator (imported from module "main").
 *   - embind: the demo registers its C++ classes and functions with JavaScript (EMSCRIPTEN_BINDINGS). Here the
 *     registrations are kept in tables, and the functions are called through them, with the same wire types
 *     embind's JavaScript uses (a std::string goes as malloc'd {u32 length, bytes}, a class by pointer, ...).
 *   - invoke_*: C++ exceptions in the demo go through JavaScript. Here a call is direct; a throw traps.
 *   - the C library's system calls: no files, no clock, no growing memory.
 * This module's own data and stack sit just above the demo's stack, where the demo's heap would start; build.py
 * moves the demo's heap start (the brk variable) past them.
 *
 * API (exports): mecari_alloc, mecari_load_step, mecari_analyze, mecari_out_len, mecari_log(_len); and `shape` for
 * HarfBuzz when built with -DHB. */
typedef unsigned int u32;
typedef unsigned char u8;
typedef unsigned long size_t;

#define EXPORT(n) __attribute__((export_name(#n)))
#define MAIN(n) __attribute__((import_module("main"), import_name(#n)))
MAIN(malloc) void *malloc(size_t);
MAIN(free) void free(void *);
MAIN(__wasm_call_ctors) void call_ctors(void);

void *memset(void *d, int c, size_t n) { volatile u8 *p = d; while (n--) *p++ = (u8)c; return d; }
void *memcpy(void *d, const void *s, size_t n) { volatile u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }
static int streq(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }
static size_t slen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
#define TRAP() __builtin_trap()

/* ---- what the C library asks of the system ---- */
static char logbuf[4096]; static u32 loglen;   /* the last of what the demo writes to stdout and stderr */
static void logw(const char *p, u32 n) { for (u32 i = 0; i < n; i++) logbuf[loglen++ % sizeof logbuf] = p[i]; }
EXPORT(fd_write) int fd_write(int fd, const u32 *iov, int n, u32 *written) {
  u32 t = 0;
  for (int i = 0; i < n; i++) { logw((const char *)iov[2 * i], iov[2 * i + 1]); t += iov[2 * i + 1]; }
  *written = t; return 0;
}
EXPORT(fd_close) int fd_close(int fd) { return 0; }
EXPORT(fd_read) int fd_read(int fd, int iov, int n, u32 *got) { *got = 0; return 8; }       /* EBADF */
EXPORT(fd_seek) int fd_seek(int fd, long long off, int whence, int out) { return 8; }
EXPORT(proc_exit) void proc_exit(int code) { logw("<proc_exit>", 11); TRAP(); }
EXPORT(exit) void exit_(int code) { logw("<exit>", 6); TRAP(); }
EXPORT(_abort_js) void abort_js(void) { logw("<_abort_js>", 11); TRAP(); }
EXPORT(clock_time_get) int clock_time_get(int id, long long prec, unsigned long long *t) { *t = 0; return 0; }
EXPORT(environ_sizes_get) int environ_sizes_get(u32 *n, u32 *size) { *n = 0; *size = 0; return 0; }
EXPORT(environ_get) int environ_get(int a, int b) { return 0; }
EXPORT(emscripten_get_now) double get_now(void) { return 0; }
EXPORT(_tzset_js) void tzset_js(int *tz, int *dl, char *std, char *dst) { *tz = 0; *dl = 0; std[0] = 0; dst[0] = 0; }
EXPORT(__syscall_fcntl64) int sys_fcntl(int a, int b, int c) { return -52; }      /* ENOSYS */
EXPORT(__syscall_ioctl) int sys_ioctl(int a, int b, int c) { return -52; }
EXPORT(__syscall_openat) int sys_openat(int a, int b, int c, int d) { return -44; }  /* ENOENT */
EXPORT(__syscall_stat64) int sys_stat(int a, int b) { return -44; }
EXPORT(_mmap_js) int mmap_js(int a, int b, int c, int d, long long e, int f, int g) { return -52; }
EXPORT(_munmap_js) int munmap_js(int a, int b, int c, int d, int e, long long f) { return -52; }
/* The memory does not grow: the demo's heap is what its memory starts with (build.py sets that). */
EXPORT(emscripten_get_heap_max) u32 get_heap_max(void) { return (u32)__builtin_wasm_memory_size(0) << 16; }
EXPORT(emscripten_resize_heap) int resize_heap(u32 size) { return 0; }
EXPORT(emscripten_errn) void errn(const char *p, u32 n) { logw(p, n); }
EXPORT(emscripten_stack_snapshot) int stack_snapshot(void) { return 0; }
EXPORT(emscripten_stack_unwind_buffer) int unwind_buffer(int a, int b, int c) { return 0; }
EXPORT(emscripten_pc_get_function) int pc_get_function(int a) { return 0; }

/* ---- C++ exceptions: none expected; one traps ---- */
EXPORT(__cxa_throw) void cxa_throw(int a, int b, int c) { logw("<throw>", 7); TRAP(); }
EXPORT(__cxa_rethrow) void cxa_rethrow(void) { logw("<__cxa_rethrow>", 15); TRAP(); }
EXPORT(__resumeException) void resume_exception(int a) { logw("<__resumeException>", 19); TRAP(); }
EXPORT(__cxa_begin_catch) int cxa_begin_catch(int a) { logw("<__cxa_begin_catch>", 19); TRAP(); }
EXPORT(__cxa_end_catch) void cxa_end_catch(void) { logw("<__cxa_end_catch>", 17); TRAP(); }
EXPORT(__cxa_find_matching_catch_2) int find_catch_2(void) { return 0; }
EXPORT(__cxa_find_matching_catch_3) int find_catch_3(int a) { return 0; }
EXPORT(__cxa_uncaught_exceptions) int uncaught_exceptions(void) { return 0; }
#include "invokes.h"

/* ---- embind: keep the registrations ---- */
typedef struct { u32 type; const char *name; u32 destructor; } cls_t;
typedef struct { u32 cls; const char *name; u32 invoker, context; } fn_t;  /* methods, properties, fields, ctors */
static cls_t classes[64]; static u32 nclasses;
static fn_t methods[256], getters[128], setters[128], ctors[32]; static u32 nmethods, ngetters, nsetters, nctors;
typedef struct { u32 type; const char *name; int value; } enumv_t;
static enumv_t enumvals[16]; static u32 nenumvals;

EXPORT(_embind_register_class)
void reg_class(u32 type, u32 ptype, u32 cptype, u32 base, u32 s1, u32 f1, u32 s2, u32 f2, u32 s3, u32 f3,
               const char *name, u32 dsig, u32 destructor) {
  if (nclasses < 64) classes[nclasses++] = (cls_t){type, name, destructor};
}
EXPORT(_embind_register_value_object)
void reg_value_object(u32 type, const char *name, u32 csig, u32 ctor, u32 dsig, u32 destructor, u32 size, u32 trivial) {
  if (nclasses < 64) classes[nclasses++] = (cls_t){type, name, destructor};
  if (nctors < 32) ctors[nctors++] = (fn_t){type, name, ctor, 0};
}
EXPORT(_embind_register_class_function)
void reg_class_function(u32 cls, const char *name, u32 argc, u32 args, u32 sig, u32 invoker, u32 context,
                        u32 pure, u32 async, u32 nonnull) {
  if (nmethods < 256) methods[nmethods++] = (fn_t){cls, name, invoker, context};
}
EXPORT(_embind_register_class_class_function)
void reg_class_class_function(u32 cls, const char *name, u32 argc, u32 args, u32 sig, u32 invoker, u32 fn,
                              u32 async, u32 nonnull) {
  if (nmethods < 256) methods[nmethods++] = (fn_t){cls, name, invoker, fn};
}
EXPORT(_embind_register_class_constructor)
void reg_class_constructor(u32 cls, u32 argc, u32 args, u32 sig, u32 invoker, u32 ctor) {
  if (nctors < 32) ctors[nctors++] = (fn_t){cls, "", invoker, ctor};
}
static void reg_prop(u32 cls, const char *name, u32 getter, u32 gctx, u32 setter, u32 sctx) {
  if (ngetters < 128) getters[ngetters++] = (fn_t){cls, name, getter, gctx};
  if (setter && nsetters < 128) setters[nsetters++] = (fn_t){cls, name, setter, sctx};
}
EXPORT(_embind_register_class_property)
void reg_class_property(u32 cls, const char *name, u32 rtype, u32 gsig, u32 getter, u32 gctx, u32 atype, u32 ssig,
                        u32 setter, u32 sctx) { reg_prop(cls, name, getter, gctx, setter, sctx); }
EXPORT(_embind_register_value_object_field)
void reg_value_object_field(u32 cls, const char *name, u32 rtype, u32 gsig, u32 getter, u32 gctx, u32 atype,
                            u32 ssig, u32 setter, u32 sctx) { reg_prop(cls, name, getter, gctx, setter, sctx); }
EXPORT(_embind_register_enum_value) void reg_enum_value(u32 type, const char *name, int value) {
  if (nenumvals < 16) enumvals[nenumvals++] = (enumv_t){type, name, value};
}
/* the rest only name types for JavaScript */
EXPORT(_embind_register_function) void reg_function(u32 a, u32 b, u32 c, u32 d, u32 e, u32 f, u32 g, u32 h) {}
EXPORT(_embind_finalize_value_object) void fin_value_object(u32 a) {}
EXPORT(_embind_register_enum) void reg_enum(u32 a, u32 b, u32 c, u32 d, u32 e) {}
EXPORT(_embind_register_optional) void reg_optional(u32 a, u32 b) {}
EXPORT(_embind_register_iterable) void reg_iterable(u32 a, u32 b, u32 c, u32 d) {}
EXPORT(_embind_register_void) void reg_void(u32 a, u32 b) {}
EXPORT(_embind_register_bool) void reg_bool(u32 a, u32 b, u32 c, u32 d) {}
EXPORT(_embind_register_integer) void reg_integer(u32 a, u32 b, u32 c, u32 d, u32 e) {}
EXPORT(_embind_register_bigint) void reg_bigint(u32 a, u32 b, u32 c, long long d, long long e) {}
EXPORT(_embind_register_float) void reg_float(u32 a, u32 b, u32 c) {}
EXPORT(_embind_register_std_string) void reg_std_string(u32 a, u32 b) {}
EXPORT(_embind_register_std_wstring) void reg_std_wstring(u32 a, u32 b, u32 c) {}
EXPORT(_embind_register_emval) void reg_emval(u32 a) {}
EXPORT(_embind_register_memory_view) void reg_memory_view(u32 a, u32 b, u32 c) {}
EXPORT(_emval_create_invoker) u32 emval_create_invoker(u32 a, u32 b, u32 c) { logw("<_emval_create_invoker>", 23); TRAP(); }
EXPORT(_emval_invoke) double emval_invoke(u32 a, u32 b, u32 c, u32 d, u32 e) { logw("<_emval_invoke>", 15); TRAP(); }
EXPORT(_emval_run_destructors) void emval_run_destructors(u32 a) {}

static u32 class_type(const char *name) {
  for (u32 i = 0; i < nclasses; i++) if (streq(classes[i].name, name)) return classes[i].type;
  logw("<no class ", 10); logw(name, slen(name)); logw(">", 1);
  TRAP();
}
static const fn_t *find(const fn_t *t, u32 n, const char *cls, const char *name) {
  u32 type = class_type(cls);
  for (u32 i = 0; i < n; i++) if (t[i].cls == type && streq(t[i].name, name)) return &t[i];
  logw("<no ", 4); logw(cls, slen(cls)); logw(".", 1); logw(name, slen(name)); logw(">", 1);
  TRAP();
}
/* Destroys an object embind handed over (a class returned by value comes as a new object). */
static void destroy(const char *cls, u32 obj) {
  u32 type = class_type(cls);
  for (u32 i = 0; i < nclasses; i++)
    if (classes[i].type == type) { ((void (*)(u32))classes[i].destructor)(obj); return; }
}
typedef u32 (*f2)(u32, u32);
typedef u32 (*f3)(u32, u32, u32);
typedef u32 (*f4)(u32, u32, u32, u32);
typedef u32 (*f10)(u32, u32, u32, u32, u32, u32, u32, u32, u32, u32);
static u32 get(const char *cls, const char *name, u32 obj) {
  const fn_t *g = find(getters, ngetters, cls, name);
  return ((f2)g->invoker)(g->context, obj);
}
static void set(const char *cls, const char *name, u32 obj, u32 v) {
  const fn_t *s = find(setters, nsetters, cls, name);
  ((void (*)(u32, u32, u32))s->invoker)(s->context, obj, v);
}
static const fn_t *method(const char *cls, const char *name) { return find(methods, nmethods, cls, name); }

/* std::string on the wire: malloc'd {u32 length, bytes, 0}. One passed as an argument is freed by the callee
 * (this embind frees it in C++); one returned is the caller's to free. */
static u32 wstr(const char *p, u32 n) {
  u32 *w = malloc(4 + n + 1);
  w[0] = n; memcpy(w + 1, p, n); ((char *)(w + 1))[n] = 0;
  return (u32)w;
}
/* Appends a std::string the demo returned to out, and frees it. */
static char *out; static u32 outlen, outcap;
static void put(const char *p, u32 n) {
  if (outlen + n + 1 > outcap) {
    u32 cap = (outlen + n + 1) * 2; char *q = malloc(cap);
    if (out) { memcpy(q, out, outlen); free(out); }
    out = q; outcap = cap;
  }
  memcpy(out + outlen, p, n); outlen += n; out[outlen] = 0;
}
static u32 strlen_wire(u32 wire) { u32 n = *(u32 *)wire; return n; }

static u32 ok(u32 status) {   /* absl::Status*: whether it is ok; destroys it */
  u32 r = get("Status", "ok", status) & 1;
  if (!r) { u32 m = get("Status", "message", status); logw((const char *)(m + 4), *(u32 *)m); free((void *)m); }
  destroy("Status", status);
  return r;
}

static u32 engine, options;
EXPORT(mecari_alloc) void *mecari_alloc(u32 n) { return malloc(n); }
EXPORT(mecari_log) const char *mecari_log(void) { return logbuf; }
EXPORT(mecari_log_len) u32 mecari_log_len(void) { return loglen; }

/* Loads the model (an .xz file, as the demo downloads) and the pron aligner, one step per call, so that each
 * call stays within what HarfBuzz lets one call run: 0 = more steps to go, 1 = loaded, 2 = failed.
 * Steps: start (C++ constructors, the engine), feed the .xz, the model, the aligner and options. */
static u32 step, dec;
EXPORT(mecari_load_step) u32 mecari_load_step(const char *xz, u32 xzlen, const char *aligner, u32 alen) {
  const fn_t *c, *m;
  switch (step) {
  case 0:
    call_ctors();
    c = find(ctors, nctors, "MecariWebDemoEngine", "");
    engine = ((u32 (*)(u32))c->invoker)(c->context);
    c = find(ctors, nctors, "StreamingXzDecompressor", "");
    dec = ((u32 (*)(u32))c->invoker)(c->context);
    break;
  case 1:
    m = method("StreamingXzDecompressor", "feedChunkPtr");
    if (!ok(((f4)m->invoker)(m->context, dec, (u32)xz, xzlen))) return step = 99, 2;
    break;
  case 2:
    m = method("MecariWebDemoEngine", "loadModelFromDecompressor");
    if (!ok(((f4)m->invoker)(m->context, engine, wstr("mecari_readings", 15), dec))) return step = 99, 2;
    destroy("StreamingXzDecompressor", dec);
    break;
  case 3: {
    m = method("MecariWebDemoEngine", "loadPronAlignerBytesPtr");
    if (!ok(((f4)m->invoker)(m->context, engine, (u32)aligner, alen))) return step = 99, 2;
    /* the demo's default comparison: STRICT, fine grained, no merging of trivial spans */
    c = find(ctors, nctors, "PronCompareOptions", "PronCompareOptions");
    options = ((u32 (*)(void))c->invoker)();
    u32 strict = 0;
    for (u32 i = 0; i < nenumvals; i++) if (streq(enumvals[i].name, "STRICT")) strict = enumvals[i].value;
    set("PronCompareOptions", "mode", options, strict);
    set("PronCompareOptions", "vowelEqChoonpu", options, 0);
    set("PronCompareOptions", "haEqWa", options, 0);
    set("PronCompareOptions", "heEqE", options, 0);
    set("PronCompareOptions", "woEqO", options, 0);
    set("PronCompareOptions", "fineGrained", options, 1);
    set("PronCompareOptions", "mergeTrivialSpans", options, 0);
    break;
  }
  case 4: return 1;
  default: return 2;
  }
  step++;
  return step == 4;
}

/* A std::vector in this libc++ is {begin, size, capacity} (not {begin, end, end of storage}); its elements are
 * the structs of mecari_web_demo_core.h, laid out for wasm32 (std::string and std::vector are 12 bytes each). */
#define TOKEN_SIZE 68      /* 3 strings, 4 size_t, bool (padded to 4), vector */
#define PRONPART_SIZE 16   /* string, 4 one-byte fields */
#define SPAN_SIZE 28       /* 2 strings, 2 bools (padded to 4) */
static u32 vec_size(const char *cls, u32 v) { const fn_t *m = method(cls, "size"); return ((f2)m->invoker)(m->context, v); }

/* One piece of the output: base TAB reading TAB w NEWLINE, as the teacher's labels ([base, reading, w]). */
static void piece_str(const char *p, u32 n, u32 reading, u32 w) {
  put(p, n); put("\t", 1);
  if (reading) put((const char *)(reading + 4), *(u32 *)reading);
  put(w ? "\t1\n" : "\t0\n", 3);
}

/* Token mode (for checking other engines): one piece per token, base = the normalized surface, reading = the
 * pronunciation parts joined by spaces, no alignment to characters. */
static u32 token_mode;
EXPORT(mecari_token_mode) void mecari_token_mode(u32 on) { token_mode = on; }
/* Lattice mode (for debugging other engines): the output is the demo's lattice JSON (nodes, scores, features). */
static u32 lattice_mode;
EXPORT(mecari_lattice_mode) void mecari_lattice_mode(u32 on) { lattice_mode = on; }

/* Analyzes UTF-8 text; returns the pieces (pointer; mecari_out_len gives the length), or 0. */
EXPORT(mecari_analyze) const char *mecari_analyze(const char *text, u32 n) {
  outlen = 0; put("", 0);
  const fn_t *m = method("MecariWebDemoEngine", "analyze");
  u32 id = wstr("mecari_readings", 15), raw = wstr(text, n);
  u32 so = ((f4)m->invoker)(m->context, engine, id, raw);
  if (!(get("StatusOrAnalysisResult", "ok", so) & 1)) { destroy("StatusOrAnalysisResult", so); return 0; }
  u32 res = get("StatusOrAnalysisResult", "value", so);
  destroy("StatusOrAnalysisResult", so);
  if (lattice_mode) {
    u32 lj = get("WebDemoAnalysisResult", "latticeJson", res);
    put((const char *)(lj + 4), strlen_wire(lj));
    free((void *)lj); destroy("WebDemoAnalysisResult", res);
    return out;
  }
  u32 edits = get("WebDemoAnalysisResult", "normalizationEdits", res);
  u32 toks = get("WebDemoAnalysisResult", "tokens", res);
  u32 nt = vec_size("VectorToken", toks), tb = ((u32 *)toks)[0], tsz = TOKEN_SIZE;
  const fn_t *align = method("MecariWebDemoEngine", "alignTokenPronunciation");
  const fn_t *special = method("MecariWebDemoEngine", "isSpecialPronunciation");
  for (u32 t = 0; t < nt; t++) {
    u32 tok = tb + t * tsz;
    u32 ws = get("WebDemoToken", "leadingWhitespace", tok);
    if (strlen_wire(ws)) piece_str((const char *)(ws + 4), strlen_wire(ws), 0, 1);
    free((void *)ws);
    u32 surf = get("WebDemoToken", "surface", tok);
    u32 parts = get("WebDemoToken", "pronParts", tok);
    u32 np = vec_size("VectorPronPart", parts), pb = ((u32 *)parts)[0], psz = PRONPART_SIZE;
    /* the token's pronunciation: its parts joined */
    char pron[1024]; u32 pl = 0, isspecial = 0;
    for (u32 k = 0; k < np; k++) {
      u32 p = get("WebDemoPronPart", "pronunciation", pb + k * psz);
      u32 l = strlen_wire(p);
      if (token_mode && k && pl + 1 < sizeof pron) pron[pl++] = ' ';
      if (pl + l < sizeof pron) { memcpy(pron + pl, (const char *)(p + 4), l); pl += l; }
      if (((f2)special->invoker)(special->context, p) & 1) isspecial = 1;  /* frees p */
    }
    destroy("VectorPronPart", parts);
    const char *sp = (const char *)(surf + 4); u32 sn = strlen_wire(surf);
    u32 pw = wstr(pron, pl);
    if (token_mode) {
      u32 norm = get("WebDemoToken", "normalizedSurface", tok);
      piece_str((const char *)(norm + 4), strlen_wire(norm), pw, 1);
      free((void *)norm);
    } else if (!np) piece_str(sp, sn, 0, 1);
    else if (isspecial) piece_str(sp, sn, 0, 1);   /* a pause (sil-m, ...): the demo shows no ruby for it */
    else {
      u32 norm = get("WebDemoToken", "normalizedSurface", tok);
      u32 ob = get("WebDemoToken", "origByteBegin", tok), oe = get("WebDemoToken", "origByteEnd", tok);
      u32 nb = get("WebDemoToken", "normByteBegin", tok);
      u32 issem = get("WebDemoToken", "isSemiotic", tok) & 1;
      set("PronCompareOptions", "isSemiotic", options, issem);
      u32 raw2 = wstr(text, n), pw2 = wstr(pron, pl);
      u32 sa = ((f10)align->invoker)(align->context, engine, raw2, edits, ob, oe, norm, nb, pw2, options);
      /* absl::StatusOr<std::vector<WebDemoAlignedSpan>> is {status, vector}: read the spans in place */
      u32 ns = (get("StatusOrAlignedSpans", "ok", sa) & 1) ? ((u32 *)sa)[2] : 0;
      if (!ns) piece_str(sp, sn, pw, 1);
      else {
        u32 sb = ((u32 *)sa)[1], ssz = SPAN_SIZE;
        for (u32 k = 0; k < ns; k++) {
          u32 s = sb + k * ssz;
          u32 tx = get("WebDemoAlignedSpan", "text", s), pr = get("WebDemoAlignedSpan", "pronunciation", s);
          u32 triv = get("WebDemoAlignedSpan", "isTrivial", s) & 1;
          piece_str((const char *)(tx + 4), strlen_wire(tx), triv ? 0 : pr, k == 0);
          free((void *)tx); free((void *)pr);
        }
      }
      destroy("StatusOrAlignedSpans", sa);
    }
    free((void *)pw); free((void *)surf);
  }
  u32 tw = get("WebDemoAnalysisResult", "trailingWhitespace", res);
  if (strlen_wire(tw)) piece_str((const char *)(tw + 4), strlen_wire(tw), 0, 1);
  free((void *)tw);
  destroy("VectorToken", toks); destroy("IcuEdits", edits); destroy("WebDemoAnalysisResult", res);
  return out;
}
EXPORT(mecari_out_len) u32 mecari_out_len(void) { return outlen; }

#ifdef HB
/* ---- HarfBuzz's Wasm shaper: shape the text, then put Mecari's readings above it as ruby glyphs ----
 * The font holds: 'Mxz ' the model (store_xz.py's .xz), 'Mal ' the pron aligner, 'Rby ' a map from kana to the
 * font's ruby glyphs (u32 count, then count pairs of u32 codepoint, u32 glyph; make_font.py draws them half size,
 * raised above the line). The model loads over the first calls (mecari_load_step), within each call's
 * instruction allowance; until it has loaded, text is shaped as usual, without ruby. */
#define HBI(n) __attribute__((import_module("hb"), import_name(#n)))
typedef struct { u32 length; u32 data; } blob_t;
typedef struct { u32 codepoint, mask, cluster, var1, var2; } info_t;
typedef struct { int x_advance, y_advance, x_offset, y_offset; u32 var; } pos_t;
typedef struct { u32 length; info_t *info; pos_t *pos; } contents_t;
HBI(buffer_copy_contents) int buffer_copy_contents(u32 buffer, contents_t *c);
HBI(buffer_set_contents) int buffer_set_contents(u32 buffer, contents_t *c);
HBI(buffer_contents_free) void buffer_contents_free(contents_t *c);
HBI(shape_with) int shape_with(u32 font, u32 buffer, u32 features, u32 n, const char *shaper);
HBI(font_get_face) u32 font_get_face(u32 font);
HBI(face_copy_table) int face_copy_table(u32 face, u32 tag, blob_t *blob);
HBI(font_get_glyph_h_advance) int font_get_glyph_h_advance(u32 font, u32 glyph);
#define TAG(a, b, c, d) ((u32)(a) << 24 | (u32)(b) << 16 | (u32)(c) << 8 | (u32)(d))

static blob_t mxz, mal, rby;
static int broken;
/* What each loading step needs, measured (run.c: 130.7, 0.53, 127.8 and 0.01 million) and rounded up: a step
 * starts only if it fits in the call. Step 0 must fit in a call for one character (2^27 + 2^22 = 138.4 million). */
static const unsigned long long step_cost[4] = {132000000ull, 1000000ull, 130000000ull, 1000000ull};

static u32 ruby_glyph(u32 cp) {
  const u32 *t = (const u32 *)rby.data;
  for (u32 i = 0; i < t[0]; i++) if (t[1 + 2 * i] == cp) return t[2 + 2 * i];
  return 0;
}
static u32 utf8_next(const u8 **s) {
  const u8 *p = *s; u32 c = *p++;
  if (c >= 0xF0) { c = (c & 7) << 18 | (p[0] & 63) << 12 | (p[1] & 63) << 6 | (p[2] & 63); p += 3; }
  else if (c >= 0xE0) { c = (c & 15) << 12 | (p[0] & 63) << 6 | (p[1] & 63); p += 2; }
  else if (c >= 0xC0) { c = (c & 31) << 6 | (p[0] & 63); p += 1; }
  *s = p; return c;
}
static u32 utf8_put(char *o, u32 c) {
  if (c < 0x80) { o[0] = (char)c; return 1; }
  if (c < 0x800) { o[0] = (char)(0xC0 | c >> 6); o[1] = (char)(0x80 | (c & 63)); return 2; }
  if (c < 0x10000) { o[0] = (char)(0xE0 | c >> 12); o[1] = (char)(0x80 | (c >> 6 & 63)); o[2] = (char)(0x80 | (c & 63)); return 3; }
  o[0] = (char)(0xF0 | c >> 18); o[1] = (char)(0x80 | (c >> 12 & 63)); o[2] = (char)(0x80 | (c >> 6 & 63)); o[3] = (char)(0x80 | (c & 63));
  return 4;
}

EXPORT(shape) int shape(u32 plan, u32 font, u32 buffer, u32 features, u32 num_features) {
  contents_t c = {0, 0, 0};
  if (!buffer_copy_contents(buffer, &c)) return 0;
  u32 n = c.length;
  u32 *cps = malloc(4 * (n + 1)), *cl = malloc(4 * (n + 1));
  for (u32 i = 0; i < n; i++) { cps[i] = c.info[i].codepoint; cl[i] = c.info[i].cluster; }
  cl[n] = 0xffffffff;
  buffer_contents_free(&c);

  /* load what fits of the model in this call */
  if (step < 4 && !broken) {
    if (!mxz.data) {
      u32 face = font_get_face(font);
      if (!face_copy_table(face, TAG('M', 'x', 'z', ' '), &mxz) || !mxz.length ||
          !face_copy_table(face, TAG('M', 'a', 'l', ' '), &mal) || !mal.length ||
          !face_copy_table(face, TAG('R', 'b', 'y', ' '), &rby) || !rby.length) broken = 1;
    }
    unsigned long long budget = (1ull << 27) + (1ull << 22) * n, spent = 1000000;  /* this call's own work */
    if (budget > 0x7fffffff) budget = 0x7fffffff;
    while (!broken && step < 4 && spent + step_cost[step] <= budget) {
      spent += step_cost[step];
      if (mecari_load_step((const char *)mxz.data, mxz.length, (const char *)mal.data, mal.length) == 2) broken = 1;
    }
  }
  int loaded = step == 4 && !broken && n;

  /* the text in UTF-8, to analyze while HarfBuzz shapes */
  const char *pieces = 0;
  if (loaded) {
    char *text = malloc(4 * n + 1); u32 tl = 0;
    for (u32 i = 0; i < n; i++) tl += utf8_put(text + tl, cps[i]);
    pieces = mecari_analyze(text, tl);
    free(text);
  }
  if (!shape_with(font, buffer, features, num_features, "ot")) { free(cps); free(cl); return 0; }
  if (!pieces) { free(cps); free(cl); return 1; }

  c = (contents_t){0, 0, 0};
  if (!buffer_copy_contents(buffer, &c)) { free(cps); free(cl); return 0; }
  /* room for every glyph, and every reading's kana */
  u32 room = c.length + outlen;
  info_t *oi = malloc(sizeof(info_t) * room); pos_t *op = malloc(sizeof(pos_t) * room);
  u32 on = 0, g = 0, ch = 0;
  const u8 *p = (const u8 *)pieces, *end = p + outlen;
  while (p < end) {
    /* base TAB reading TAB w NEWLINE: the base's characters are the next ones of the text */
    const u8 *b = p; u32 nb = 0;
    while (*p != '\t') { u32 cp = utf8_next(&p); nb++; (void)cp; }
    const u8 *r = ++p; while (*p != '\t') p++;
    const u8 *re = p; while (*p != '\n') p++; p++;
    (void)b;
    u32 cs = ch, ce = ch + nb > n ? n : ch + nb;
    ch = ce;
    /* the glyphs of these characters (clusters run forward, left to right) */
    u32 gs = g;
    while (g < c.length && c.info[g].cluster < cl[ce]) g++;
    int w = 0;
    for (u32 k = gs; k < g; k++) { oi[on] = c.info[k]; op[on] = c.pos[k]; w += c.pos[k].x_advance; on++; }
    if (r == re || cs == ce) continue;
    /* the reading: kana glyphs with no advance, centred above the base */
    u32 first = on; int rw = 0;
    for (const u8 *q = r; q < re;) {
      u32 gid = ruby_glyph(utf8_next(&q));
      if (!gid) continue;
      int a = font_get_glyph_h_advance(font, gid);
      oi[on] = (info_t){gid, 0, cl[cs], 0, 0};
      op[on] = (pos_t){0, 0, rw, 0, 0};
      rw += a; on++;
    }
    for (u32 k = first; k < on; k++) op[k].x_offset += -w + (w - rw) / 2;
  }
  for (; g < c.length; g++) { oi[on] = c.info[g]; op[on] = c.pos[g]; on++; }
  buffer_contents_free(&c);
  contents_t o = {on, oi, op};
  int okk = buffer_set_contents(buffer, &o);
  free(oi); free(op); free(cps); free(cl);
  return okk;
}
#endif
