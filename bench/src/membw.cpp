// Measures how fast this machine can read from memory with 1 to 16 threads, as the capacity side
// of the scaling analysis. Four patterns: sequential streams, and random 512-, 128-, and 3840-byte
// blocks fetched with a software prefetch window, like the search's vector reads for SIFT float,
// SIFT uint8, and GIST float vectors. Prints one JSON
// line per pattern and thread count, each the median of three repetitions.
//
// Usage: membw [buffer_mb=2048]
#include <arm_neon.h>
#include <pthread.h>
#include <pthread/qos.h>
#include <time.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

static constexpr size_t kLine = 128;
static constexpr int kRepetitions = 3;
static const int kThreadCounts[] = {1, 2, 4, 6, 8, 10, 12, 14, 16};

struct Pattern {
    const char *name;
    size_t block;    // 0 for sequential
    size_t window;   // prefetch distance, in blocks
    size_t accesses; // per thread, for random patterns
};

static const Pattern kPatterns[] = {
    {"sequential", 0, 0, 0},
    {"random512", 512, 16, 2000000},
    {"random128", 128, 48, 4000000},
    {"random3840", 3840, 4, 400000},
};

static volatile uint32_t g_sink;

static inline uint64_t now_ns() { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }

// Reads every byte of a block with cheap arithmetic, so loads dominate.
static inline uint32x4_t touch(const uint8_t *data, size_t bytes, uint32x4_t acc) {
    for (size_t i = 0; i < bytes; i += 64) {
        const uint8x16x4_t v = vld1q_u8_x4(data + i);
        const uint8x16_t x = veorq_u8(veorq_u8(v.val[0], v.val[1]), veorq_u8(v.val[2], v.val[3]));
        acc = vaddq_u32(acc, vpaddlq_u16(vpaddlq_u8(x)));
    }
    return acc;
}

static inline void prefetch_block(const uint8_t *data, size_t bytes) {
    for (size_t i = 0; i < bytes; i += kLine) __builtin_prefetch(data + i, 0, 3);
}

static double measure(const Pattern &pattern, int threads, const uint8_t *buffer, size_t bytes,
                      const std::vector<std::vector<uint32_t>> &sequences) {
    std::atomic<int> ready{0};
    std::atomic<bool> go{false};
    std::vector<std::thread> pool;
    const size_t slice = bytes / threads / kLine * kLine;
    const int passes = 4;
    for (int t = 0; t < threads; t++) {
        pool.emplace_back([&, t] {
            pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
            uint32x4_t acc = vdupq_n_u32(0);
            ready++;
            while (!go.load(std::memory_order_acquire)) {
            }
            if (pattern.block == 0) {
                const uint8_t *start = buffer + t * slice;
                for (int pass = 0; pass < passes; pass++) acc = touch(start, slice, acc);
            } else {
                const std::vector<uint32_t> &order = sequences[t];
                const size_t count = pattern.accesses;
                for (size_t k = 0; k < count; k++) {
                    if (k + pattern.window < count) {
                        prefetch_block(buffer + order[k + pattern.window] * pattern.block,
                                       pattern.block);
                    }
                    acc = touch(buffer + order[k] * pattern.block, pattern.block, acc);
                }
            }
            g_sink = vaddvq_u32(acc);
        });
    }
    while (ready.load() < threads) {
    }
    const uint64_t start = now_ns();
    go.store(true, std::memory_order_release);
    for (std::thread &thread : pool) thread.join();
    const double seconds = (now_ns() - start) / 1e9;
    const double moved = pattern.block == 0
                             ? static_cast<double>(slice) * threads * passes
                             : static_cast<double>(pattern.accesses) * pattern.block * threads;
    return moved / seconds / 1e9;
}

int main(int argc, char **argv) {
    const size_t megabytes = argc > 1 ? std::stoul(argv[1]) : 2048;
    const size_t bytes = megabytes << 20;
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    void *memory = nullptr;
    if (posix_memalign(&memory, kLine, bytes) != 0) {
        std::fprintf(stderr, "failed to allocate %zu MB\n", megabytes);
        return 2;
    }
    uint8_t *buffer = static_cast<uint8_t *>(memory);
    for (size_t i = 0; i < bytes; i++) buffer[i] = static_cast<uint8_t>(i * 2654435761u >> 24);

    for (const Pattern &pattern : kPatterns) {
        std::vector<std::vector<uint32_t>> sequences(16);
        if (pattern.block != 0) {
            const uint32_t blocks = static_cast<uint32_t>(bytes / pattern.block);
            for (int t = 0; t < 16; t++) {
                uint64_t x = 0x9E3779B97F4A7C15ULL * (t + 1);
                sequences[t].resize(pattern.accesses);
                for (uint32_t &index : sequences[t]) {
                    x ^= x << 13;
                    x ^= x >> 7;
                    x ^= x << 17;
                    index = static_cast<uint32_t>((x >> 11) % blocks);
                }
            }
        }
        for (const int threads : kThreadCounts) {
            std::vector<double> samples;
            for (int r = 0; r < kRepetitions; r++) {
                samples.push_back(measure(pattern, threads, buffer, bytes, sequences));
            }
            std::sort(samples.begin(), samples.end());
            std::printf("{\"pattern\":\"%s\",\"threads\":%d,\"gbps\":%.2f,\"min\":%.2f,\"max\":%.2f}\n",
                        pattern.name, threads, samples[kRepetitions / 2], samples.front(),
                        samples.back());
            std::fflush(stdout);
        }
    }
    std::free(memory);
    return 0;
}
