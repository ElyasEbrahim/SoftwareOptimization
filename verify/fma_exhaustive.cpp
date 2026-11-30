// Checks the NEON fused multiply-add instruction (FMLA) on this CPU for every input the float
// distance kernels can feed it on 128-d vectors with integer components in 0..255: a difference
// d in [-255, 255] and a partial sum s >= 0 with s + d*d <= 128 * 255 * 255. Lemma K4 in
// kernels.py proves the same property in Z3's model of IEEE-754; this runs the real instruction.
#include <arm_neon.h>

#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>

static constexpr int32_t kMaxSum = 128 * 255 * 255;

static void check_one(int d, std::atomic<uint64_t> &cases, std::atomic<uint64_t> &bad) {
    uint64_t local_cases = 0, local_bad = 0;
    const int32_t square = d * d, limit = kMaxSum - square;
    const float32x4_t vd = vdupq_n_f32(static_cast<float>(d));
    const int32x4_t vsquare = vdupq_n_s32(square), step = vdupq_n_s32(4);
    const int32_t first_lanes[4] = {0, 1, 2, 3};
    int32x4_t vs = vld1q_s32(first_lanes);
    int32_t s = 0;
    for (; s + 3 <= limit; s += 4) {
        const int32x4_t exact = vaddq_s32(vs, vsquare);
        const float32x4_t r = vfmaq_f32(vcvtq_f32_s32(vs), vd, vd);
        const uint32x4_t same_bits = vceqq_u32(vreinterpretq_u32_f32(r),
                                               vreinterpretq_u32_f32(vcvtq_f32_s32(exact)));
        const uint32x4_t same_value = vceqq_s32(vcvtq_s32_f32(r), exact);
        local_bad += vaddvq_u32(vshrq_n_u32(vmvnq_u32(vandq_u32(same_bits, same_value)), 31));
        vs = vaddq_s32(vs, step);
        local_cases += 4;
    }
    for (; s <= limit; s++) {
        const float r = vgetq_lane_f32(vfmaq_f32(vdupq_n_f32(static_cast<float>(s)), vd, vd), 0);
        const float e = static_cast<float>(s + square);
        local_bad += !(std::bit_cast<uint32_t>(r) == std::bit_cast<uint32_t>(e) &&
                       static_cast<int32_t>(r) == s + square);
        local_cases++;
    }
    cases += local_cases;
    bad += local_bad;
}

int main() {
    uint64_t expected = 0;
    for (int d = -255; d <= 255; d++) expected += static_cast<uint64_t>(kMaxSum - d * d) + 1;

    std::atomic<int> next{-255};
    std::atomic<uint64_t> cases{0}, bad{0};
    std::vector<std::thread> workers;
    const unsigned count = std::max(1u, std::thread::hardware_concurrency());
    for (unsigned t = 0; t < count; t++) {
        workers.emplace_back([&] {
            for (int d; (d = next.fetch_add(1)) <= 255;) check_one(d, cases, bad);
        });
    }
    for (std::thread &worker : workers) worker.join();

    const bool ok = cases.load() == expected && bad.load() == 0;
    std::printf("  %-70s %s\n", "Hardware: FMLA is exact on all 4,242,036,351 kernel inputs",
                ok ? "CHECKED" : "FAILED");
    std::printf("  inputs checked %llu of %llu, mismatches %llu\n",
                static_cast<unsigned long long>(cases.load()),
                static_cast<unsigned long long>(expected),
                static_cast<unsigned long long>(bad.load()));
    return ok ? 0 : 1;
}
