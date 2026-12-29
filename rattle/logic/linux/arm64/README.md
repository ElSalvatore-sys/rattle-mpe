# Linux's calls on arm64

What differs from x86-64 in the numbers and names of Linux's calls. Nothing uses this yet: no target, runtime or
theorem imports it.

`logic/linux/calls` has the calls that a program may make, with x86-64's numbers. On arm64 no
number below 424 means the same call, and 36 of the 320 calls that the model knows don't exist.

| Module | What it has |
|---|---|
| `src/Numbers.antt` | arm64's number for 284 calls, and the 36 calls that only x86-64 has |
| `src/Instead.antt` | for each of the 29 missing calls that a program may make on x86-64, a call that does its work |
| `src/Open.antt` | four flags of `open` with arm64's bits, and `may_open` with arm64's `O_DIRECT` |
| `src/Proofs.antt` | what the tables compute to |

## What is proved

- No two calls share a number (`has_one_call_each`).
- Each of the model's 320 calls has a number or is in the list of missing ones, and not both (`covers_the_model`).
- Each row of `RattleLinux.Rows` has a call on arm64, or `instead` names one. That one is on arm64 too, and is itself
  a call that a program may make already (`each_row_has_a_way`).
- **`RattleLinux.SystemCalls.may_open` can't be used on arm64 as it is.** It refuses bit 0x4000, which is `O_DIRECT` on
  x86-64 and `O_DIRECTORY` on arm64. There it lets `O_DIRECT` through (`shared_test_allows_direct`) and refuses to open
  a directory (`shared_test_refuses_directory`). `Signatures.antt` has the same test, and `may_start` for `openat2` has
  a mask of such bits. Neither is changed here.

## What is assumed

That the numbers and flags are Linux's. They are copied from Linux 6.17. `tests/run.py` compares them.

Nothing here says that a call in `instead` does the same as the one that it stands for. Their arguments differ:

| Missing | Instead | What a caller has to change |
|---|---|---|
| `open`, `stat`, `access`, `readlink`, `unlink`, `mkdir`, `link`, `symlink`, `mknod`, `chmod`, `chown` | the call with `at` | pass `AT_FDCWD` for each path |
| `rename` | `renameat2` | pass `AT_FDCWD` twice, and no flags |
| `lstat`, `lchown` | `newfstatat`, `fchownat` | also pass `AT_SYMLINK_NOFOLLOW` |
| `rmdir` | `unlinkat` | also pass `AT_REMOVEDIR` |
| `utime`, `utimes`, `futimesat` | `utimensat` | give the times in nanoseconds |
| `pipe`, `eventfd`, `epoll_create`, `inotify_init` | `pipe2`, `eventfd2`, `epoll_create1`, `inotify_init1` | pass no flags. `epoll_create` also refuses a size of 0 |
| `dup2` | `dup3` | `dup3` refuses two equal descriptors, where `dup2` gives the descriptor back |
| `epoll_wait` | `epoll_pwait` | pass no signal mask |
| `poll`, `select` | `ppoll`, `pselect6` | give the timeout as a `timespec` |
| `getdents` | `getdents64` | read another layout |
| `time` | `clock_gettime` | read the seconds of `CLOCK_REALTIME` |
| `getpgrp` | `getpgid` | pass 0 |

Not here: the layouts of structs that differ (`stat`, `epoll_event`, `semid64_ds`), and how a call is made.

## Checking

From `rattle/`, once `build/call-table` is there:

```sh
antt check --no-cache logic/linux/arm64
ANTT=... CC=aarch64-linux-gnu-gcc python3 logic/linux/arm64/tests/run.py [scripts/syscall.tbl]
```

The second compares the tables with the kernel's headers for arm64, and with the kernel's own table if it is given. It
also tries wrong versions: the headers have to refuse three, and antt has to refuse nine, each at the theorem that it
breaks. It runs nothing on arm64.
