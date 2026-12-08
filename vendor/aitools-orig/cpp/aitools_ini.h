#pragma once
#include <map>
#include <sstream>
#include <string>

namespace aitools::ini {

using Document = std::map<std::string, std::map<std::string, std::string>>;

inline std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

inline Document parse(const std::string& text) {
    Document doc;
    std::istringstream in(text);
    std::string line, sec;
    while (std::getline(in, line)) {
        std::string t = trim(line);
        if (t.empty() || t[0] == ';' || t[0] == '#') continue;
        if (t.front() == '[' && t.back() == ']') {
            sec = trim(t.substr(1, t.size() - 2));
            continue;
        }
        auto eq = t.find('=');
        if (eq != std::string::npos) {
            doc[sec][trim(t.substr(0, eq))] = trim(t.substr(eq + 1));
        }
    }
    return doc;
}

} // namespace aitools::ini
