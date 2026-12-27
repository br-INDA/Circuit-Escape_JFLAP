"""automata.py - the DFAs behind Circuit Escape (shared by the game and make_jff.py).
Each DFA is a partial transition table; any missing move goes to the trap state DEAD (qD)."""
DEAD = "qD"


class DFA:
    def __init__(self, name, alphabet, start, accepting, delta, language, layout, has_dead=True):
        self.name, self.alphabet, self.start = name, tuple(alphabet), start
        self.accepting, self.delta, self.language = set(accepting), dict(delta), language
        self.layout, self.has_dead = layout, has_dead      # layout: state -> (u, v) in 0..1

    def step(self, s, a):
        return DEAD if s == DEAD else self.delta.get((s, a), DEAD)

    def live_edges(self):
        return [(s, a, t) for (s, a), t in self.delta.items() if t != DEAD]

    def run(self, w):
        path = [self.start]
        for c in w:
            path.append(self.step(path[-1], c))
            if path[-1] == DEAD:
                break
        return path

    def accepts(self, w):
        return self.run(w)[-1] in self.accepting

    def full_table(self):
        """Complete transition function (missing moves -> qD) - what JFLAP gets."""
        states = list(self.layout) + [DEAD]
        return {(s, a): self.step(s, a) for s in states for a in self.alphabet}


# Mission 1: R B Y G
DFA_WIRES = DFA("wires", "RBYG", "q0", {"q4"},
                {("q0", "R"): "q1", ("q1", "B"): "q2", ("q2", "Y"): "q3", ("q3", "G"): "q4"},
                "R B Y G  (cables in exactly this order)",
                {f"q{i}": (i / 4, 0.5) for i in range(5)})

# Mission 2: A (B+ L)^3 C
DFA_REACTOR = DFA("reactor", "ABLC", "q0", {"q8"},
                  {("q0", "A"): "q1", ("q1", "B"): "q2", ("q2", "B"): "q2", ("q2", "L"): "q3",
                   ("q3", "B"): "q4", ("q4", "B"): "q4", ("q4", "L"): "q5",
                   ("q5", "B"): "q6", ("q6", "B"): "q6", ("q6", "L"): "q7", ("q7", "C"): "q8"},
                  "A (B+ L)^3 C   (B+ = one or more B)",
                  {"q0": (0, .1), "q1": (.28, .1), "q2": (.56, .1), "q3": (.86, .1), "q4": (1, .55),
                   "q5": (.7, .55), "q6": (.4, .55), "q7": (.1, .55), "q8": (.1, 1)})

# Mission 3: starts with 1  AND  no "00"  AND  ends with 101  AND  odd number of 1s
# (product of 4 simple DFAs, minimised).  State = (KMP state of "101", parity of 1s)
#   q1=(1,odd) q2=(1,even) q3=(10,odd) q4=(10,even) q5=(101,odd)=ACCEPT q6=(101,even)
DFA_BOMB = DFA("bomb", "01", "q0", {"q5"},
               {("q0", "1"): "q1",
                ("q1", "1"): "q2", ("q1", "0"): "q3", ("q2", "1"): "q1", ("q2", "0"): "q4",
                ("q3", "1"): "q6", ("q4", "1"): "q5",
                ("q5", "1"): "q2", ("q5", "0"): "q3", ("q6", "1"): "q1", ("q6", "0"): "q4"},
               "starts 1 & no 00 & ends 101 & odd #1s",
               {"q0": (0, .5), "q1": (.25, .15), "q2": (.25, .85), "q3": (.58, 0), "q4": (.58, 1),
                "q5": (.92, .62), "q6": (.92, .2)})

TESTS = ([("M1", DFA_WIRES, w) for w in ("RBYG", "RBGY", "BRYG")] +
         [("M2", DFA_REACTOR, w) for w in ("ABLBLBLC", "ABBLBBLBLC", "ABLBLC", "ALBLBLBC", "ABLBLBLCC")] +
         [("M3", DFA_BOMB, w) for w in ("1101", "10101", "111101", "101", "0101", "11001", "1011", "")])
