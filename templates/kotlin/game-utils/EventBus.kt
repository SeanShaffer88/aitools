package com.aitools.game.core

class EventBus {
    private val listeners = mutableMapOf<Class<*>, MutableList<(Any) -> Unit>>()

    inline fun <reified T : Any> subscribe(noinline handler: (T) -> Unit) {
        register(T::class.java) { event -> handler(event as T) }
    }

    fun register(type: Class<*>, handler: (Any) -> Unit) {
        listeners.getOrPut(type) { mutableListOf() }.add(handler)
    }

    fun publish(event: Any) {
        listeners[event.javaClass]?.forEach { it(event) }
    }
}
