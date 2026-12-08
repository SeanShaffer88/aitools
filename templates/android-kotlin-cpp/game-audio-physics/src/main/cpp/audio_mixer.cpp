#include "audio_mixer.h"
#include <algorithm>
#include <cmath>

namespace aitools::audio {

static constexpr float kTwoPi = 6.28318530717958647692f;

StereoMixer::StereoMixer(int32_t sample_rate) : sample_rate_(sample_rate) {}

void StereoMixer::trigger_tone(float freq_hz, float gain, float duration_sec) {
    Voice v{};
    v.freq_hz = freq_hz;
    v.gain = gain;
    v.remaining_frames = static_cast<int32_t>(std::max(0.0f, duration_sec) * static_cast<float>(sample_rate_));
    voices_.push_back(v);
}

void StereoMixer::render_interleaved(float* out_stereo, int32_t num_frames) {
    for (int32_t i = 0; i < num_frames; ++i) {
        float mix = 0.0f;
        for (auto& v : voices_) {
            if (v.remaining_frames <= 0) continue;
            mix += std::sin(v.phase) * v.gain;
            v.phase += kTwoPi * v.freq_hz / static_cast<float>(sample_rate_);
            if (v.phase >= kTwoPi) v.phase -= kTwoPi;
            --v.remaining_frames;
        }
        float clamped = std::clamp(mix, -1.0f, 1.0f);
        out_stereo[i * 2] = clamped;
        out_stereo[i * 2 + 1] = clamped;
    }
    voices_.erase(
        std::remove_if(voices_.begin(), voices_.end(), [](const Voice& v) { return v.remaining_frames <= 0; }),
        voices_.end());
}

int32_t StereoMixer::active_voices() const {
    return static_cast<int32_t>(voices_.size());
}

} // namespace aitools::audio
