#!/usr/bin/env python3
"""Write CREDITS.md (full attribution) from the edit decision list and the source metadata."""
import json, os, sys, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
EDL = json.load(open("work/build/edl.json"))
TL = json.load(open("work/build/timeline.json"))
PICKS = json.load(open("work/meta/photo_picks.json"))
out = sys.argv[1] if len(sys.argv) > 1 else "output/CREDITS.md"

SPECIES_ZH = {"Ursus maritimus": "北极熊", "Pusa hispida": "环斑海豹", "Odobenus rosmarus": "海象",
              "Ovibos moschatus": "麝牛", "Rangifer tarandus": "驯鹿", "Balaena mysticetus": "弓头鲸",
              "Vulpes lagopus": "北极狐", "Sterna paradisaea": "北极燕鸥", "Bubo scandiacus": "雪鸮"}
VIDEOS = {
    "zig": ("GSFC_20170517_Zigzag_m12608_East", "IceBridge tackles Svalbard, North Pole, and Greenland in One Day",
            "NASA Goddard Space Flight Center", "2017-05-17", ""),
    "arc": ("ARCSIX Greenland", "ARCSIX Greenland Video Highlights of NASA ARCSIX Arctic Radiation and Sea Ice Melt "
            "Airborne Campaign", "NASA Langley Research Center", "2024-06-10", "videographer: Gary Banziger"),
    "oib": ("GSFC_20150422_OIB_m11862_southwest_coastal", "IceBridge Heads for the Coast",
            "NASA Goddard Space Flight Center", "2015-04-22", ""),
    "sea": ("GSFC_20160826_Arctic_m12353_SeaIce", "Measuring Sea Ice at the Peak of Melt",
            "NASA Goddard Space Flight Center", "2016-08-26", ""),
    "tun": ("GSFC_20170810_Arctic_m12682_Tundra", "Earth Expedition: Flying Over a Greening Arctic Tundra",
            "NASA Goddard Space Flight Center", "2017-08-10", ""),
    "nl": ("How Can I See the Northern Lights", "How Can I See the Northern Lights? We Asked a NASA Expert",
           "NASA Headquarters", "2025-03-17",
           "only shots credited in the source video to NASA/Joy Ng and NASA/Chris Pirner were used"),
}
ISS = {
    "iss072e188141": ("A bright green aurora borealis streams above Earth's surface", "2024-11-15",
                      "Expedition 72 crew"),
    "iss046e015599": ("Earth observation taken by the Expedition 46 crew", "2016-01-20",
                      "Expedition 46 crew (photographer: Scott Kelly)"),
    "iss072e451060": ("A red and green aurora borealis above Canada's Gulf of St. Lawrence", "2025-01-04",
                      "Expedition 72 crew"),
}


def tc(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def nasa_url(nid):
    return "https://images.nasa.gov/details/" + urllib.parse.quote(nid)


photos, isss, vids = {}, {}, {}
for s in EDL["shots"]:
    if s["kind"] == "photo" and s.get("key") in PICKS:
        photos.setdefault(s["key"], []).append((s["t0"], s["t1"], s["path"]))
    elif s["kind"] == "photo":
        isss.setdefault(s["key"], []).append((s["t0"], s["t1"]))
    elif s["kind"] == "video" and s["src"] in VIDEOS:
        vids.setdefault(s["src"], []).append((s["t0"], s["t1"], s["in_"], s["speed"]))

L = []
w = L.append
w(f"# {TL['title']}  ·  {TL['title_en']} — 素材来源与许可 / Credits and licences\n")
w("本片为原创纪录短片，全部画面与声音均来自公有领域或知识共享（CC0 / CC BY）素材，"
  "或在本项目中原创生成。成片以 **CC BY 4.0** 许可发布：转载、剪辑请署名本片，并保留下列原作者署名。\n")
w("This is an original short documentary. Every picture and sound in it is public domain, CC0 or CC BY material, "
  "or was created for this project. The film is released under **CC BY 4.0**; reuse must keep the attributions "
  "below. NASA material is used under NASA's media guidelines; it does not imply NASA endorsement.\n")

w("## 野生动物摄影 · Wildlife photographs (iNaturalist)\n")
w("All photographs were cropped/reframed to 16:9, scaled, animated with pan-and-zoom moves, colour graded, and "
  "given a vignette and film grain; titles and subtitles are overlaid. Each photo's own page states the exact "
  "licence version.\n")
w("| # | 物种 Species | 摄影 Photographer | 许可 Licence | 照片 Photo | 观察记录 Observation | 片中时间 In film | 附加修改 Extra changes |")
w("|---|---|---|---|---|---|---|---|")
lic_name = {"CC0": "CC0 1.0", "CC-BY": "CC BY"}
order = sorted(photos, key=lambda k: photos[k][0][0])
for i, k in enumerate(order, 1):
    p = PICKS[k]
    sp = p["species"]
    times = ", ".join(f"{tc(a)}–{tc(b)}" for a, b, _ in photos[k])
    extra = "传感器坏点（青色竖纹）修复 · sensor-defect streaks removed by inpainting" if "retouch" in photos[k][0][2] \
        else ""
    w(f"| {i} | {SPECIES_ZH.get(sp, '')} *{sp}* | {p['name']} (@{p['login']}) | {lic_name.get(p['license'], p['license'])} "
      f"| [{p['photo_id']}](https://www.inaturalist.org/photos/{p['photo_id']}) "
      f"| [observation](https://www.inaturalist.org/observations/{p['obs']}) | {times} | {extra} |")
w("")
names = sorted({(PICKS[k]["name"], PICKS[k]["login"]) for k in order}, key=lambda x: x[0].lower())
w(f"Photographers ({len(names)}): " + ", ".join(f"{n} (@{l})" for n, l in names) + ".\n")

w("## 航拍与极光影像 · Aerial and aurora video (NASA, public domain)\n")
w("Cropped, scaled, slowed (0.4×–0.8×, frame-blended where noted), colour graded, with vignette and grain added. "
  "Burned-in credit lines in the aurora footage were cropped out of frame, so the credit is given here and in "
  "the end roll. **No NASA audio was used.**\n")
w("| 来源 Source | NASA ID | 机构 Centre · 日期 Date | 片中时间 In film (source time) | 备注 Notes |")
w("|---|---|---|---|---|")
for k in sorted(vids, key=lambda k: vids[k][0][0]):
    nid, title, centre, date, note = VIDEOS[k]
    uses = "; ".join(f"{tc(a)}–{tc(b)} (src {sr:.0f}s @{sp:g}×)" for a, b, sr, sp in vids[k])
    w(f"| [{title}]({nasa_url(nid)}) | `{nid}` | {centre} · {date} | {uses} | {note} |")
w("")
w("## 国际空间站摄影 · ISS astronaut photography (NASA, public domain)\n")
anno = [s for s in EDL["shots"] if s.get("anno")]
anno_txt = "; ".join(f"{s['key'].upper()} carries an added label at {tc(s['anno']['t0'])}–{tc(s['anno']['t1'])}"
                     for s in anno)
w("Image courtesy of the Earth Science and Remote Sensing Unit, NASA Johnson Space Center. "
  f"Cropped, animated with pan-and-zoom and colour graded; {anno_txt}.\n")
w("| NASA ID | 标题 Title | 日期 Date | 拍摄 Crew | 片中时间 In film |")
w("|---|---|---|---|---|")
for k in sorted(isss, key=lambda k: isss[k][0][0]):
    title, date, crew = ISS[k]
    times = ", ".join(f"{tc(a)}–{tc(b)}" for a, b in isss[k])
    w(f"| [{k.upper()}]({nasa_url(k)}) | {title} | {date} | {crew} | {times} |")
w("")
w("## 地图与数据图形 · Maps and data graphics\n")
w("- **海冰范围 Sea-ice extent (1979 / 2012 / 2024 September):** NOAA/NSIDC Climate Data Record of Passive "
  "Microwave Sea Ice Concentration, Version 4 — Meier, W. N., F. Fetterer, A. K. Windnagel and J. S. Stewart "
  "(2021), NSIDC, doi:10.7265/efmz-2t65. Rendered on a 3-D globe for this film.")
w("- **地球底图 Globe texture and coastlines:** Natural Earth I raster and 10 m land polygons — "
  "naturalearthdata.com (public domain), regraded.")
w("- **数据卡 Statistic cards:** see `script/fact_sources.md` for every figure and its reference.\n")
w("## 声音 · Sound\n")
w("- **旁白 Narration:** synthetic Mandarin voice generated with Kokoro-82M v1.1-zh (sherpa-onnx multi-lang "
  "build, Apache-2.0) running on sherpa-onnx (Apache-2.0); every line checked by SenseVoice speech recognition.")
w("- **配乐 Score:** original music composed programmatically for this film and rendered with FluidSynth "
  "(LGPL-2.1) and the MuseScore General SoundFont (MIT).")
w("- **音效 Sound effects and ambience:** all synthesized for this film (wind, water, ice, whale blows, "
  "transitions); no recorded effects libraries were used.\n")
w("## 字体 · Fonts\n")
w("Noto Sans CJK SC, Noto Serif CJK SC, Inter — SIL Open Font License 1.1.\n")
w("## 工具 · Tools\n")
w("Python (NumPy, SciPy, OpenCV, Pillow, soundfile, pyloudnorm), FFmpeg/x264. All editing, compositing, "
  "motion graphics, grading and mixing were done by the scripts in `scripts/`.\n")
open(out, "w", encoding="utf-8").write("\n".join(L))
print("wrote", out, len(photos), "photos,", len(vids), "videos,", len(isss), "ISS photos")

# ------------------------------------------------------------------ YouTube description
CHAPTERS = [(0, "序幕 · 会呼吸的海洋"), (33, "北极在哪里"), (54, "第一章 · 冰原之王"), (93, "冰洞旁的守候"),
            (125, "第二章 · 冰缘生灵"), (153, "麝牛"), (169, "驯鹿"), (179, "弓头鲸"), (193, "北极群像"),
            (203, "第三章 · 极夜之光"), (218, "极光"), (249, "第四章 · 消融"), (259, "海冰四十五年"),
            (289, "格陵兰冰盖"), (305, "尾声"), (319, "片尾字幕")]
assert CHAPTERS[0][0] == 0 and all(b[0] - a[0] >= 10 for a, b in zip(CHAPTERS, CHAPTERS[1:]))
by_person = {}
for k in order:
    p = PICKS[k]
    by_person.setdefault((p["name"], p["login"], lic_name.get(p["license"], p["license"])), []).append(p["photo_id"])
D = []
d = D.append
d(f"{TL['title']} | {TL['title_en']}（自然纪录短片）\n")
d("在地球的最北端，有一片会呼吸的海洋。冬天，它冻结成接近两个澳大利亚大小的冰原；夏天，冰原在阳光下碎裂、退去。"
  "这部纪录短片跟随北极熊、海象、麝牛、驯鹿与弓头鲸，穿过极夜与极光，走进一个正在消融的冰封王国。\n")
d("Where the ocean breathes: a short Arctic wildlife documentary about polar bears, walruses, muskoxen, caribou "
  "and bowhead whales, the polar night and its auroras, and a kingdom of ice that is melting.\n")
d("章节 Chapters")
for t, name in CHAPTERS:
    d(f"{t // 60}:{t % 60:02d} {name}")
d("")
d("素材与署名 Credits")
d("野生动物摄影 · iNaturalist（照片链接 inaturalist.org/photos/编号）：")
for (name, login, lic), ids in sorted(by_person.items(), key=lambda kv: kv[0][0].lower()):
    d(f"• {name} (@{login}) {lic}: " + ", ".join(str(i) for i in ids))
d("CC BY 许可（具体版本以各照片页面为准）https://creativecommons.org/licenses/by/4.0/ · "
  "CC0 https://creativecommons.org/publicdomain/zero/1.0/")
d("照片均经裁切、缩放、推拉摇移、调色，并加入颗粒与文字。")
d("")
d("航拍与极光影像：NASA（公有领域）— Operation IceBridge（Goddard）、ARCSIX（Langley，摄像 Gary Banziger）、"
  "\"Measuring Sea Ice at the Peak of Melt\"、\"Flying Over a Greening Arctic Tundra\"；"
  "极光摄影 NASA/Joy Ng、NASA/Chris Pirner。未使用 NASA 视频原声。")
d("国际空间站照片：ISS046-E-15599、ISS072-E-188141、ISS072-E-451060 — "
  "Image courtesy of the Earth Science and Remote Sensing Unit, NASA Johnson Space Center.")
d("海冰数据：NOAA/NSIDC Sea Ice Concentration CDR v4（Meier et al., 2021, doi:10.7265/efmz-2t65）；"
  "底图 Natural Earth（公有领域）。")
d("数据卡：Durner et al. 2011（9天·687公里）；George et al. 1999（弓头鲸年龄）；"
  "Rantanen et al. 2022（北极升温约4倍）；NASA GRACE/GRACE-FO（格陵兰冰量损失）。")
d("旁白：Kokoro TTS 合成语音（Apache-2.0）。配乐与音效为本片原创（FluidSynth + MuseScore General 音色库，MIT）。")
d("字体：Noto Sans/Serif CJK、Inter（SIL OFL 1.1）。")
d("")
d("本片以 CC BY 4.0 许可发布。NASA 素材的使用不代表 NASA 对本片的认可。")
d("")
d("#北极 #纪录片 #北极熊 #极光 #大自然")
txt = "\n".join(D)
open("output/youtube_description.txt", "w", encoding="utf-8").write(txt)
print("wrote output/youtube_description.txt", len(txt), "chars")
assert len(txt) <= 5000, "YouTube descriptions are limited to 5000 characters"
