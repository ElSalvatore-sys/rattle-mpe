# SPDX-License-Identifier: Apache-2.0
"""use.py all|own|none|other FIRST [SECOND]: opens the libraries with dlopen and finds the calls with dlsym."""
import ctypes
import sys


def function(library, name, result, *arguments):
    found = library[name]
    found.restype = result
    found.argtypes = arguments
    return found


how, paths = sys.argv[1], sys.argv[2:]
libraries = [ctypes.CDLL(path) for path in paths]
names = ["first", "second"][: len(libraries)]
if how == "all":
    assert function(libraries[0], "rattle_library_init", ctypes.c_int)() == 0
elif how in ("own", "other"):
    started = 1 if how == "other" else len(libraries)
    for name, library in list(zip(names, libraries))[:started]:
        assert function(library, f"{name}_library_init", ctypes.c_int)() == 0
for name, library, given, answer in zip(names, libraries, (41, 1), (42, 101)):
    add = function(library, f"{name}_add", ctypes.c_uint64, ctypes.c_uint64)
    assert add(given) == answer
print("ok")
