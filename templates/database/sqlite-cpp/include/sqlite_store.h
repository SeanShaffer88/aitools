#pragma once
#include <sqlite3.h>
#include <stdexcept>
#include <string>

namespace aitools::db {

class SqliteHandle {
public:
    explicit SqliteHandle(const std::string& path) {
        if (sqlite3_open(path.c_str(), &db_) != SQLITE_OK) {
            std::string err = db_ ? sqlite3_errmsg(db_) : "open failed";
            sqlite3_close(db_);
            throw std::runtime_error(err);
        }
        exec("PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;");
    }
    ~SqliteHandle() { if (db_) sqlite3_close(db_); }
    SqliteHandle(const SqliteHandle&) = delete;
    SqliteHandle& operator=(const SqliteHandle&) = delete;

    void exec(const std::string& sql) {
        char* err = nullptr;
        if (sqlite3_exec(db_, sql.c_str(), nullptr, nullptr, &err) != SQLITE_OK) {
            std::string msg = err ? err : "sqlite exec error";
            sqlite3_free(err);
            throw std::runtime_error(msg);
        }
    }

private:
    sqlite3* db_ = nullptr;
};

} // namespace aitools::db
