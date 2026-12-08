package com.aitools.game.core

class ObjectPool<T>(
    private val factory: () -> T,
    private val reset: (T) -> Unit = {},
    private val maxSize: Int = 256,
) {
    private val free = ArrayDeque<T>()

    fun borrow(): T = if (free.isNotEmpty()) free.removeLast() else factory()

    fun release(item: T) {
        reset(item)
        if (free.size < maxSize) free.addLast(item)
    }
}
