"""make_jff.py - exports every game DFA to JFLAP (.jff) + a test-string file for Input > Multiple Run.
Run:  python3 make_jff.py      ->  jflap/mission1_wires.jff ... jflap/mission3_bomb_tests.txt"""
import os
from automata import DEAD, DFA_WIRES, DFA_REACTOR, DFA_BOMB, TESTS


def to_jff(dfa):
    states = list(dfa.layout) + [DEAD]
    ids = {s: i for i, s in enumerate(states)}
    pos = {s: (70 + u * 760, 70 + v * 380) for s, (u, v) in dfa.layout.items()}
    pos[DEAD] = (900, 500)
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>', "<structure>", "\t<type>fa</type>", "\t<automaton>"]
    for s in states:
        x, y = pos[s]
        tag = ("<initial/>" if s == dfa.start else "") + ("<final/>" if s in dfa.accepting else "")
        out.append(f'\t\t<state id="{ids[s]}" name="{s}"><x>{x:.1f}</x><y>{y:.1f}</y>{tag}</state>')
    for (s, a), t in dfa.full_table().items():
        out.append(f"\t\t<transition><from>{ids[s]}</from><to>{ids[t]}</to><read>{a}</read></transition>")
    out += ["\t</automaton>", "</structure>"]
    return "\n".join(out)


if __name__ == "__main__":
    os.makedirs("jflap", exist_ok=True)
    for n, (name, dfa) in enumerate([("wires", DFA_WIRES), ("reactor", DFA_REACTOR), ("bomb", DFA_BOMB)], 1):
        open(f"jflap/mission{n}_{name}.jff", "w").write(to_jff(dfa))
        # JFLAP's Multiple Run: first line of the file is the first test string (an empty string = blank line)
        open(f"jflap/mission{n}_{name}_tests.txt", "w").write(
            "\n".join(w for m, d, w in TESTS if d is dfa) + "\n")
    print("written to ./jflap")
