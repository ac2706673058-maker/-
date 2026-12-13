"""Master timeline: narration placement, sections, chapter cards and music cues (seconds).
Writes work/build/timeline.json, which the music, sound, subtitle and compositor scripts read.

usage: timeline.py <narration.json> <narration_wav_dir> <out.json>
"""
import json, sys, soundfile as sf

NARR_AT = {
    "c1": 2.6, "c2": 8.0, "c3": 15.0, "c4": 20.7,
    "m1": 39.0, "m2": 43.4, "m3": 49.2,
    "p1": 58.2, "p2": 63.0, "p3": 70.4, "p4": 79.0, "p5": 85.2,
    "p6": 93.8, "p7": 100.8, "p8": 108.6, "p9": 114.0,
    "w1": 129.2, "w2": 135.9, "w3": 146.7, "x1": 154.0, "x2": 158.8, "r1": 169.8, "b1": 179.6, "b2": 186.0,
    "n1": 207.4, "n2": 211.8, "n3": 219.0, "n4": 223.8, "n5": 234.0, "n6": 240.0,
    "s1": 253.2, "s2": 259.0, "s3": 268.92, "s4": 274.26, "s5": 284.0, "g1": 289.4, "s6": 297.8,
    "f1": 305.0, "f2": 308.6,
}

SECTIONS = [  # name, start, end
    ("cold_open", 0.0, 26.5), ("title", 26.5, 33.0), ("map", 33.0, 54.0),
    ("ch1_card", 54.0, 57.6), ("bear", 57.6, 93.0), ("hunt", 93.0, 125.0),
    ("ch2_card", 125.0, 128.6), ("walrus", 128.6, 153.0), ("muskox_reindeer", 153.0, 179.0), ("whale", 179.0, 193.0),
    ("montage", 193.0, 203.0),
    ("ch3_card", 203.0, 206.6), ("polar_night", 206.6, 218.6), ("aurora", 218.6, 249.0),
    ("ch4_card", 249.0, 252.6), ("melt_intro", 252.6, 258.0), ("seaice_data", 258.0, 283.2), ("melt", 283.2, 305.0),
    ("ending", 305.0, 313.5), ("end_title", 313.5, 319.0), ("credits", 319.0, 343.0),
]
TOTAL = 343.0

CHAPTERS = [  # start, number, zh, en
    (54.0, "第一章", "冰原之王", "THE ICE KING"),
    (125.0, "第二章", "冰缘生灵", "LIFE AT THE EDGE"),
    (203.0, "第三章", "极夜之光", "LIGHTS OF THE POLAR NIGHT"),
    (249.0, "第四章", "消融", "THE THAW"),
]


def main():
    script = json.load(open(sys.argv[1]))
    wdir, out = sys.argv[2], sys.argv[3]
    lines = []
    prev_end = -1
    for ln in script["lines"]:
        d = sf.info(f"{wdir}/{ln['id']}.wav").duration
        t0 = NARR_AT[ln["id"]]
        if t0 < prev_end + 0.25:
            raise SystemExit(f"overlap at {ln['id']}: starts {t0:.2f}, previous ends {prev_end:.2f}")
        lines.append({"id": ln["id"], "sec": ln["sec"], "start": t0, "end": round(t0 + d, 3), "dur": round(d, 3),
                      "text": ln.get("show", ln["speak"])})
        prev_end = t0 + d
    sec_end = {s[0]: s[2] for s in SECTIONS}
    tl = {"total": TOTAL, "fps": 24, "narration": lines,
          "sections": [{"name": n, "start": a, "end": b} for n, a, b in SECTIONS],
          "chapters": [{"start": a, "num": n, "zh": z, "en": e} for a, n, z, e in CHAPTERS],
          "title": script["title"], "title_en": script["title_en"]}
    json.dump(tl, open(out, "w"), ensure_ascii=False, indent=1)
    voiced = sum(l["dur"] for l in lines)
    print(f"{len(lines)} lines, narration {voiced:.1f}s of {TOTAL:.0f}s ({100 * voiced / TOTAL:.0f}%), last line ends {prev_end:.2f}")


if __name__ == "__main__":
    main()
