// SPDX-License-Identifier: Apache-2.0
// SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
// Linux x86-64 host intrinsics for the temporary, trusted stage-zero compiler.
// The compiler itself, including its workspace and string allocator, is Tersy.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

using Int = std::int64_t;
static_assert(sizeof(void*) == sizeof(Int));
static Int globals[512];
static unsigned char scratch[65536];
static int countArgs;
static char **arguments;

static Int f_memory() { return Int(globals); }
static Int f_workspace() { return Int(scratch); }
static Int f_hostTarget() { return 0; }
static Int f_argc() { return countArgs; }
static Int f_argv(Int i) { return Int(arguments[i]); }
static Int f_load(Int i) { return globals[i]; }
static void f_save(Int i, Int v) { globals[i] = v; }
static Int f_region(Int n) {
    return Int(mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
}
static Int f_resizeMapping(Int p, Int size, Int next) {
    return Int(mremap(reinterpret_cast<void*>(p), size, next, MREMAP_MAYMOVE));
}

// Literal lengths and image patches need not be naturally aligned.
static Int f_word(Int p) {
    Int v;
    std::memcpy(&v, reinterpret_cast<void*>(p), sizeof v);
    return v;
}
static void f_putWord(Int p, Int v) {
    std::memcpy(reinterpret_cast<void*>(p), &v, sizeof v);
}
static Int f_byteAt(Int p) { return *reinterpret_cast<unsigned char*>(p); }
static void f_poke(Int p, Int v) { *reinterpret_cast<unsigned char*>(p) = v; }
static void f_transfer(Int dst, Int src, Int n) {
    std::memmove(reinterpret_cast<void*>(dst), reinterpret_cast<void*>(src), n);
}

// Tersy stores a byte count (including a final newline) before each string.
struct Text { Int address; };
static Int f_address(Text s) { return s.address; }
static Text f_stringAt(Int p) { return {p}; }
static bool operator==(Text a, Text b) {
    return a.address == b.address ||
        (f_word(a.address) == f_word(b.address) &&
         !std::memcmp(reinterpret_cast<void*>(a.address + 8),
                      reinterpret_cast<void*>(b.address + 8), f_word(a.address)));
}
static bool operator!=(Text a, Text b) { return !(a == b); }
[[noreturn]] static void f_abort(Text s) { throw s; }

static Int f_fileOpen(Int path, Int writeMode) {
    return open(reinterpret_cast<char*>(path), writeMode ? O_WRONLY | O_CREAT | O_TRUNC : O_RDONLY, 0644);
}
static Int f_fileCreate(Int path) {
    return open(reinterpret_cast<char*>(path), O_WRONLY | O_CREAT | O_EXCL, 0700);
}
static Int f_fileRead(Int fd, Int buf, Int n) { return read(fd, reinterpret_cast<void*>(buf), n); }
static Int f_fileWrite(Int fd, Int buf, Int n) { return write(fd, reinterpret_cast<void*>(buf), n); }
static Int f_fileClose(Int fd) { return close(fd); }

void f_main();
int main(int argc, char **argv) {
    if (argc != 4 || std::strcmp(argv[1], "bootstrap") != 0) {
        std::fputs("usage: stage0 bootstrap compiler.ty stage1\n", stderr);
        return 2;
    }
    countArgs = argc;
    arguments = argv;
    try {
        f_main();
    } catch (Text message) {
        std::fwrite(reinterpret_cast<void*>(message.address + 8), 1, f_word(message.address), stderr);
        return 1;
    }
}
