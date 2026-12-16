/* Shape a UTF-8 string with the given shaper list and print glyph names. usage: drive font text shapers repeat */
#include <hb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
int main(int argc, char **argv) {
  hb_blob_t *blob = hb_blob_create_from_file(argv[1]);
  hb_face_t *face = hb_face_create(blob, 0);
  hb_font_t *font = hb_font_create(face);
  const char *shapers[] = {argv[3], NULL};
  int repeat = argc > 4 ? atoi(argv[4]) : 1, ok = 0;
  struct timespec a, b;
  hb_buffer_t *buf = hb_buffer_create();
  double first = 0;
  clock_gettime(CLOCK_MONOTONIC, &a);
  for (int r = 0; r < repeat; r++) {
    hb_buffer_reset(buf);
    hb_buffer_add_utf8(buf, argv[2], -1, 0, -1);
    hb_buffer_guess_segment_properties(buf);
    ok = hb_shape_full(font, buf, NULL, 0, shapers);
    if (r == 0) { clock_gettime(CLOCK_MONOTONIC, &b); first = (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6; }
  }
  clock_gettime(CLOCK_MONOTONIC, &b);
  double total = (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6;
  unsigned n;
  hb_glyph_info_t *info = hb_buffer_get_glyph_infos(buf, &n);
  for (unsigned i = 0; ok && i < n; i++) { char name[64]; hb_font_glyph_to_string(font, info[i].codepoint, name, sizeof name); printf("%s ", name); }
  printf("\n");
  fprintf(stderr, "shaper=%s ok=%d chars=%u first=%.2fms rest=%.3fms/call\n", argv[3], ok, hb_buffer_get_length(buf), first, repeat > 1 ? (total - first) / (repeat - 1) : 0);
  return !ok;
}
