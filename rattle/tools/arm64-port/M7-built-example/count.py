#!/usr/bin/env python3
# How long a schedule of turns of a built program would have to be to reach a thread's start and go on.
#   python3 count.py PROGRAM
# PROGRAM is thread.rt beside this file, built with the baseline generator (rattle-prove --baseline). It runs the
# file's words in emulate.py, which answers libSystem's calls itself, and counts the steps. A measurement, no proof.
# It also prints the word at `main`'s place (the first word of the text, where the start jumps to), for the premise of
# `TurnsMeet.EveryChoice.first`: no stand-in (a stub's first word is 0x100000B0, and `main` is at no stub) and an
# instruction (the store of `main`'s first push). A check of one file by a script, no proof.
import os, sys, tempfile
import emulate

def main():
    path = sys.argv[1]
    start = emulate.Machine(path).file.segments
    text = [s for s in start if s[0] == '__RATTLE_TEXT'][0][1]
    word = emulate.Machine(path).file.word(text)
    print("the word at main's place %x: %08x" % (text, word))
    assert word != 0x100000B0, "main's place holds a stub's first word"
    # STUR (64-bit): the only shape of a first word that this check knows; another one is to be looked at by hand.
    assert word & 0xFFE00C00 == 0xF8000000, "main's first word isn't a STUR: look at it"
    with tempfile.TemporaryDirectory() as folder:
        trace = os.path.join(folder, 'trace')
        emulate.run(path, trace)
        entered = spawned = False
        steps, thread, words = 0, 0, set()
        for line in open(trace):
            p = line.split()
            if p[0] == 'END':
                continue
            if p[1] == 'SPAWN':
                spawned = True
            if p[1] in ('CALL', 'SPAWN', 'SWITCH', 'EXIT', 'RETURNED'):
                continue
            if p[0] != '0':
                thread += 1
                continue
            entered = entered or int(p[1], 16) == text
            if entered and not spawned:
                steps += 1
                words.add(p[1])
    print('main: %d steps from the first word of the text to the call of pthread_create, over %d words' % (steps, len(words)))
    print('the new thread: %d steps to its end' % thread)

if __name__ == '__main__':
    main()
