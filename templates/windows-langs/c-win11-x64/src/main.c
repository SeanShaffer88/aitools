#include <stdio.h>
#include <string.h>

int main(int argc, char** argv) {
    if (argc > 1 && strcmp(argv[1], "--version") == 0) {
        puts("win11_c_app 0.1.0 (x64)");
        return 0;
    }
    puts("Hello Windows 11 x64 C17");
    return 0;
}
