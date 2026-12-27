// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! How long a waiter looks before it sleeps.

// This is a `.rs` file only so that it can say `cfg(target_arch)`, which a `.rt` file can't.

/// How often `Condvar::wait` looks for a notice, once it has unlocked, before it counts itself as a sleeper and
/// sleeps. A notice that comes in that time costs no system call, neither there nor in the notifier. It bounds the
/// time that a waiter spins. A look is a load and a `spin_loop`, which on Apple's cores is `YIELD`, and that does
/// next to nothing: 2000 looks took 0.57 microseconds on an M3 Pro.
#[cfg(target_arch = "aarch64")]
pub(crate) const LOOKS: u32 = 2000;

/// On x86 `spin_loop` is `PAUSE`, many times longer, and no count has been measured on Linux. So it doesn't look.
#[cfg(not(target_arch = "aarch64"))]
pub(crate) const LOOKS: u32 = 0;
