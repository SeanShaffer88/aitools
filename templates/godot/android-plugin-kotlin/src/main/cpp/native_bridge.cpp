#include <jni.h>
#include <cstdint>

extern "C" JNIEXPORT jint JNICALL
Java_com_aitools_godot_AitoolsPlugin_nativeComputeScore(
    JNIEnv* /*env*/, jobject /*thiz*/, jint base, jint multiplier) {
    return base * multiplier;
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_aitools_godot_AitoolsPlugin_nativeLibraryVersion(
    JNIEnv* env, jobject /*thiz*/) {
    return env->NewStringUTF("aitools-godot-native 1.0.0");
}
