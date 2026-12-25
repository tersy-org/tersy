// SPDX-License-Identifier: Apache-2.0
// SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
// Translate the trusted compiler subset to C++17. Stage zero never compiles
// application code. The resulting native Tersy compiler handles that job.
#include <cctype>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;

static vector<string> lex(const string &line) {
    vector<string> tokens;
    size_t i = 0;
    while (i < line.size()) {
        unsigned char c = line[i++];
        if (isspace(c)) continue;
        if (c == '#') break;
        size_t start = i - 1;
        if (c == '"') {
            string value = "\"";
            while (line.at(i) != '"') {
                char ch = line[i++];
                if (ch == '\\') {
                    ch = line.at(i++);
                    if (ch == 'n') ch = '\n';
                    else if (ch == 't') ch = '\t';
                    else if (string("\\\"{}").find(ch) == string::npos)
                        throw runtime_error("unknown escape");
                } else if (ch == '{') {
                    throw runtime_error("interpolation is outside the bootstrap subset");
                }
                value += ch;
            }
            ++i;
            tokens.push_back(value + '"');
            continue;
        }
        if (isalpha(c) || c == '_') {
            while (isalnum((unsigned char)line[i]) || line[i] == '_') ++i;
        } else if (isdigit(c)) {
            while (isdigit((unsigned char)line[i])) ++i;
        } else if ((c == '-' && line[i] == '>') ||
                   (string("=!<>").find(c) != string::npos && line[i] == '=')) {
            ++i;
        }
        tokens.push_back(line.substr(start, i - start));
    }
    return tokens;
}

struct Translator {
    vector<string> tokens;
    size_t pos = 0;
    bool runtime = false;
    string prototypes, constants, code, pool;
    map<string,size_t> offsets;
    unsigned depth = 0;

    string peek() const { return pos < tokens.size() ? tokens[pos] : ""; }
    bool eat(const string &s) {
        if (peek() != s) return false;
        ++pos;
        return true;
    }
    void need(const string &s) {
        if (!eat(s)) throw runtime_error("expected " + s + ", got " + peek());
    }
    string take() {
        if (pos == tokens.size()) throw runtime_error("unexpected end of line");
        return tokens[pos++];
    }
    string type() {
        if (eat("int")) return "Int";
        if (eat("bool")) return "bool";
        need("str");
        return "Text";
    }

    // seed() walks this packed pool to intern names before scanning sources.
    string literal(const string &value) {
        auto [it, fresh] = offsets.emplace(value, pool.size());
        if (fresh) {
            uint64_t n = value.size() + 1;
            for (int i = 0; i < 8; ++i) pool += char(n >> (8*i));
            pool += value + '\n';
        }
        return "Text{f_literals()+" + to_string(it->second) + "}";
    }

    string atom() {
        if (eat("(")) {
            string e = expr();
            need(")");
            return "(" + e + ")";
        }
        if (eat("try")) return atom(); // failures propagate as Text exceptions
        if (eat("not")) return "(!" + atom() + ")";
        if (eat("-")) {
            if (eat("9223372036854775808")) return "INT64_MIN";
            return "(-" + atom() + ")";
        }
        string name = take();
        if (name[0] == '"') return literal(name.substr(1, name.size()-2));
        if (isdigit((unsigned char)name[0])) return "Int{" + name + "}";
        if (name == "true" || name == "false") return name;
        if (!eat("(")) return "v_" + name;
        // Only the compiler uses sparse logical word indices. Runtime
        // intrinsics address the small array of global control words.
        if (!runtime && name == "load") name = "workRead";
        if (!runtime && name == "save") name = "workWrite";
        string fn = "f_" + name;
        if (eat(")")) return fn + "()";
        string args = expr();
        if (eat(")")) return fn + "(" + args + ")";
        while (eat(",")) args += "," + expr();
        need(")");
        // Braced initializers evaluate arguments in source order.
        return "std::apply(" + fn + ",std::tuple{" + args + "})";
    }

    string expr(int minPrec = 1) {
        static const map<string,int> precedence = {
            {"or",1},{"and",2},{"==",3},{"!=",3},{"<",3},{"<=",3},{">",3},{">=",3},
            {"+",4},{"-",4},{"*",5},{"/",5},{"%",5}
        };
        string left = atom();
        for (;;) {
            auto op = precedence.find(peek());
            if (op == precedence.end() || op->second < minPrec) return left;
            string symbol = take();
            string right = expr(op->second + 1);
            // Preserve side effects of parser calls on both sides. C++ already
            // sequences the short-circuit operators and skips their RHS.
            if (symbol != "and" && symbol != "or" &&
                left.find("f_") != string::npos && right.find("f_") != string::npos)
                left = "([&]{auto lhs=" + left + ";return lhs" + symbol + right + ";}())";
            else
                left = "(" + left + " " + symbol + " " + right + ")";
        }
    }

    string function() {
        string signature = "f_" + take() + "(";
        need("(");
        if (!eat(")")) {
            do {
                string param = take();
                need(":");
                signature += type() + " v_" + param;
                if (peek() == ",") signature += ",";
            } while (eat(","));
            need(")");
        }
        signature = (eat("->") ? type() : "void") + " " + signature + ")";
        prototypes += signature + ";\n";
        ++depth;
        return signature + " {";
    }

    string binding() {
        string var = "v_" + take();
        need("=");
        string init = expr();
        if (!depth) {
            constants += "constexpr auto " + var + " = " + init + ";\n";
            return "";
        }
        if (!eat("else")) return "auto " + var + " = " + init + ";";
        string result = "decltype(" + init + ") " + var + "; try {" + var + "=" + init + ";}";
        if (isalpha((unsigned char)peek()[0])) {
            ++depth;
            return result + " catch (Text v_" + take() + ") {";
        }
        return result + " catch (Text) {" + var + "=" + expr() + ";}";
    }

    string statement() {
        if (eat("fn")) return function();
        if (eat("def") || eat("fixed")) return binding();
        if (eat("end")) {
            if (!depth) throw runtime_error("unmatched end");
            --depth;
            return "}";
        }
        if (eat("else")) {
            if (eat("if")) return "} else if (" + expr() + ") {";
            return "} else {";
        }
        if (eat("unsafe")) { ++depth; return "{"; }
        if (peek() == "if" || peek() == "while") {
            ++depth;
            string keyword = take();
            return keyword + " (" + expr() + ") {";
        }
        if (eat("return")) return peek().empty() ? "return;" : "return " + expr() + ";";
        if (eat("fail")) return "throw " + expr() + ";";
        if (eat("break")) return "break;";
        if (eat("continue")) return "continue;";
        if (tokens.size() > 1 && tokens[1] == "=") {
            string var = take();
            need("=");
            return "v_" + var + "=" + expr() + ";";
        }
        return expr() + ";";
    }

    void translate(const string &path) {
        ifstream input(path);
        if (!input) throw runtime_error("cannot open " + path);
        string line;
        int n = 0;
        try {
            while (getline(input,line)) {
                ++n;
                tokens = lex(line);
                if (tokens.empty()) continue;
                pos = 0;
                code += statement() + "\n";
                if (pos != tokens.size()) throw runtime_error("unexpected token " + peek());
            }
            if (depth) throw runtime_error("missing end");
        } catch (const exception &e) {
            throw runtime_error(path + ":" + to_string(n) + ": " + e.what());
        }
    }

    void emit() const {
        cout << "#include <tuple>\n#include \"host.hpp\"\nstatic const unsigned char pool[] = {";
        size_t i = 0;
        for (unsigned char c : pool) {
            if (i++ % 32 == 0) cout << '\n';
            cout << int(c) << ',';
        }
        cout << "};\nInt f_literals(){return Int(pool);}\n"
                "Int f_boundary(){return Int(pool+sizeof pool);}\n"
             << prototypes << constants << code;
    }
};

int main(int argc, char **argv) {
    if (argc != 4) {
        cerr << "usage: translate standard.ty files.ty compiler.ty\n";
        return 2;
    }
    try {
        Translator t;
        t.runtime = true;
        t.translate(argv[1]);
        t.translate(argv[2]);
        t.runtime = false;
        t.translate(argv[3]);
        t.emit();
    } catch (const exception &e) {
        cerr << e.what() << '\n';
        return 1;
    }
}
