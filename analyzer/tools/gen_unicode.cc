// Writes the Unicode properties the analyzer needs, from ICU:
//   runs.tsv: start  general_category  script  flags   (one line per run of equal values)
//   norm.tsv: code_point  replacement (UTF-8, may be empty)   (input normalization, per code point)
// flags: 1 = white space (u_isUWhiteSpace), 2 = Katakana block, 4 = has Latin script (uscript_hasScript)
#include <unicode/uchar.h>
#include <unicode/uscript.h>
#include <unicode/normalizer2.h>
#include <unicode/unistr.h>
#include <cstdio>
#include <string>
static bool IsNormalizableLetterlikeSymbol(UChar32 c) {
  return c == 0x212F || ((U_GET_GC_MASK(c) & U_GC_L_MASK) != 0 && c != 0x2133);
}
static bool IsCjkCompatSup(UChar32 c) {
  return c == 0x3378 || c == 0x3379 || c == 0x339F || c == 0x33A0 || c == 0x33A1 || c == 0x33A2 || c == 0x33A3 ||
         c == 0x33A4 || c == 0x33A5 || c == 0x33A6 || c == 0x33A8 || c == 0x33AF;
}
static bool CompatNormalizable(UChar32 c) {
  UBlockCode b = ublock_getCode(c);
  return c == 0x309F || (b == UBLOCK_LETTERLIKE_SYMBOLS && IsNormalizableLetterlikeSymbol(c)) ||
         b == UBLOCK_MATHEMATICAL_ALPHANUMERIC_SYMBOLS || b == UBLOCK_HALFWIDTH_AND_FULLWIDTH_FORMS ||
         (b == UBLOCK_CJK_COMPATIBILITY && !IsCjkCompatSup(c)) || b == UBLOCK_ENCLOSED_ALPHANUMERICS ||
         b == UBLOCK_ENCLOSED_ALPHANUMERIC_SUPPLEMENT || b == UBLOCK_ENCLOSED_CJK_LETTERS_AND_MONTHS ||
         b == UBLOCK_ENCLOSED_IDEOGRAPHIC_SUPPLEMENT || b == UBLOCK_ALPHABETIC_PRESENTATION_FORMS;
}
int main() {
  UErrorCode e = U_ZERO_ERROR;
  const icu::Normalizer2* nfkc = icu::Normalizer2::getNFKCInstance(e);
  const icu::Normalizer2* nfc = icu::Normalizer2::getNFCInstance(e);
  FILE* r = fopen("runs.tsv", "w"); FILE* n = fopen("norm.tsv", "w"); FILE* comp = fopen("compose.tsv", "w");
  int pg = -1, ps = -1, pf = -1;
  for (UChar32 c = 0; c <= 0x10FFFF; ++c) {
    UErrorCode err = U_ZERO_ERROR;
    int g = u_charType(c), s = uscript_getScript(c, &err);
    int f = (u_isUWhiteSpace(c) ? 1 : 0) | (ublock_getCode(c) == UBLOCK_KATAKANA ? 2 : 0) |
            (uscript_hasScript(c, USCRIPT_LATIN) ? 4 : 0);
    if (g != pg || s != ps || f != pf) { fprintf(r, "%d\t%d\t%d\t%d\n", c, g, s, f); pg = g; ps = s; pf = f; }
    icu::UnicodeString u(c), out;
    err = U_ZERO_ERROR;
    (CompatNormalizable(c) ? nfkc : nfc)->normalize(u, out, err);
    if (U_SUCCESS(err) && out != u) { std::string o; out.toUTF8String(o); fprintf(n, "%d\t%s\n", c, o.c_str()); }
    // compositions of a base with a following combining mark (for NFC across code points)
    if (c >= 0x3041 && c <= 0x30FF) for (UChar32 m : {0x3099, 0x309A}) {
      UChar32 x = nfc->composePair(c, m);
      if (x >= 0) fprintf(comp, "%d\t%d\t%d\n", c, m, x);
    }
  }
  fclose(r); fclose(n); fclose(comp);
}
