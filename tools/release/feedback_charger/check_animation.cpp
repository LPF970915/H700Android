// QEMU-only asset reader. Never open a display, start healthd, or request power changes.
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <minui/minui.h>
#include "AnimationParser.h"

static bool frame_ok(GRSurface* image) {
    if (!image || image->width != 120 || image->height != 186 ||
        image->pixel_bytes != 4 || image->row_bytes != 480) return false;
    const auto* p = image->data();
    for (size_t n = 4; n < image->height * image->row_bytes; n += 4) {
        if (memcmp(p, p + n, 3)) return true;
    }
    return false;
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    const std::string res(argv[1]);
    std::ifstream in(res + "/values/charger/animation.txt");
    if (!in) return 3;
    std::string desc((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    android::animation anim{};
    if (!android::parse_animation_desc(desc, &anim) || anim.num_frames != 6 ||
        anim.num_cycles != 3 || anim.first_frame_repeats != 2) return 4;
    anim.set_resource_root(res + "/images/");
    if (anim.animation_file != res + "/images/charger/battery_scale.png" ||
        anim.fail_file != res + "/images/charger/battery_fail.png") return 5;
    GRSurface* fail = nullptr;
    if (res_create_display_surface(anim.fail_file.c_str(), &fail) || !frame_ok(fail)) return 6;
    GRSurface** frames = nullptr;
    int count = 0, fps = 0;
    if (res_create_multi_display_surface(anim.animation_file.c_str(), &count, &fps, &frames) ||
        count != 6 || fps <= 0 || !frames) return 7;
    for (int i = 0; i < count; ++i) {
        if (!frame_ok(frames[i]) || anim.frames[i].disp_time != 750) return 8;
        for (int j = 0; j < i; ++j) {
            if (memcmp(frames[i]->data(), frames[j]->data(), 480 * 186) == 0) return 9;
        }
    }
    // Match the first valid frame in healthd_mode_charger and check the rest
    // of each cycle. A full battery must never wrap to the empty icon.
    for (int level = 0; level <= 100; ++level) {
        const int expected = level >= 96 ? 5 : level / 20;
        int first = -1, last = -1;
        for (int i = 0; i < count; ++i) {
            const auto& frame = anim.frames[i];
            if (level < frame.min_level || level > frame.max_level) continue;
            if (first < 0) first = i;
            last = i;
        }
        if (first != expected || last != 5) return 10;
    }
    puts("CHARGER_OK levels=101 distinct=6 unknown=1");
    return 0;
}
