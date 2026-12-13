"""Join the filtered iNaturalist open-data tables and rank free-licensed photos per species.

usage: inat_rank.py <inat_dir> <out.json>
Inputs (from the iNaturalist open-data S3 bucket): species.tsv, descendants.tsv, arctic_obs.tsv, arctic_photos.tsv, observers.csv.gz
"""
import csv, gzip, json, sys
from collections import defaultdict

LIMIT = {"Ursus maritimus": 90, "Odobenus rosmarus": 48, "Ovibos moschatus": 40, "Rangifer tarandus": 40, "Pusa hispida": 36,
         "Balaena mysticetus": 40, "Vulpes lagopus": 36, "Bubo scandiacus": 30, "Sterna paradisaea": 24, "Monodon monoceros": 24,
         "Delphinapterus leucas": 24, "Erignathus barbatus": 24, "Pagophilus groenlandicus": 16, "Lepus arcticus": 16,
         "Lagopus muta": 12, "Alle alle": 12, "Canis lupus arctos": 16, "Cystophora cristata": 8}


def main():
    d, out = sys.argv[1], sys.argv[2]
    sp = {}
    for row in csv.reader(open(f"{d}/species.tsv"), delimiter="\t"):
        if row[1] in LIMIT:
            sp[row[0]] = row[1]
    for row in csv.reader(open(f"{d}/descendants.tsv"), delimiter="\t"):
        if row[2] in sp and row[0] not in sp:
            sp[row[0]] = sp[row[2]]
    obs = {}
    with open(f"{d}/arctic_obs.tsv") as f:
        r = csv.DictReader(f, delimiter="\t")
        for o in r:
            if o["taxon_id"] in sp:
                obs[o["observation_uuid"]] = o
    cands = defaultdict(list)
    with open(f"{d}/arctic_photos.tsv") as f:
        r = csv.DictReader(f, delimiter="\t")
        for p in r:
            o = obs.get(p["observation_uuid"])
            if not o:
                continue
            w, h = int(p["width"]), int(p["height"])
            if w < 1400 or w < 1.25 * h:
                continue
            name = sp[o["taxon_id"]]
            lat = float(o["latitude"] or 0)
            cands[name].append({"photo_id": int(p["photo_id"]), "ext": p["extension"], "license": p["license"], "w": w, "h": h,
                                "observer_id": p["observer_id"], "obs": p["observation_uuid"], "lat": lat,
                                "lon": float(o["longitude"] or 0), "date": o["observed_on"], "species": name})
    need = {c["observer_id"] for v in cands.values() for c in v}
    who = {}
    with gzip.open(f"{d}/observers.csv.gz", "rt") as f:
        r = csv.reader(f, delimiter="\t")
        next(r)
        for row in r:
            if row[0] in need:
                who[row[0]] = {"login": row[1], "name": row[2] if len(row) > 2 else ""}
    res = {}
    for name, lst in cands.items():
        # prefer high-latitude, large, and spread across observers (max 4 per observer)
        lst.sort(key=lambda c: (-(c["lat"] >= 60), -c["w"], -c["photo_id"]))
        per = defaultdict(int); pick = []
        for c in lst:
            if per[c["observer_id"]] >= 4:
                continue
            per[c["observer_id"]] += 1
            c.update(who.get(c["observer_id"], {"login": "?", "name": ""}))
            pick.append(c)
            if len(pick) >= LIMIT[name]:
                break
        res[name] = pick
        print(f"{name:28s} {len(lst):5d} landscape >=1400px  -> {len(pick)} picked; lat>=60: {sum(c['lat'] >= 60 for c in pick)}")
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
