cmake_minimum_required(VERSION 3.25)
project(aitools_gdext VERSION 0.1.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(aitools_gdext SHARED
  src/fast_math.cpp
  src/register_types.cpp
)
target_include_directories(aitools_gdext PRIVATE src)
