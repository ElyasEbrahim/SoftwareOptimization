#pragma once

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>

// A dense matrix loaded from a <uint32 rows><uint32 cols><values> file.
template <class T>
struct Matrix {
    uint32_t rows = 0;
    uint32_t cols = 0;
    T *data = nullptr;

    const T *row(size_t index) const { return data + index * cols; }
    size_t size() const { return static_cast<size_t>(rows) * cols; }
};

inline void *aligned_or_die(size_t alignment, size_t bytes) {
    void *memory = nullptr;
    if (posix_memalign(&memory, alignment, bytes) != 0) {
        std::fprintf(stderr, "failed to allocate %zu bytes\n", bytes);
        std::exit(2);
    }
    return memory;
}

template <class T>
Matrix<T> load_matrix(const std::string &path) {
    FILE *file = std::fopen(path.c_str(), "rb");
    if (file == nullptr) {
        std::perror(path.c_str());
        std::exit(2);
    }
    uint32_t header[2];
    if (std::fread(header, sizeof(uint32_t), 2, file) != 2) {
        std::fprintf(stderr, "%s: missing header\n", path.c_str());
        std::exit(2);
    }
    Matrix<T> matrix;
    matrix.rows = header[0];
    matrix.cols = header[1];
    matrix.data = static_cast<T *>(aligned_or_die(128, matrix.size() * sizeof(T)));
    if (std::fread(matrix.data, sizeof(T), matrix.size(), file) != matrix.size()) {
        std::fprintf(stderr, "%s: truncated data\n", path.c_str());
        std::exit(2);
    }
    std::fclose(file);
    return matrix;
}
