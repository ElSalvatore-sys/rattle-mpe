# Our processor model against someone else's recordings

Every ARM64 proof here trusts `compiler/backend/arm64/model`, which says what each instruction does. This folder runs
that model on 1,024 function calls that an independent project,
[ethaenall/a64-crosscheck](https://github.com/ethaenall/a64-crosscheck), recorded on an Apple processor. All 1,024 agree.

The recordings are theirs, and we ran the comparison. It isn't a review of our proofs by them.

To check it yourself, from the top of the repository, with Rust's Cargo:

```sh
(cd antt && cargo build --release -p antt)
antt/target/release/antt check rattle/tools/arm64-model-cases
```

`python3 generate.py` writes `src` again from `recording.json`.

- The recording holds x0, x1 and the flags. The other values that a case names are ours, as `generate.py` says.
- The calls use 16 of the model's 153 forms of instruction ([the rest](untouched.md)). Our own hardware test,
  `hardware` in `compiler/backend/arm64/prove.py`, draws from all 153 and compares them with a Mac.
- It's a test, not a proof, and it uses AnTT's native numbers, which are trusted.
