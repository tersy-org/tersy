<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org> -->
<h1 align="center">
  <a href="https://tersy.org/"><img src="https://tersy.org/docs/assets/wordmark.svg" width="236" alt="Tersy"></a>
</h1>

<p align="center">
  A statically typed language that compiles directly to native code.<br>
  Linux x86-64 &nbsp;·&nbsp; Windows x86-64 &nbsp;·&nbsp; macOS ARM64
</p>

<p align="center">
  <a href="https://tersy.org/docs/"><strong>Documentation</strong></a> &nbsp;·&nbsp;
  <a href="https://tersy.org/docs/examples.html">Examples</a> &nbsp;·&nbsp;
  <a href="https://tersy.org/docs/vscode.html">VS Code</a> &nbsp;·&nbsp;
  <a href="https://tersy.org/docs/library.html">Standard library</a> &nbsp;·&nbsp;
  <a href="https://github.com/tersy-org/tersy/releases">Releases</a>
</p>

> [!WARNING]
> **Tersy is experimental and isn’t ready for production.** There’s still substantial work ahead. Core design decisions, syntax, and standard library features may change between releases, and those changes can break existing programs.

## Why Tersy?

Tersy aims to pair simple, readable code with native performance. It’s designed
for developers who want to ship software without taking on the complexity
of C, C++, or Rust.

Local type inference keeps everyday code short. Explicit function signatures
make it easy to see what goes in and what comes back. Single ownership helps
the compiler catch mistakes like using a value after moving it. The goal is
to help you ship faster and more safely while keeping runtime overhead low.

## A first look

<img align="right" src="https://tersy.org/docs/assets/computer.png" width="156" alt="Pixel art of a desktop computer running a terminal">

Tersy infers local types and makes function signatures explicit. In this
example, `square` takes and returns an integer. The compiler infers the
type of `total` from its initial value.

```tersy
fn square(n:int) -> int
    return n*n
end

fn main()
    # Add the squares of three numbers.
    def total = 0
    for n in [2,3,4]
        total = total+square(n)
    end
    print("Total: {total}")
end
```

The [example](examples/squares.ty) prints `Total: 29`.

## How Tersy works

| Feature | What it means for your code |
| --- | --- |
| [Ownership](https://tersy.org/docs/ownership.html) | Each object has one owner. Use `take` to move it or `copy` to edit an independent version. |
| [Error handling](https://tersy.org/docs/errors.html) | The compiler tracks which calls can fail. Use `try` to pass an error to the caller or `else` to handle it locally. |
| [Parallel execution](https://tersy.org/docs/parallel.html) | Group independent tasks in a `parallel` block. Their results become available together at `end`. |
| [Native compilation](https://tersy.org/docs/cli.html) | The compiler is written in Tersy and produces executables directly, without a separate assembler or linker. |

## Get started

Choose a [compiler archive](https://github.com/tersy-org/tersy/releases) for
your platform and extract it. The [examples](examples/) are included in this
repository. Run the commands below from the repository root, adjusting the
compiler path if you extracted it elsewhere.

### Linux x86-64

Keep the `tersy` launcher beside its `stage3` binary. To use the launcher
in a fresh source checkout, [build the compiler](#build-from-source) first.

```sh
./tersy check examples/squares.ty
./tersy run examples/squares.ty
./tersy run examples/number.ty examples/number.txt
```

### Windows x86-64 and macOS ARM64

The native compiler supports `check` and `build`. Run the resulting
executable directly.

**Windows PowerShell**

```powershell
.\tersy.exe build examples/squares.ty squares.exe
.\squares.exe
```

**macOS**

```sh
./tersy build examples/squares.ty squares
./squares
```

### Cross-compile from Linux

```sh
./tersy build --target windows-amd64 examples/users.ty users.exe
./tersy build --target darwin-arm64 examples/users.ty users.mac
```

The output path is optional. If a file already exists at the chosen path,
`build` stops to avoid overwriting it.

## Build from source

On Linux x86-64, install a C++17 compiler such as GCC and the usual shell
utilities, including awk, cmp and sha256sum. No existing Tersy installation
or binary download is required.

```sh
./setup.sh
./tersy run examples/squares.ty
```

Set `CXX` to select another C++ compiler, for example `CXX=g++ ./setup.sh`.
Run setup again after editing the [compiler](compiler/) or [runtime](runtime/).

### How the first build works

1. A small [C++17 translator](bootstrap/stage0.cpp) reads the subset of
   Tersy used by the compiler and emits C++. The host compiler builds that
   code with the [Linux runtime primitives](bootstrap/host.hpp).
2. This temporary compiler builds the same Tersy sources into a native
   stage-one compiler. Two further builds run entirely in Tersy.
3. Setup compares all three native binaries byte for byte before installing
   the final one at `bootstrap/linux-amd64`. The launcher uses this binary
   for everyday builds. Temporary C++ files are removed.

The translator handles trusted compiler sources only. If you introduce a
new language feature into the compiler itself, extend the translator first
and run `./tests/bootstrap.sh` to check a clean build.

<details>
<summary><strong>Rebuild and verify the compiler</strong></summary>

Run the native tests and build all three targets.

```sh
./tests/native.sh
./bootstrap.sh --all
```

The bootstrap script prints the path to a fresh build directory. From
that directory, build one more stage and compare it with the previous one.

```sh
./stage3 bootstrap compiler.ty stage4
cmp stage3 stage4
```

**Use bootstrap only with trusted compiler sources.** It enables private
runtime operations. Use `check`, `build`, and `run` for ordinary programs.

</details>

## Manual builds and releases

In GitHub Actions, run **Native compiler tests** to build and test all three
targets without publishing. For a public build, run **Tersy compiler prerelease**
with a version like 0.2.0-rc.1 or **Tersy compiler release** with a version
like 0.2.0 on main. Both workflows rerun the native tests, verify SHA256SUMS,
and create the matching GitHub tag and release. Pushes do not trigger builds.

## License

[Apache License 2.0](LICENSE)
