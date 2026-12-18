/* A stand-in for Mecari in the HarfBuzz Wasm shaper: the same shape of work, with made-up weights.
 * For each position: look up every dictionary word that starts there (up to MAXW characters, by hashing),
 * score each candidate by adding FEATS weights picked by hashing the word and the characters around it
 * (a linear node scorer, as Mecari's), keep the cheapest path (no connection costs, as Mecari), trace it back.
 *
 * Tables, read from the font in `shape` (or passed by meter.c to `work`):
 *   'Dic ' : u32 nslots (a power of 2), then nslots u32 word hashes (0 = empty), open addressing
 *   'Mdl ' : u32 feats, u32 nweights (a power of 2), then nweights int16 weights
 * `shape` runs the normal shaper and then the lattice over the text; it marks word starts by putting the
 * path's cost in the glyph's var field, so the result is used and the compiler cannot drop the work. */
typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef short i16;
typedef unsigned char u8;
typedef struct { u32 length; u32 data; } blob_t;
typedef struct { u32 codepoint, mask, cluster, var1, var2; } info_t;
typedef struct { int x_advance, y_advance, x_offset, y_offset; u32 var; } pos_t;
typedef struct { u32 length; info_t *info; pos_t *pos; } contents_t;
#ifndef METER
#define IMPORT(n) __attribute__((import_module("env"), import_name(#n)))
IMPORT(buffer_copy_contents) int buffer_copy_contents(u32 buffer, contents_t *c);
IMPORT(buffer_set_contents) int buffer_set_contents(u32 buffer, contents_t *c);
IMPORT(buffer_contents_free) void buffer_contents_free(contents_t *c);
IMPORT(shape_with) int shape_with(u32 font, u32 buffer, u32 features, u32 n, const char *shaper);
IMPORT(font_get_face) u32 font_get_face(u32 font);
IMPORT(face_copy_table) int face_copy_table(u32 face, u32 tag, blob_t *blob);
#endif

#define MAXLEN 4096
#define MAXW 8
static u32 text[MAXLEN + 2];      /* text[0] and text[n+1] are 0: the edges */
static i32 best[MAXLEN + 1];
static u8 back[MAXLEN + 1];       /* length of the last word of the best path ending here */
static u8 start[MAXLEN];          /* 1 where the best path starts a word */
static blob_t dic, mdl;

/* clang turns loops into calls to memset/memcpy, which would be imports HarfBuzz refuses: give our own. */
void *memset(void *d, int c, unsigned long n) { volatile u8 *p = d; while (n--) *p++ = (u8)c; return d; }
void *memcpy(void *d, const void *s, unsigned long n) { volatile u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }

static inline u32 mix(u32 h) { h ^= h >> 16; h *= 0x7feb352d; h ^= h >> 15; h *= 0x846ca68b; h ^= h >> 16; return h; }

static int found(const u32 *slots, u32 mask, u32 h) {
  if (!h) h = 1;
  for (u32 k = h & mask;; k = (k + 1) & mask) {
    if (slots[k] == h) return 1;
    if (!slots[k]) return 0;
  }
}

/* text[1..n] holds the characters. Returns the total cost of the best path. */
__attribute__((export_name("work")))
i32 work(const u32 *dtab, const u32 *mtab, u32 n) {
  u32 mask = dtab[0] - 1;
  const u32 *slots = dtab + 1;
  u32 feats = mtab[0], wmask = mtab[1] - 1;
  const i16 *w = (const i16 *)(mtab + 2);
  best[0] = 0;
  for (u32 j = 1; j <= n; j++) best[j] = 0x3fffffff;
  for (u32 i = 0; i < n; i++) {                 /* a word starting at text[i+1] */
    u32 h = 0x9e3779b9;
    for (u32 len = 1; len <= MAXW && i + len <= n; len++) {
      h = mix(h ^ text[i + len]);
      if (len > 1 && !found(slots, mask, h)) continue;  /* one character is always a candidate (unknown word) */
      /* the node score: FEATS weights, each picked by the word and some characters around it */
      i32 s = 0;
      u32 l1 = text[i], l2 = i ? text[i - 1] : 0, r1 = text[i + len + 1], r2 = i + len + 1 <= n ? text[i + len + 2] : 0;
      for (u32 f = 0; f < feats; f++) {
        u32 key;
        switch (f & 7) {
          case 0: key = h; break;
          case 1: key = h ^ (l1 * 0x01000193); break;
          case 2: key = h ^ (r1 * 0x01000193); break;
          case 3: key = h ^ (l1 * 0x01000193) ^ (r1 * 0x0100019b); break;
          case 4: key = text[i + 1] ^ (l1 << 7); break;
          case 5: key = text[i + len] ^ (r1 << 7); break;
          case 6: key = h ^ (l2 * 0x01000193) ^ (l1 * 0x0100019b); break;
          default: key = h ^ (r1 * 0x01000193) ^ (r2 * 0x0100019b); break;
        }
        s += w[mix(key + f * 0x632be5ab) & wmask];
      }
      i32 c = best[i] + s + 1000;
      if (c < best[i + len]) { best[i + len] = c; back[i + len] = (u8)len; }
    }
  }
  for (u32 j = 0; j < n; j++) start[j] = 0;
  for (u32 j = n; j > 0; j -= back[j]) start[j - back[j]] = 1;
  return best[n];
}

__attribute__((export_name("text_ptr"))) u32 *text_ptr(void) { return text + 1; }

#ifndef METER
__attribute__((export_name("shape")))
int shape(u32 plan, u32 font, u32 buffer, u32 features, u32 num_features) {
  if (!dic.data) {
    u32 face = font_get_face(font);
    if (!face_copy_table(face, ('D' << 24) | ('i' << 16) | ('c' << 8) | ' ', &dic) || !dic.length) return 0;
    if (!face_copy_table(face, ('M' << 24) | ('d' << 16) | ('l' << 8) | ' ', &mdl) || !mdl.length) return 0;
  }
  contents_t c = {0, 0, 0};
  if (!buffer_copy_contents(buffer, &c)) return 0;
  u32 n = c.length < MAXLEN ? c.length : MAXLEN;
  for (u32 i = 0; i < n; i++) text[i + 1] = c.info[i].codepoint;
  text[n + 1] = 0;
  buffer_contents_free(&c);
  i32 total = work((const u32 *)dic.data, (const u32 *)mdl.data, n);
  if (!shape_with(font, buffer, features, num_features, "ot")) return 0;
  c = (contents_t){0, 0, 0};
  if (!buffer_copy_contents(buffer, &c)) return 0;
  for (u32 g = 0; g < c.length && g < n; g++) c.pos[g].var = start[g] ? (u32)total : 0;
  int ok = buffer_set_contents(buffer, &c);
  buffer_contents_free(&c);
  return ok;
}
#endif
