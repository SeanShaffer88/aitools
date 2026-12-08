package com.aitools.game.core

class FixedTimestepLoop(
    private val fixedDt: Double = 1.0 / 60.0,
    private val maxFrameDt: Double = 0.25,
) {
    private var accumulator: Double = 0.0

    fun advance(frameDt: Double, onStep: (Double) -> Unit): Int {
        val clamped = frameDt.coerceIn(0.0, maxFrameDt)
        accumulator += clamped
        var steps = 0
        while (accumulator >= fixedDt) {
            onStep(fixedDt)
            accumulator -= fixedDt
            steps++
        }
        return steps
    }

    fun interpolationAlpha(): Double = (accumulator / fixedDt).coerceIn(0.0, 1.0)
}
