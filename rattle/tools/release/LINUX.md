# Rattle MPE on Linux

A **research preview** for x86-64 Ubuntu and Debian, and other x86-64 Linux by the script below. It is a port of
[Anthropic's Rattle](https://github.com/anthropics/rattle): a Rust-like language whose contracts are checked by the AnTT
prover before the program is built.

You need an x86-64 processor with **AVX2** (Intel from 2013, AMD from 2015; in a virtual machine, pass the host's
processor through) and a few GB of disk. On a processor without AVX2 the commands say so and stop. There is no build
for ARM Linux.

## Install

Take `rattle-mpe_VERSION_amd64.deb` from the [releases](https://github.com/punnerud/rattle-mpe/releases), compare its
sha256 with the one beside it, and install it with apt:

```sh
sha256sum -c rattle-mpe_VERSION_amd64.deb.sha256
sudo apt install ./rattle-mpe_VERSION_amd64.deb
```

The package is `rattle-mpe` (Debian's `r-cran-rattle` is something else). It puts its files in
`/usr/lib/rattle-mpe` and the commands `rattle`, `rattle-linux` and `rattle-prove` in `/usr/bin`. It runs no script
of its own as root.

Without apt or without root, the script installs into `~/.local`. Read it before you run it, as with any script from the
net: `curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | less`.

```sh
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh
```

It fetches one archive from the project's GitHub release over https, checks it against the sha256 written in the script,
and never uses sudo or edits your shell's start files. `sh -s -- --help` lists `--version`, `--prefix` and
`--uninstall`. `--prove` also needs `bash`, `perl` and `awk`, which the script looks for.

## A first program

```sh
echo 'fn main() -> u8 { println!("Hello, world!"); 0 }' > hello.rt
rattle-linux hello.rt -o hello
./hello
```

This checks no contract and no proof. **Without `--prove`, nobody checks what the language asks you to prove**, and even
safe code can corrupt memory.

## A proved program

The package has an example with a contract: a library's function takes only numbers below 42, and the program calls it.

```sh
cp -r /usr/lib/rattle-mpe/rattle/tools/linux/example . && cd example     # by the script: ~/.local/share/rattle-mpe/VERSION/rattle/...
printf '%s\n' 'mylib mylib std' 'app app std mylib' > app.crates
rattle-linux app.crates --prove -o next
./next; echo $?                                                          # 42
sed -i 's/next(41)/next(42)/' app/src/main.rt
rattle-linux app.crates --prove -o next                                  # refused: the call breaks the contract
```

A `.crates` file has a line for each crate, dependencies first: name, root file or folder, and dependencies. The last is
the program. A crate's folder holds `src/`, and `proofs/`, `specs/` and `lemmas/` beside it. The language is described
in [the guide](https://github.com/punnerud/rattle-mpe/blob/main/rattle/docs/GUIDE.md).

## The standard library's proof results come with the package

Proving the standard library takes hours and several GB. The package therefore holds its results, made by our release
workflow with the same compiler, sources and target, and **`--prove` trusts them by default: your machine does not check
them again**. A result is taken only under the same key, a hash of the compiler, the step's options and the sources. If
any of these differs, the crate is proved on your machine instead, into `~/.cache/rattle-prove`.

To trust none of them and prove everything yourself:

```sh
rattle-linux app.crates --prove --without-shipped-proofs -o next     # hours; give it 16 GB of memory
```

## Which compiler this is

`/usr/share/doc/rattle-mpe/BUILDINFO` names the commit, the compiler's sha256 and whether everything was built in one
run. The compiler is built from that commit by an older `rattle` of ours (the seed, also named there): it is stage 2 of
the self-hosting chain. **It was not built by the original's `bootstrap.sh` from nothing**, and it is not the final,
optimized stage of that chain. The compiler itself is not verified: it links AnTT and was built without checking proofs.

## What is proved, and what is not

For a program built with `--prove`, each crate and the library crates it uses meet their contracts, and their MIR (the
compiler's intermediate form) has no undefined behaviour; the original's backend theorem carries that to the executable
for programs without foreign code. You trust AnTT, the front end that turns source into MIR, the model of the x86
processor and of Linux's system calls, and the shipped results above.
[The threat model](https://github.com/punnerud/rattle-mpe/blob/main/rattle/docs/THREAT_MODEL.md) lists the trusted base
and known holes. A proved program can still stop by running out of stack or heap.

Parts of the library are **not proved**. A module named `*-unproved` is proved only as far as other code uses it: in
`core` (`any-outline`, `mem`, `object`, `slice-disjoint`), `alloc` (`alloc`, `object`, `vec`) and `std` (`error`,
`object`, `rc-object-counts`, `string`, `sync-arc-object-counts`).

**This project's own proof work is on ARM64 and macOS, not on x86-64.** The x86-64 side is the original's, as our
changes to the shared compiler and library leave it. What was run for this package:

- run again: the proofs of the standard library's crates (in the release's workflow), and the example above, which is
  proved, run and refused in clean containers;
- **not** run again for this package: the compiler's and the backend's own proofs, the original's bootstrap and its
  independent recheck of the backend's proofs, and the original's test suite.

`rattle-linux` builds programs of Rattle crates only. Calls to Rust or C need the steps of `rattle --help`.

## Remove

```sh
sudo apt remove rattle-mpe
```

or, after the script, `curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh -s -- --uninstall`. Your proof
cache stays in `~/.cache/rattle-prove`; delete the folder to free it.

## License

Apache-2.0. `LICENSE`, `NOTICE` and the notices of everything linked into the compiler are in
`/usr/share/doc/rattle-mpe/`.
