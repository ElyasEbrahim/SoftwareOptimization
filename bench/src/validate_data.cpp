// Validates the assumptions the benchmark depends on:
//   1. Shapes are consistent: base and test vectors share a dimension, and the ground truth
//      covers every test query.
//   2. With integer=1, every component is an integer in [0, 255], which the exactness proofs
//      and lossless uint8 storage require. Otherwise the share of integer values is reported.
//   3. The file's top-10 ground truth matches an independent brute-force search.
//
// Usage: validate_data <data_dir> [integer=1]
#include <arm_neon.h>
#include <pthread.h>
#include <pthread/qos.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <limits>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "common.h"

static constexpr size_t kTop = 10;
static constexpr size_t kBatch = 64;
static constexpr float kTolerance = 1e-3f;

static inline float l2_squared(const float *a, const float *b, size_t n) {
    float32x4_t s0 = vdupq_n_f32(0), s1 = s0, s2 = s0, s3 = s0;
    size_t i = 0;
    for (; i + 16 <= n; i += 16) {
        const float32x4_t d0 = vsubq_f32(vld1q_f32(a + i), vld1q_f32(b + i));
        const float32x4_t d1 = vsubq_f32(vld1q_f32(a + i + 4), vld1q_f32(b + i + 4));
        const float32x4_t d2 = vsubq_f32(vld1q_f32(a + i + 8), vld1q_f32(b + i + 8));
        const float32x4_t d3 = vsubq_f32(vld1q_f32(a + i + 12), vld1q_f32(b + i + 12));
        s0 = vfmaq_f32(s0, d0, d0);
        s1 = vfmaq_f32(s1, d1, d1);
        s2 = vfmaq_f32(s2, d2, d2);
        s3 = vfmaq_f32(s3, d3, d3);
    }
    float sum = vaddvq_f32(vaddq_f32(vaddq_f32(s0, s1), vaddq_f32(s2, s3)));
    for (; i < n; i++) {
        const float t = a[i] - b[i];
        sum += t * t;
    }
    return sum;
}

struct ValueReport {
    size_t outside_integer_range = 0;
    float low = std::numeric_limits<float>::infinity();
    float high = -std::numeric_limits<float>::infinity();
};

static ValueReport check_values(const Matrix<float> &matrix) {
    ValueReport report;
    for (size_t i = 0; i < matrix.size(); i++) {
        const float value = matrix.data[i];
        report.low = std::min(report.low, value);
        report.high = std::max(report.high, value);
        if (!(value >= 0.f && value <= 255.f && value == std::floor(value))) {
            report.outside_integer_range++;
        }
    }
    return report;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        std::fprintf(stderr, "usage: %s <data_dir> [integer=1]\n", argv[0]);
        return 2;
    }
    const bool require_integer = argc > 2 && std::string(argv[2]) == "integer=1";
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0);
    const std::string dir = argv[1];
    const auto train = load_matrix<float>(dir + "/train.fbin");
    const auto test = load_matrix<float>(dir + "/test.fbin");
    const auto neighbors = load_matrix<int32_t>(dir + "/neighbors.ibin");
    const auto distances = load_matrix<float>(dir + "/distances.fbin");
    const size_t dim = train.cols;

    printf("shapes: train %u x %u, test %u x %u, neighbors %u x %u, distances %u x %u\n",
           train.rows, train.cols, test.rows, test.cols, neighbors.rows, neighbors.cols,
           distances.rows, distances.cols);
    const bool shapes_ok = train.rows > 0 && test.cols == dim && neighbors.rows == test.rows &&
                           distances.rows == test.rows && neighbors.cols >= kTop &&
                           distances.cols == neighbors.cols;

    const ValueReport train_values = check_values(train);
    const ValueReport test_values = check_values(test);
    printf("train values: range [%g, %g], outside integer 0-255: %zu of %zu\n", train_values.low,
           train_values.high, train_values.outside_integer_range, train.size());
    printf("test values:  range [%g, %g], outside integer 0-255: %zu of %zu\n", test_values.low,
           test_values.high, test_values.outside_integer_range, test.size());
    const bool integer_data =
        train_values.outside_integer_range == 0 && test_values.outside_integer_range == 0;
    printf("integer data: %s (%s)\n", integer_data ? "yes" : "no",
           require_integer ? "required" : "not required");
    const bool values_ok = integer_data || !require_integer;

    const auto start = std::chrono::steady_clock::now();
    std::atomic<size_t> next{0}, wrong_distance{0}, wrong_neighbor{0}, checked{0};
    std::vector<std::thread> pool;
    for (unsigned t = 0; t < 12; t++) {
        pool.emplace_back([&] {
            pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0);
            std::vector<std::vector<std::pair<float, uint32_t>>> heaps(kBatch);
            for (;;) {
                const size_t first = next.fetch_add(kBatch);
                if (first >= test.rows) break;
                const size_t count = std::min<size_t>(kBatch, test.rows - first);
                for (auto &heap : heaps) heap.clear();
                for (uint32_t base = 0; base < train.rows; base++) {
                    const float *vector = train.row(base);
                    for (size_t c = 0; c < count; c++) {
                        const float d = l2_squared(test.row(first + c), vector, dim);
                        auto &heap = heaps[c];
                        if (heap.size() < kTop) {
                            heap.emplace_back(d, base);
                            std::push_heap(heap.begin(), heap.end());
                        } else if (d < heap.front().first) {
                            std::pop_heap(heap.begin(), heap.end());
                            heap.back() = {d, base};
                            std::push_heap(heap.begin(), heap.end());
                        }
                    }
                }
                for (size_t c = 0; c < count; c++) {
                    const size_t q = first + c;
                    std::sort(heaps[c].begin(), heaps[c].end());
                    for (size_t k = 0; k < kTop; k++) {
                        const float expected = distances.row(q)[k];
                        if (std::fabs(std::sqrt(heaps[c][k].first) - expected) > kTolerance) {
                            wrong_distance++;
                        }
                        const float listed = std::sqrt(
                            l2_squared(test.row(q), train.row(neighbors.row(q)[k]), dim));
                        if (std::fabs(listed - expected) > kTolerance) wrong_neighbor++;
                        checked++;
                    }
                }
            }
        });
    }
    for (auto &worker : pool) worker.join();
    const double seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();

    printf("ground truth: %zu top-10 entries checked by brute force in %.1f s\n", checked.load(),
           seconds);
    printf("ground truth: wrong distances %zu, listed neighbors with wrong distance %zu\n",
           wrong_distance.load(), wrong_neighbor.load());
    const bool truth_ok = checked.load() == test.rows * kTop && wrong_distance.load() == 0 &&
                          wrong_neighbor.load() == 0;
    const bool ok = shapes_ok && values_ok && truth_ok;
    printf("result: %s\n", ok ? "PASS" : "FAIL");
    return ok ? 0 : 1;
}
