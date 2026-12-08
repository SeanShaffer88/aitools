#include <iostream>
#include <string>

int main(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--version") {
            std::cout << "win11_cpp_app 0.1.0 (x64)\n";
            return 0;
        }
    }
    std::cout << "Hello Windows 11 x64 C++20\n";
    return 0;
}
