// Exercise memory pressure, quality and view remapping without Metal.
#include "../nvn/nvn_texture_policy.h"
#include <assert.h>
#include <stdio.h>
static unsigned checks;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "failed %s at line %d\n", #c, __LINE__); return 1; } ++checks; } while (0)
int main(void) {
    unsigned two = NVN_TEXTURE_TARGET_2D;
    CHECK(pkg_mip_start(two, 512, 512, 2) == 1);
    CHECK(pkg_mip_start(two, 511, 1024, 2) == 0);
    CHECK(pkg_mip_start(two, 4096, 128, 9) == 0);
    CHECK(pkg_mip_start(two, 1024, 1024, 1) == 0);
    CHECK(pkg_mip_start(NVN_TEXTURE_TARGET_CUBEMAP, 1024, 1024, 9) == 1);
    CHECK(pkg_mip_start(NVN_TEXTURE_TARGET_CUBEMAP_ARRAY, 1024, 1024, 9) == 1);
    CHECK(pkg_mip_start(NVN_TEXTURE_TARGET_2D_ARRAY, 1024, 1024, 9) == 1);
    CHECK(!pkg_mip_start(NVN_TEXTURE_TARGET_3D, 1024, 1024, 9));
    CHECK(pkg_backing_eligible(0, NVN_TEXTURE_FLAGS_IMAGE, 1));
    CHECK(!pkg_backing_eligible(NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS, 0, 1));
    CHECK(!pkg_backing_eligible(NVN_MEMORY_POOL_FLAGS_VIRTUAL, 0, 1));
    CHECK(!pkg_backing_eligible(0, NVN_TEXTURE_FLAGS_DISPLAY, 1));
    CHECK(!pkg_backing_eligible(0, NVN_TEXTURE_FLAGS_VIDEO_DECODE, 1));
    CHECK(!pkg_backing_eligible(0, NVN_TEXTURE_FLAGS_LINEAR, 1));
    CHECK(!pkg_backing_eligible(0, NVN_TEXTURE_FLAGS_SPARSE, 1));
    CHECK(!pkg_backing_eligible(0, 0, 4));
    unsigned first, length;
    CHECK(pkg_view_levels(9, 1, 0, 0, &first, &length) && first == 0 && length == 9);
    CHECK(pkg_view_levels(9, 1, 0, 1, &first, &length) && first == 0 && length == 1);
    CHECK(pkg_view_levels(9, 1, 2, 5, &first, &length) && first == 1 && length == 5);
    CHECK(pkg_view_levels(9, 1, 9, 9, &first, &length) && first == 8 && length == 1);
    CHECK(!pkg_view_levels(9, 1, 10, 1, &first, &length));
    CHECK(!pkg_view_levels(0, 1, 0, 1, &first, &length));
    for (unsigned shift = 0; shift < 4; shift++) for (unsigned n = 1; n <= 16; n++)
        for (unsigned start = 0; start < n + shift; start++) for (unsigned count = 0; count <= 16; count++) {
            CHECK(pkg_view_levels(n, shift, start, count, &first, &length));
            CHECK(first < n && length && length <= n - first);
        }
    CHECK(up_cache_window(1)==16 && up_cache_window(0)==32);
    CHECK(!pkg_trim_policy(UINT64_MAX, 0, 0, 0, 16).target);
    CHECK(!pkg_trim_policy(UINT64_MAX, 0, 0, 0, 16).purge);
    CHECK(pkg_trim_policy(UINT64_MAX, 1, 0, 0, 4).target == (256ull << 20));
    CHECK(pkg_trim_policy(UINT64_MAX, 0, 1, 0, 4).target == (512ull << 20));
    CHECK(pkg_trim_policy(128ull << 20, 1, 1, 0, 4).target == (640ull << 20));
    CHECK(pkg_trim_policy(128ull << 20, 0, 0, 0, 4).idle == 8);
    CHECK(pkg_trim_policy(512ull << 20, 0, 0, 1, 16).purge);
    CHECK(!pkg_trim_policy(512ull << 20, 0, 0, 1, 15).purge);
    CHECK(!pkg_trim_allowed(89, 90, 0, 0, 0, 0));
    CHECK(pkg_trim_allowed(90, 90, 0, 0, 0, 0));
    CHECK(!pkg_trim_allowed(90, 90, 1, 0, 0, 0));
    CHECK(!pkg_trim_allowed(90, 90, 0, 1, 0, 0));
    CHECK(!pkg_trim_allowed(90, 90, 0, 0, 1, 0));
    CHECK(!pkg_trim_allowed(90, 90, 0, 0, 0, 1));
    printf("texture policy: %u checks passed\n", checks);
    return 0;
}
