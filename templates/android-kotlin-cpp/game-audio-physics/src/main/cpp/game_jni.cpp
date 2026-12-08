#include <jni.h>
#include "audio_mixer.h"
#include "physics_2d.h"

static aitools::physics::World2D g_world({0.0f, -9.81f});
static aitools::audio::StereoMixer g_mixer(48000);

extern "C" {

JNIEXPORT jint JNICALL
Java_com_aitools_game_GameEngineBridge_nativeStepPhysics(JNIEnv* /*env*/, jobject /*thiz*/, jfloat dt) {
    return static_cast<jint>(g_world.step(dt));
}

JNIEXPORT void JNICALL
Java_com_aitools_game_GameEngineBridge_nativeTriggerTone(
    JNIEnv* /*env*/, jobject /*thiz*/, jfloat freqHz, jfloat gain, jfloat durationSec) {
    g_mixer.trigger_tone(freqHz, gain, durationSec);
}

JNIEXPORT jint JNICALL
Java_com_aitools_game_GameEngineBridge_nativeActiveVoices(JNIEnv* /*env*/, jobject /*thiz*/) {
    return static_cast<jint>(g_mixer.active_voices());
}

}
