// SPDX-License-Identifier: Apache-2.0

//! The ids of types, through generic code. Each of its recipes has the two halves of a distance to another, which the
//! Mach-O object writer once refused as references that overlap.

use std::any::Any;
use std::any::TypeId;

fn same<T: Any, U: Any>() -> bool {
    TypeId::of::<T>() == TypeId::of::<U>()
}

fn main() {
    let value: &dyn Any = &7u32;
    println!("{} {} {}", same::<u32, u32>(), same::<u32, i32>(), value.is::<u32>());
}
