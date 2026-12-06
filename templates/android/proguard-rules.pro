# R8/ProGuard keep rules for Godot 4 Android release builds.
# Copy to: <game>/android/build/proguard-rules.pro (referenced from build.gradle.snippet)

# Godot runtime
-keep class org.godotengine.** { *; }
-keep class com.godot.** { *; }

# Keep all JNI entry points of your native plugins
-keepclasseswithmembernames class * {
    native <methods>;
}

# Keep GDExtension/Godot plugin GDScript-facing classes if you register Java/Kotlin classes
-keep class * extends android.app.Activity { *; }

# Example: keep a specific plugin package
# -keep class com.example.myplugin.** { *; }
