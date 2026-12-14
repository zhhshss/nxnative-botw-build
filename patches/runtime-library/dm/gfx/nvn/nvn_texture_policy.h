// Memory policy for the Apple texture cache. Keep these decisions GPU-independent.
#pragma once
#include "include/nvn.h"
#include <stdint.h>
#include <stddef.h>

enum { PKG_PURGE_IDLE = 90, PKG_EVICT_IDLE_CRITICAL = 8, PKG_TRIM_LIMIT = 64 };
#define PKG_EVICT_LOW (512ull << 20)
#define PKG_EVICT_GOAL (768ull << 20)
#define PKG_EVICT_CRITICAL (256ull << 20)

static inline unsigned pkg_mip_start(unsigned target, unsigned width, unsigned height, unsigned levels) {
    if (width < 512 || height < 512 || levels < 2) return 0;
    switch (target) {
        case NVN_TEXTURE_TARGET_2D: case NVN_TEXTURE_TARGET_2D_ARRAY:
        case NVN_TEXTURE_TARGET_RECTANGLE:
        case NVN_TEXTURE_TARGET_CUBEMAP: case NVN_TEXTURE_TARGET_CUBEMAP_ARRAY: return 1;
        default: return 0;
    }
}

static inline int pkg_backing_eligible(unsigned pool_flags, unsigned flags, unsigned samples) {
    return samples <= 1 && !(pool_flags & (NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS | NVN_MEMORY_POOL_FLAGS_VIRTUAL))
        && !(flags & (NVN_TEXTURE_FLAGS_DISPLAY | NVN_TEXTURE_FLAGS_VIDEO_DECODE | NVN_TEXTURE_FLAGS_SPARSE |
                       NVN_TEXTURE_FLAGS_LINEAR | NVN_TEXTURE_FLAGS_LINEAR_RENDER_TARGET));
}

// Descriptor levels are guest-relative, even if a finer mip is missing.
// Clamp an entirely omitted view to the finest level that still exists.
static inline int pkg_view_levels(unsigned available, unsigned shift, unsigned start, unsigned count,
                                  unsigned *first, unsigned *length) {
    unsigned total = available + shift;
    if (!available || start >= total) return 0;
    if (!count || count > total - start) count = total - start;
    unsigned end = start + count;
    if (start < shift) start = shift;
    *first = start - shift;
    *length = end > start ? end - start : 1;
    return 1;
}

typedef struct { uint64_t target, idle; int purge; } pkg_trim_plan;
static inline pkg_trim_plan pkg_trim_policy(uint64_t available, int warning, int critical, int low_memory, uint64_t serial) {
    uint64_t target = available < PKG_EVICT_LOW ? PKG_EVICT_GOAL - available : 0;
    uint64_t pressure = critical ? PKG_EVICT_GOAL - PKG_EVICT_CRITICAL : warning ? PKG_EVICT_GOAL - PKG_EVICT_LOW : 0;
    return (pkg_trim_plan){ target > pressure ? target : pressure,
                            critical || available < PKG_EVICT_CRITICAL ? PKG_EVICT_IDLE_CRITICAL : PKG_PURGE_IDLE,
                            low_memory && (serial & 15) == 0 };
}

static inline int pkg_trim_allowed(uint64_t age, uint64_t idle, int writable, int gpu_written, int has_parent, int in_table) {
    return age >= idle && !writable && !gpu_written && !has_parent && !in_table;
}

static inline unsigned up_cache_window(int low_memory) { return low_memory ? 16u : 32u; }
