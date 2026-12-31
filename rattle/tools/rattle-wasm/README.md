# rattle-wasm: Rattle programs as WebAssembly

[Try it in your browser](https://punnerud.github.io/rattle-mpe/).

**Experimental, not verified.** Nothing here says that a module does what its source says: not the generator, not the
files that run it, and not the library's MIR, which is made without checking any contract. It is no part of
[M7](../../docs/STATUS.md), and the command never runs `rattle verdict`.

```sh
brew install punnerud/rattle/rattle-macos node
git clone --depth 1 https://github.com/punnerud/rattle-mpe
cd rattle-mpe/rattle/tools/rattle-wasm
./rattle-wasm run example/main.rt                                        # build and run under Node
./rattle-wasm build example/main.rt -o main.wasm --html main.html        # a module, and a page to open
```

It runs from a checkout. It isn't part of the Homebrew package or the Python package.

## The command

```
rattle-wasm build PROGRAM [-o FILE.wasm] [--html PAGE.html] [--verbose]
rattle-wasm run [--dir FOLDER]... PROGRAM [ARGUMENT...]
rattle-wasm --help
```

`PROGRAM` is one `.rt` file over the standard library, or a `.crates` file with a line `NAME ROOT [DEPENDENCY...]`
for each crate, the program last, as for [rattle-mac](../rattle-mac/README.md). Rust and C crates are refused.

The first build makes two things and keeps them in `~/Library/Caches/rattle-wasm` (`~/.cache/rattle-wasm` on Linux, or
`RATTLE_WASM_CACHE`): the generator, built by your compiler, and the library's MIR. That took about 3 minutes on a recent Mac. Both are made again when the compiler or their sources change. Old ones aren't removed.
The compiler is `rattle` on `PATH`, or `RATTLE_BIN`.

The program's MIR is made for x86-64 Linux, so the system calls of `std` become imports of the module, which
[the host files](../../third_party/rattle-wasm/host) answer. Every module has a custom section `rattle-wasm` with the
text `experimental, not verified`.

## What works, and what is refused

Programs that compute, use the heap, print, panic, read their input, arguments and environment, and use files. Files
are kept in the host's memory: `--dir` reads a folder in, and nothing is written back to disk.

A program that uses any of the following is **refused when the module is built**, with each function and the reason:

- threads
- sockets, signals, and every other system call that the host doesn't have
- `extern "C"` and `extern "Rust"` functions, and Rust and C crates

Limits:

- **Memory is at most 4 GiB** (WebAssembly's 32-bit memory). `usize` stays 64 bits, and an address or a length above
  4 GiB stops the program.
- A panic ends with the same status as on the Mac and prints the same message, and then one more line on standard
  error, `rattle-wasm: aborted: abort`.
- The page of `--html` has no standard input and no terminal, can't sleep, and starts with no arguments. It runs on the
  page's own thread, so a long program freezes the page until it ends.

## The compiler in a browser

[The page](https://punnerud.github.io/rattle-mpe/) also compiles what is typed into it. **Experimental, not verified.**
[`browser/`](browser) builds the compiler and the generator as modules. The compiler is the single-threaded
`compiler/cli/bootstrap`. Its copy of `compiler/pool` starts no threads; nothing else differs. From this folder:

```sh
(cd ../../../antt && cargo build --release -p antt)   # prints one of the compiler's crates
ANTT=$PWD/../../../antt/target/release/antt python3 browser/build.py COMPILER
python3 site/build.py --compiler COMPILER --out SITE
node site/test.mjs SITE WORK chrome firefox webkit
```

- The browser fetches the compiler, about 10 MB, when one first presses the button.
- What is typed is compiled as a `.rs` file, the Rust dialect, so an overflow or an index out of bounds stops the program:
  in a `.rt` file they are proof obligations, and nothing in the page proves anything.
- The page refuses the word `unsafe` wherever it stands. Threads, sockets and signals are refused by the generator.

The job `page` of [the workflow](../../../.github/workflows/rattle-wasm.yml) builds the published folder and tries it in
Chrome and Firefox. `browser/node.mjs` compiles and runs one program with the same modules under Node.

## How it is tested

`test.py` builds every `program_test` of `tests/first_programs` and `tests/programs` with the command, runs each
module under Node, and compares status and output with what the test's `BUILD.bazel` declares. With `--mac` it also
builds each program natively with `rattle-mac` and compares with that. [`expected.tsv`](expected.tsv) has one row for
each test. The script fails if an answer is wrong, if a module isn't built for another reason than a refusal, or if a
row is worse than the table says. It also checks the command's first line, the custom section and the page.

The last run, on 2026-12-26, was on arm64 macOS with `--mac`, the Homebrew compiler 2026.12.23.3, Node 26 and
headless Google Chrome, without network access:

| Of 144 program tests | |
|---|---|
| Same status and output | 109 |
| Refused: threads | 28 |
| Refused: system calls that the host doesn't have (sockets and others) | 6 |
| Refused: signals and threads | 1 |
| Wrong answer | 0 |

The example's page showed the expected output in Chrome. It hasn't been tried in Safari or Firefox.

The workflow `rattle-wasm.yml` runs the same test on x86-64 Linux, without `--mac`, with the `stage2` compiler that
other workflows start from. Its first run, on 2026-12-26, gave the same table.

```sh
python3 test.py --mac          # everything, on a Mac
python3 test.py tests/programs/vec/app       # one test
python3 test.py --write-table  # after a change that moves rows
```

## Credit

The generator and the files that run a module are those of [RattleForge](https://github.com/raysaeed/RattleForge)
(`tools/rattle-wasm`, commit `c0fd74f`), which has them from [mikamika06/rattle-wasm](https://github.com/mikamika06/rattle-wasm);
the reuse of freed memory is by [midagedev](https://github.com/midagedev). Apache-2.0. What is changed here, and their
notices, are in [third_party/rattle-wasm](../../third_party/rattle-wasm/README.md).
