"""
Circuit Escape - an FLA mini project (DFA-based puzzle game)
=============================================================
Story : A bomb is armed on a damaged spaceship. Rewire the power bus, recharge
        the reactor, then crack the final override code before the countdown ends.

Every mission is judged by a real DFA stored as a transition table (automata.py).
The same tables are exported to JFLAP by make_jff.py.

Rules : an invalid move or a rejected code = 1 STRIKE and -10 seconds.
        3 strikes on a mission (or the timer reaching 0) = the bomb explodes.

Missions
    1  Restore the Circuit : DRAG each cable to its matching terminal (mouse)
    2  Reactor Recharge    : search the room for clues, work the keypad (A/B/C) and
                             pull the LEVER (SPACE / L / click) the instant the
                             falling current overlaps the green target band
    3  Final Override      : LIGHTS OUT - flashlight (mouse) hunt for hidden-ink clues, then key in
                             the binary override code (0 / 1)

Keys    ENTER submit / continue   BACKSPACE clear   H hint (-5s)
        T reveal the full DFA map (-10s)   M mute   F11 fullscreen   ESC quit
Run:    python3 -m pip install pygame   then   python3 circuit_escape.py
"""
import sys
import math
import array
import random
import pygame

from automata import DEAD, DFA_WIRES, DFA_REACTOR, DFA_BOMB, TESTS

# --------------------------------------------------------------------------
# 1. CONSTANTS
# --------------------------------------------------------------------------
W, H = 1280, 720                       # logical canvas (16:9) - scaled to the display
RED, BLUE, YELLOW, GREEN = (220, 60, 60), (60, 110, 230), (235, 200, 50), (60, 190, 90)
GREY = (90, 100, 120)
BG, PANEL, PANEL2 = (9, 13, 24), (20, 27, 45), (28, 38, 62)
TXT, DIM = (232, 236, 246), (128, 140, 168)
OK, BAD, WARN, CYAN = (80, 222, 125), (244, 84, 84), (252, 202, 72), (72, 202, 226)
FIRE = [(255, 240, 160), (255, 200, 60), (255, 140, 30), (240, 80, 20), (200, 40, 15)]

STAGE = pygame.Rect(30, 92, 820, 528)
MONITOR = pygame.Rect(870, 92, 380, 528)
MSGBAR = pygame.Rect(30, 632, 1220, 72)

TOTAL_TIME = 240        # seconds for the whole game (keeps running between retries)
MAX_STRIKES = 3         # strikes allowed per mission before the bomb blows
TIME_PENALTY = 10       # seconds lost per strike
HINT_COST = 5           # first manual hint on a mission
PEEK_COST = 10          # revealing the full DFA map on a puzzle mission
LOCK_TIME = 0.9         # panel freeze after a strike (so the dead state is visible)

WIRE_Y = [190, 290, 390, 490]

# Level 2 reactor geometry (absolute canvas coordinates)
TUBE_X, TUBE_W, TUBE_TOP, TUBE_BOT = 540, 40, 140, 440
BAND_TOP, BAND_BOT = 340, 400                  # the green target band on the conduit
CORE = (560, 492)
LEVER_X, LEVER_TOP, LEVER_BOT = 745, 165, 405
PULSE_SPEEDS = [150, 210, 280]                 # px/s, faster for each recharge cycle

# --------------------------------------------------------------------------
# 2. LEVEL DATA
# --------------------------------------------------------------------------
REACTOR_OBJECTS = [
    dict(kind="note", rect=(50, 120, 100, 92), name="Wall note",
         text="WALL NOTE: 'Coolant FIRST. Nothing on this console may be touched before valve A is open.'",
         reveals=[("q0", "A")]),
    dict(kind="screen", rect=(172, 120, 132, 92), name="Cracked screen",
         text="CRACKED SCREEN: 'RECHARGE CYCLE = calibrate the rods with pulse B (once or many times), THEN pull the lever.'",
         reveals=[(s, "B") for s in ("q1", "q2", "q3", "q4", "q5", "q6")]),
    dict(kind="clipboard", rect=(326, 120, 100, 92), name="Engineer's log",
         text="ENGINEER'S LOG: 'Exactly three recharge cycles. Seal with C only after the third, or the core fuses.'",
         reveals=[("q2", "L"), ("q4", "L"), ("q6", "L"), ("q7", "C")]),
    dict(kind="mug", rect=(62, 250, 58, 54), name="Coffee mug",
         text="A coffee mug. Still warm. Someone left in a hurry... (nothing useful)", reveals=[]),
    dict(kind="extinguisher", rect=(205, 232, 40, 104), name="Fire extinguisher",
         text="Fire extinguisher. Expired in 2019. Not going to help with a reactor.", reveals=[]),
    dict(kind="fusebox", rect=(300, 250, 110, 78), name="Fuse box",
         text="Fuse box. Every fuse is fine - the problem is the reactor, not the wiring.", reveals=[]),
]

BOMB_OBJECTS = [
    dict(kind="poster", rect=(50, 116, 100, 124), name="Security poster", rule="starts1",
         text="HIDDEN INK on the SECURITY POSTER: 'Every override code BEGINS with a 1. A leading 0 trips the lock.'",
         reveals=[("q0", "1")]),
    dict(kind="toolbox", rect=(692, 128, 126, 92), name="Toolbox", rule="no00",
         text="HIDDEN INK under the TOOLBOX LID: 'Two dead bits in a row (00) = SIGNAL COLLISION. The keypad jams for good.'",
         reveals=[("q1", "0"), ("q2", "0"), ("q5", "0"), ("q6", "0")]),
    dict(kind="sticky", rect=(192, 126, 84, 84), name="Sticky note", rule="ends101",
         text="HIDDEN INK on the STICKY NOTE: 'The handshake 101 must be the very LAST thing you send.'",
         reveals=[("q3", "1"), ("q4", "1")]),
    dict(kind="calculator", rect=(330, 126, 92, 92), name="Calculator", rule="odd",
         text="HIDDEN INK on the CALCULATOR: 'CHECKSUM - the total number of 1 bits in the code must be ODD.'",
         reveals=[("q1", "1"), ("q2", "1"), ("q5", "1"), ("q6", "1")]),
    dict(kind="memo", rect=(700, 232, 110, 52), name="Old memo",
         text="OLD MEMO stamped EXPIRED: 'Codes must end with 110.'  Superseded years ago - a decoy, ignore it!", reveals=[]),
    dict(kind="photo", rect=(470, 128, 84, 72), name="Framed photo",
         text="A framed photo of the engineer's cat. Cute. (nothing useful)", reveals=[]),
    dict(kind="mug", rect=(584, 150, 58, 54), name="Coffee mug",
         text="A cold coffee mug labelled 'WORLD'S OKAYEST BOMB TECH'. (nothing useful)", reveals=[]),
    dict(kind="plant", rect=(50, 330, 90, 150), name="Potted plant",
         text="A very dead plant. Nobody has watered it since the last drill. (nothing useful)", reveals=[]),
]

RULES = {   # rule id -> (label, predicate) - used only by the scanner readout
    "starts1": ("starts with 1", lambda s: s.startswith("1")),
    "no00": ("no '00' collision", lambda s: "00" not in s),
    "ends101": ("ends with 101", lambda s: s.endswith("101")),
    "odd": ("odd number of 1s", lambda s: s.count("1") % 2 == 1),
}

LEVELS = [
    dict(dfa=DFA_WIRES, title="MISSION 1 - RESTORE THE CIRCUIT", mode="wires", max_len=6,
         free_hint=True, secret=False, objects=[],
         story="The ship is losing power. Drag each cable to its matching terminal in the right order to restore the main bus.",
         hint="Maintenance note: connect Red, Blue, Yellow, then Green. Each correct cable advances the DFA one state.",
         buttons=[("R", "Red", RED), ("B", "Blue", BLUE), ("Y", "Yellow", YELLOW), ("G", "Green", GREEN)]),
    dict(dfa=DFA_REACTOR, title="MISSION 2 - REACTOR RECHARGE", mode="reactor", max_len=22,
         secret=True, objects=REACTOR_OBJECTS,
         story="The core is dying. Search the room for maintenance clues (click things!), work the A/B/C console and pull the LEVER "
               "(SPACE) exactly when the falling current overlaps the green band. The lever counts as the symbol L.",
         hint="Hint: A first, then three times 'one or more B, then the lever', then C.   Language: A(B+L)^3 C.",
         buttons=[("A", "COOLANT", (55, 190, 225)), ("B", "CALIBRATE", (235, 175, 65)), ("C", "SEAL", (90, 205, 135))]),
    dict(dfa=DFA_BOMB, title="MISSION 3 - FINAL OVERRIDE", mode="bomb", max_len=18,
         secret=True, objects=BOMB_OBJECTS,
         story="POWER OUT! The bomb room is pitch black. Sweep your FLASHLIGHT (mouse) to find the 4 hidden-ink clues, ignore the decoys "
               "and the EXPIRED memo, then key in a binary code the DFA accepts. Watch out for power surges!",
         hint="Hint: opening bit, no 00 collision, closing handshake 101, odd number of 1s. Build it backwards: end with 101, then fix the parity.",
         buttons=[("0", "0", GREY), ("1", "1", GREY)]),
]

# --------------------------------------------------------------------------
# 3. SYNTHESISED SOUND EFFECTS (no audio files needed)
# --------------------------------------------------------------------------
RATE = 22050


def tone(freq, dur, vol=0.35, kind="sine", end_freq=None):
    n, phase, out = int(RATE * dur), 0.0, []
    for i in range(n):
        t = i / n
        f = freq if end_freq is None else freq + (end_freq - freq) * t
        phase += 2 * math.pi * f / RATE
        v = math.sin(phase) if kind == "sine" else (1.0 if math.sin(phase) >= 0 else -1.0)
        out.append(v * vol * min(1.0, i / 120) * (1 - t) ** 1.2)
    return out


def noise(dur, vol=0.35, smooth=0.5):
    n, y, out = int(RATE * dur), 0.0, []
    for i in range(n):
        y += smooth * (random.uniform(-1, 1) - y)
        out.append(y * vol * (1 - i / n) ** 2)
    return out


def explosion():
    n, y, out = int(RATE * 2.2), 0.0, []
    for i in range(n):
        t = i / RATE
        y += (0.55 if t < 0.15 else 0.10) * (random.uniform(-1, 1) - y)
        rumble = math.sin(2 * math.pi * (70 - 25 * t) * t)
        out.append((y * 0.95 + rumble * 0.55) * math.exp(-t * 2.0))
    return out


def build_sounds():
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(RATE, -16, 1, 512)
        channels = pygame.mixer.get_init()[2]
    except pygame.error:
        return {}
    raw = {
        "click": tone(900, 0.04, 0.25),
        "switch": tone(240, 0.07, 0.4, "square") + tone(420, 0.05, 0.25, "square"),
        "key": tone(1000, 0.05, 0.3),
        "connect": tone(520, 0.07) + tone(780, 0.12),
        "snap": noise(0.08, 0.4),
        "alarm": (tone(880, 0.14, 0.3, "square") + tone(620, 0.14, 0.3, "square")) * 2,
        "error": tone(190, 0.38, 0.35, "square", end_freq=80),
        "tick": tone(1300, 0.03, 0.3),
        "lever": tone(130, 0.10, 0.45, "square") + noise(0.06, 0.4),
        "charge": tone(280, 0.35, 0.3, end_freq=1100),
        "found": tone(660, 0.07, 0.3) + tone(990, 0.16, 0.3),
        "clear": tone(523, 0.1) + tone(659, 0.1) + tone(784, 0.1) + tone(1047, 0.3),
        "win": tone(523, 0.12) + tone(659, 0.12) + tone(784, 0.12) + tone(1047, 0.15)
               + tone(784, 0.12) + tone(1047, 0.12) + tone(1319, 0.5),
        "boom": explosion(),
    }
    sounds = {}
    for name, samples in raw.items():
        buf = array.array("h")
        for v in samples:
            s = max(-32767, min(32767, int(v * 32767)))
            buf.extend([s] * channels)
        sounds[name] = pygame.mixer.Sound(buffer=buf.tobytes())
    return sounds


def mix(a, b, f):
    f = max(0.0, min(1.0, f))
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


# --------------------------------------------------------------------------
# 4. GAME
# --------------------------------------------------------------------------
class Game:
    def __init__(self):
        pygame.mixer.pre_init(RATE, -16, 1, 512)
        pygame.init()
        self.fullscreen = True                       # F11 toggles
        self.display = self.make_display()
        self.canvas = self.screen = pygame.Surface((W, H))
        pygame.display.set_caption("Circuit Escape - FLA Mini Project")
        self.clock = pygame.time.Clock()
        mono = "consolas,menlo,dejavusansmono,couriernew,monospace"
        self.f_tiny = pygame.font.SysFont(mono, 13)
        self.f_sm = pygame.font.SysFont(mono, 15)
        self.f_mid = pygame.font.SysFont(mono, 20, bold=True)
        self.f_big = pygame.font.SysFont(mono, 32, bold=True)
        self.f_huge = pygame.font.SysFont(mono, 64, bold=True)
        self.sounds = build_sounds()
        self.sound_on = True
        self.scene = "menu"           # menu | play | cleared | win | lose
        self.best_score = 0
        self.particles, self.sparks = [], []
        self.explode_t = 0.0
        self.stars = [[random.uniform(0, W), random.uniform(0, H), random.uniform(10, 50),
                       random.choice((1, 1, 2))] for _ in range(110)]
        self.scan = pygame.Surface((W, H), pygame.SRCALPHA)
        for y in range(0, H, 3):
            pygame.draw.line(self.scan, (0, 0, 0, 34), (0, y), (W, y))
        self.vig = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(46):
            pygame.draw.rect(self.vig, (255, 25, 25, int(150 * (1 - i / 46) ** 2)),
                             (i, i, W - 2 * i, H - 2 * i), 1)
        self.reset_game()

    def make_display(self):
        flags = getattr(pygame, "SCALED", 0) | (pygame.FULLSCREEN if self.fullscreen else 0)
        try:
            return pygame.display.set_mode((W, H), flags)
        except pygame.error:
            self.fullscreen = False
            return pygame.display.set_mode((W, H))

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.display = self.make_display()

    # ---------- sound ----------
    def play(self, name):
        if self.sound_on and name in self.sounds:
            self.sounds[name].play()

    # ---------- state ----------
    def reset_game(self):
        self.level_idx = 0
        self.time_left = float(TOTAL_TIME)
        self.attempts = 0
        self.total_strikes = 0
        self.score = 0
        self.rank = '-'
        self.fail_reason = ""
        self.cleared_info = None
        self.last_tick = -1
        self.shake = 0.0
        self.load_level()

    def load_level(self):
        self.level = LEVELS[self.level_idx]
        self.dfa = self.level["dfa"]
        mode = self.level["mode"]
        self.typed = ""
        self.state = self.dfa.start
        self.trace = [self.state]
        self.last_move = None
        self.strikes = 0
        self.lock = 0.0
        self.lock_reset = True
        self.show_hint = bool(self.level.get("free_hint"))
        self.hint_paid = False
        self.peeked = False
        self.flash = 0.0
        self.anim = {}
        self.edge_flash = {}
        self.sparks = []
        self.drag = None
        self.dark = pygame.Surface(STAGE.size, pygame.SRCALPHA)
        self.disarm, self.surge_t, self.next_surge = 0.0, 0.0, 12.0
        self.objects = [dict(o, rect=pygame.Rect(o["rect"])) for o in self.level["objects"]]
        self.found = set()
        self.known = set() if self.level["secret"] else {(s, a) for s, a, _ in self.dfa.live_edges()}
        self.wires_mode = mode == "wires"
        self.auto_accept = self.wires_mode
        self.msg, self.msg_col = self.level["story"], DIM
        # level-2 reactor
        self.pulse_y = float(TUBE_TOP)
        self.lever_t, self.lever_dir = 0.0, 0
        self.core_glow = 0.0
        # keypad buttons
        self.buttons = []
        for k, (sym, label, col) in enumerate(self.level["buttons"]):
            if mode == "reactor":
                self.buttons.append((pygame.Rect(50 + k * 122, 440, 108, 74), sym, label, col))
            elif mode == "bomb":
                self.buttons.append((pygame.Rect(300 + k * 140, 482, 120, 54), sym, label, col))
        self.clear_btn = pygame.Rect(370, 566, 110, 44)
        self.submit_btn = pygame.Rect(490, 566, 200, 44)
        if self.auto_accept:
            self.submit_btn = pygame.Rect(-300, -300, 1, 1)
            self.clear_btn = pygame.Rect(490, 566, 200, 44)
            self.reset_wires()

    def locked(self):
        return self.lock > 0

    def charges(self):
        return self.typed.count("L")

    # ---------- wire level helpers ----------
    def reset_wires(self):
        self.wire_slot = {}
        self.right_order = random.sample(range(4), 4)
        self.drag = None

    def left_pad(self, i):
        return pygame.Rect(110, WIRE_Y[i] - 17, 54, 34)

    def right_pad(self, j):
        return pygame.Rect(700, WIRE_Y[j] - 17, 54, 34)

    def connect_wire(self, i, slot):
        if self.locked():
            return
        sym = self.level["buttons"][i][0]
        if self.right_order[slot] != i:
            self.play("snap")
            self.msg, self.msg_col = "Colours don't match - the wire snaps back (no transition).", WARN
            return
        self.wire_slot[i] = slot
        self.play("connect")
        self.press(sym)
        if self.state in self.dfa.accepting:
            self.submit()

    # ---------- gameplay (also used by the tests) ----------
    def dead_reason(self, prev, sym):
        mode = self.level["mode"]
        if mode == "reactor":
            if prev == "q0":
                return "the console is dead until coolant valve A is open."
            if sym == "A":
                return "coolant is already running - valve A only works at the very start."
            if sym == "L":
                return "lever pulled without calibrating the rods first (need B before every pull)."
            if sym == "C":
                return "sealed too early - the core fused. Seal only after the 3rd recharge."
            if prev == "q7":
                return "the core is fully charged - only the seal C is left."
            return "invalid reactor protocol."
        if mode == "bomb":
            if prev == "q0" and sym == "0":
                return "override codes must start with 1 - the lock tripped."
            return "SIGNAL COLLISION: two 0 bits in a row jammed the keypad."
        return "invalid transition."

    def press(self, sym):
        if self.locked():
            return
        if len(self.typed) >= self.level["max_len"]:
            self.msg, self.msg_col = "Input buffer full - submit or clear.", WARN
            return
        prev = self.state
        self.anim[sym] = 0.25
        self.typed += sym
        self.state = self.dfa.step(prev, sym)
        self.trace.append(self.state)
        self.known.add((prev, sym))
        self.last_move = (prev, sym)
        mode = self.level["mode"]
        if not self.wires_mode and sym != "L":
            self.play("key" if mode == "bomb" else "switch")
        if self.state == DEAD:
            self.strike(f"delta({prev},{sym}) = {DEAD}: " + self.dead_reason(prev, sym))
        elif mode == "reactor":
            names = {"A": "coolant valve open", "B": "rods calibrated", "L": "LEVER! the core drinks the current",
                     "C": "reactor sealed"}
            self.msg, self.msg_col = f"delta({prev},{sym}) = {self.state}: {names[sym]}.", CYAN
        else:
            self.msg, self.msg_col = f"delta({prev},{sym}) = {self.state}", CYAN

    def reset_input(self):
        self.typed, self.state = "", self.dfa.start
        self.trace = [self.state]
        self.last_move = None
        if self.wires_mode:
            self.reset_wires()

    def clear(self):
        if self.locked():
            return
        self.reset_input()
        self.msg, self.msg_col = "Input cleared. The timer is still running!", WARN

    def strike(self, reason, reset=True):
        self.strikes += 1
        self.total_strikes += 1
        self.time_left -= TIME_PENALTY
        self.flash = 0.6
        self.shake = 0.45
        self.show_hint = True
        self.play("alarm" if self.level["mode"] == "reactor" else "error")
        self.msg = f"STRIKE {self.strikes}/{MAX_STRIKES} (-{TIME_PENALTY}s): {reason}"
        self.msg_col = BAD
        if self.strikes >= MAX_STRIKES:
            self.explode("Too many strikes - the bomb detonated.")
        elif self.time_left <= 0:
            self.time_left = 0
            self.explode("The penalties used up the last seconds.")
        else:
            self.lock = LOCK_TIME if reset else 0.5
            self.lock_reset = reset

    def submit(self):
        if self.locked():
            return False
        s = self.typed
        self.attempts += 1
        if self.state in self.dfa.accepting:
            if self.level_idx == len(LEVELS) - 1:
                self.start_disarm()
            else:
                self.cleared_info = dict(title=self.level["title"], string=s, path=self.trace[:],
                                         language=self.dfa.language, strikes=self.strikes)
                self.level_idx += 1
                self.load_level()
                self.scene = "cleared"
                self.play("clear")
            return True
        why = "the empty string is not in the language." if s == "" else \
            f"'{s}' ended in {self.state}, not an accepting state."
        self.strike("REJECTED - " + why)
        return False

    def start_disarm(self):
        self.disarm = 0.001
        self.lock, self.lock_reset = 99.0, False
        self.msg, self.msg_col = "CODE ACCEPTED - override engaged. Disarming...", OK
        self.play("charge")

    def finish_win(self):
        self.score = max(0, int(self.time_left) * 10 + 300 - self.total_strikes * 100)
        self.best_score = max(self.best_score, self.score)
        self.rank = 'S' if self.score >= 1200 else 'A' if self.score >= 800 else 'B' if self.score >= 400 else 'C'
        self.scene = "win"
        self.play("win")

    def explode(self, reason):
        self.fail_reason = reason
        self.scene = "lose"
        self.explode_t = 0.0
        self.play("boom")
        self.particles = []
        cy = 300
        for _ in range(180):
            a, sp = random.uniform(0, 2 * math.pi), random.uniform(80, 760)
            life = random.uniform(0.8, 2.0)
            self.particles.append(dict(x=W / 2, y=cy, vx=math.cos(a) * sp, vy=math.sin(a) * sp, life=life,
                                       max=life, col=random.choice(FIRE), size=random.uniform(3, 9), g=420))
        for _ in range(50):
            a, sp = random.uniform(0, 2 * math.pi), random.uniform(20, 170)
            life = random.uniform(1.8, 3.2)
            self.particles.append(dict(x=W / 2 + random.uniform(-40, 40), y=cy, vx=math.cos(a) * sp,
                                       vy=math.sin(a) * sp - 60, life=life, max=life, col=(70, 70, 78),
                                       size=random.uniform(14, 30), g=-30))

    # ---------- room exploration ----------
    def burst(self, x, y, col, n=22, speed=260):
        for _ in range(n):
            a, sp = random.uniform(0, 2 * math.pi), random.uniform(40, speed)
            life = random.uniform(0.3, 0.8)
            self.sparks.append(dict(x=x, y=y, vx=math.cos(a) * sp, vy=math.sin(a) * sp - 40,
                                    life=life, max=life, col=col))

    def clue_total(self):
        return sum(1 for o in self.objects if o["reveals"])

    def clues_found(self):
        return sum(1 for i, o in enumerate(self.objects) if o["reveals"] and i in self.found)

    def examine(self, idx):
        o = self.objects[idx]
        first = idx not in self.found
        self.found.add(idx)
        self.msg, self.msg_col = o["text"], CYAN if o["reveals"] else DIM
        if o["reveals"] and first:
            for e in o["reveals"]:
                self.known.add(e)
                self.edge_flash[e] = 1.0
            self.play("found")
            self.burst(o["rect"].centerx, o["rect"].centery, OK)
            self.msg += f"   [{len(o['reveals'])} transition(s) added to the DFA map]"
            if self.clues_found() == self.clue_total():
                self.msg += "  ALL CLUES FOUND!"
        elif first:
            self.play("click")

    # ---------- reactor lever ----------
    def pulse_in_band(self):
        return BAND_TOP <= self.pulse_y <= BAND_BOT

    def pull_lever(self):
        if self.locked() or self.level["mode"] != "reactor":
            return
        self.lever_dir, self.lever_t = 1, max(self.lever_t, 0.0)
        self.play("lever")
        if self.pulse_in_band():
            self.core_glow = 1.0
            self.burst(CORE[0], CORE[1], (120, 230, 255), n=30, speed=320)
            self.play("charge")
            self.press("L")
        else:
            self.play("snap")
            self.strike("lever pulled while the current was outside the green band (it only counts when they overlap).",
                        reset=False)

    def toggle_hint(self):
        if self.show_hint:
            self.show_hint = False
            return
        if not self.hint_paid and not self.level.get("free_hint") and self.strikes == 0:
            self.time_left -= HINT_COST
            self.hint_paid = True
            self.msg, self.msg_col = f"Hint used (-{HINT_COST}s).", WARN
        self.show_hint = True

    def peek_map(self):
        if not self.level["secret"] or self.peeked:
            return
        self.peeked = True
        self.time_left -= PEEK_COST
        for s, a, _ in self.dfa.live_edges():
            self.known.add((s, a))
        self.msg, self.msg_col = f"Full DFA map revealed (-{PEEK_COST}s). Acceptance is now visible too.", WARN

    # ---------- events ----------
    def handle(self, ev):
        if ev.type == pygame.QUIT:
            pygame.quit(); sys.exit()
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                pygame.quit(); sys.exit()
            if ev.key == pygame.K_m:
                self.sound_on = not self.sound_on
                return
            if ev.key == pygame.K_F11:
                self.toggle_fullscreen()
                return
            if ev.key == pygame.K_TAB and self.scene in ("win", "lab"):
                self.scene = "lab" if self.scene == "win" else "win"
                return
            if self.scene != "play":
                if ev.key == pygame.K_RETURN:
                    self.next_scene()
                return
            mode = self.level["mode"]
            if mode == "reactor" and ev.key == pygame.K_SPACE:
                self.pull_lever()
            elif ev.key == pygame.K_RETURN:
                if not self.auto_accept:
                    self.submit()
            elif ev.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                self.clear()
            elif ev.key == pygame.K_t:
                self.peek_map()
            elif ev.key == pygame.K_h:
                self.toggle_hint()
            else:
                ch = ev.unicode.upper()
                if mode == "reactor" and ch == "L":
                    self.pull_lever()
                elif ch in self.dfa.alphabet and ch != "L" and not self.wires_mode:
                    self.press(ch)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.scene != "play":
                self.next_scene()
                return
            for i, o in enumerate(self.objects):
                if o["rect"].collidepoint(ev.pos):
                    self.examine(i)
                    return
            if self.level["mode"] == "reactor" and pygame.Rect(LEVER_X - 55, LEVER_TOP - 20, 110, 270).collidepoint(ev.pos):
                self.pull_lever()
                return
            for r, sym, _, _ in self.buttons:
                if r.collidepoint(ev.pos):
                    self.press(sym)
            if self.submit_btn.collidepoint(ev.pos):
                self.submit()
            if self.clear_btn.collidepoint(ev.pos):
                self.clear()
            if self.wires_mode and not self.locked():
                for i in range(4):
                    if i not in self.wire_slot and self.left_pad(i).inflate(16, 16).collidepoint(ev.pos):
                        self.drag = (i, ev.pos)
                        self.play("click")
        elif ev.type == pygame.MOUSEMOTION and self.drag:
            self.drag = (self.drag[0], ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.drag:
            i, pos = self.drag
            self.drag = None
            for slot in range(4):
                if self.right_pad(slot).inflate(24, 24).collidepoint(pos):
                    self.connect_wire(i, slot)
                    break

    def next_scene(self):
        if self.scene == "cleared":
            self.scene = "play"
        elif self.scene == "lose" and self.explode_t < 1.6:
            return
        else:
            self.reset_game()
            self.scene = "play"

    def update(self, dt):
        self.flash = max(0.0, self.flash - dt)
        self.shake = max(0.0, self.shake - dt)
        self.core_glow = max(0.0, self.core_glow - dt * 1.5)
        for k in list(self.anim):
            self.anim[k] = max(0.0, self.anim[k] - dt)
        for k in list(self.edge_flash):
            self.edge_flash[k] = max(0.0, self.edge_flash[k] - dt * 0.6)
        for sp in self.sparks:
            sp["x"] += sp["vx"] * dt
            sp["y"] += sp["vy"] * dt
            sp["vy"] += 500 * dt
            sp["life"] -= dt
        self.sparks = [s for s in self.sparks if s["life"] > 0]
        for st in self.stars:
            st[1] = (st[1] + st[2] * dt) % H
        if self.scene == "play":
            if self.level["mode"] == "reactor":
                speed = PULSE_SPEEDS[min(self.charges(), len(PULSE_SPEEDS) - 1)]
                self.pulse_y += speed * dt
                if self.pulse_y > TUBE_BOT:
                    self.pulse_y = TUBE_TOP
                if self.lever_dir == 1:
                    self.lever_t = min(1.0, self.lever_t + dt * 7)
                    if self.lever_t >= 1.0:
                        self.lever_dir = -1
                elif self.lever_dir == -1:
                    self.lever_t = max(0.0, self.lever_t - dt * 2.5)
                    if self.lever_t <= 0.0:
                        self.lever_dir = 0
            if self.level["mode"] == "bomb" and not self.disarm:
                self.surge_t = max(0.0, self.surge_t - dt)
                self.next_surge -= dt
                if self.next_surge <= 0:
                    self.next_surge, self.surge_t = random.uniform(14, 22), 1.4
                    self.play("lever")
                    self.msg, self.msg_col = "POWER SURGE! The flashlight flickers - wait for it to steady.", WARN
            if self.disarm:
                self.disarm += dt
                if self.disarm >= 2.6:
                    self.disarm = 0.0
                    self.finish_win()
                    return
            if self.lock > 0:
                self.lock -= dt
                if self.lock <= 0:
                    self.lock = 0.0
                    if self.lock_reset:
                        self.reset_input()
                        self.msg += " Input reset - try again."
            if not self.disarm:
                self.time_left -= dt
            sec = int(math.ceil(self.time_left))
            if self.time_left <= 10 and sec != self.last_tick and sec > 0:
                self.last_tick = sec
                self.play("tick")
            if self.time_left <= 0:
                self.time_left = 0
                self.explode("The countdown reached zero.")
        elif self.scene == "lose":
            self.explode_t += dt
            for p in self.particles:
                p["x"] += p["vx"] * dt
                p["y"] += p["vy"] * dt
                p["vy"] += p["g"] * dt
                p["vx"] *= 0.995
                p["life"] -= dt

    # ---------- drawing helpers ----------
    def text(self, s, font, col, pos, center=False, right=False):
        img = font.render(s, True, col)
        rect = img.get_rect(center=pos) if center else img.get_rect(topright=pos) if right else img.get_rect(topleft=pos)
        self.screen.blit(img, rect)

    def wrap(self, s, font, col, x, y, width):
        line = ""
        for word in s.split():
            if font.size(line + word)[0] > width:
                self.text(line, font, col, (x, y)); y += font.get_height() + 2; line = ""
            line += word + " "
        self.text(line, font, col, (x, y))
        return y + font.get_height() + 2

    def panel(self, rect, fill=PANEL, border=None, radius=12, width=2):
        pygame.draw.rect(self.screen, fill, rect, border_radius=radius)
        if border:
            pygame.draw.rect(self.screen, border, rect, width, border_radius=radius)

    def draw_stars(self, dim=1.0):
        for x, y, sp, size in self.stars:
            c = int((70 + sp * 2.6) * dim)
            pygame.draw.circle(self.screen, (c, c, min(255, c + 30)), (int(x), int(y)), size)

    def draw_header(self):
        frac = max(0.0, self.time_left / TOTAL_TIME)
        col = OK if frac > .4 else WARN if frac > .2 else BAD
        bar = pygame.Rect(30, 14, 700, 24)
        self.panel(bar, PANEL, radius=8)
        pygame.draw.rect(self.screen, col, (bar.x, bar.y, max(8, int(bar.w * frac)), bar.h), border_radius=8)
        m, s = divmod(max(0, int(self.time_left)), 60)
        self.text(f"BOMB TIMER {m}:{s:02d}", self.f_sm, (245, 245, 250), bar.center, center=True)
        for k in range(MAX_STRIKES):
            c = (780 + k * 36, 26)
            if k < self.strikes:
                pygame.draw.circle(self.screen, BAD, c, 11)
                self.text("X", self.f_sm, (20, 10, 10), c, center=True)
            else:
                pygame.draw.circle(self.screen, DIM, c, 11, 2)
        self.text("STRIKES", self.f_tiny, DIM, (780 - 11, 42))
        self.text(f"MISSION {self.level_idx + 1}/{len(LEVELS)}", self.f_mid, CYAN, (W - 30, 16), right=True)
        self.text(self.level["title"], self.f_mid, TXT, (30, 54))

    def draw_room(self, tint):
        st = STAGE
        pygame.draw.rect(self.screen, mix(PANEL, tint, .14), st, border_radius=14)
        for x in range(st.x + 40, st.right, 80):
            pygame.draw.line(self.screen, mix(PANEL, tint, .26), (x, st.y + 6), (x, st.bottom - 76), 1)
        floor = pygame.Rect(st.x, st.bottom - 76, st.w, 76)
        pygame.draw.rect(self.screen, mix(BG, tint, .10), floor, border_bottom_left_radius=14,
                         border_bottom_right_radius=14)
        pygame.draw.line(self.screen, mix(PANEL, tint, .6), (st.x, floor.y), (st.right, floor.y), 2)
        pygame.draw.rect(self.screen, mix(PANEL, tint, .55), st, 2, border_radius=14)

    # ---------- room objects ----------
    def draw_object(self, i, o, t):
        s, r, k = self.screen, o["rect"], o["kind"]
        mx, my = pygame.mouse.get_pos()
        hover = r.collidepoint((mx, my))
        found = i in self.found
        if k == "note":
            pygame.draw.rect(s, (238, 226, 150), r, border_radius=3)
            for n in range(4):
                pygame.draw.line(s, (150, 140, 90), (r.x + 10, r.y + 26 + n * 16), (r.right - 10, r.y + 26 + n * 16), 2)
            pygame.draw.circle(s, (200, 50, 50), (r.centerx, r.y + 9), 6)
        elif k == "screen":
            pygame.draw.rect(s, (40, 46, 60), r, border_radius=6)
            scr = r.inflate(-14, -14)
            pygame.draw.rect(s, (10, 48, 58), scr)
            for n in range(4):
                pygame.draw.line(s, (60, 170, 140), (scr.x + 6, scr.y + 10 + n * 16), (scr.x + 20 + (n * 23) % 70, scr.y + 10 + n * 16), 2)
            pygame.draw.lines(s, (170, 235, 245), False, [(scr.x + 40, scr.y), (scr.x + 58, scr.y + 26), (scr.x + 48, scr.y + 48), (scr.x + 76, scr.bottom)], 2)
        elif k == "clipboard":
            pygame.draw.rect(s, (110, 78, 48), r, border_radius=5)
            pygame.draw.rect(s, (236, 236, 228), r.inflate(-14, -18).move(0, 4))
            pygame.draw.rect(s, (170, 170, 175), (r.centerx - 16, r.y - 2, 32, 12), border_radius=3)
            for n in range(4):
                pygame.draw.line(s, (120, 120, 130), (r.x + 16, r.y + 30 + n * 14), (r.right - 16, r.y + 30 + n * 14), 2)
        elif k == "mug":
            pygame.draw.rect(s, (230, 230, 235), (r.x, r.y + 8, r.w - 12, r.h - 8), border_radius=6)
            pygame.draw.ellipse(s, (95, 55, 30), (r.x + 4, r.y + 8, r.w - 20, 12))
            pygame.draw.circle(s, (230, 230, 235), (r.right - 12, r.centery + 6), 12, 5)
            for n in range(2):
                off = int(math.sin(t * 3 + n) * 3)
                pygame.draw.line(s, (150, 160, 180), (r.x + 14 + n * 14 + off, r.y + 2), (r.x + 14 + n * 14 - off, r.y - 12), 2)
        elif k == "extinguisher":
            pygame.draw.rect(s, (200, 50, 45), (r.x, r.y + 20, r.w, r.h - 20), border_radius=12)
            pygame.draw.rect(s, (40, 40, 45), (r.x + 10, r.y + 6, r.w - 20, 18), border_radius=4)
            pygame.draw.line(s, (40, 40, 45), (r.x + 28, r.y + 12), (r.right + 10, r.y + 26), 4)
            pygame.draw.rect(s, (240, 240, 240), (r.x + 6, r.y + 55, r.w - 12, 24))
        elif k == "fusebox":
            pygame.draw.rect(s, (70, 76, 88), r, border_radius=6)
            for n in range(5):
                pygame.draw.rect(s, (60, 200, 90) if (n + int(t)) % 5 else (220, 190, 60),
                                 (r.x + 10 + n * 19, r.y + 14, 12, 28), border_radius=3)
            pygame.draw.line(s, (130, 140, 155), (r.x + 8, r.y + 54), (r.right - 8, r.y + 54), 2)
        elif k == "poster":
            pygame.draw.rect(s, (236, 232, 214), r)
            pygame.draw.rect(s, (200, 60, 60), (r.x, r.y, r.w, 26))
            self.text("SECURITY", self.f_tiny, (255, 255, 255), (r.centerx, r.y + 13), center=True)
            pygame.draw.circle(s, (60, 90, 160), (r.centerx, r.y + 62), 20, 4)
            pygame.draw.rect(s, (60, 90, 160), (r.centerx - 8, r.y + 58, 16, 22))
            for n in range(2):
                pygame.draw.line(s, (130, 130, 120), (r.x + 12, r.y + 94 + n * 11), (r.right - 12, r.y + 94 + n * 11), 2)
        elif k == "toolbox":
            pygame.draw.rect(s, (190, 55, 45), r, border_radius=7)
            pygame.draw.rect(s, (150, 40, 35), (r.x, r.y, r.w, 26), border_radius=7)
            pygame.draw.arc(s, (60, 60, 65), (r.centerx - 24, r.y - 18, 48, 40), 0, math.pi, 5)
            pygame.draw.rect(s, (230, 230, 230), (r.centerx - 8, r.y + 22, 16, 12), border_radius=3)
            self.text("00", self.f_mid, (255, 235, 150), (r.centerx, r.y + 62), center=True)
        elif k == "sticky":
            pygame.draw.rect(s, (252, 230, 90), r)
            pygame.draw.polygon(s, (225, 200, 60), [(r.right, r.bottom - 18), (r.right, r.bottom), (r.right - 18, r.bottom)])
            self.text("1 0 1", self.f_mid, (110, 80, 20), (r.centerx, r.centery - 4), center=True)
            self.text("!", self.f_mid, (200, 50, 50), (r.centerx, r.bottom - 18), center=True)
        elif k == "calculator":
            pygame.draw.rect(s, (60, 66, 82), r, border_radius=7)
            pygame.draw.rect(s, (120, 190, 150), (r.x + 8, r.y + 8, r.w - 16, 20))
            for a in range(3):
                for b in range(3):
                    pygame.draw.rect(s, (200, 205, 215), (r.x + 9 + a * 25, r.y + 38 + b * 17, 20, 12), border_radius=3)
        elif k == "photo":
            pygame.draw.rect(s, (120, 90, 60), r, border_radius=3)
            pygame.draw.rect(s, (170, 200, 220), r.inflate(-12, -12))
            pygame.draw.circle(s, (230, 160, 70), (r.centerx, r.centery + 6), 15)
            pygame.draw.polygon(s, (230, 160, 70), [(r.centerx - 14, r.centery - 4), (r.centerx - 8, r.centery - 20), (r.centerx - 2, r.centery - 8)])
            pygame.draw.polygon(s, (230, 160, 70), [(r.centerx + 14, r.centery - 4), (r.centerx + 8, r.centery - 20), (r.centerx + 2, r.centery - 8)])
        elif k == "plant":
            pygame.draw.polygon(s, (140, 85, 60), [(r.x + 15, r.bottom - 55), (r.right - 15, r.bottom - 55), (r.right - 24, r.bottom), (r.x + 24, r.bottom)])
            for ang in (-0.9, -0.4, 0.1, 0.6, 1.0):
                tip = (r.centerx + math.sin(ang) * 40, r.bottom - 120 + abs(ang) * 28)
                pygame.draw.line(s, (110, 120, 60), (r.centerx, r.bottom - 55), tip, 5)
        elif k == "memo":
            pygame.draw.rect(s, (225, 222, 205), r)
            for n in range(3):
                pygame.draw.line(s, (140, 140, 130), (r.x + 8, r.y + 12 + n * 11), (r.right - 8, r.y + 12 + n * 11), 2)
            pygame.draw.rect(s, (200, 50, 50), r.inflate(-30, -30).move(0, 6), 2)
            self.text("EXPIRED", self.f_tiny, (200, 50, 50), (r.centerx, r.centery + 6), center=True)
        # glow / status marks
        is_clue = bool(o["reveals"])
        if found:
            pygame.draw.circle(s, OK if is_clue else GREY, (r.right - 4, r.y + 4), 11)
            pygame.draw.lines(s, (10, 20, 12), False, [(r.right - 9, r.y + 4), (r.right - 5, r.y + 9), (r.right + 2, r.y - 2)], 3)
        elif hover:
            pygame.draw.rect(s, CYAN, r.inflate(10, 10), 2, border_radius=8)
            self.text(o["name"], self.f_sm, CYAN, (r.centerx, r.bottom + 14), center=True)
        else:
            glow = 0.5 + 0.5 * math.sin(t * 2.5 + i)
            pygame.draw.circle(s, mix(PANEL, WARN, glow), (r.right - 4, r.y + 4), 4)

    # ---------- play scenes ----------
    def draw_play(self):
        t = pygame.time.get_ticks() / 1000
        self.draw_header()
        mode = self.level["mode"]
        if mode == "wires":
            self.draw_wires()
        elif mode == "reactor":
            self.draw_reactor(t)
        else:
            self.draw_bomb(t)
        # input row + buttons
        label_sub = "ENGAGE CORE (Enter)" if mode == "reactor" else "DISARM (Enter)"
        btns = [(self.clear_btn, "RESET WIRES", BAD)] if self.auto_accept else \
            [(self.submit_btn, label_sub, OK), (self.clear_btn, "CLEAR", BAD)]
        for r, label, col in btns:
            pygame.draw.rect(self.screen, col, r, border_radius=10)
            self.text(label, self.f_sm, (10, 10, 10), r.center, center=True)
        box = pygame.Rect(50, 566, 300, 44)
        self.panel(box, PANEL, (60, 72, 100), 8)
        self.text("input: " + (self.typed[-18:] or "(empty)"), self.f_mid, TXT, (box.x + 12, box.y + 12))
        self.draw_monitor()
        # message bar
        self.panel(MSGBAR, PANEL, (50, 62, 92), 10)
        y = self.wrap(self.msg, self.f_sm, self.msg_col, MSGBAR.x + 14, MSGBAR.y + 8, MSGBAR.w - 28)
        if self.show_hint:
            self.wrap(self.level["hint"], self.f_sm, WARN, MSGBAR.x + 14, y + 2, MSGBAR.w - 28)
        for sp in self.sparks:
            f = sp["life"] / sp["max"]
            pygame.draw.circle(self.screen, mix(BG, sp["col"], f), (int(sp["x"]), int(sp["y"])), max(1, int(4 * f)))
        if self.time_left < 25 and self.scene == "play":
            self.vig.set_alpha(int(255 * (0.45 + 0.55 * abs(math.sin(t * 4)))))
            self.screen.blit(self.vig, (0, 0))

    def draw_flash(self, rect):
        if self.flash > 0:
            ov = pygame.Surface(rect.size, pygame.SRCALPHA)
            ov.fill((255, 40, 40, int(150 * min(1, self.flash / 0.6))))
            self.screen.blit(ov, rect.topleft)
            for _ in range(14):
                x = random.randint(rect.x + 40, rect.right - 40)
                y = random.randint(rect.y + 10, rect.bottom - 10)
                pygame.draw.line(self.screen, (255, 235, 120), (x, y), (x + random.randint(-16, 16), y + random.randint(-16, 16)), 2)

    # ---- level 1 ----
    @staticmethod
    def wire_path(p0, p3):
        dx = max(abs(p3[0] - p0[0]) * 0.5, 40)
        c1, c2 = (p0[0] + dx, p0[1]), (p3[0] - dx, p3[1])
        pts = []
        for k in range(25):
            t = k / 24; u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p3[1]))
        return pts

    def draw_wire(self, p0, p3, col):
        pts = self.wire_path(p0, p3)
        pygame.draw.lines(self.screen, (15, 15, 20), False, pts, 13)
        pygame.draw.lines(self.screen, col, False, pts, 8)
        pygame.draw.lines(self.screen, tuple(min(255, c + 70) for c in col), False, [(x, y - 2) for x, y in pts], 2)

    def draw_wires(self):
        self.draw_room((120, 130, 160))
        self.text("Drag each cable to the terminal of the SAME colour:", self.f_sm, DIM, (60, 110))
        self.text(f"cables fixed: {len(self.wire_slot)}/4", self.f_sm, CYAN, (60, 134))
        for i in range(4):
            col = self.level["buttons"][i][2]
            L, R = self.left_pad(i), self.right_pad(i)
            colR = self.level["buttons"][self.right_order[i]][2]
            pygame.draw.rect(self.screen, (120, 125, 138), L, border_radius=6)
            pygame.draw.rect(self.screen, col, (L.x + 28, L.y, 26, 34), border_radius=6)
            pygame.draw.rect(self.screen, (120, 125, 138), R, border_radius=6)
            pygame.draw.rect(self.screen, colR, (R.x, R.y, 26, 34), border_radius=6)
            if self.wire_slot.get(self.right_order[i]) == i:
                pygame.draw.circle(self.screen, OK, (R.x + 40, R.centery), 6)
        for i, slot in self.wire_slot.items():
            self.draw_wire(self.left_pad(i).midright, self.right_pad(slot).midleft, self.level["buttons"][i][2])
        if self.drag:
            i, pos = self.drag
            self.draw_wire(self.left_pad(i).midright, pos, self.level["buttons"][i][2])
        self.draw_flash(STAGE)

    # ---- level 2 ----
    def draw_reactor(self, t):
        self.draw_room((40, 120, 150))
        self.text("REACTOR ROOM // click things!", self.f_sm, DIM, (50, 100))
        for i, o in enumerate(self.objects):
            self.draw_object(i, o, t)
        self.text(f"CLUES FOUND {self.clues_found()}/{self.clue_total()}", self.f_sm, OK, (50, 352))
        self.text("CONSOLE  (keys A / B / C)", self.f_sm, DIM, (50, 414))
        for r, sym, label, col in self.buttons:
            active = self.anim.get(sym, 0) > 0
            pygame.draw.rect(self.screen, (8, 14, 22), r.move(0, 5), border_radius=10)
            pygame.draw.rect(self.screen, col if active else mix(col, (30, 43, 54), .25), r.move(0, 3 if active else 0), border_radius=10)
            pygame.draw.rect(self.screen, (205, 225, 235), r.move(0, 3 if active else 0), 2, border_radius=10)
            self.text(sym, self.f_big, (12, 20, 28), (r.centerx, r.y + 26 + (3 if active else 0)), center=True)
            self.text(label, self.f_sm, (12, 20, 28), (r.centerx, r.y + 56 + (3 if active else 0)), center=True)
        self.text("LEVER = symbol L: SPACE / L / click", self.f_tiny, WARN, (50, 524))
        self.text("when the current hits the band", self.f_tiny, WARN, (50, 540))
        # machine
        mach = pygame.Rect(470, 106, 360, 444)
        self.panel(mach, (14, 22, 36), (70, 110, 140), 14, 3)
        self.text("RECHARGE UNIT", self.f_sm, CYAN, (mach.centerx, mach.y + 14), center=True)
        tube = pygame.Rect(TUBE_X, TUBE_TOP - 6, TUBE_W, TUBE_BOT - TUBE_TOP + 12)
        pygame.draw.rect(self.screen, (6, 12, 18), tube, border_radius=10)
        pygame.draw.rect(self.screen, (120, 160, 185), tube, 2, border_radius=10)
        band = pygame.Rect(TUBE_X - 14, BAND_TOP, TUBE_W + 28, BAND_BOT - BAND_TOP)
        in_band = self.pulse_in_band()
        pygame.draw.rect(self.screen, (30, 120, 70) if not in_band else (60, 220, 120), band, border_radius=6)
        pygame.draw.rect(self.screen, (170, 255, 200), band, 2, border_radius=6)
        self.text("< TARGET", self.f_tiny, (170, 255, 200), (band.right + 8, band.centery - 7))
        # falling current (a glowing line + faint trail)
        py = int(self.pulse_y)
        for n in range(1, 8):
            pygame.draw.line(self.screen, mix((6, 12, 18), (255, 245, 190), 0.30 - n * 0.04),
                             (TUBE_X + 4, py - n * 7), (TUBE_X + TUBE_W - 4, py - n * 7), 3)
        pygame.draw.line(self.screen, (255, 250, 210), (TUBE_X + 2, py), (TUBE_X + TUBE_W - 2, py), 6)
        pygame.draw.line(self.screen, (255, 255, 255), (TUBE_X - 12, py), (TUBE_X + TUBE_W + 12, py), 2)
        # core + charge cells
        ch = min(3, self.charges())
        core_col = OK if self.state in self.dfa.accepting and self.peeked else (70, 210, 235) if ch else (235, 155, 65)
        glow = int(21 + 2 * math.sin(t * 3) + self.core_glow * 9)
        pygame.draw.circle(self.screen, mix((14, 22, 36), core_col, 0.25), CORE, glow + 9)
        pygame.draw.circle(self.screen, core_col, CORE, glow)
        pygame.draw.circle(self.screen, (220, 252, 255), CORE, 8)
        self.text("REACTOR CORE", self.f_tiny, CYAN, (CORE[0], CORE[1] + 42), center=True)
        for n in range(3):
            cell = pygame.Rect(650 + n * 40, 482, 30, 20)
            pygame.draw.rect(self.screen, OK if n < ch else (30, 44, 56), cell, border_radius=4)
            pygame.draw.rect(self.screen, (160, 190, 205), cell, 1, border_radius=4)
        self.text(f"CHARGE {ch}/3", self.f_sm, OK if ch == 3 else TXT, (650, 460))
        # lever
        pygame.draw.rect(self.screen, (8, 12, 18), (LEVER_X - 6, LEVER_TOP, 12, LEVER_BOT - LEVER_TOP), border_radius=6)
        hy = int(LEVER_TOP + (LEVER_BOT - LEVER_TOP) * self.lever_t)
        pygame.draw.line(self.screen, (150, 155, 165), (LEVER_X, LEVER_TOP - 6), (LEVER_X, hy), 8)
        pygame.draw.circle(self.screen, (210, 70, 60), (LEVER_X, hy), 20)
        pygame.draw.circle(self.screen, (255, 170, 150), (LEVER_X - 6, hy - 6), 6)
        self.text("LEVER", self.f_sm, WARN, (LEVER_X, LEVER_BOT + 36), center=True)
        self.text("SPACE", self.f_tiny, DIM, (LEVER_X, LEVER_BOT + 54), center=True)
        if self.level_idx == 1:
            self.draw_flash(STAGE)

    # ---- level 3 ----
    def draw_bomb(self, t):
        s = self.screen
        self.draw_room((150, 40, 70))
        for i, o in enumerate(self.objects):
            self.draw_object(i, o, t)
        # darkness + flashlight: clues are only visible inside the beam (or once found)
        dk = self.dark
        dk.fill((0, 0, 0, 228))
        mx, my = pygame.mouse.get_pos()
        R = 135 if self.surge_t <= 0 else random.randint(20, 70)
        for k in range(10):
            pygame.draw.circle(dk, (0, 0, 0, int(228 * (1 - (k + 1) / 10))), (mx - STAGE.x, my - STAGE.y),
                               max(2, int(R * (1 - 0.09 * k))))
        for i, o in enumerate(self.objects):
            if i in self.found:
                pygame.draw.rect(dk, (0, 0, 0, 0), o["rect"].move(-STAGE.x, -STAGE.y).inflate(26, 26), border_radius=12)
        s.blit(dk, STAGE.topleft)
        pygame.draw.rect(s, (160, 55, 85), STAGE, 2, border_radius=14)
        self.text("BOMB ROOM // POWER OUT - sweep the FLASHLIGHT (mouse) and click what you find", self.f_sm, WARN, (50, 98))
        self.text(f"CLUES FOUND {self.clues_found()}/{self.clue_total()}", self.f_sm, OK, (50, 280))
        dis = self.disarm > 0
        body = pygame.Rect(240, 296, 380, 254)
        self.panel(body, (36, 28, 40), (160, 55, 85) if not dis else OK, 16, 3)
        for x in range(body.x + 14, body.right - 20, 28):
            pygame.draw.polygon(s, YELLOW, [(x, body.y + 5), (x + 14, body.y + 5), (x + 6, body.y + 12), (x - 8, body.y + 12)])
        pygame.draw.circle(s, OK if dis else mix((70, 12, 22), BAD, 0.5 + 0.5 * math.sin(t * 5)), (body.right - 24, body.bottom - 20), 7)
        self.text("SAFE" if dis else "ARMED", self.f_tiny, OK if dis else BAD, (body.right - 40, body.bottom - 20), right=True)
        lcd = pygame.Rect(262, 316, 226, 44)
        pygame.draw.rect(s, (5, 22, 18), lcd, border_radius=7)
        pygame.draw.rect(s, (65, 150, 105), lcd, 2, border_radius=7)
        cursor = "_" if (pygame.time.get_ticks() // 400) % 2 == 0 else " "
        self.text("DISARMING" if dis else (self.typed[-13:] or "AWAITING") + cursor, self.f_mid, (115, 255, 165), (lcd.x + 10, lcd.y + 12))
        tm = pygame.Rect(496, 316, 102, 44)
        pygame.draw.rect(s, (28, 8, 16), tm, border_radius=7)
        pygame.draw.rect(s, (155, 55, 85), tm, 2, border_radius=7)
        m, sec = divmod(max(0, int(self.time_left)), 60)
        self.text(f"{m:02d}:{sec:02d}", self.f_mid, BAD, tm.center, center=True)
        # signal scope: the typed bits drawn as a square wave
        sc = pygame.Rect(262, 368, 336, 78)
        pygame.draw.rect(s, (4, 16, 14), sc, border_radius=7)
        pygame.draw.rect(s, (55, 120, 95), sc, 2, border_radius=7)
        for gx in range(sc.x + 18, sc.right, 18):
            pygame.draw.line(s, (12, 40, 34), (gx, sc.y + 4), (gx, sc.bottom - 4), 1)
        wcol = BAD if (self.state == DEAD or self.flash > 0) else (110, 255, 160)
        hi, lo = sc.y + 26, sc.bottom - 12
        pts, x = [], sc.x + 8
        for b in self.typed[-18:]:
            yy = hi if b == "1" else lo
            pts.append((x, yy))
            x += 18
            pts.append((x, yy))
        if len(pts) >= 2:
            pygame.draw.lines(s, wcol, False, pts, 3)
        if pygame.time.get_ticks() // 300 % 2 == 0:
            pygame.draw.line(s, (200, 255, 220), (x, sc.y + 6), (x, sc.bottom - 6), 2)
        self.text("SIGNAL SCOPE", self.f_tiny, (70, 160, 125), (sc.x + 8, sc.y + 3))
        if dis:
            pygame.draw.rect(s, (60, 220, 120), (sc.x + 6, sc.bottom - 16, int((sc.w - 12) * min(1, self.disarm / 2.6)), 8))
        for r, sym, label, col in self.buttons:
            down = self.anim.get(sym, 0) > 0
            rr = r.move(0, 3 if down else 0)
            pygame.draw.rect(s, (175, 185, 195) if down else (222, 227, 234), rr, border_radius=10)
            pygame.draw.rect(s, (35, 45, 55), rr, 2, border_radius=10)
            self.text(sym, self.f_big, (15, 22, 30), rr.center, center=True)
        # rule scanner (lights up as clues are found)
        sx = pygame.Rect(640, 296, 200, 254)
        self.panel(sx, (10, 18, 28), (60, 100, 130), 12, 2)
        self.text("RULE SCANNER", self.f_sm, CYAN, (sx.centerx, sx.y + 14), center=True)
        for n, rule in enumerate(["starts1", "no00", "ends101", "odd"]):
            ry = sx.y + 36 + n * 52
            idx = next(i for i, o in enumerate(self.objects) if o.get("rule") == rule)
            if idx in self.found:
                label, cond = RULES[rule]
                good = cond(self.typed) if self.typed else False
                pygame.draw.circle(s, OK if good else (110, 40, 50), (sx.x + 22, ry + 16), 9)
                self.wrap(label, self.f_sm, TXT if good else DIM, sx.x + 40, ry + 6, 150)
            else:
                pygame.draw.circle(s, (40, 50, 62), (sx.x + 22, ry + 16), 9, 2)
                self.text("??? locked", self.f_sm, DIM, (sx.x + 40, ry + 8))
        self.text("scanner = readout only;", self.f_tiny, DIM, (sx.x + 10, sx.bottom - 34))
        self.text("the DFA decides", self.f_tiny, DIM, (sx.x + 10, sx.bottom - 20))
        if self.surge_t > 0:
            self.text("!! POWER SURGE !!", self.f_mid, WARN, (STAGE.centerx, 262), center=True)
        self.draw_flash(body)

    # ---------- DFA monitor ----------
    def draw_monitor(self):
        m = MONITOR
        self.panel(m, PANEL, (60, 72, 104), 12)
        self.text("DFA MONITOR", self.f_mid, CYAN, (m.x + 16, m.y + 10))
        hidden = self.level["secret"] and not self.peeked
        col = BAD if self.state == DEAD else OK if (self.state in self.dfa.accepting and not hidden) else TXT
        self.text("state: " + self.state, self.f_mid, col, (m.x + 16, m.y + 38))
        tag = "acceptance hidden (T reveals map, -10s)" if hidden else \
            "ACCEPTING" if self.state in self.dfa.accepting else "DEAD (trap)" if self.state == DEAD else "non-accepting"
        self.text(tag, self.f_tiny, DIM if hidden else col, (m.x + 16, m.y + 62))
        area = pygame.Rect(m.x + 8, m.y + 82, m.w - 16, 260)
        pygame.draw.rect(self.screen, (13, 19, 33), area, border_radius=10)
        self.draw_diagram(area, hidden)
        total = len(self.dfa.live_edges())
        known = sum(1 for s, a, _ in self.dfa.live_edges() if (s, a) in self.known)
        y = area.bottom + 8
        self.text(f"map discovered: {known}/{total} transitions", self.f_sm, OK if known == total else WARN, (m.x + 16, y))
        trace = " > ".join(self.trace[-6:])
        y = self.wrap("path: " + ("... " if len(self.trace) > 6 else "") + trace, self.f_sm, DIM, m.x + 16, y + 22, m.w - 32)
        if hidden:
            self.wrap("H = hint (-5s)   |   T = reveal full map (-10s)", self.f_tiny, DIM, m.x + 16, y + 4, m.w - 32)
        else:
            self.wrap("L = " + self.dfa.language, self.f_tiny, DIM, m.x + 16, y + 4, m.w - 32)

    def draw_diagram(self, area, hidden):
        dfa = self.dfa
        pos = {s: (area.x + 34 + u * (area.w - 68), area.y + 36 + v * (area.h - 86))
               for s, (u, v) in dfa.layout.items() if s != DEAD}
        edges = {}
        for (s, a), tgt in dfa.delta.items():
            if tgt != DEAD and (s, a) in self.known:
                edges.setdefault((s, tgt), []).append(a)
        hot = self.last_move
        for (s, tgt), labels in edges.items():
            is_hot = hot is not None and hot[0] == s and hot[1] in labels and self.state == tgt
            fl = max((self.edge_flash.get((s, a), 0) for a in labels), default=0)
            self.draw_edge(pos[s], pos[tgt], ",".join(labels), (s, tgt) in edges and (tgt, s) in edges, is_hot, fl)
        for s, p in pos.items():
            cur = s == self.state
            visited = s in self.trace
            fill = (28, 92, 112) if cur else (30, 48, 76) if visited else PANEL2
            pygame.draw.circle(self.screen, fill, (int(p[0]), int(p[1])), 17)
            ring = CYAN if cur else (110, 125, 160)
            pygame.draw.circle(self.screen, ring, (int(p[0]), int(p[1])), 17, 3 if cur else 2)
            if s in dfa.accepting and not hidden:
                pygame.draw.circle(self.screen, OK, (int(p[0]), int(p[1])), 12, 2)
            self.text(s, self.f_tiny, TXT, p, center=True)
        sp = pos[dfa.start]
        pygame.draw.line(self.screen, TXT, (sp[0] - 40, sp[1]), (sp[0] - 19, sp[1]), 2)
        pygame.draw.polygon(self.screen, TXT, [(sp[0] - 18, sp[1]), (sp[0] - 26, sp[1] - 5), (sp[0] - 26, sp[1] + 5)])
        if dfa.has_dead:
            dead = pygame.Rect(area.right - 78, area.bottom - 34, 68, 24)
            on = self.state == DEAD
            pygame.draw.rect(self.screen, (110, 28, 38) if on else (30, 22, 32), dead, border_radius=6)
            pygame.draw.rect(self.screen, BAD if on else (90, 60, 70), dead, 2, border_radius=6)
            self.text("qD trap", self.f_tiny, BAD if on else DIM, dead.center, center=True)

    def draw_edge(self, p0, p1, label, curved, hot, flash):
        col = mix((105, 120, 155), OK, 1.0) if hot else mix((105, 120, 155), (255, 235, 120), flash)
        w = 3 if hot or flash > 0.3 else 2
        R = 17
        if p0 == p1:      # self loop above the node
            c = (int(p0[0]), int(p0[1]) - R - 7)
            pygame.draw.circle(self.screen, col, c, 9, w)
            self.text(label, self.f_tiny, TXT if hot else (190, 200, 225), (c[0], c[1] - 18), center=True)
            return
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln
        off = 26 if curved else 0
        ctrl = ((p0[0] + p1[0]) / 2 + nx * off, (p0[1] + p1[1]) / 2 + ny * off)

        def unit(a, b):
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
            return (b[0] - a[0]) / d, (b[1] - a[1]) / d
        u0, u1 = unit(p0, ctrl), unit(p1, ctrl)
        a = (p0[0] + u0[0] * R, p0[1] + u0[1] * R)
        b = (p1[0] + u1[0] * (R + 3), p1[1] + u1[1] * (R + 3))
        pts = []
        for k in range(17):
            t = k / 16; q = 1 - t
            pts.append((q * q * a[0] + 2 * q * t * ctrl[0] + t * t * b[0],
                        q * q * a[1] + 2 * q * t * ctrl[1] + t * t * b[1]))
        pygame.draw.lines(self.screen, col, False, pts, w)
        d = unit(pts[-3], pts[-1])
        tip = pts[-1]
        left = (tip[0] - d[0] * 9 - d[1] * 5, tip[1] - d[1] * 9 + d[0] * 5)
        right = (tip[0] - d[0] * 9 + d[1] * 5, tip[1] - d[1] * 9 - d[0] * 5)
        pygame.draw.polygon(self.screen, col, [tip, left, right])
        mid = pts[8]
        sign = 1 if curved else -1
        self.text(label, self.f_tiny, TXT if hot else (190, 200, 225),
                  (mid[0] + nx * 11 * sign, mid[1] + ny * 11 * sign), center=True)

    # ---------- other scenes ----------
    def draw_menu(self):
        t = pygame.time.get_ticks() / 1000
        self.draw_stars()
        pulse = 0.75 + 0.25 * math.sin(t * 2)
        self.text("CIRCUIT ESCAPE", self.f_huge, mix(BG, CYAN, pulse), (W // 2, 170), center=True)
        self.text("a sci-fi puzzle adventure powered by Deterministic Finite Automata", self.f_mid, TXT, (W // 2, 230), center=True)
        lines = ["MISSION 1  Restore the Circuit   - drag the cables into the right order",
                 "MISSION 2  Reactor Recharge      - search the room, work the console, time the lever",
                 "MISSION 3  Final Override        - lights out! flashlight hunt, hidden clues, binary code",
                 "",
                 "Every input is a DFA transition and the DFA decides if you pass.",
                 f"A mistake costs a STRIKE and {TIME_PENALTY}s. {MAX_STRIKES} strikes or 0:00 = BOOM.",
                 "H hint (-5s)  |  T reveal DFA map (-10s)  |  M mute  |  F11 fullscreen  |  ESC quit"]
        for i, l in enumerate(lines):
            self.text(l, self.f_sm, DIM if i > 2 else TXT, (W // 2, 300 + i * 28), center=True)
        if int(t * 2) % 2 == 0:
            self.text("Press ENTER or click to start", self.f_big, OK, (W // 2, 560), center=True)

    def draw_cleared(self):
        info = self.cleared_info
        self.draw_stars(0.7)
        self.text(info["title"].split(" - ")[0] + " CLEARED!", self.f_big, OK, (W // 2, 110), center=True)
        self.text("The DFA ACCEPTED your string", self.f_mid, TXT, (W // 2, 160), center=True)
        box = pygame.Rect(180, 200, W - 360, 200)
        self.panel(box, PANEL, (60, 72, 104), 14)
        self.text(f"L = {info['language']}", self.f_sm, CYAN, (box.x + 24, box.y + 20))
        s = info["string"]
        self.text(f"string : {s if len(s) < 40 else s[:37] + '...'}", self.f_mid, TXT, (box.x + 24, box.y + 54))
        y = self.wrap("path   : " + "  >  ".join(info["path"]), self.f_sm, OK, box.x + 24, box.y + 94, box.w - 48)
        self.text(f"final state {info['path'][-1]} is accepting  |  strikes this mission: {info['strikes']}",
                  self.f_sm, DIM, (box.x + 24, box.bottom - 34))
        self.text("NEXT: " + self.level["title"], self.f_mid, WARN, (W // 2, 440), center=True)
        self.wrap(self.level["story"], self.f_sm, DIM, 220, 480, W - 440)
        self.text("Timer paused. Press ENTER or click to continue", self.f_mid, OK, (W // 2, 620), center=True)

    def draw_win(self):
        t = pygame.time.get_ticks() / 1000
        self.draw_stars()
        for k in range(3):
            r = int(((t * 0.6 + k / 3) % 1) * 340)
            pygame.draw.circle(self.screen, mix(OK, BG, (r / 340) ** 0.5), (W // 2, 200), r, 3)
        self.text("BOMB DEFUSED!", self.f_huge, OK, (W // 2, 200), center=True)
        self.text("The spaceship is safe. You escaped!", self.f_mid, TXT, (W // 2, 290), center=True)
        for i, l in enumerate([f"Time left   : {int(self.time_left)}s", f"Strikes     : {self.total_strikes}",
                               f"Submissions : {self.attempts}", f"SCORE       : {self.score}",
                               f"Best (this session): {self.best_score}", f"RANK        : {self.rank}"]):
            self.text(l, self.f_mid, WARN if l.startswith("SCORE") else TXT, (W // 2, 350 + i * 32), center=True)
        self.text("TAB = open the DFA TEST LAB", self.f_sm, CYAN, (W // 2, 566), center=True)
        self.text("Press ENTER or click to play again  |  ESC to quit", self.f_sm, DIM, (W // 2, 600), center=True)

    def draw_lab(self):
        self.draw_stars(0.7)
        self.text("DFA TEST LAB  -  valid & invalid string testing", self.f_big, CYAN, (W // 2, 40), center=True)
        self.text("Each row runs through the same transition tables the game uses (and make_jff.py exports to JFLAP).",
                  self.f_sm, DIM, (W // 2, 78), center=True)
        cols = (90, 170, 330, 800)
        for cx, h in zip(cols, ("MISSION", "STRING", "PATH THROUGH THE DFA", "VERDICT")):
            self.text(h, self.f_sm, WARN, (cx, 108))
        y = 134
        for name, dfa, w in TESTS:
            path = dfa.run(w)
            ok = path[-1] in dfa.accepting
            verdict = "ACCEPT" if ok else ("REJECT (trap state)" if path[-1] == DEAD else "REJECT (not accepting)")
            col = OK if ok else BAD
            self.text(name, self.f_sm, DIM, (cols[0], y))
            self.text(w or "(empty)", self.f_sm, TXT, (cols[1], y))
            self.text(" > ".join(path), self.f_sm, DIM, (cols[2], y))
            self.text(verdict, self.f_sm, col, (cols[3], y))
            y += 25
        self.wrap("LIMITS (CO4): a DFA has finite memory. It can count to 3 (Mission 2) but can NOT check 'equal number of 0s and 1s' "
                  "or 'n charges then n seals' for unbounded n - that needs a PDA (stack) or a Turing machine. Mission 2 stays "
                  "regular only because the 3 is fixed.", self.f_sm, TXT, 90, y + 14, W - 180)
        self.text("TAB = back  |  ENTER or click = play again  |  ESC = quit", self.f_sm, OK, (W // 2, 672), center=True)

    def draw_lose(self):
        t = self.explode_t
        s = self.screen
        cx, cy = W // 2, 300
        if t < 1.3:
            pygame.draw.circle(s, mix((255, 210, 140), BG, t / 1.3), (cx, cy), int(t * 760), max(2, int(22 * (1 - t / 1.3))))
        if t < 1.7:
            k = t / 1.7
            R = 30 + 300 * math.sqrt(k)
            for scale, col in ((1.0, (170, 35, 10)), (0.78, (240, 100, 20)), (0.52, (255, 195, 60)), (0.26, (255, 250, 210))):
                pygame.draw.circle(s, mix(col, BG, k ** 2), (cx, cy), int(R * scale * (1 - 0.35 * k * (1 - scale))))
        for p in self.particles:
            if p["life"] > 0:
                f = p["life"] / p["max"]
                pygame.draw.circle(s, mix(p["col"], BG, 1 - f), (int(p["x"]), int(p["y"])), max(1, int(p["size"] * (0.4 + 0.6 * f))))
        if t < 0.14:
            s.fill(mix((255, 255, 255), (255, 220, 160), t / 0.14))
        a = (t - 1.2) / 0.6
        if a > 0:
            self.text("BOOM!", self.f_huge, mix(BG, BAD, a), (W // 2, 130), center=True)
            self.text("MISSION FAILED", self.f_big, mix(BG, TXT, a), (W // 2, 510), center=True)
            self.text(self.fail_reason, self.f_sm, mix(BG, WARN, a), (W // 2, 552), center=True)
            self.text(f"You reached mission {self.level_idx + 1} of {len(LEVELS)} | strikes: {self.total_strikes}",
                      self.f_sm, mix(BG, DIM, a), (W // 2, 580), center=True)
            if t > 1.6:
                self.text("Press ENTER or click to try again  |  ESC to quit", self.f_sm, mix(BG, OK, a), (W // 2, 640), center=True)

    def draw(self):
        self.canvas.fill(BG)
        if self.scene == "menu":
            self.draw_menu()
        elif self.scene == "play":
            self.draw_play()
        elif self.scene == "cleared":
            self.draw_cleared()
        elif self.scene == "win":
            self.draw_win()
        elif self.scene == "lab":
            self.draw_lab()
        else:
            self.draw_lose()
        self.canvas.blit(self.scan, (0, 0))
        amp = int(10 * self.shake / 0.45) if self.scene == "play" else \
            int(18 * max(0.0, 1 - self.explode_t / 1.4)) if self.scene == "lose" else 0
        self.display.fill(BG)
        self.display.blit(self.canvas, (random.randint(-amp, amp), random.randint(-amp, amp)) if amp else (0, 0))
        pygame.display.flip()

    def run(self):
        while True:
            dt = min(self.clock.tick(60) / 1000, 0.1)
            for ev in pygame.event.get():
                self.handle(ev)
            self.update(dt)
            self.draw()


if __name__ == "__main__":
    Game().run()