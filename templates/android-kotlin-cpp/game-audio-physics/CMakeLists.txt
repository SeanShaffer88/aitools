cmake_minimum_required(VERSION 3.22.1)
project(game_audio_physics LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(game_audio_physics SHARED
    src/main/cpp/physics_2d.cpp
    src/main/cpp/audio_mixer.cpp
    src/main/cpp/game_jni.cpp
)
target_include_directories(game_audio_physics PUBLIC src/main/cpp)
