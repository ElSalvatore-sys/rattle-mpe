# Theorems that aren't checked on ARM64

These crates have code and rest on a file that the port changes, and no `prove.py` checks their theorem for ARM64. The original's theorem
about the same crate is for x86-64, where our checks run it. The right column says what isn't known on ARM64 because of it. It is written
from each crate's own description. The work belongs to [M7.8](../../../docs/STATUS.md).

`ci_proofs.py unchecked` fails if such a crate isn't named here, or if one that is named has got its check.

## Premises that the checked theorems take

The theorems of the compiler's crates that are checked here, `mac_objects`' among them, take premises about hidden fields of the
compiler's own library types: the reader of a type's private fields, and proofs that it agrees with what the type owns. They are
about the compiler, not about the program that it compiles. Each is proved in the theorem of the crate that owns the type, and
nobody has put these parts together on ARM64 yet: the original's verdict for the compiler does, and none is made for ARM64.
It is M7.8's work.

## Threads and Quick's and O3's code: no step of its own is missing

Read from the statements, not run. A pass's `Refinement` (`codegen/optimizing/run/specs/Run.antt`) is one sequential run, with
memory equal at calls. It is a middle step, not what is claimed of a function.

- The refinement is applied under the rights that MIR has so far. `held_at`
  (`codegen/common/interface/specs/Lowered.antt`) makes an address writable where `is_writable memory touched` holds, readable
  where `may_read` does, and otherwise unmapped, and `explains` in `codegen/common/refinement/lemmas/Following.antt` holds for
  any rights that include these.
- `touched` is what MIR has accessed since it last synchronized: at a call, an atomic, a fence, a thread local or a cast from an
  integer to a pointer. `is_writable` is the thread's own memory, or bytes that MIR has written since then, and `is_readable`
  adds those that it has accessed, read-only blocks and the image (`refinement/function/src/Operations.antt`).
- So the code may add a load only of a byte that MIR has accessed, and add and undo a store only where MIR has written. Another
  thread that conflicted would race, and a verified program has no race (`refinement/function/src/Simulation.antt`).
- The result for a function is `Simulation`, which is what `Implements` asks, for O3 and for Quick
  (`codegen/quick/stages/specs/Stages.antt`, `RunsDirectly`). The original's `ThreadsAreCorrect`
  (`refinement/threads/src/Theorem.antt`) takes `Implements` of each function and a safe source.
- On ARM64 the chain is `arm64_implements` and `follows` (`compiler/backend/arm64/theorems`), then
  `compiler/backend/arm64/order`. Its premise is what the linked objects hold, whichever generator wrote it.

What is missing for a Mac program is the same for all three generators: its objects are stated with macOS's table of calls and
`arm64_implements` takes Linux's (M7.5, M7.8), and M7.4's open items.

## Passes on MIR. These come first, as they change every program

| Crate | What isn't known |
| --- | --- |
| `specialized` | that an executable of the specialized program is one of the program as written |

The other passes are checked by `quick/prove.py`, as what a Mac's `-O3` build rests on. `inlined`, `recurred`, `pruned`,
`one_thread` and `rewrite_theory` are checked in part: their theorems that join a pass to an x86-64 executable are left out
(`compiler/backend/arm64/quick/left_out.tsv`). What the passes keep for a Mac program is said by `mac_objects`' theorem.

## The build

| Crate | What isn't known |
| --- | --- |
| `backend` | that the stages put together, from a program's MIR to its executable, give an executable of that program. Its statement is about an x86-64 process on Linux |
| `specializing` | that Quick's build of a proved program (specialize, compile, link) meets its contract |
| `beside`, `assembled` | what a program with code from outside MIR, such as an `asm fn`, does |
| `objects` | only that its functions meet their contracts. It serves builds with no verdict, and the original says that no theorem covers the code it writes |

## Commands

| Crate | What isn't known |
| --- | --- |
| `link_versions` | that an unproved link refuses objects compiled against other interfaces |
| `rattle`, `driver`, `cli`, `prover` | that the commands' own functions meet their contracts when they run on ARM64. What is proved of a program is checked by AnTT, not by these |

## Theory

| Crate | What isn't known |
| --- | --- |
| `assembly_theory`, `x64_routines`, `x64_assembly` | nothing that an ARM64 program uses today: they are about `asm fn`s of x86-64, and a program with one is refused for ARM64. If ARM64 gets them, `x64_assembly` needs its theorem |
| `x64_performs`, `x86_processor`, `linux` | that what these say of x86-64's processor and of a process on Linux still holds with our `x64`, whose arithmetic on floats gives ARM64's NaN and not x86's. None of `prove.py`'s three lists for ARM64 reads them |

## Calls by name on a Mac

The theorem about a whole program that calls by name (`named_program_follows`, `arm64/darwin/lemmas/NamedProgram.antt`)
is proved for one thread, under premises that no theorem about a built program meets yet: the table at its head says who
is to meet each. That the runtime's `report` is the 37 words that are proved (`NamedReport.antt`) is read off a built
program and not shown. Proved, for the routines that call by name: `report` (`NamedReport.antt`), where libSystem
answers as `IsReporting` says; `read`, `write` and `exit` whole (`NamedMoves.antt`, `NamedExit.antt` of `arm64/darwin/lemmas`), where libSystem behaves
as `IsDarwin` says and answers as `IsAssumedBeyond` does; and a covered row's call (`NamedRows.antt`), where it behaves
as `Behaves` says and there is room for its function. The theorem of the Darwin wrappers
(`program_follows`) is about a start and routines that the compiler doesn't build. So are the theorems of the programs that
are linked with them in `arm64/darwin/lemmas` (`*Whole.antt`) and those of `arm64/theorems` that rest on `Tabled.antt`: they
speak of programs made by hand, with an earlier runtime, and no program that the compiler builds today is one of them.

`named_program_follows` takes what is assumed of macOS over its host's kernel, and no theorem gives such a host. The
assumptions are false of macOS for a host that tells failures with Linux's numbers, as `program_follows`'s does (EAGAIN
is 35 on macOS and 11 there). `IsReporting` also needs a host that tells every failed report as `EIO`. Until such a host
is defined, the theorem says nothing about a Mac for a program whose calls can fail.

Left out too:

- Which error a failed `report` had: MIR is told `EIO` for every one.
- `readv`, `writev` and the other vectored calls, `sendmsg` and `recvmsg`: their memory is that of a list's buffers,
  which a row's kinds don't say.
- `pread` of no bytes at offset 0: what is assumed of `_pread` there calls it a `read` with no room, so the row's
  assumption can't stand beside it.

## What macOS does that no row says

macOS guards some descriptors that its own libraries open. `close` on one, or `dup2` onto one, stops the program. The rows of both
say only what a call that comes back gives.

## What has been accepted by hand on ARM64

No script checks these, so they stay in the tables above. On 25 December 2026 their theorems were accepted on the ARM64 tree
(`over/`), with the proof store (not from nothing), after `beside` was taken out of the dependencies for the trial: its source
names what an x86-64 executable is.

- `driver`, `prover`, `link_versions`: whole.
- In part, with these modules left out: `specialized` (`Driver`, `Lemmas.Linking`, `Lemmas.Theorem`, and of `Lemmas.Items`:
  `Copies`, `Holding`, `Reaching`, `Specializing`, `Theorem`). What is left out is what composes the pass with the theorem about
  an x86-64 executable, so no chain from it to an ARM64 program follows from this.

## What the generators' note says

`verdict -O3` for macOS prints how many functions came from O3, from Quick and from the baseline. The function that prints
is `#[unconfined]`: it takes the three numbers and returns nothing, so neither the objects nor the verdict depend on it.

## What a macOS verdict says that isn't macOS

A verdict for `aarch64-macos` reads `IsVerified x86_64 limits macos_calls linux_loader code main guarantee`. Only the table of
calls is macOS's in it.

| Part | What isn't known |
| --- | --- |
| Page size | `x86_64` has 4096 bytes and a Mac 16384, so the statement allows unmapping or remapping a part aligned to 4096, which macOS doesn't do as stated |
| Past a mapping | nothing promises a fault: an access past a mapping's end, or in an unmapped part, is a fault of the MIR, which a verified program is proved never to make, and the theorem says nothing of what the machine does there. A part that a program unmaps is so no guard page on a Mac, and the statement never said that it was |
| Target | the fix is an `aarch64_macos` target through the backend's proofs, which rewrite the target to `x86_64` in many places (237 by roscopeco's count). Not done |
| Loader | nothing `linux_loader` says is false of macOS's data, but the claim it makes about the start is proved for Linux's start. On a Mac a reader has to trust the start, which this verdict doesn't cover: a `macos_loader` of its own isn't written |
| Executable | the theorem is about MIR. The executable comes from the runtime and, per function, from the baseline generator or, with `-O3`, from O3, Quick or the baseline |
