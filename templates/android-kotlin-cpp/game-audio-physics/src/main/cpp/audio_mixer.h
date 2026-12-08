#pragma once
#include <cstdint>
#include <vector>

namespace aitools::audio {

struct Voice {
    float freq_hz = 440.0f;
    float gain = 0.25f;
    float phase = 0.0f;
    int32_t remaining_frames = 0;
};

class StereoMixer {
public:
    explicit StereoMixer(int32_t sample_rate = 48000);
    void trigger_tone(float freq_hz, float gain, float duration_sec);
    void render_interleaved(float* out_stereo, int32_t num_frames);
    int32_t active_voices() const;

private:
    int32_t sample_rate_;
    std::vector<Voice> voices_;
};

} // namespace aitools::audio
