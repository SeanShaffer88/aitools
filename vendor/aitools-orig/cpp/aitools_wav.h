#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

namespace aitools::wav {

inline bool write_pcm16(const std::string& path, const std::vector<float>& samples,
                        uint32_t sample_rate = 48000, uint16_t channels = 1) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    const uint32_t data_bytes = static_cast<uint32_t>(samples.size() * sizeof(int16_t));
    const uint32_t riff_size = 36 + data_bytes;
    const uint32_t byte_rate = sample_rate * channels * sizeof(int16_t);
    const uint16_t block_align = channels * sizeof(int16_t);
    const uint16_t bits = 16;
    const uint16_t pcm_fmt = 1;
    const uint32_t fmt_size = 16;

    auto w16 = [&](uint16_t v) { out.write(reinterpret_cast<const char*>(&v), 2); };
    auto w32 = [&](uint32_t v) { out.write(reinterpret_cast<const char*>(&v), 4); };

    out.write("RIFF", 4); w32(riff_size); out.write("WAVE", 4);
    out.write("fmt ", 4); w32(fmt_size); w16(pcm_fmt); w16(channels);
    w32(sample_rate); w32(byte_rate); w16(block_align); w16(bits);
    out.write("data", 4); w32(data_bytes);
    for (float s : samples) {
        float c = std::clamp(s, -1.0f, 1.0f);
        int16_t i16 = static_cast<int16_t>(c * 32767.0f);
        out.write(reinterpret_cast<const char*>(&i16), 2);
    }
    return static_cast<bool>(out);
}

inline std::vector<float> synth_sine(float freq_hz, float duration_sec, uint32_t sample_rate = 48000, float gain = 0.5f) {
    const size_t n = static_cast<size_t>(duration_sec * static_cast<float>(sample_rate));
    std::vector<float> out(n);
    constexpr float kTwoPi = 6.28318530717958647692f;
    for (size_t i = 0; i < n; ++i) {
        out[i] = std::sin(kTwoPi * freq_hz * static_cast<float>(i) / static_cast<float>(sample_rate)) * gain;
    }
    return out;
}

} // namespace aitools::wav
