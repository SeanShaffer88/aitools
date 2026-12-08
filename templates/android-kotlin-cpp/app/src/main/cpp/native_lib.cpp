#include <jni.h>
#include <string>

extern "C" JNIEXPORT jstring JNICALL
Java_com_aitools_app_NativeLib_stringFromJNI(JNIEnv* env, jobject /*thiz*/) {
    std::string hello = "Hello from Android Kotlin + C++20 JNI";
    return env->NewStringUTF(hello.c_str());
}

extern "C" JNIEXPORT jint JNICALL
Java_com_aitools_app_NativeLib_addIntegers(JNIEnv* /*env*/, jobject /*thiz*/, jint a, jint b) {
    return a + b;
}
