#pragma once
#include <array>
#include <atomic>
#include <cstddef>

namespace aitools {

// Lock-free Single-Producer Single-Consumer ring buffer (Capacity must be power of 2).
template <typename T, size_t Capacity>
class SpscRingBuffer {
    static_assert((Capacity & (Capacity - 1)) == 0 && Capacity >= 2, "Capacity must be power of 2 >= 2");
public:
    bool push(const T& item) noexcept {
        const size_t w = write_idx_.load(std::memory_order_relaxed);
        const size_t next = (w + 1) & kMask;
        if (next == read_idx_.load(std::memory_order_acquire)) return false;
        buf_[w] = item;
        write_idx_.store(next, std::memory_order_release);
        return true;
    }

    bool pop(T& out) noexcept {
        const size_t r = read_idx_.load(std::memory_order_relaxed);
        if (r == write_idx_.load(std::memory_order_acquire)) return false;
        out = buf_[r];
        read_idx_.store((r + 1) & kMask, std::memory_order_release);
        return true;
    }

    bool empty() const noexcept {
        return read_idx_.load(std::memory_order_acquire) == write_idx_.load(std::memory_order_acquire);
    }

private:
    static constexpr size_t kMask = Capacity - 1;
    std::array<T, Capacity> buf_{};
    alignas(64) std::atomic<size_t> write_idx_{0};
    alignas(64) std::atomic<size_t> read_idx_{0};
};

} // namespace aitools
