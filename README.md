# JFLAP part (10 marks) - Circuit Escape

Files: `jflap/mission1_wires.jff`, `mission2_reactor.jff`, `mission3_bomb.jff` + `*_tests.txt`
(regenerate any time with `python3 make_jff.py`; the same tables drive the game, so game = JFLAP).

## Rubric -> what to show
| Marks | Rubric item | What to do |
|---|---|---|
| 3 (CO3) | Problem description & automata design | Open each .jff. Explain alphabet, states, qD trap. Mission 3 = intersection of 4 simple DFAs (starts 1, no 00, ends 101, odd #1s), minimised to 7 states + trap. State = (progress through "101", parity of 1s). |
| 4 (CO4) | Testing valid/invalid strings | JFLAP: **Input > Multiple Run** > *Load Inputs* > pick `*_tests.txt` > Run Inputs. Screenshot the Accept/Reject table. (The game's DFA TEST LAB screen shows the same table: press TAB on the win screen.) Also **Input > Step by State** for one accepted and one rejected string. |
| 3 (CO1) | Justification / viva | See Q&A below. |

## Extra JFLAP features worth demoing (cheap, impressive)
- **Convert > Minimize DFA** on mission3 -> shows it is already minimal.
- **Convert > Convert FA to RE** on mission1/2 -> mission 2 gives A(B+L)^3 C style RE.
- **Test > Highlight Nondeterminism** -> nothing highlighted = it is a real DFA (complete, 1 move per symbol).

## Test table (all verified)
| Mission | String | Result | Why |
|---|---|---|---|
| 1 | RBYG | accept | correct order |
| 1 | RBGY / BRYG | reject | wrong order -> qD |
| 2 | ABLBLBLC, ABBLBBLBLC | accept | A (B+ L)^3 C |
| 2 | ABLBLC | reject | seal after 2 charges -> qD |
| 2 | ALBLBLBC | reject | lever before calibrating |
| 2 | ABLBLBLCC | reject | extra symbol after final state |
| 3 | 1101, 10101, 111101 | accept | all 4 rules hold |
| 3 | 101 | reject | even number of 1s (ends in non-accepting q6) |
| 3 | 0101 | reject | starts with 0 |
| 3 | 11001 | reject | contains 00 |
| 3 | 1011 | reject | does not end in 101 |
| 3 | (empty) | reject | q0 not accepting |

## Viva Q&A
- **Why a DFA?** Fixed finite memory, one move per symbol, deterministic; every wrong move has a defined trap state (qD) = explosion.
- **Why 7 states in Mission 3?** Need to remember (a) how much of "101" the suffix matches (3 options once started) and (b) parity of 1s (2 options) -> 3x2 = 6, plus start q0. "00" and a leading 0 go to qD.
- **How did you build it?** Product (intersection) construction of 4 small DFAs, then minimised. Regular languages are closed under intersection.
- **Limitation (CO4)?** A DFA cannot count unboundedly: "equal 0s and 1s" is not regular (pumping lemma) -> needs a PDA. Mission 2's "exactly 3" is fine because 3 is fixed.
- **NFA?** Could write "ends 101" as a 4-state NFA; subset construction gives the DFA part used here.
