/* Feasibility 2: a minimal HarfBuzz Wasm shaper. No libc, no allocator of its own.
 * 1. keeps the input text, 2. runs the normal OpenType shaper, 3. picks readings by okurigana,
 * which GSUB could not see in Chromium. With -DMODEL it also loads the `Mdl ` table (a stand-in for a model). */
typedef unsigned int u32;
typedef struct { u32 length; u32 data; } blob_t;
typedef struct { u32 codepoint, mask, cluster, var1, var2; } info_t;
typedef struct { int x_advance, y_advance, x_offset, y_offset; u32 var; } pos_t;
typedef struct { u32 length; info_t *info; pos_t *pos; } contents_t;
#define IMPORT(n) __attribute__((import_module("env"), import_name(#n)))
IMPORT(buffer_copy_contents) int buffer_copy_contents(u32 buffer, contents_t *c);
IMPORT(buffer_set_contents) int buffer_set_contents(u32 buffer, contents_t *c);
IMPORT(buffer_contents_free) void buffer_contents_free(contents_t *c);
IMPORT(shape_with) int shape_with(u32 font, u32 buffer, u32 features, u32 n, const char *shaper);
IMPORT(font_get_glyph) u32 font_get_glyph(u32 font, u32 unicode, u32 vs);
IMPORT(font_get_glyph_h_advance) int font_get_glyph_h_advance(u32 font, u32 glyph);
IMPORT(font_get_face) u32 font_get_face(u32 font);
IMPORT(face_copy_table) int face_copy_table(u32 face, u32 tag, blob_t *blob);
#include "rules.h"
#define MAXLEN 4096
static u32 text[MAXLEN], cluster[MAXLEN];
static blob_t model;
static u32 model_sum;
#ifdef SPIN
volatile u32 sink;
#endif

__attribute__((export_name("shape")))
int shape(u32 plan, u32 font, u32 buffer, u32 features, u32 num_features) {
#ifdef MODEL
  if (!model.data) { /* first call in this instance: load the model once, keep it */
    if (!face_copy_table(font_get_face(font), ('M' << 24) | ('d' << 16) | ('l' << 8) | ' ', &model) || !model.length) return 0;
    const unsigned char *p = (const unsigned char *)model.data;
    for (u32 i = 0; i < model.length; i++) model_sum += p[i]; /* touch every byte */
  }
#endif
#ifdef SPIN
  for (u32 i = 0; i < (u32)SPIN; i++) sink += i;
#endif
  contents_t c = {0, 0, 0};
  if (!buffer_copy_contents(buffer, &c)) return 0;
  u32 n = c.length < MAXLEN ? c.length : MAXLEN;
  for (u32 i = 0; i < n; i++) { text[i] = c.info[i].codepoint; cluster[i] = c.info[i].cluster; }
  buffer_contents_free(&c);
  if (!shape_with(font, buffer, features, num_features, "ot")) return 0;
  c = (contents_t){0, 0, 0};
  if (!buffer_copy_contents(buffer, &c)) return 0;
  for (u32 g = 0; g < c.length; g++) {
    u32 i = 0;
    while (i < n && cluster[i] != c.info[g].cluster) i++;
    if (i >= n) continue;
    for (u32 r = 0; r < sizeof RULES / sizeof *RULES; r++) {
      if (RULES[r].kanji != text[i]) continue;
      u32 k = 0;
      while (k < 3 && RULES[r].ctx[k] && i + 1 + k < n && text[i + 1 + k] == RULES[r].ctx[k]) k++;
      if (k < 3 && RULES[r].ctx[k]) continue;
      u32 glyph = font_get_glyph(font, text[i], 0xE01E1 + RULES[r].reading);
      if (glyph) { c.info[g].codepoint = glyph; c.pos[g].x_advance = font_get_glyph_h_advance(font, glyph); }
      break;
    }
  }
  int ok = buffer_set_contents(buffer, &c);
  buffer_contents_free(&c);
  return ok;
}
