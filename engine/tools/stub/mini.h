#pragma once
#include <cstdint>
#include "absl/numeric/bits.h"
struct Bits {
  static int Log2Floor(uint32_t n) { return n == 0 ? -1 : 31 - __builtin_clz(n); }
  static int Log2Floor64(uint64_t n) { return n == 0 ? -1 : 63 - __builtin_clzll(n); }
  static int Log2FloorNonZero64(uint64_t n) { return 63 - __builtin_clzll(n); }
};
struct LittleEndian { static uint64_t ToHost64(uint64_t x) { return x; } };
#include <cstring>
inline uint64_t UNALIGNED_LOAD64(const void* p) { uint64_t v; std::memcpy(&v, p, 8); return v; }
inline uint32_t UNALIGNED_LOAD32(const void* p) { uint32_t v; std::memcpy(&v, p, 4); return v; }
