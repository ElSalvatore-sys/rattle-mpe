// SPDX-License-Identifier: Apache-2.0
// use [all|own|none|other]: Swift, by the module maps that the build wrote. `-D SECOND` uses the second library too.
import first
#if SECOND
import second
#endif

let how = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "all"
var status: Int32 = 0
if how == "all" {
    status = rattle_library_init()
} else if how == "own" {
    status = first_library_init()
    #if SECOND
    if status == 0 { status = second_library_init() }
    #endif
} else if how == "other" {
    status = first_library_init()
}
precondition(status == 0)
precondition(first_add(41) == 42)
#if SECOND
precondition(second_add(1) == 101)
#endif
print("ok")
