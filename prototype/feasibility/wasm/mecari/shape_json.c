/* Shapes each line of a file with a font's Wasm shaper (HarfBuzz built with -Dwasm=enabled) and prints, per line,
 * the glyphs as JSON: {"t": line, "ms": time, "g": [[gid, x_advance, x_offset, y_offset], ...]}.
 * The font's model loads over the first calls: lines are shaped `warm` times first, on the first line, unprinted.
 * usage: shape_json font.ttf lines.txt [warm] */
#include <hb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
int main(int argc, char **argv) {
  hb_blob_t *blob = hb_blob_create_from_file(argv[1]);
  hb_face_t *face = hb_face_create(blob, 0);
  hb_font_t *font = hb_font_create(face);
  const char *shapers[] = {"wasm", NULL};
  FILE *f = fopen(argv[2], "r"); if (!f) { perror(argv[2]); return 1; }
  int warm = argc > 3 ? atoi(argv[3]) : 4;
  static char line[1 << 16];
  hb_buffer_t *buf = hb_buffer_create();
  int first = 1;
  while (fgets(line, sizeof line, f)) {
    line[strcspn(line, "\n")] = 0;
    if (!*line) continue;
    for (int w = 0; w < (first ? warm : 0); w++) {
      double t0 = now();
      hb_buffer_reset(buf); hb_buffer_add_utf8(buf, line, -1, 0, -1); hb_buffer_guess_segment_properties(buf);
      int ok = hb_shape_full(font, buf, NULL, 0, shapers);
      fprintf(stderr, "warm-up call %d: ok=%d %u glyphs %.0f ms\n", w, ok, hb_buffer_get_length(buf), now() - t0);
    }
    first = 0;
    double t0 = now();
    hb_buffer_reset(buf); hb_buffer_add_utf8(buf, line, -1, 0, -1); hb_buffer_guess_segment_properties(buf);
    int ok = hb_shape_full(font, buf, NULL, 0, shapers);
    double ms = now() - t0;
    unsigned n; hb_glyph_info_t *info = hb_buffer_get_glyph_infos(buf, &n);
    hb_glyph_position_t *pos = hb_buffer_get_glyph_positions(buf, &n);
    printf("{\"t\": \"%s\", \"ok\": %d, \"ms\": %.2f, \"g\": [", line, ok, ms);
    for (unsigned i = 0; i < n; i++)
      printf("%s[%u, %d, %d, %d]", i ? ", " : "", info[i].codepoint, pos[i].x_advance, pos[i].x_offset, pos[i].y_offset);
    printf("]}\n");
  }
  return 0;
}
