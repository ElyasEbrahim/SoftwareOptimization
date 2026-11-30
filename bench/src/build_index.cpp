// Builds one HNSW index with unmodified hnswlib. Insertion is single-threaded and seeded, so the
// resulting graph is deterministic. Every search variant loads this same file.
//
// Usage: build_index <train.fbin> <output.idx> [M] [efConstruction] [seed]
#include <pthread.h>
#include <pthread/qos.h>

#include <chrono>
#include <cstdio>
#include <string>

#include "common.h"
#include "hnswlib/hnswlib.h"

int main(int argc, char **argv) {
    if (argc < 3) {
        std::fprintf(stderr, "usage: %s <train.fbin> <output.idx> [M] [efC] [seed]\n", argv[0]);
        return 2;
    }
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0);
    const size_t m = argc > 3 ? std::stoul(argv[3]) : 16;
    const size_t ef_construction = argc > 4 ? std::stoul(argv[4]) : 200;
    const size_t seed = argc > 5 ? std::stoul(argv[5]) : 100;

    const auto train = load_matrix<float>(argv[1]);
    hnswlib::L2Space space(train.cols);
    hnswlib::HierarchicalNSW<float> index(&space, train.rows, m, ef_construction, seed);

    const auto start = std::chrono::steady_clock::now();
    for (size_t i = 0; i < train.rows; i++) {
        index.addPoint(train.row(i), i);
        if ((i + 1) % 100000 == 0) {
            const double elapsed =
                std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
            std::printf("inserted %zu in %.1f s\n", i + 1, elapsed);
            std::fflush(stdout);
        }
    }
    const double seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    index.saveIndex(argv[2]);
    std::printf("built M=%zu efConstruction=%zu seed=%zu in %.1f s\n", m, ef_construction, seed,
                seconds);
    return 0;
}
