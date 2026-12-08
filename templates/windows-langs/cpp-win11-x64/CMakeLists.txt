cmake_minimum_required(VERSION 3.25)
project(win11_cpp_app VERSION 0.1.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(win11_cpp_app src/main.cpp)
enable_testing()
add_executable(test_app tests/test_main.cpp)
add_test(NAME test_app COMMAND test_app)
