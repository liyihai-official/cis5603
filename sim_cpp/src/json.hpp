// 最小 JSON 解析器：只为读 port_data/ 的场景文件（对象、数组、数字、字符串、true/false/null）。
// 数字用 strtod 解析：Python 的 json 写浮点用最短往返表示，strtod 读回来逐位相同。
#pragma once
#include <cstdlib>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace json {

struct Value {
    enum Kind { Null, Bool, Number, String, Array, Object } kind = Null;
    bool b = false;
    double num = 0.0;
    std::string str;
    std::vector<Value> arr;
    std::vector<std::pair<std::string, Value>> obj;   // 保持文件里的顺序

    const Value& operator[](const std::string& k) const {
        for (auto& kv : obj)
            if (kv.first == k) return kv.second;
        throw std::runtime_error("json: missing key " + k);
    }
    bool has(const std::string& k) const {
        for (auto& kv : obj)
            if (kv.first == k) return true;
        return false;
    }
    const Value& operator[](size_t i) const { return arr.at(i); }
    size_t size() const { return kind == Array ? arr.size() : obj.size(); }
    bool is_null() const { return kind == Null; }
};

class Parser {
public:
    explicit Parser(const std::string& s) : s_(s), i_(0) {}
    Value parse() {
        Value v = value();
        ws();
        if (i_ != s_.size()) throw std::runtime_error("json: trailing data");
        return v;
    }

private:
    const std::string& s_;
    size_t i_;

    void ws() {
        while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\n' || s_[i_] == '\r' || s_[i_] == '\t')) ++i_;
    }
    char peek() {
        ws();
        if (i_ >= s_.size()) throw std::runtime_error("json: unexpected end");
        return s_[i_];
    }
    void expect(char c) {
        if (peek() != c) throw std::runtime_error(std::string("json: expected ") + c);
        ++i_;
    }
    Value value() {
        char c = peek();
        if (c == '{') return object();
        if (c == '[') return array();
        if (c == '"') { Value v; v.kind = Value::String; v.str = string(); return v; }
        if (s_.compare(i_, 4, "true") == 0) { i_ += 4; Value v; v.kind = Value::Bool; v.b = true; return v; }
        if (s_.compare(i_, 5, "false") == 0) { i_ += 5; Value v; v.kind = Value::Bool; v.b = false; return v; }
        if (s_.compare(i_, 4, "null") == 0) { i_ += 4; return Value(); }
        return number();
    }
    Value object() {
        Value v; v.kind = Value::Object;
        expect('{');
        if (peek() == '}') { ++i_; return v; }
        for (;;) {
            if (peek() != '"') throw std::runtime_error("json: expected key");
            std::string k = string();
            expect(':');
            v.obj.emplace_back(k, value());
            char c = peek();
            ++i_;
            if (c == '}') break;
            if (c != ',') throw std::runtime_error("json: expected , or }");
        }
        return v;
    }
    Value array() {
        Value v; v.kind = Value::Array;
        expect('[');
        if (peek() == ']') { ++i_; return v; }
        for (;;) {
            v.arr.push_back(value());
            char c = peek();
            ++i_;
            if (c == ']') break;
            if (c != ',') throw std::runtime_error("json: expected , or ]");
        }
        return v;
    }
    std::string string() {
        expect('"');
        std::string out;
        while (i_ < s_.size() && s_[i_] != '"') {
            char c = s_[i_++];
            if (c == '\\') {
                char e = s_[i_++];
                switch (e) {
                    case '"': out += '"'; break;
                    case '\\': out += '\\'; break;
                    case '/': out += '/'; break;
                    case 'b': out += '\b'; break;
                    case 'f': out += '\f'; break;
                    case 'n': out += '\n'; break;
                    case 'r': out += '\r'; break;
                    case 't': out += '\t'; break;
                    case 'u': {   // 只需要 ASCII / BMP；场景文件里的 tag 和名字都是 ASCII
                        unsigned cp = std::stoul(s_.substr(i_, 4), nullptr, 16);
                        i_ += 4;
                        if (cp < 0x80) out += char(cp);
                        else if (cp < 0x800) { out += char(0xC0 | (cp >> 6)); out += char(0x80 | (cp & 0x3F)); }
                        else { out += char(0xE0 | (cp >> 12)); out += char(0x80 | ((cp >> 6) & 0x3F)); out += char(0x80 | (cp & 0x3F)); }
                        break;
                    }
                    default: throw std::runtime_error("json: bad escape");
                }
            } else {
                out += c;
            }
        }
        expect('"');
        return out;
    }
    Value number() {
        const char* start = s_.c_str() + i_;
        char* end = nullptr;
        double d = std::strtod(start, &end);
        if (end == start) throw std::runtime_error("json: bad number");
        i_ += size_t(end - start);
        Value v; v.kind = Value::Number; v.num = d;
        return v;
    }
};

inline Value parse(const std::string& s) { return Parser(s).parse(); }

}  // namespace json
