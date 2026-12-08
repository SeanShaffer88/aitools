package com.aitools.app

object NativeLib {
    init { System.loadLibrary("aitools_native") }

    external fun stringFromJNI(): String
    external fun addIntegers(a: Int, b: Int): Int
}
