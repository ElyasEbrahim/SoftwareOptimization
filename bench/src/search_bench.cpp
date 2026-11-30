// Runs the query workload against a saved HNSW index and reports throughput, latency,
// recall, and a byte-exact copy of the results.
//
// Usage: search_bench index=<file> data=<dir> [ef=40[,60,...]] [rounds=5] [warmup=1]
//          [layout=packed|aligned|split] [order=none|bfs|rcm] [window=8]
//          [queries=test|train] [threads=1] [qos=interactive|initiated|default|utility|background]
//          [result=<file>] [variant=<label>]
#include <arm_neon.h>
#include <pthread.h>
#include <pthread/qos.h>
#include <time.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <thread>
#include <vector>

#include "common.h"
#include "hnswlib/hnswlib.h"

using Index = hnswlib::HierarchicalNSW<float>;

static constexpr size_t kTop = 10;
static constexpr size_t kLine = 128;

#ifdef PILOT_COUNT_DISTANCES
static uint64_t g_distance_calls = 0;

static float counting_l2(const void *a, const void *b, const void *param) {
    g_distance_calls++;
    const float *x = static_cast<const float *>(a);
    const float *y = static_cast<const float *>(b);
    const size_t n = *static_cast<const size_t *>(param);
    float sum = 0;
    for (size_t i = 0; i < n; i++) {
        const float t = x[i] - y[i];
        sum += t * t;
    }
    return sum;
}
#endif

#ifdef PILOT_NEON_KERNEL
static float neon_l2(const void *a_, const void *b_, const void *param) {
    const float *a = static_cast<const float *>(a_);
    const float *b = static_cast<const float *>(b_);
    const size_t n = *static_cast<const size_t *>(param);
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
#endif

#if defined(PILOT_COUNT_DISTANCES) || defined(PILOT_NEON_KERNEL)
class PilotSpace : public hnswlib::SpaceInterface<float> {
    size_t dim_;

 public:
    explicit PilotSpace(size_t dim) : dim_(dim) {}
    size_t get_data_size() override { return dim_ * sizeof(float); }
    hnswlib::DISTFUNC<float> get_dist_func() override {
#ifdef PILOT_COUNT_DISTANCES
        return counting_l2;
#else
        return neon_l2;
#endif
    }
    void *get_dist_func_param() override { return &dim_; }
};
using Space = PilotSpace;
#else
using Space = hnswlib::L2Space;
#endif

// Squared L2 over uint8 vectors, returned as a float. Every sum is an exact integer below 2^24,
// so on integer-valued data such as SIFT it equals the float kernel's result bit for bit.
static float l2_u8(const void *a_, const void *b_, const void *param) {
    const uint8_t *a = static_cast<const uint8_t *>(a_);
    const uint8_t *b = static_cast<const uint8_t *>(b_);
    const size_t n = *static_cast<const size_t *>(param);
    uint32x4_t acc0 = vdupq_n_u32(0), acc1 = acc0;
    size_t i = 0;
#if defined(__ARM_FEATURE_DOTPROD)
    for (; i + 32 <= n; i += 32) {
        const uint8x16_t d0 = vabdq_u8(vld1q_u8(a + i), vld1q_u8(b + i));
        const uint8x16_t d1 = vabdq_u8(vld1q_u8(a + i + 16), vld1q_u8(b + i + 16));
        acc0 = vdotq_u32(acc0, d0, d0);
        acc1 = vdotq_u32(acc1, d1, d1);
    }
#endif
    uint32_t sum = vaddvq_u32(vaddq_u32(acc0, acc1));
    for (; i < n; i++) {
        const int d = static_cast<int>(a[i]) - static_cast<int>(b[i]);
        sum += static_cast<uint32_t>(d * d);
    }
    return static_cast<float>(sum);
}

static size_t g_u8_dim = 0;

static uint8_t to_u8(float value) {
    if (!(value >= 0.f && value <= 255.f && value == std::floor(value))) {
        std::fprintf(stderr, "error: %g is not an integer in 0-255, so uint8 storage would be lossy\n",
                     value);
        std::exit(2);
    }
    return static_cast<uint8_t>(value);
}

enum class Layout { Packed, Aligned, Split };

[[noreturn]] static void die(const std::string &message) {
    std::fprintf(stderr, "error: %s\n", message.c_str());
    std::exit(2);
}

static Layout parse_layout(const std::string &name) {
    if (name == "packed") return Layout::Packed;
    if (name == "aligned") return Layout::Aligned;
    if (name == "split") return Layout::Split;
    die("unknown layout " + name);
}

// Returns new_of_old for a breadth-first traversal of level 0. With by_degree and reverse set,
// this is reverse Cuthill-McKee.
static std::vector<uint32_t> traversal_order(const Index &index, bool by_degree, bool reverse) {
    const size_t n = index.cur_element_count;
    std::vector<uint32_t> order;
    order.reserve(n);
    std::vector<uint8_t> seen(n, 0);
    std::vector<uint32_t> neighbors;
    const auto degree = [&](uint32_t id) { return index.getListCount(index.get_linklist0(id)); };
    const auto visit_from = [&](uint32_t start) {
        size_t head = order.size();
        seen[start] = 1;
        order.push_back(start);
        while (head < order.size()) {
            const uint32_t current = order[head++];
            hnswlib::linklistsizeint *list = index.get_linklist0(current);
            const unsigned count = index.getListCount(list);
            neighbors.assign(list + 1, list + 1 + count);
            if (by_degree) {
                std::stable_sort(neighbors.begin(), neighbors.end(),
                                 [&](uint32_t a, uint32_t b) { return degree(a) < degree(b); });
            }
            for (const uint32_t id : neighbors) {
                if (!seen[id]) {
                    seen[id] = 1;
                    order.push_back(id);
                }
            }
        }
    };
    visit_from(index.enterpoint_node_);
    for (uint32_t id = 0; id < n; id++) {
        if (!seen[id]) visit_from(id);
    }
    if (reverse) std::reverse(order.begin(), order.end());
    std::vector<uint32_t> new_of_old(n);
    for (uint32_t position = 0; position < n; position++) new_of_old[order[position]] = position;
    return new_of_old;
}

// Rewrites the index for a new id order and memory layout. Each neighbor list keeps its original
// order with ids renamed, so the search visits the same vectors in the same sequence. With
// u8_vectors, the split layout stores each vector as uint8, which is lossless for SIFT.
static void rewrite_index(Index &index, const std::vector<uint32_t> &new_of_old, Layout layout,
                          bool u8_vectors) {
    const size_t n = index.cur_element_count;
    const size_t link_bytes = index.size_links_level0_;
    const size_t vector_bytes = index.data_size_;
    const size_t dim = vector_bytes / sizeof(float);
    const size_t stored_bytes = u8_vectors ? dim : vector_bytes;
    const size_t label_bytes = sizeof(hnswlib::labeltype);
    const size_t old_record = index.size_data_per_element_;
    const size_t old_links = index.offsetLevel0_;
    const size_t old_data = index.offsetData_;
    const size_t old_label = index.label_offset_;
    const bool permute = !new_of_old.empty();
    const auto rename = [&](uint32_t id) { return permute ? new_of_old[id] : id; };

    const size_t offset_links = 0;
    size_t record, offset_data, offset_label;
    if (layout == Layout::Aligned) {
        offset_label = link_bytes;
        offset_data = (link_bytes + label_bytes + kLine - 1) / kLine * kLine;
        record = offset_data + vector_bytes;
    } else if (layout == Layout::Split) {
        offset_label = link_bytes;
        offset_data = 0;
        record = link_bytes + label_bytes;
    } else {
        offset_data = link_bytes;
        offset_label = link_bytes + vector_bytes;
        record = offset_label + label_bytes;
    }

    char *level0 = static_cast<char *>(aligned_or_die(kLine, n * record));
    char *vectors = layout == Layout::Split
                        ? static_cast<char *>(aligned_or_die(kLine, n * stored_bytes))
                        : nullptr;
    for (size_t old_id = 0; old_id < n; old_id++) {
        const size_t new_id = rename(old_id);
        const char *source = index.data_level0_memory_ + old_id * old_record;
        char *target = level0 + new_id * record;
        std::memcpy(target + offset_links, source + old_links, link_bytes);
        std::memcpy(target + offset_label, source + old_label, label_bytes);
        uint32_t *links = reinterpret_cast<uint32_t *>(target + offset_links);
        const unsigned count = *reinterpret_cast<unsigned short *>(links);
        for (unsigned i = 1; i <= count; i++) links[i] = rename(links[i]);
        if (u8_vectors) {
            const float *values = reinterpret_cast<const float *>(source + old_data);
            uint8_t *packed = reinterpret_cast<uint8_t *>(vectors + new_id * stored_bytes);
            for (size_t d = 0; d < dim; d++) packed[d] = to_u8(values[d]);
        } else {
            char *vector = vectors ? vectors + new_id * vector_bytes : target + offset_data;
            std::memcpy(vector, source + old_data, vector_bytes);
        }
    }

    std::vector<int> levels(index.element_levels_.size(), 0);
    char **lists = static_cast<char **>(std::malloc(sizeof(char *) * index.max_elements_));
    if (lists == nullptr) die("failed to allocate upper-level lists");
    for (size_t old_id = 0; old_id < n; old_id++) {
        const size_t new_id = rename(old_id);
        const int level = index.element_levels_[old_id];
        levels[new_id] = level;
        lists[new_id] = index.linkLists_[old_id];
        for (int l = 0; l < level; l++) {
            uint32_t *links = reinterpret_cast<uint32_t *>(index.linkLists_[old_id] +
                                                           l * index.size_links_per_element_);
            const unsigned count = *reinterpret_cast<unsigned short *>(links);
            for (unsigned i = 1; i <= count; i++) links[i] = rename(links[i]);
        }
    }

    std::free(index.data_level0_memory_);
    std::free(index.linkLists_);
    index.data_level0_memory_ = level0;
    index.linkLists_ = lists;
    index.element_levels_ = std::move(levels);
    index.size_data_per_element_ = record;
    index.offsetLevel0_ = offset_links;
    index.offsetData_ = offset_data;
    index.label_offset_ = offset_label;
    index.enterpoint_node_ = rename(index.enterpoint_node_);
#ifdef PILOT_SPLIT_LAYOUT
    index.pilot_vectors_ = vectors;
#endif
    if (u8_vectors) {
        g_u8_dim = dim;
        index.data_size_ = dim;
        index.fstdistfunc_ = l2_u8;
        index.dist_func_param_ = &g_u8_dim;
    }
}

// Checks that a rewritten index implements the relabeling that verify/search.py proves safe:
// ids form a permutation, every node keeps its label, vector, and levels, every neighbor list
// keeps its length, flags, and order with each id renamed, and the entry point is renamed.
// Dies on the first difference and returns the number of neighbor entries checked.
static size_t validate_rewrite(const Index &original, const Index &rewritten,
                               const std::vector<uint32_t> &new_of_old, bool u8_vectors) {
    const bool permute = !new_of_old.empty();
    const auto rename = [&](uint32_t id) { return permute ? new_of_old[id] : id; };
    const size_t n = original.cur_element_count;
    const size_t dim = original.data_size_ / sizeof(float);
    if (rewritten.cur_element_count != n) die("validation: element count changed");
    if (rewritten.maxlevel_ != original.maxlevel_) die("validation: top level changed");
    if (rewritten.enterpoint_node_ != rename(original.enterpoint_node_)) {
        die("validation: entry point not renamed");
    }
    const auto same_list = [&](const unsigned *a, const unsigned *b) {
        if (a[0] != b[0]) die("validation: neighbor-list header changed");
        const unsigned count = *reinterpret_cast<const unsigned short *>(a);
        for (unsigned i = 1; i <= count; i++) {
            if (b[i] != rename(a[i])) die("validation: neighbor list not renamed in order");
        }
        return count;
    };
    std::vector<uint8_t> seen(n, 0);
    size_t entries = 0;
    for (uint32_t old_id = 0; old_id < n; old_id++) {
        const uint32_t new_id = rename(old_id);
        if (new_id >= n || seen[new_id]++) die("validation: ids are not a permutation");
        entries += same_list(original.get_linklist0(old_id), rewritten.get_linklist0(new_id));
        if (original.getExternalLabel(old_id) != rewritten.getExternalLabel(new_id)) {
            die("validation: label changed");
        }
        const char *before = original.data_level0_memory_ +
                             old_id * original.size_data_per_element_ + original.offsetData_;
        const char *after = rewritten.getDataByInternalId(new_id);
        if (u8_vectors) {
            const float *values = reinterpret_cast<const float *>(before);
            const uint8_t *bytes = reinterpret_cast<const uint8_t *>(after);
            for (size_t d = 0; d < dim; d++) {
                if (static_cast<float>(bytes[d]) != values[d]) die("validation: vector changed");
            }
        } else if (std::memcmp(before, after, original.data_size_) != 0) {
            die("validation: vector changed");
        }
        const int level = original.element_levels_[old_id];
        if (rewritten.element_levels_[new_id] != level) die("validation: level changed");
        for (int l = 1; l <= level; l++) {
            entries += same_list(original.get_linklist(old_id, l), rewritten.get_linklist(new_id, l));
        }
    }
    return entries;
}

struct Hit {
    uint32_t label;
    float distance;
};

static inline uint64_t now_ns() { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }

static double percentile_us(std::vector<uint64_t> values, double fraction) {
    const size_t position =
        std::min(values.size() - 1, static_cast<size_t>(fraction * values.size()));
    std::nth_element(values.begin(), values.begin() + position, values.end());
    return values[position] / 1000.0;
}

static qos_class_t parse_qos(const std::string &name) {
    if (name == "interactive") return QOS_CLASS_USER_INTERACTIVE;
    if (name == "initiated") return QOS_CLASS_USER_INITIATED;
    if (name == "default") return QOS_CLASS_DEFAULT;
    if (name == "utility") return QOS_CLASS_UTILITY;
    if (name == "background") return QOS_CLASS_BACKGROUND;
    die("unknown qos " + name);
}

// Runs every query once and returns the round's wall-clock seconds. With several threads, each
// takes batches of queries from a shared counter, so faster threads pick up more work.
static double run_round(const Index &index, const std::vector<const void *> &queries,
                        std::vector<Hit> &hits, std::vector<uint64_t> &latency, size_t threads,
                        qos_class_t qos) {
    constexpr size_t kBatchSize = 32;
    std::atomic<size_t> next{0};
    const auto work = [&] {
        for (;;) {
            const size_t first = next.fetch_add(kBatchSize);
            if (first >= queries.size()) return;
            const size_t last = std::min(queries.size(), first + kBatchSize);
            for (size_t q = first; q < last; q++) {
                const uint64_t start = now_ns();
                auto result = index.searchKnn(queries[q], kTop);
                for (size_t position = kTop; position-- > 0;) {
                    hits[q * kTop + position] = {static_cast<uint32_t>(result.top().second),
                                                 result.top().first};
                    result.pop();
                }
                latency[q] = now_ns() - start;
            }
        }
    };
    const uint64_t start = now_ns();
    if (threads <= 1) {
        work();
    } else {
        std::vector<std::thread> pool;
        for (size_t t = 0; t < threads; t++) {
            pool.emplace_back([&] {
                pthread_set_qos_class_self_np(qos, 0);
                work();
            });
        }
        for (std::thread &thread : pool) thread.join();
    }
    return (now_ns() - start) / 1e9;
}

static void print_list(const char *name, const std::vector<double> &values, bool last = false) {
    std::printf("\"%s\":[", name);
    for (size_t i = 0; i < values.size(); i++) {
        std::printf("%s%.3f", i ? "," : "", values[i]);
    }
    std::printf("]%s", last ? "" : ",");
}

int main(int argc, char **argv) {
    std::map<std::string, std::string> args = {
        {"ef", "40"},      {"rounds", "5"},    {"warmup", "1"},      {"layout", "packed"},
        {"order", "none"}, {"window", "8"},    {"queries", "test"},  {"result", ""},
        {"variant", "unnamed"}, {"threads", "1"}, {"qos", "interactive"}, {"vectors", "float"}};
    for (int i = 1; i < argc; i++) {
        const std::string item = argv[i];
        const size_t split = item.find('=');
        if (split == std::string::npos) die("expected key=value, got " + item);
        args[item.substr(0, split)] = item.substr(split + 1);
    }
    if (!args.count("index") || !args.count("data")) die("index= and data= are required");

    const qos_class_t qos = parse_qos(args["qos"]);
    const size_t threads = std::stoul(args["threads"]);
    pthread_set_qos_class_self_np(qos, 0);

    const std::string dir = args["data"];
    const auto test = load_matrix<float>(dir + "/test.fbin");
    const auto truth_ids = load_matrix<int32_t>(dir + "/neighbors.ibin");
    const auto truth_distances = load_matrix<float>(dir + "/distances.fbin");

    Space space(test.cols);
    uint64_t mark = now_ns();
    Index index(&space, args["index"]);
    const double load_seconds = (now_ns() - mark) / 1e9;

    const Layout layout = parse_layout(args["layout"]);
#ifdef PILOT_SPLIT_LAYOUT
    if (layout != Layout::Split) die("this binary requires layout=split");
#else
    if (layout == Layout::Split) die("this binary was not built for layout=split");
#endif
#ifdef PILOT_PATCHED
    if (index.maxM0_ > Index::kPilotMaxDegree) die("graph degree exceeds the prefetch buffer");
    index.pilot_window_ = std::stoul(args["window"]);
#endif
    if (args["vectors"] != "float" && args["vectors"] != "u8") die("unknown vectors " + args["vectors"]);
    const bool u8_vectors = args["vectors"] == "u8";
    if (u8_vectors && layout != Layout::Split) die("vectors=u8 needs layout=split");

    mark = now_ns();
    std::vector<uint32_t> new_of_old;
    if (args["order"] == "bfs") {
        new_of_old = traversal_order(index, false, false);
    } else if (args["order"] == "rcm") {
        new_of_old = traversal_order(index, true, true);
    } else if (args["order"] != "none") {
        die("unknown order " + args["order"]);
    }
    const bool rewritten = layout != Layout::Packed || !new_of_old.empty() || u8_vectors;
    if (rewritten) rewrite_index(index, new_of_old, layout, u8_vectors);
    const double transform_seconds = (now_ns() - mark) / 1e9;
    if (args["corrupt_for_test"] == "1") {
        // Test hook for the validator: swap two neighbors of the entry point.
        hnswlib::linklistsizeint *list = index.get_linklist0(index.enterpoint_node_);
        if (index.getListCount(list) >= 2) std::swap(list[1], list[2]);
    }
    size_t validated_entries = 0;
    if (args["validate"] == "1") {
        if (!rewritten) die("validate=1 needs a layout, order, or vectors change to check");
        Space original_space(test.cols);
        const Index original(&original_space, args["index"]);
        validated_entries = validate_rewrite(original, index, new_of_old, u8_vectors);
    }
    const size_t bytes_per_element =
        index.size_data_per_element_ + (layout == Layout::Split ? index.data_size_ : 0);

    std::vector<const void *> queries;
    if (args["queries"] == "test") {
        for (size_t q = 0; q < test.rows; q++) queries.push_back(test.row(q));
    } else if (args["queries"] == "train") {
        // Held-out profile for PGO: base vectors rather than the measured test queries.
        static const auto train = load_matrix<float>(dir + "/train.fbin");
        for (size_t b = 0; b < train.rows; b += 500) queries.push_back(train.row(b));
    } else {
        die("unknown query set " + args["queries"]);
    }
    std::vector<uint8_t> query_bytes;
    if (u8_vectors) {
        const size_t dim = test.cols;
        query_bytes.resize(queries.size() * dim);
        for (size_t q = 0; q < queries.size(); q++) {
            const float *values = static_cast<const float *>(queries[q]);
            for (size_t d = 0; d < dim; d++) query_bytes[q * dim + d] = to_u8(values[d]);
        }
        for (size_t q = 0; q < queries.size(); q++) queries[q] = query_bytes.data() + q * dim;
    }

    const size_t rounds = std::stoul(args["rounds"]);
    const size_t warmup = std::stoul(args["warmup"]);
    std::vector<size_t> ef_values;
    {
        std::string list = args["ef"];
        size_t start = 0;
        while (start <= list.size()) {
            const size_t end = list.find(',', start);
            ef_values.push_back(std::stoul(list.substr(start, end - start)));
            if (end == std::string::npos) break;
            start = end + 1;
        }
    }

    std::vector<Hit> hits(queries.size() * kTop), reference(queries.size() * kTop);
    std::vector<uint64_t> latency(queries.size());
    for (const size_t ef : ef_values) {
        index.setEf(ef);
        bool deterministic = true;
#ifdef PILOT_COUNT_DISTANCES
        if (threads > 1) die("the counting build is single-threaded");
        g_distance_calls = 0;
#endif
#ifdef PILOT_COUNT_HOPS
        index.pilot_hops_ = 0;
#endif
        run_round(index, queries, reference, latency, threads, qos);
#ifdef PILOT_COUNT_DISTANCES
        const double calls_per_query = static_cast<double>(g_distance_calls) / queries.size();
#else
        const double calls_per_query = -1.0;
#endif
#ifdef PILOT_COUNT_HOPS
        const double hops_per_query = static_cast<double>(index.pilot_hops_) / queries.size();
#else
        const double hops_per_query = -1.0;
#endif
        for (size_t r = 1; r < warmup; r++) run_round(index, queries, hits, latency, threads, qos);

        std::vector<double> qps, p50, p99;
        for (size_t r = 0; r < rounds; r++) {
            const double seconds = run_round(index, queries, hits, latency, threads, qos);
            qps.push_back(queries.size() / seconds);
            p50.push_back(percentile_us(latency, 0.50));
            p99.push_back(percentile_us(latency, 0.99));
            if (std::memcmp(hits.data(), reference.data(), hits.size() * sizeof(Hit)) != 0) {
                deterministic = false;
            }
        }

        double recall = -1.0, recall_id = -1.0;
        if (args["queries"] == "test") {
            size_t tolerant = 0, exact_ids = 0;
            for (size_t q = 0; q < queries.size(); q++) {
                const float threshold = truth_distances.row(q)[kTop - 1] + 1e-3f;
                const int32_t *ids = truth_ids.row(q);
                for (size_t k = 0; k < kTop; k++) {
                    const Hit &hit = hits[q * kTop + k];
                    if (std::sqrt(hit.distance) <= threshold) tolerant++;
                    if (std::find(ids, ids + kTop, static_cast<int32_t>(hit.label)) != ids + kTop) {
                        exact_ids++;
                    }
                }
            }
            recall = static_cast<double>(tolerant) / (queries.size() * kTop);
            recall_id = static_cast<double>(exact_ids) / (queries.size() * kTop);
        }

        if (!args["result"].empty()) {
            std::string path = args["result"];
            if (ef_values.size() > 1) path += ".ef" + std::to_string(ef);
            FILE *file = std::fopen(path.c_str(), "wb");
            if (file == nullptr) die("cannot write " + path);
            std::fwrite(hits.data(), sizeof(Hit), hits.size(), file);
            std::fclose(file);
        }

        std::printf(
            "{\"variant\":\"%s\",\"ef\":%zu,\"layout\":\"%s\",\"order\":\"%s\",\"window\":%s,"
            "\"threads\":%zu,\"qos\":\"%s\",\"vectors\":\"%s\","
            "\"queries\":%zu,\"recall\":%.6f,\"recall_id\":%.6f,\"deterministic\":%s,"
            "\"load_s\":%.3f,\"transform_s\":%.3f,\"bytes_per_element\":%zu,"
            "\"distance_calls_per_query\":%.2f,\"hops_per_query\":%.2f,"
            "\"validated_entries\":%zu,",
            args["variant"].c_str(), ef, args["layout"].c_str(), args["order"].c_str(),
            args["window"].c_str(), threads, args["qos"].c_str(), args["vectors"].c_str(),
            queries.size(), recall, recall_id, deterministic ? "true" : "false", load_seconds,
            transform_seconds, bytes_per_element, calls_per_query, hops_per_query,
            validated_entries);
        print_list("qps", qps);
        print_list("p50_us", p50);
        print_list("p99_us", p99, true);
        std::printf("}\n");
        std::fflush(stdout);
    }
    return 0;
}
