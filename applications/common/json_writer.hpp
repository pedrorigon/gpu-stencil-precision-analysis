// Escritor JSON mínimo (sem dependências externas) para os registros de execução.
// Números de ponto flutuante usam %.17g (ida e volta exata para double); valores não finitos
// viram null, porque JSON não representa NaN/Inf — a contagem de não finitos é registrada à parte.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>
#include <type_traits>
#include <unistd.h>
#include <vector>

namespace stencil {

class JsonWriter {
public:
    JsonWriter() { first_.push_back(true); }

    void begin_object(const char* key = nullptr) { open(key, '{'); }
    void end_object() { close('}'); }
    void begin_array(const char* key = nullptr) { open(key, '['); }
    void end_array() { close(']'); }

    void kv(const char* key, const std::string& v) { prefix(key); quote(v); }
    void kv(const char* key, const char* v) { prefix(key); quote(v ? std::string(v) : std::string()); }
    void kv(const char* key, bool v) { prefix(key); out_ += v ? "true" : "false"; }
    void kv(const char* key, double v) { prefix(key); number(v); }
    void kv(const char* key, float v) { kv(key, static_cast<double>(v)); }
    template <typename I, typename = std::enable_if_t<std::is_integral<I>::value && !std::is_same<I, bool>::value>>
    void kv(const char* key, I v) {
        prefix(key);
        out_ += std::is_signed<I>::value ? std::to_string(static_cast<long long>(v))
                                         : std::to_string(static_cast<unsigned long long>(v));
    }
    void kv_null(const char* key) { prefix(key); out_ += "null"; }

    // Elementos de arrays.
    void value(double v) { prefix(nullptr); number(v); }
    void value(long long v) { prefix(nullptr); out_ += std::to_string(v); }
    void value(const std::string& v) { prefix(nullptr); quote(v); }

    const std::string& str() const { return out_; }

    // Grava num arquivo temporário ao lado, sincroniza com o disco e renomeia: uma queda no meio da escrita deixa o
    // arquivo anterior (ou nenhum), nunca um JSON pela metade com o nome final (DEC-041, R5).
    bool write_file(const std::string& path) const {
        const std::string tmp = path + ".tmp-" + std::to_string(static_cast<long long>(getpid()));
        std::FILE* f = std::fopen(tmp.c_str(), "w");
        if (!f) return false;
        bool ok = std::fwrite(out_.data(), 1, out_.size(), f) == out_.size();
        ok = (std::fputc('\n', f) != EOF) && ok;
        ok = (std::fflush(f) == 0) && ok;
        ok = (fsync(fileno(f)) == 0) && ok;
        ok = (std::fclose(f) == 0) && ok;
        if (ok && std::rename(tmp.c_str(), path.c_str()) == 0) return true;
        std::remove(tmp.c_str());
        return false;
    }

private:
    std::string out_;
    std::vector<bool> first_;

    void indent() { out_.append(2 * (first_.size() - 1), ' '); }
    void prefix(const char* key) {
        if (!first_.back()) out_ += ',';
        first_.back() = false;
        if (first_.size() > 1) { out_ += '\n'; indent(); }
        if (key) { quote(key); out_ += ": "; }
    }
    void open(const char* key, char c) {
        prefix(key);
        out_ += c;
        first_.push_back(true);
    }
    void close(char c) {
        bool empty = first_.back();
        first_.pop_back();
        if (!empty) { out_ += '\n'; indent(); }
        out_ += c;
    }
    void number(double v) {
        if (!std::isfinite(v)) { out_ += "null"; return; }
        char buf[40];
        std::snprintf(buf, sizeof buf, "%.17g", v);
        out_ += buf;
    }
    void quote(const std::string& s) {
        out_ += '"';
        for (unsigned char c : s) {
            switch (c) {
                case '"': out_ += "\\\""; break;
                case '\\': out_ += "\\\\"; break;
                case '\n': out_ += "\\n"; break;
                case '\r': out_ += "\\r"; break;
                case '\t': out_ += "\\t"; break;
                default:
                    if (c < 0x20) {
                        char buf[8];
                        std::snprintf(buf, sizeof buf, "\\u%04x", c);
                        out_ += buf;
                    } else {
                        out_ += static_cast<char>(c);
                    }
            }
        }
        out_ += '"';
    }
};

}  // namespace stencil
