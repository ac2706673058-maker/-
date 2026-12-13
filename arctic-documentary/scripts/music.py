"""Original score for the documentary, written as code (D minor / F major, cue-by-cue to the timeline).
Writes one MIDI file per stem (tempo fixed at 60 BPM so 1 beat = 1 second; cues keep their own beat grids).

usage: music.py <outdir>
"""
import itertools, json, os, random, sys
import mido

TPB = 960
random.seed(11)
PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8,
      "A": 9, "A#": 10, "Bb": 10, "B": 11}


def n(s):
    """'D4' -> 62, 'Bb2' -> 46"""
    name, octv = (s[:2], s[2:]) if len(s) > 2 and s[1] in "#b" else (s[:1], s[1:])
    return 12 * (int(octv) + 1) + PC[name]


CHORD = {
    "Dm": [2, 5, 9], "Dm9": [2, 5, 9, 4, 0], "Dmadd9": [2, 5, 9, 4], "Bb": [10, 2, 5], "Bbmaj7": [10, 2, 5, 9],
    "F": [5, 9, 0], "Fadd9": [5, 9, 0, 7], "C": [0, 4, 7], "Cadd9": [0, 4, 7, 2], "Gm": [7, 10, 2], "Gm7": [7, 10, 2, 5],
    "Gm9": [7, 10, 2, 5, 9], "A": [9, 1, 4], "A7": [9, 1, 4, 7], "Asus4": [9, 2, 4], "Am": [9, 0, 4], "Am7": [9, 0, 4, 7],
    "Eb": [3, 7, 10], "Ebmaj7": [3, 7, 10, 2],
}


class Stem:
    def __init__(self, name):
        self.name, self.ev, self.progs = name, [], {}

    def prog(self, ch, program, bank=0, vol=100, rev=0, pan=64):
        self.progs[ch] = (bank, program, vol, rev, pan)

    def note(self, ch, t, dur, pitch, vel, human=0.0):
        if human:
            t += random.uniform(-human, human)
            vel += random.randint(-5, 5)
        vel = max(1, min(127, int(vel)))
        t = max(0.0, t)
        self.ev.append([t, max(0.03, dur), ch, int(pitch), vel])

    def cc(self, ch, t, num, val):
        self.ev.append([max(0.0, t), None, ch, num, max(0, min(127, int(val)))])

    def ramp(self, ch, t0, t1, v0, v1, num=11, rate=24):
        k = max(2, int((t1 - t0) * rate))
        for i in range(k + 1):
            self.cc(ch, t0 + (t1 - t0) * i / k, num, v0 + (v1 - v0) * i / k)

    def bend(self, ch, t0, t1, b0, b1, rate=40):
        k = max(2, int((t1 - t0) * rate))
        for i in range(k + 1):
            self.ev.append([t0 + (t1 - t0) * i / k, "bend", ch, int(b0 + (b1 - b0) * i / k), 0])

    def save(self, path):
        # trim overlapping same-pitch notes on a channel so a note-off never cuts a later note
        notes = sorted([e for e in self.ev if isinstance(e[1], float) or isinstance(e[1], int)], key=lambda e: (e[2], e[3], e[0]))
        for a, b in zip(notes, notes[1:]):
            if a[2] == b[2] and a[3] == b[3] and a[0] + a[1] > b[0] - 0.01:
                a[1] = max(0.02, b[0] - a[0] - 0.01)
        msgs = []
        for ch, (bank, program, vol, rev, pan) in self.progs.items():
            if bank:
                msgs.append((0.0, 0, mido.Message("control_change", channel=ch, control=0, value=bank)))
            msgs.append((0.0, 0, mido.Message("program_change", channel=ch, program=program)))
            for num, val in ((7, vol), (11, 100), (91, rev), (93, 0), (10, pan)):
                msgs.append((0.0, 0, mido.Message("control_change", channel=ch, control=num, value=val)))
        for t, d, ch, p, v in self.ev:
            if d is None:
                msgs.append((t, 1, mido.Message("control_change", channel=ch, control=p, value=v)))
            elif d == "bend":
                msgs.append((t, 1, mido.Message("pitchwheel", channel=ch, pitch=max(-8192, min(8191, p)))))
            else:
                msgs.append((t, 2, mido.Message("note_on", channel=ch, note=p, velocity=v)))
                msgs.append((t + d, 0, mido.Message("note_off", channel=ch, note=p, velocity=0)))
        msgs.sort(key=lambda m: (m[0], m[1]))
        mid = mido.MidiFile(ticks_per_beat=TPB)
        tr = mido.MidiTrack(); mid.tracks.append(tr)
        tr.append(mido.MetaMessage("set_tempo", tempo=1_000_000))
        last = 0
        for t, _, m in msgs:
            tick = int(round(t * TPB))
            m.time = tick - last
            last = tick
            tr.append(m)
        tr.append(mido.MetaMessage("end_of_track", time=TPB * 2))
        mid.save(path)


class Cue:
    def __init__(self, t0, bpm, bpb=4):
        self.t0, self.spb, self.bpb = t0, 60.0 / bpm, bpb

    def t(self, bar, beat=0.0):
        return self.t0 + (bar * self.bpb + beat) * self.spb

    def d(self, beats):
        return beats * self.spb


def voicing(chord, lo, hi, nv, prev=None):
    pcs = CHORD[chord]
    cands = [p for p in range(lo, hi + 1) if p % 12 in pcs]
    best, bc = None, 1e9
    for combo in itertools.combinations(cands, nv):
        s = {p % 12 for p in combo}
        if pcs[0] not in s or pcs[1] not in s:
            continue
        gaps = [b - a for a, b in zip(combo, combo[1:])]
        if any(g < 3 and a < 55 for g, a in zip(gaps, combo)) or any(g == 1 for g in gaps):
            continue
        cost = -4 * len(s)
        if prev:
            cost += sum(abs(a - b) for a, b in zip(combo, sorted(prev))) * 0.6
        else:
            cost += abs(sum(combo) / nv - (lo + hi) / 2) * 0.5
        cost += 0.15 * (combo[-1] - combo[0])
        if cost < bc:
            best, bc = combo, cost
    return list(best)


def pad(st, ch, prog_chords, lo, hi, nv, vel, legato=0.12):
    """prog_chords: list of (t_start, t_end, chord). Voice-led sustained chords."""
    prev = None
    for t0, t1, c in prog_chords:
        v = voicing(c, lo, hi, nv, prev)
        for p in v:
            st.note(ch, t0, t1 - t0 + legato, p, vel)
        prev = v


def bassline(st, ch, prog_chords, octave, vel, rhythm=None):
    for t0, t1, c in prog_chords:
        root = 12 * (octave + 1) + CHORD[c][0]
        if rhythm is None:
            st.note(ch, t0, t1 - t0 + 0.05, root, vel)
        else:
            for off, dur, v in rhythm(t0, t1):
                st.note(ch, t0 + off, dur, root, vel * v, human=0.01)


def arp(st, ch, t0, t1, chord, step, lo, hi, vel, pattern="up", dur_mult=1.6, human=0.008, accent=4):
    tones = [p for p in range(lo, hi + 1) if p % 12 in CHORD[chord]]
    if pattern == "updown":
        seq = tones + tones[-2:0:-1]
    elif pattern == "down":
        seq = tones[::-1]
    else:
        seq = tones
    t, i = t0, 0
    while t < t1 - 1e-6:
        v = vel * (1.12 if i % accent == 0 else 0.92)
        st.note(ch, t, step * dur_mult, seq[i % len(seq)], v, human=human)
        t += step; i += 1


def melody(st, ch, cue, bar, beat, notes, vel, human=0.01, legato=1.02):
    """notes: list of (pitch_name or None, beats[, vel_mult])"""
    pos = bar * cue.bpb + beat
    for item in notes:
        pn, b = item[0], item[1]
        vm = item[2] if len(item) > 2 else 1.0
        if pn:
            st.note(ch, cue.t(0, pos), cue.d(b) * legato, n(pn), vel * vm, human=human)
        pos += b


def gliss(st, ch, t0, dur, lo, hi, chord, vel, up=True):
    tones = [p for p in range(lo, hi + 1) if p % 12 in CHORD[chord]]
    if not up:
        tones = tones[::-1]
    step = dur / len(tones)
    for i, p in enumerate(tones):
        st.note(ch, t0 + i * step, 1.2, p, vel * (0.7 + 0.5 * i / len(tones)))


def roll(st, ch, t0, t1, pitch, v0, v1, rate=16):
    k = max(2, int((t1 - t0) * rate))
    for i in range(k):
        st.note(ch, t0 + i / rate, 0.12, pitch, v0 + (v1 - v0) * i / k)


def bars(cue, chords, start_bar=0, beats_each=None):
    """Turn a chord list into (t0, t1, chord) using the cue's bar grid. Items: 'Dm' or ('Dm', beats)."""
    out, pos = [], start_bar * cue.bpb
    for c in chords:
        name, b = (c, cue.bpb) if isinstance(c, str) else c
        out.append((cue.t(0, pos), cue.t(0, pos + b), name))
        pos += b
    return out


# ============================================================================ score
S, B, WD, K, V, P = (Stem(x) for x in ("strings", "brass", "winds", "keys", "choir", "perc"))
S.prog(0, 49, rev=40); S.prog(1, 49, rev=40); S.prog(2, 48, rev=40); S.prog(3, 42, rev=35, pan=50); S.prog(4, 43, rev=35, pan=58)
S.prog(5, 45, rev=40); S.prog(6, 44, rev=40); S.prog(7, 40, rev=40, pan=70)
B.prog(0, 60, rev=40, pan=56); B.prog(1, 57, rev=40, pan=74); B.prog(2, 58, rev=40, pan=70)
WD.prog(0, 73, rev=40, pan=70); WD.prog(1, 71, rev=40, pan=58); WD.prog(2, 68, rev=40, pan=66); WD.prog(3, 70, rev=40, pan=60)
K.prog(0, 0, rev=40); K.prog(1, 46, rev=45, pan=52); K.prog(2, 8, rev=55, pan=76); K.prog(3, 9, rev=55, pan=70)
V.prog(0, 52, rev=50); V.prog(1, 53, rev=50); V.prog(2, 94, rev=50); V.prog(3, 92, rev=50, pan=72); V.prog(5, 91, rev=55)
P.prog(0, 47, rev=40); P.prog(9, 48, rev=40)  # channel 10 = drum bank; 48 = Orchestra Kit
CUES = {}


def all_exp(t, val, chans=((S, 0), (S, 1), (S, 2), (S, 3), (S, 4), (V, 0), (V, 1), (V, 2), (B, 0), (B, 1), (B, 2))):
    for st, ch in chans:
        st.cc(ch, t, 11, val)


# ---------------------------------------------------------------- Q1 cold open 0 -> 26.5 (title hit)
c = Cue(0.25, 64); CUES["cold_open"] = c
prog = bars(c, ["Dmadd9", "Dmadd9", "Bbmaj7", "F", "C", "Gm", ("Asus4", 2), ("A", 2)])
V.note(2, 0.25, 26.4, n("D3"), 46); V.note(2, 0.25, 26.4, n("A3"), 40); V.ramp(2, 0.25, 26.2, 55, 100)
pad(S, 0, prog, 62, 81, 3, 46); S.ramp(0, 0.25, 26.3, 50, 112)
pad(S, 1, prog[2:], 45, 64, 3, 52); S.ramp(1, c.t(2), 26.3, 55, 112)
bassline(S, 4, prog[2:], 2, 58); bassline(S, 3, prog[4:], 3, 52); S.ramp(4, c.t(2), 26.3, 70, 115); S.ramp(3, c.t(4), 26.3, 70, 112)
pno = [("A4", 1.5), ("D5", 1.0), ("E5", 1.5), ("F5", 3), ("E5", 1), ("D5", 2), ("C5", 1), ("A4", 1), ("C5", 3), ("A4", 1),
       ("G4", 2), ("E5", 2), ("D5", 2), ("Bb4", 2), ("A4", 2), ("C#5", 1), ("E5", 1)]
melody(K, 0, c, 0, 0, pno, 50, legato=1.6)
for i, (t0, t1, ch_) in enumerate(prog):
    K.note(0, t0, t1 - t0 + 0.5, 12 * 3 + CHORD[ch_][0], 38 + 3 * i)
    K.cc(0, t0 + 0.02, 64, 127); K.cc(0, t1 - 0.04, 64, 0)
for (t0, t1, ch_) in prog[3:6]:
    arp(K, 1, t0, t1, ch_, c.d(0.5), 50, 79, 40)
B.note(0, c.t(5), c.d(4), n("Bb3"), 52); B.note(0, c.t(5), c.d(4), n("D4"), 50)
B.note(0, c.t(6), c.d(4) + 0.1, n("A3"), 58); B.note(0, c.t(6), c.d(2), n("D4"), 56); B.note(0, c.t(6, 2), c.d(2) + 0.1, n("C#4"), 60)
B.note(0, c.t(6, 2), c.d(2) + 0.1, n("E4"), 60); B.ramp(0, c.t(5), 26.4, 60, 120)
roll(P, 0, c.t(6), 26.45, n("A2"), 25, 105)

# ---------------------------------------------------------------- Q2 title 26.5 -> 33.0
c = Cue(26.5, 64); CUES["title"] = c
all_exp(26.49, 118)
hit = [(26.5, 30.25, "Dm"), (30.25, 33.4, "Bb")]
pad(S, 1, hit, 50, 67, 4, 100); pad(S, 2, hit, 62, 77, 4, 98); pad(V, 0, hit, 55, 77, 4, 92)
bassline(S, 4, hit, 2, 110); bassline(S, 3, hit, 3, 100); bassline(B, 2, hit, 2, 96)
B.note(1, 26.5, 3.8, n("D3"), 96); B.note(1, 26.5, 3.8, n("A3"), 92); B.note(1, 30.25, 3.1, n("Bb2"), 86); B.note(1, 30.25, 3.1, n("F3"), 84)
melody(B, 0, c, 0, 0, [("A4", 1), ("D5", 1), ("E5", 1), ("F5", 1), ("E5", 1.5), ("D5", 0.5), ("C5", 1), ("D5", 2.6)], 100)
P.note(0, 26.5, 2.0, n("D3"), 124); P.note(0, c.t(0, 3), 1.0, n("A2"), 92); P.note(0, c.t(1), 1.5, n("D3"), 96)
P.note(9, 26.5, 3.0, 36, 124); P.note(9, 26.5, 3.0, 49, 112); P.note(9, c.t(1), 2.0, 36, 90)
gliss(K, 1, c.t(1), 0.9, n("D3"), n("D6"), "Bb", 70)
for st, ch in ((S, 1), (S, 2), (S, 3), (S, 4), (V, 0), (B, 0), (B, 1), (B, 2)):
    st.ramp(ch, 31.2, 33.3, 118, 30)

# ---------------------------------------------------------------- Q3 map 33.0 -> 54.0
c = Cue(33.0, 96); CUES["map"] = c
all_exp(33.35, 90)
V.note(5, 33.0, 5.3, n("D4"), 52); V.note(5, 33.0, 5.3, n("A4"), 48); V.note(5, 33.0, 5.3, n("E5"), 44)
V.ramp(5, 33.0, 34.5, 40, 95); V.ramp(5, 36.5, 38.6, 95, 40)
pent = ["D6", "F6", "G6", "A6", "C7", "D7", "A5", "C6"]
t = 33.2
while t < 52.5:
    if random.random() < (0.75 if t < 38 else 0.35):
        K.note(2, t, 0.8, n(random.choice(pent)), random.randint(32, 52))
    t += c.d(0.5)
prog = bars(c, ["Dm", "Bb", "F", "C", "Gm", ("Asus4", 2), ("A", 2), ("Dm", 4)], start_bar=2)
pad(S, 1, prog, 50, 67, 3, 62); S.ramp(1, 38.0, 52.8, 70, 108); S.ramp(1, 53.0, 55.5, 108, 40)
for t0, t1, ch_ in prog[:-1]:
    v = voicing(ch_, 62, 76, 3)
    pat = [v[0], v[1], v[2], v[1]] * 2
    for i, p in enumerate(pat):
        S.note(2, t0 + i * c.d(0.5), c.d(0.45), p, 58 + (10 if i % 4 == 0 else 0), human=0.006)
S.ramp(2, 38.0, 52.9, 62, 110)
bassline(S, 4, prog, 2, 72, rhythm=lambda a, b: [(0, (b - a) / 2, 1.0), ((b - a) / 2, (b - a) / 2, 0.85)])
bassline(S, 3, prog[1:], 3, 64)
for (bar, beat, notes) in [(4, 0, ["A3", "C4"]), (5, 0, ["G3", "C4"]), (6, 0, ["G3", "Bb3", "D4"]), (7, 0, ["A3", "D4"]), (7, 2, ["A3", "C#4", "E4"])]:
    for pn in notes:
        B.note(0, c.t(bar, beat), c.d(4 if beat == 0 and bar < 7 else 2) + 0.1, n(pn), 66)
B.ramp(0, c.t(4), c.t(8), 70, 112); B.ramp(0, c.t(8), 55.0, 112, 50)
for bar in range(4, 9):
    P.note(0, c.t(bar), 1.0, n("D3") if bar % 2 == 0 else n("A2"), 58 + 6 * (bar - 4))
for bar in (6, 7):
    P.note(9, c.t(bar), 1.0, 36, 60 + 10 * (bar - 6))
S.note(1, c.t(8), 2.6, n("D3"), 70)

# ---------------------------------------------------------------- Q4 chapter 1 card + bear 54.0 -> 93.0
all_exp(53.9, 85)
gliss(K, 1, 54.0, 0.8, n("D3"), n("A5"), "Dm", 62)
pad(S, 1, [(54.0, 57.7, "Dm")], 50, 65, 3, 62); S.ramp(1, 54.0, 55.6, 50, 100); S.ramp(1, 55.6, 57.6, 100, 75)
B.note(0, 54.2, 3.3, n("D4"), 60); B.ramp(0, 54.2, 55.8, 50, 100); B.ramp(0, 55.8, 57.5, 100, 60)
roll(P, 0, 54.0, 55.4, n("D3"), 25, 70)
c = Cue(57.6, 72); CUES["bear"] = c
prog = bars(c, ["Dm", "Bb", "F", "C", "Dm", "Gm", "Bb", "A", "Dm", "Bb", ("Gm", 2), ("A", 2)])
pad(S, 1, prog, 50, 69, 4, 64); S.ramp(1, 57.6, 60.0, 60, 92)
bassline(S, 4, prog, 2, 70)
bassline(S, 3, prog, 3, 60, rhythm=lambda a, b: [(0, (b - a) / 2, 1.0), ((b - a) / 2, (b - a) / 2, 0.8)])
mel = [("A4", 1), ("D5", 1), ("E5", 1), ("F5", 1), ("D5", 3), ("F5", 1), ("E5", 1.5), ("C5", 0.5), ("A4", 2), ("G4", 2), ("C5", 1), ("E5", 1),
       ("F5", 2), ("E5", 1), ("D5", 1), ("D5", 2), ("Bb4", 1), ("G4", 1), ("D5", 1), ("F5", 1), ("Bb5", 2), ("A5", 2), ("G5", 1), ("E5", 1),
       ("F5", 3), ("E5", 1), ("D5", 4), ("Bb4", 2), ("A4", 2)]
melody(S, 0, c, 0, 0, mel, 58, legato=1.08)
S.ramp(0, 57.6, 60.0, 70, 96)
melody(B, 0, c, 4, 0, [("F4", 2), ("E4", 1), ("D4", 1), ("D4", 2), ("Bb3", 1), ("G3", 1), ("D4", 1), ("F4", 1), ("Bb4", 2), ("A4", 2), ("G4", 1), ("E4", 1)], 56)
for t0, t1, ch_ in prog[2:]:
    arp(K, 1, t0, t1, ch_, c.d(0.5), 55, 79, 38)
roll(P, 0, c.t(6), c.t(8) - 0.05, n("A2"), 20, 70); P.note(0, c.t(8), 1.5, n("D3"), 82)
P.note(9, c.t(8), 2.0, 36, 70)

# ---------------------------------------------------------------- Q5 hunt 93.0 -> 125.0
c = Cue(93.0, 100); CUES["hunt"] = c
all_exp(92.95, 100)
for bar in range(0, 6):
    t0 = c.t(bar)
    cello = ["D3", "D3", "D3", "Eb3", "D3", "D3", "C3", "D3"]
    for i, pn in enumerate(cello):
        S.note(3, t0 + i * c.d(0.5), c.d(0.42), n(pn), 70 + (16 if i in (0, 3) else 0) + 2 * bar, human=0.005)
    for i in range(4):
        S.note(4, t0 + i * c.d(1), c.d(0.6), n("D2"), 78 + 3 * bar, human=0.005)
    if bar >= 1:
        P.note(9, t0, 0.6, 36, 64 + 6 * bar); P.note(9, c.t(bar, 2), 0.6, 36, 56 + 6 * bar)
        P.note(9, c.t(bar, 3.5), 0.4, 41, 58 + 5 * bar)
    if bar >= 2:
        P.note(0, t0, 0.8, n("D3"), 60 + 8 * bar)
S.note(6, c.t(2), c.t(6) - c.t(2) + 0.3, n("A4"), 44); S.note(6, c.t(2), c.t(6) - c.t(2) + 0.3, n("Bb4"), 40)
S.ramp(6, c.t(2), c.t(6), 50, 118); S.ramp(6, c.t(6), 108.4, 118, 20)
B.note(1, c.t(3), c.d(4), n("D2"), 60); B.note(1, c.t(4), c.d(8) + 0.2, n("Eb2"), 64); B.ramp(1, c.t(3), c.t(6), 60, 120); B.ramp(1, c.t(6), 107.2, 120, 0)
V.note(3, 93.2, 15.2, n("A5"), 44); V.ramp(3, 93.2, 104.0, 40, 100); V.ramp(3, 106.0, 108.6, 100, 30)
# 106.8-108.6: held breath (heartbeat in SFX) -- p8 "落空": soft unresolved chords
all_exp(108.5, 80)
pad(S, 1, [(108.6, 111.0, "Bbmaj7"), (111.0, 113.5, "Gm9")], 43, 69, 4, 50)
for t0, pn in ((108.6, "D5"), (110.2, "A4"), (111.8, "F4")):
    K.note(0, t0, 2.4, n(pn), 46)
K.cc(0, 108.55, 64, 127); K.cc(0, 113.3, 64, 0)
c = Cue(113.4, 76); CUES["swim"] = c
prog = bars(c, ["F", "C", "Dm", ("Bb", 2), ("C", 2)])
pad(S, 0, prog, 60, 79, 3, 58); S.ramp(0, 113.4, 122.9, 60, 112); S.ramp(0, 123.0, 125.4, 112, 40)
pad(S, 1, prog, 45, 62, 3, 60); S.ramp(1, 113.4, 122.9, 70, 112); S.ramp(1, 123.0, 125.4, 112, 40)
for t0, t1, ch_ in prog:
    arp(S, 2, t0, t1, ch_, c.d(0.5), 55, 72, 56, pattern="updown", dur_mult=1.1)
S.ramp(2, 113.4, 122.9, 60, 110); S.ramp(2, 123.0, 125.0, 110, 30)
bassline(S, 4, prog, 2, 70)
melody(B, 0, c, 0, 0, [("C4", 1), ("F4", 1), ("G4", 1), ("A4", 1), ("G4", 2), ("E4", 1), ("C4", 1), ("D4", 1), ("E4", 1), ("F4", 1),
                       ("A4", 1), ("G4", 2), ("F4", 1), ("E4", 1.2)], 60)
B.ramp(0, 113.4, 122.9, 70, 105); B.ramp(0, 123.0, 125.2, 105, 30)
roll(P, 0, c.t(3), c.t(3, 3.6), n("A2"), 20, 66)

# ---------------------------------------------------------------- Q6 chapter 2 card + life 125.0 -> 203.0
all_exp(124.95, 90)
gliss(K, 1, 125.0, 1.0, n("F3"), n("F6"), "F", 64)
melody(K, 2, Cue(125.4, 120), 0, 0, [("C6", 1), ("F6", 1), ("G6", 1), ("A6", 3)], 52, legato=2.0)
pad(S, 1, [(125.0, 128.7, "F")], 53, 69, 3, 52); pad(V, 2, [(125.0, 128.8, "Fadd9")], 53, 72, 3, 44)
c = Cue(128.6, 104); CUES["walrus"] = c
prog = bars(c, ["F", "C", "Dm", "Bb", "F", "C", "Bb", "C", "F", "Bb", "C"])
for t0, t1, ch_ in prog:
    root = CHORD[ch_][0]
    lo_root = 12 * 3 + root if root <= 4 else 12 * 2 + root + (12 if root < 5 else 0)
    v = voicing(ch_, 60, 72, 2)
    for beat in range(4):
        tt = t0 + beat * c.spb
        if beat % 2 == 0:
            S.note(5, tt, 0.5, lo_root if beat == 0 else lo_root + 7, 76, human=0.008)
        else:
            for p in v:
                S.note(5, tt, 0.4, p, 58, human=0.008)
S.ramp(5, 128.6, 130.0, 80, 100)
bsn = [("F3", 1), ("A3", 1), ("C4", 1.5), ("A3", 0.5), ("G3", 1), ("E3", 1), ("C3", 2)]
melody(WD, 3, c, 0, 0, bsn, 72, legato=0.9)
melody(WD, 1, c, 2, 0, [("A4", 1), ("G4", 1), ("F4", 1), ("D4", 1), ("F4", 2), ("D4", 2)], 54, legato=0.95)
melody(WD, 3, c, 4, 0, [("F3", 1), ("A3", 1), ("C4", 1), ("F4", 1), ("E4", 1), ("D4", 1), ("C4", 2)], 62, legato=0.9)
melody(WD, 1, c, 6, 0, [("D5", 1.5), ("C5", 0.5), ("Bb4", 1), ("A4", 1), ("G4", 2), ("C5", 2)], 50, legato=0.95)
melody(WD, 3, c, 8, 0, [("F3", 1), ("C3", 1), ("F3", 1), ("A3", 1), ("Bb3", 2), ("D4", 2), ("C4", 1), ("E3", 1), ("G3", 1), ("C3", 1)], 66, legato=0.9)
pad(S, 1, prog, 53, 69, 3, 46)
c = Cue(153.0, 84); CUES["muskox"] = c
all_exp(152.95, 92)
prog = bars(c, ["Dm", "Bb", "F", "C", "Dm", "Gm", "Bb", "C", ("Dm", 2), ("A", 2)])
pad(S, 1, prog, 50, 69, 4, 62); S.ramp(1, 153.0, 156.0, 60, 95)
bassline(S, 4, prog, 2, 72)
melody(B, 0, c, 0, 0, [("D4", 2), ("F4", 1), ("A4", 1), ("Bb4", 2), ("A4", 1), ("F4", 1), ("A4", 2), ("G4", 1), ("F4", 1), ("E4", 4)], 60)
for t0, t1, ch_ in prog[5:]:
    v = voicing(ch_, 57, 72, 3)
    for k in range(int(round((t1 - t0) / c.spb))):
        tt = t0 + k * c.spb
        S.note(2, tt, c.d(0.48), v[k % 3], 66, human=0.006)
        S.note(2, tt + c.d(0.5), c.d(0.22), v[(k + 1) % 3], 54, human=0.006)
        S.note(2, tt + c.d(0.75), c.d(0.22), v[(k + 2) % 3], 54, human=0.006)
S.ramp(2, c.t(5), c.t(8), 60, 102)
for bar in range(5, 9):
    P.note(0, c.t(bar), 0.8, n("D3"), 54 + 4 * (bar - 5)); P.note(0, c.t(bar, 2), 0.8, n("A2"), 48 + 4 * (bar - 5))
melody(S, 0, c, 4, 0, [("F5", 2), ("E5", 1), ("D5", 1), ("D5", 2), ("Bb4", 1), ("G4", 1), ("D5", 1), ("F5", 1), ("Bb5", 2), ("G5", 4)], 54)
c = Cue(179.0, 60); CUES["whale"] = c
all_exp(178.95, 90)
prog = [(179.0, 183.0, "Dm"), (183.0, 187.0, "Bb"), (187.0, 191.0, "Gm"), (191.0, 193.1, "A")]
pad(V, 1, prog, 55, 72, 3, 56); V.ramp(1, 179.0, 183.0, 50, 100)
S.note(4, 179.0, 14.1, n("D2"), 70)
for (t0, t1, _), pn in zip(prog, ("D3", "F3", "G3", "E3")):
    S.note(3, t0, t1 - t0 + 0.1, n(pn), 62)
B.note(2, 183.0, 8.0, n("Bb1"), 52); B.ramp(2, 183.0, 187.0, 40, 100); B.ramp(2, 187.0, 191.0, 100, 40)
V.note(3, 181.5, 3.2, n("A4"), 46); V.bend(3, 181.5, 183.2, 0, 4096); V.bend(3, 183.2, 184.7, 4096, -1500); V.bend(3, 184.8, 184.9, 0, 0)
V.note(3, 188.2, 3.0, n("E5"), 40); V.bend(3, 188.2, 189.6, 0, 3000); V.bend(3, 189.6, 191.2, 3000, -2500); V.bend(3, 191.3, 191.4, 0, 0)
c = Cue(193.0, 90); CUES["montage"] = c
all_exp(192.95, 104)
prog = bars(c, ["F", "C", "Dm", "Bb"])
for t0, t1, ch_ in prog:
    arp(K, 0, t0, t1, ch_, c.d(0.25), 60, 84, 58, pattern="updown", dur_mult=2.0)
    K.note(0, t0, t1 - t0, 12 * 3 + CHORD[ch_][0], 62); K.note(0, t0, t1 - t0, 12 * 2 + CHORD[ch_][0], 56)
    K.cc(0, t0 + 0.02, 64, 127); K.cc(0, t1 - 0.03, 64, 0)
melody(S, 2, c, 0, 0, [("C5", 1), ("F5", 1), ("G5", 1), ("A5", 1), ("G5", 2), ("E5", 1), ("C5", 1), ("D5", 1), ("E5", 1), ("F5", 1),
                       ("A5", 1), ("G5", 4)], 86, legato=1.0)
melody(S, 7, c, 0, 0, [("C6", 1), ("F6", 1), ("G6", 1), ("A6", 1), ("G6", 2), ("E6", 1), ("C6", 1), ("D6", 1), ("E6", 1), ("F6", 1),
                       ("A6", 1), ("G6", 4)], 60, legato=1.0)
pad(S, 1, prog, 48, 67, 4, 70); bassline(S, 4, prog, 2, 80)
for (t0, t1, ch_), notes in zip(prog, (["A3", "C4"], ["G3", "C4"], ["F3", "A3"], ["F3", "Bb3"])):
    for pn in notes:
        B.note(0, t0, t1 - t0 + 0.05, n(pn), 72)
for bar in range(4):
    P.note(0, c.t(bar), 1.0, n("A2") if bar % 2 else n("D3"), 70)
S.ramp(2, 201.0, 203.3, 104, 50); S.ramp(1, 201.0, 203.3, 104, 50); B.ramp(0, 201.0, 203.3, 104, 40)

# ---------------------------------------------------------------- Q7 chapter 3 card + night 203.0 -> 249.0
all_exp(202.95, 90)
melody(K, 2, Cue(203.2, 100), 0, 0, [("A5", 1), ("D6", 1), ("E6", 1), ("F6", 3)], 50, legato=2.5)
pad(V, 2, [(203.0, 206.7, "Dmadd9")], 50, 72, 3, 46)
c = Cue(206.6, 60); CUES["polar_night"] = c
prog = [(206.6, 210.6, "Dmadd9"), (210.6, 214.6, "Bbmaj7"), (214.6, 217.6, "Gm9"), (217.6, 218.7, "Asus4")]
pad(V, 1, prog, 52, 72, 4, 52); pad(S, 1, prog, 45, 62, 3, 50); pad(V, 2, prog, 45, 64, 3, 40)
for (t0, t1, ch_), pn in zip(prog, ("D2", "Bb1", "G1", "A1")):
    K.note(0, t0, t1 - t0 + 0.5, n(pn), 48); K.note(0, t0, t1 - t0 + 0.5, n(pn) + 12, 40)
    K.cc(0, t0 + 0.02, 64, 127); K.cc(0, t1 - 0.03, 64, 0)
for t0, pn in ((208.6, "A5"), (212.6, "F5"), (216.1, "D5")):
    K.note(3, t0, 2.0, n(pn), 34)
c = Cue(218.6, 66); CUES["aurora"] = c
all_exp(218.55, 70)
prog = bars(c, ["Bbmaj7", "Cadd9", "Dmadd9", "Am7", "Bbmaj7", "Cadd9", "Dmadd9", "Bbmaj7", ("Gm9", 2)])
for t0, t1, ch_ in prog:
    arp(K, 2, t0, min(t1, 249.0), ch_, c.d(0.25), 72, 91, 40, pattern="updown", dur_mult=3.0, human=0.004)
    arp(K, 1, t0, min(t1, 249.0), ch_, c.d(0.5), 55, 74, 36, pattern="up", dur_mult=2.5)
pad(V, 0, prog, 55, 76, 4, 60); V.ramp(0, 218.6, 222.0, 30, 82); V.ramp(0, c.t(5), c.t(6), 82, 118); V.ramp(0, c.t(7), 249.5, 118, 50)
pad(S, 0, prog, 62, 81, 3, 52); S.ramp(0, 218.6, 222.0, 30, 80); S.ramp(0, c.t(5), c.t(6), 80, 112); S.ramp(0, c.t(7), 249.5, 112, 40)
pad(S, 1, prog, 45, 62, 3, 52); S.ramp(1, 218.6, 222.0, 40, 85); S.ramp(1, c.t(5), c.t(6), 85, 112); S.ramp(1, c.t(7), 249.5, 112, 40)
bassline(S, 4, prog, 2, 56)
top = [("A5", 4), ("G5", 4), ("F5", 2), ("E5", 2), ("E5", 4), ("D5", 4), ("E5", 4), ("F5", 2), ("A5", 2), ("F5", 4), ("D5", 2)]
melody(V, 3, c, 0, 0, top, 50, legato=1.05)
for pn in ("D4", "F4", "A4"):
    B.note(0, c.t(6), c.d(4) + 0.1, n(pn), 62)
for pn in ("D4", "F4", "Bb4"):
    B.note(0, c.t(7), c.d(4) + 0.1, n(pn), 58)
B.ramp(0, c.t(6), c.t(6, 2), 40, 100); B.ramp(0, c.t(7, 2), 248.5, 100, 20)
roll(P, 0, c.t(5, 2), c.t(6) - 0.03, n("D3"), 15, 64); P.note(0, c.t(6), 1.5, n("D3"), 70)

# ---------------------------------------------------------------- Q8 chapter 4 card + melt 249.0 -> 303.5
all_exp(248.95, 90)
K.note(0, 249.0, 3.6, n("D2"), 74); K.note(0, 249.0, 3.6, n("D3"), 64); K.cc(0, 248.98, 64, 127); K.cc(0, 252.5, 64, 0)
S.note(3, 249.0, 3.8, n("D3"), 56); pad(V, 2, [(249.0, 252.7, "Dm")], 45, 62, 3, 44)
for t0, d_, pn in ((252.6, 1.0, "A4"), (253.6, 1.0, "D5"), (254.6, 0.8, "E5"), (255.4, 1.9, "F5"), (257.0, 0.5, "E5"), (257.5, 0.9, "D5")):
    K.note(0, t0, d_ * 1.4, n(pn), 50, human=0.01)
K.cc(0, 252.58, 64, 127); K.cc(0, 255.35, 64, 0); K.cc(0, 255.42, 64, 127); K.cc(0, 258.1, 64, 0)
pad(S, 1, [(252.6, 255.4, "Dm"), (255.4, 257.3, "Bb")], 50, 65, 3, 48)
c = Cue(257.2, 80); CUES["seaice_data"] = c
prog = bars(c, ["Dm", "Bb", "Gm", ("Asus4", 2), ("A", 2), "Eb", "Dm", "Bb", "Gm", "A"])
for t0, t1, ch_ in prog:
    r = 12 * 2 + CHORD[ch_][0] + (12 if CHORD[ch_][0] < 2 else 0)
    k = 0
    while t0 + k * c.d(0.5) < t1 - 1e-6:
        tt = t0 + k * c.d(0.5)
        S.note(3, tt, c.d(0.4), r + 12, 58 + (10 if k % 2 == 0 else 0), human=0.004)
        if k % 2 == 0:
            S.note(4, tt, c.d(0.8), r, 64, human=0.004)
        k += 1
S.ramp(3, 257.2, 269.0, 70, 104); S.ramp(4, 257.2, 269.0, 70, 104); S.ramp(3, 278.2, 284.4, 104, 60); S.ramp(4, 278.2, 284.4, 104, 60)
t = 257.2
while t < 284.2:
    K.note(2, t, 0.25, n("D6"), 30 + (8 if abs((t - 257.2) / c.spb - round((t - 257.2) / c.spb)) < 1e-3 else 0))
    t += c.d(0.5)
pad(S, 1, prog, 50, 69, 4, 58); S.ramp(1, 257.2, 269.2, 60, 100); S.ramp(1, 269.2, 278.0, 100, 112); S.ramp(1, 281.2, 284.6, 112, 60)
B.note(1, c.t(4), c.d(4), n("Eb2"), 92); B.note(1, c.t(4), c.d(4), n("Bb2"), 86); B.note(2, c.t(4), c.d(4), n("Eb1"), 90)
B.ramp(1, c.t(4), c.t(5), 120, 50); B.ramp(2, c.t(4), c.t(5), 120, 50)
P.note(0, c.t(4), 2.0, n("D3"), 100); P.note(9, c.t(4), 2.5, 36, 100)
roll(P, 0, c.t(6, 2), c.t(7) - 0.03, n("A2"), 25, 80); P.note(0, c.t(7), 1.8, n("D3"), 92); P.note(9, c.t(7), 2.0, 36, 86)
for bar in (5, 6, 8):
    P.note(9, c.t(bar), 0.8, 36, 58)
for pn in ("G3", "Bb3", "D4"):
    B.note(0, c.t(7), c.d(4) + 0.1, n(pn), 66)
for pn in ("A3", "C#4", "E4"):
    B.note(0, c.t(8), c.d(4) + 0.2, n(pn), 62)
B.ramp(0, c.t(7), c.t(7, 2), 50, 104); B.ramp(0, c.t(8, 2), 284.6, 104, 30)
c = Cue(284.2, 66); CUES["melt"] = c
all_exp(284.15, 88)
prog = bars(c, ["Dm", "Bb", "F", "C", "Gm", ("A", 1.9)])
pad(S, 1, prog, 50, 69, 4, 56); bassline(S, 4, prog, 2, 64); pad(V, 1, prog, 55, 72, 3, 42)
melody(S, 3, c, 0, 0, [("A3", 1), ("D4", 1), ("E4", 1), ("F4", 1), ("D4", 3), ("C4", 1), ("C4", 2), ("A3", 2), ("G3", 2), ("C4", 1),
                       ("E4", 1), ("D4", 2), ("Bb3", 2), ("C#4", 1.9)], 62, legato=1.05)
roll(P, 0, c.t(1, 2), c.t(2) - 0.03, n("D3"), 20, 84); P.note(0, c.t(2), 2.5, n("D3"), 96); P.note(9, c.t(2), 3.0, 36, 92)
B.note(2, c.t(2), c.d(4), n("F1"), 70); B.ramp(2, c.t(2), c.t(3), 110, 30)

# ---------------------------------------------------------------- Q9 ending 303.5 -> 343.0
c = Cue(303.5, 72); CUES["ending"] = c
all_exp(303.45, 80)
prog = bars(c, ["F", "C", ("Bb", 2), ("C", 2)])
for t0, t1, ch_ in prog:
    arp(K, 0, t0, t1, ch_, c.d(0.5), 57, 79, 52, pattern="updown", dur_mult=2.2)
    K.note(0, t0, t1 - t0, 12 * 3 + CHORD[ch_][0], 54); K.cc(0, t0 + 0.02, 64, 127); K.cc(0, t1 - 0.03, 64, 0)
pad(S, 1, prog, 50, 69, 4, 58); S.ramp(1, 303.5, 313.4, 60, 116)
pad(S, 0, prog, 62, 79, 3, 54); S.ramp(0, 303.5, 313.4, 50, 116)
bassline(S, 4, prog, 2, 66); S.ramp(4, 303.5, 313.4, 70, 118)
arp(S, 2, c.t(2), c.t(3) - 0.05, "C", c.d(0.25), 60, 84, 60, pattern="up", dur_mult=1.0); S.ramp(2, c.t(2), c.t(3), 60, 120)
roll(P, 0, c.t(2, 2), c.t(3) - 0.03, n("A2"), 20, 100)
# end title hit 313.5
all_exp(313.45, 118)
hit = bars(c, ["F", "C"], start_bar=3)
pad(S, 1, hit, 48, 67, 4, 100); pad(S, 2, hit, 60, 77, 4, 92); pad(V, 0, hit, 55, 77, 4, 90)
bassline(S, 4, hit, 2, 108); bassline(S, 3, hit, 3, 98); bassline(B, 2, hit, 2, 92)
for (t0, t1, ch_) in hit:
    for p in voicing(ch_, 45, 60, 2):
        B.note(1, t0, t1 - t0, p, 90)
melody(B, 0, c, 3, 0, [("C5", 1), ("F5", 1), ("G5", 1), ("A5", 1), ("G5", 1.5), ("F5", 0.5), ("E5", 1), ("C5", 1.3)], 104)
melody(S, 7, c, 3, 0, [("C6", 1), ("F6", 1), ("G6", 1), ("A6", 1), ("G6", 1.5), ("F6", 0.5), ("E6", 1), ("C6", 1.3)], 80)
P.note(0, 313.5, 2.0, n("D3"), 118); P.note(9, 313.5, 3.0, 36, 118); P.note(9, 313.5, 3.0, 49, 104)
gliss(K, 1, c.t(4), 0.9, n("C3"), n("C6"), "C", 66)
for st, ch in ((S, 1), (S, 2), (S, 3), (S, 4), (V, 0), (B, 0), (B, 1), (B, 2), (S, 7)):
    st.ramp(ch, c.t(4, 1), c.t(5) + 0.4, 118, 40)
c = Cue(320.17, 66); CUES["credits"] = c
all_exp(320.1, 70)
prog = bars(c, ["Dm", "Bb", "F", "C", ("Dm", 2), ("Bb", 2), ("Fadd9", 4)])
pad(S, 1, prog, 50, 69, 4, 50); S.ramp(1, 320.17, 323.0, 40, 82); S.ramp(1, 338.4, 343.0, 82, 0)
pad(V, 2, prog, 50, 69, 3, 38); V.ramp(2, 338.4, 343.0, 100, 0)
melody(K, 0, c, 0, 0, [("A4", 1), ("D5", 1), ("E5", 1), ("F5", 1), ("D5", 3), ("C5", 1), ("C5", 2), ("A4", 2), ("G4", 2), ("E5", 2),
                       ("F5", 2), ("D5", 2)], 54, legato=1.3)
for t0, t1, ch_ in prog:
    K.note(0, t0, t1 - t0, 12 * 3 + CHORD[ch_][0], 44); K.cc(0, t0 + 0.02, 64, 127); K.cc(0, t1 - 0.03, 64, 0)
for pn in ("F3", "C4", "G4", "A4", "C5"):
    K.note(0, c.t(5), 4.6, n(pn), 50)
K.cc(0, 342.5, 64, 0)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for st in (S, B, WD, K, V, P):
        st.save(f"{out}/{st.name}.mid")
        print(st.name, len(st.ev), "events")
    json.dump({k: {"t0": v.t0, "spb": v.spb, "bpb": v.bpb} for k, v in CUES.items()}, open(f"{out}/cues.json", "w"), indent=1)


if __name__ == "__main__":
    main()
