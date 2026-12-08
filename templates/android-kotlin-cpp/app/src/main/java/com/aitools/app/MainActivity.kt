package com.aitools.app

import android.app.Activity
import android.os.Bundle
import android.widget.TextView

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val tv = TextView(this)
        tv.text = "${NativeLib.stringFromJNI()} (2+3=${NativeLib.addIntegers(2, 3)})"
        setContentView(tv)
    }
}
