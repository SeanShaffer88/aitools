package com.aitools.godot

class AitoolsPlugin {
    companion object {
        init { System.loadLibrary("aitools_godot_native") }
    }

    external fun nativeComputeScore(base: Int, multiplier: Int): Int
    external fun nativeLibraryVersion(): String

    fun getPluginName(): String = "AitoolsPlugin"
}
