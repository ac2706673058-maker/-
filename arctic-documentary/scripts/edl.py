#!/usr/bin/env python3
"""Edit decision list for the finished film.

Writes work/build/edl.json: shots (video / photo / graphics plates with Ken Burns moves,
speed, crops, grades and transitions) plus overlay tracks (title, chapter cards, species
lower-thirds, stat cards, annotation, credits, subtitles are added by compose.py from the
narration timeline).

Time values are film seconds (24 fps). For video plates `in` is the source time at the
shot's content start (its cut point, or half a dissolve earlier).
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = "work/raw/nasa/"
SRC = {
    "zig": N + "GSFC_20170517_Zigzag_m12608_East~orig.mp4",        # Svalbard / NE Greenland, 30 fps
    "arc": N + "ARCSIX_Greenland~orig.mp4",                         # 29.97 fps
    "oib": N + "GSFC_20150422_OIB_m11862_southwest_coastal~orig.mp4",  # SW Greenland, 720p 29.97
    "sea": N + "GSFC_20160826_Arctic_m12353_SeaIce~orig.mp4",       # 59.94 fps
    "tun": N + "GSFC_20170810_Arctic_m12682_Tundra~orig.mp4",       # 59.94 fps
    "nl": N + "How_Can_I_See_the_Northern_Lights~orig.mp4",         # 29.97 fps
    "map": "work/build/gfx_map_v2.mp4",
    "night": "work/build/gfx_night.mp4",
    "seaice": "work/build/gfx_seaice.mp4",
}
ISS = {k: f"work/raw/nasa_img/{k}.jpg" for k in ("iss072e188141", "iss046e015599", "iss072e451060")}

PICKS = json.load(open(os.path.join(ROOT, "work/meta/photo_picks.json")))

# grade presets (see compose.grade)
G_AIR = dict(exp=0.0, temp=-0.10, con=1.10, sat=1.0)
G_OIB = dict(exp=0.10, temp=-0.18, con=1.22, sat=1.12, black=0.05)
G_PHOTO = dict(exp=0.0, temp=-0.04, con=1.06, sat=0.96)
G_NIGHT = dict(exp=0.0, temp=0.0, con=1.06, sat=1.06)
G_NONE = None

shots = []


def _t(kind, d):
    return None if kind == "cut" else {"type": kind, "dur": d}


def V(t0, t1, src, tin, speed, trans=("cut", 0), crop=None, blend=False, grade=G_AIR, **kw):
    s = dict(kind="video", t0=t0, t1=t1, path=SRC[src], src=src, in_=tin, speed=speed,
             trans=_t(*trans), crop=crop, blend=blend, grade=grade)
    s.update(kw)
    shots.append(s)
    return s


def P(t0, t1, key, kb0, kb1, trans=("cut", 0), grade=G_PHOTO, **kw):
    if key in PICKS:
        pk = PICKS[key]
        path = f"work/raw/inat_orig/{pk['photo_id']}.{pk['ext']}"
        rt = f"work/build/retouch/{pk['photo_id']}.png"   # defect-retouched copy, if any (scripts/retouch.py)
        if os.path.exists(os.path.join(ROOT, rt)):
            path = rt
    else:
        path = ISS[key]
    s = dict(kind="photo", t0=t0, t1=t1, key=key, path=path, kb0=kb0, kb1=kb1,
             trans=_t(*trans), grade=grade)
    s.update(kw)
    shots.append(s)
    return s


def GFX(t0, t1, src, trans=("cut", 0), **kw):
    s = dict(kind="video", t0=t0, t1=t1, path=SRC[src], src=src, in_=0.0, speed=1.0,
             trans=_t(*trans), crop=None, blend=False, grade=None, vignette=0.45, grain=0.6)
    s.update(kw)
    shots.append(s)
    return s


# ------------------------------------------------------------------ cold open 0 - 26.5
V(0.0, 7.6, "arc", 100.2, 0.8)                                      # c1 floes in deep blue water
V(7.6, 14.6, "zig", 133.0, 0.8, ("dissolve", 0.6))                   # c2 continuous ice, cracks
V(14.6, 18.5, "sea", 46.56, 0.4, grade=dict(G_AIR, exp=-0.05))       # c3 melt ponds (hard cut: summer)
V(18.5, 20.3, "zig", 106.4, 0.8)                                     # c3 floes breaking apart
P(20.3, 26.5, "ursu29", (0.5, 0.5, 1.0), (0.62, 0.56, 0.74), ("dissolve", 0.6),
  grade=dict(G_PHOTO, temp=0.04, sat=1.0))                           # c4 bear in golden light
# ------------------------------------------------------------------ title 26.5 - 33
V(26.5, 33.0, "zig", 25.6, 0.8, crop=[0.16, 0.06, 1.0, 0.90])        # Svalbard glacier (propeller cropped)
# ------------------------------------------------------------------ map 33 - 54
GFX(33.0, 54.0, "map", ("dissolve", 0.6))
# ------------------------------------------------------------------ chapter 1 + bear 54 - 93
V(54.0, 57.6, "zig", 113.5, 0.8, ("dip", 0.8))                       # card background
P(57.6, 63.0, "ursu35", (0.5, 0.52, 1.0), (0.5, 0.46, 0.82), ("dissolve", 0.6))
P(63.0, 70.2, "ursu73", (0.56, 0.5, 0.88), (0.46, 0.47, 0.84))
P(70.2, 78.6, "ursu44", (0.5, 0.47, 1.0), (0.52, 0.42, 0.72), ("dissolve", 0.5))
P(78.6, 84.8, "ursu32", (0.5, 0.5, 1.0), (0.5, 0.5, 0.78))
P(84.8, 89.0, "ursu58", (0.5, 0.5, 1.0), (0.36, 0.5, 0.72))
P(89.0, 93.0, "ursu26", (0.6, 0.55, 0.9), (0.67, 0.66, 0.66), grade=dict(G_PHOTO, temp=0.03))
# ------------------------------------------------------------------ hunt 93 - 125
P(93.0, 96.6, "pusa19", (0.45, 0.55, 0.95), (0.5, 0.52, 0.8))
P(96.6, 100.4, "pusa26", (0.45, 0.52, 0.86), (0.42, 0.52, 0.7))
P(100.4, 104.4, "ursu25", (0.5, 0.62, 0.9), (0.53, 0.64, 0.78), ("dissolve", 0.5))
P(104.4, 108.6, "ursu86", (0.5, 0.45, 1.0), (0.4, 0.42, 0.86))
P(108.6, 113.4, "ursu87", (0.42, 0.42, 0.86), (0.5, 0.45, 1.0), ("dissolve", 0.8),
  grade=dict(G_PHOTO, sat=0.85, exp=-0.08))
P(113.4, 118.8, "ursu61", (0.505, 0.495, 0.6), (0.5, 0.5, 0.92))
V(118.8, 125.0, "oib", 120.3, 0.8, ("dissolve", 0.6), grade=G_OIB)  # open water at the ice edge
# ------------------------------------------------------------------ chapter 2 + life 125 - 203
V(125.0, 128.6, "tun", 0.6, 0.8, ("dip", 0.8), crop=[0.0, 0.1, 0.9, 1.0],
  grade=dict(G_AIR, temp=0.0, sat=1.05))
P(128.6, 131.9, "odob31", (0.5, 0.55, 0.95), (0.46, 0.56, 0.8), ("dissolve", 0.6))
P(131.9, 135.6, "odob9", (0.5, 0.5, 1.0), (0.55, 0.5, 0.85))
P(135.6, 140.8, "odob32", (0.5, 0.5, 1.0), (0.5, 0.45, 0.82))
P(140.8, 146.4, "odob22", (0.62, 0.6, 0.86), (0.66, 0.58, 0.72))
P(146.4, 153.0, "odob33", (0.5, 0.5, 1.0), (0.58, 0.42, 0.74), ("dissolve", 0.5))
P(153.0, 158.6, "ovib31", (0.5, 0.5, 1.0), (0.62, 0.42, 0.78), ("dissolve", 0.8))
P(158.6, 163.6, "ovib6", (0.5, 0.5, 1.0), (0.4, 0.48, 0.8))
P(163.6, 169.4, "ovib34", (0.5, 0.5, 0.82), (0.52, 0.5, 0.7))
P(169.4, 173.4, "rang9", (0.55, 0.42, 1.0), (0.6, 0.40, 0.86), ("dissolve", 0.5))
P(173.4, 176.4, "rang31", (0.45, 0.5, 1.0), (0.5, 0.48, 0.9))
P(176.4, 179.0, "rang23", (0.55, 0.55, 0.9), (0.58, 0.6, 0.72))
P(179.0, 182.4, "bala3", (0.55, 0.45, 1.0), (0.56, 0.42, 0.86), ("dissolve", 0.8))
P(182.4, 186.0, "bala2", (0.55, 0.55, 0.95), (0.55, 0.55, 0.8))
P(186.0, 193.0, "bala6", (0.52, 0.48, 1.0), (0.57, 0.47, 0.86), ("dissolve", 0.6))
P(193.0, 195.667, "vulp34", (0.45, 0.5, 1.0), (0.42, 0.5, 0.86))     # montage, cuts on the beat
P(195.667, 198.333, "ster16", (0.5, 0.42, 1.0), (0.52, 0.42, 0.86))
P(198.333, 201.0, "bubo13", (0.58, 0.5, 0.95), (0.62, 0.5, 0.75))
P(201.0, 203.0, "ursu57", (0.42, 0.45, 0.9), (0.38, 0.44, 0.76))
# ------------------------------------------------------------------ chapter 3: polar night + aurora 203 - 249
GFX(203.0, 218.6, "night", ("dip", 1.0))
# the photographer credit is burned in at y >= 0.906 of these clips: every crop stops at y = 0.90
V(218.6, 223.6, "nl", 53.62, 0.5, ("dissolve", 0.8), crop=[0.0, 0.02, 0.88, 0.90], blend=True, grade=G_NIGHT)
V(223.6, 227.6, "nl", 58.6, 0.4, ("dissolve", 0.6), crop=[0.0, 0.02, 0.88, 0.90], blend=True, grade=G_NIGHT)
V(227.6, 233.6, "nl", 91.7, 0.8, ("dissolve", 0.6), crop=[0.04, 0.02, 0.92, 0.90], grade=G_NIGHT)
P(233.6, 239.8, "iss072e188141", (0.5, 0.55, 0.62), (0.55, 0.53, 0.52), ("dissolve", 0.6), grade=G_NIGHT,
  anno=dict(pt=[0.62, 0.528], t0=234.9, t1=239.5,
            lines=["绿色极光 · 氧原子", "高度约100–150公里"], dx=150, dy=-190))
P(239.8, 245.0, "iss046e015599", (0.5, 0.6, 0.88), (0.52, 0.56, 0.76), ("dissolve", 0.8), grade=G_NIGHT)
P(245.0, 249.0, "iss072e451060", (0.33, 0.56, 0.56), (0.37, 0.58, 0.5), ("dissolve", 0.8), grade=G_NIGHT)
# ------------------------------------------------------------------ chapter 4: the thaw 249 - 305
V(249.0, 252.6, "zig", 152.2, 0.8, ("dip", 1.0), grade=dict(G_AIR, sat=0.85))
V(252.6, 258.0, "sea", 43.0, 0.4, ("dissolve", 0.6))
GFX(258.0, 283.2, "seaice", ("dip", 1.0), vignette=0.25, grain=0.4)
V(283.2, 289.4, "sea", 60.05, 0.4, ("dissolve", 0.6))
V(289.4, 293.4, "oib", 81.2, 0.8, grade=G_OIB)                       # Greenland glacier meets the fjord
V(293.4, 297.4, "oib", 109.6, 0.8, ("dissolve", 0.6), grade=G_OIB)   # icebergs off SW Greenland
P(297.4, 305.0, "ursu17", (0.57, 0.5, 0.6), (0.56, 0.5, 0.8), ("dissolve", 0.6))
# ------------------------------------------------------------------ ending 305 - 343
V(305.0, 308.4, "zig", 97.7, 0.8, ("dissolve", 0.8))
P(308.4, 313.5, "ursu89", (0.55, 0.42, 1.0), (0.58, 0.40, 0.8), ("dissolve", 0.8), grade=dict(G_PHOTO, temp=0.02))
V(313.5, 319.0, "zig", 178.6, 0.8)                                   # end title
V(319.0, 343.0, "zig", 163.2, 0.5, ("dissolve", 1.0), blend=True)   # credits

# ------------------------------------------------------------------ overlays
overlays = []
overlays.append(dict(type="title", t0=26.5, t1=33.0, zh="北极", sub="冰封王国", en="ARCTIC · KINGDOM OF ICE", dim=0.30))
for t0, num, zh, en, extra in [(54.0, "第一章", "冰原之王", "THE ICE KING", {}),
                               (125.0, "第二章", "冰缘生灵", "LIFE AT THE EDGE", {}),
                               (203.2, "第三章", "极夜之光", "LIGHTS OF THE POLAR NIGHT", {"scrim": 0.55}),
                               (249.0, "第四章", "消融", "THE THAW", {})]:
    o = dict(type="chapter", t0=t0, t1=t0 + 3.6, num=num, zh=zh, en=en, dim=0.42)
    o.update(extra)
    overlays.append(o)

LT = [  # species name, latin, IUCN status code, start, end
    ("北极熊", "Ursus maritimus", "VU", 58.4, 62.9),
    ("环斑海豹", "Pusa hispida", "LC", 93.8, 98.2),
    ("海象", "Odobenus rosmarus", "VU", 129.4, 133.9),
    ("麝牛", "Ovibos moschatus", "LC", 153.8, 158.3),
    ("驯鹿", "Rangifer tarandus", "VU", 169.9, 173.2),
    ("弓头鲸", "Balaena mysticetus", "LC", 179.8, 184.3),
    ("北极狐", "Vulpes lagopus", "LC", 193.35, 195.45),
    ("北极燕鸥", "Sterna paradisaea", "LC", 196.0, 198.1),
    ("雪鸮", "Bubo scandiacus", "VU", 198.65, 200.8),
]
for zh, la, st, a, b in LT:
    overlays.append(dict(type="lower_third", t0=a, t1=b, zh=zh, latin=la, status=st))

overlays += [
    dict(type="stat", t0=119.0, t1=124.7, x=240, y=290, items=[
        dict(value=9, fmt="{:d}", unit="天", count=(120.6, 121.4)),
        dict(value=687, fmt="{:d}", unit="公里", count=(121.7, 122.9))],
        label="一头雌性北极熊的连续游泳纪录", note="2008年 · 波弗特海", box=0.22),
    dict(type="stat", t0=189.4, t1=192.9, x=1240, y=330, items=[
        dict(value=200, fmt="{:d}+", unit="岁", count=(189.7, 190.9))],
        label="已知最长寿的哺乳动物之一", note="弓头鲸 · 年龄测定研究", box=0.3),
    dict(type="bars", t0=284.3, t1=289.2, x=1150, y=330,
         title="升温速度（1979–2021）", big="≈4×",
         bars=[("全球平均", 1.0, "1×"), ("北极", 3.8, "约4×")], note="数据：Rantanen 等，2022"),
    dict(type="stat", t0=294.0, t1=297.3, x=1200, y=320, items=[
        dict(value=2000, fmt="{:d}+", unit="亿吨/年", count=(294.4, 295.8))],
        label="格陵兰冰盖年均冰量损失", note="NASA GRACE / GRACE-FO 卫星观测", box=0.4),
    dict(type="end_title", t0=313.5, t1=318.9, zh="北极", sub="冰封王国", en="ARCTIC · KINGDOM OF ICE"),
    dict(type="credits", t0=319.0, t1=343.0, dim=0.5),
    dict(type="fade", t0=0.0, t1=2.2, mode="in", start=0.35),
    dict(type="fade", t0=341.5, t1=343.0, mode="out"),
]
# subtitles placed over the sea-ice graphic sit under the globe, clear of the data panel
sub_zones = [dict(t0=258.0, t1=283.2, cx=660)]

edl = dict(fps=24, w=1920, h=1080, total=343.0, shots=shots, overlays=overlays, sub_zones=sub_zones)

if __name__ == "__main__":
    out = os.path.join(ROOT, "work/build/edl.json")
    # sanity: contiguous coverage, no gaps/overlaps
    prev = 0.0
    for s in shots:
        assert abs(s["t0"] - prev) < 1e-6, (s, prev)
        assert s["t1"] > s["t0"]
        prev = s["t1"]
    assert abs(prev - edl["total"]) < 1e-6
    json.dump(edl, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"{len(shots)} shots, {len(overlays)} overlays -> {out}")
