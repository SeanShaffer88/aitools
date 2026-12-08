package com.aitools.game

class GameEngineBridge {
    external fun nativeStepPhysics(dt: Float): Int
    external fun nativeTriggerTone(freqHz: Float, gain: Float, durationSec: Float)
    external fun nativeActiveVoices(): Int

    companion object {
        init {
            System.loadLibrary("game_audio_physics")
        }
    }
}
