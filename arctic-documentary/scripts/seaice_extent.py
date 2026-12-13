"""September/March Arctic sea-ice extent from NOAA/NSIDC CDR v4 monthly (25 km polar stereographic)."""
import glob, json, re, sys, numpy as np, h5py
D = sys.argv[1]
anc = h5py.File(f"{D}/anc_nh.nc", "r")
lat = np.deg2rad(anc["latitude"][:].astype(np.float64))
a, e, phc = 6378273.0, 0.081816153, np.deg2rad(70.0)           # Hughes 1980 ellipsoid, true scale at 70N
m = lambda p: np.cos(p) / np.sqrt(1 - e**2 * np.sin(p)**2)
t = lambda p: np.tan(np.pi/4 - p/2) / ((1 - e*np.sin(p)) / (1 + e*np.sin(p)))**(e/2)
k = (m(phc) * t(lat)) / (t(phc) * m(lat))
area = (25.0**2) / k**2                                         # km^2 per cell
out = {}
for f in sorted(glob.glob(f"{D}/seaice_conc_monthly_nh_*.nc")):
    ym = re.search(r"_nh_(\d{6})_", f).group(1)
    c = h5py.File(f, "r")["cdr_seaice_conc_monthly"][0].astype(np.int16)
    ice = ((c >= 15) & (c < 251)) | (c == 251)   # 101-104 appear in the filled pole hole of recent files
    out[ym] = round(float(area[ice].sum()) / 1e6, 3)          # million km^2
json.dump(out, open(sys.argv[2], "w"), indent=0)
sep = {int(k[:4]): v for k, v in out.items() if k.endswith("09")}
mar = {int(k[:4]): v for k, v in out.items() if k.endswith("03")}
print("Sept:", " ".join(f"{y}:{v:.2f}" for y, v in sep.items()))
avg = lambda d, y0, y1: np.mean([d[y] for y in range(y0, y1 + 1) if y in d])
s80, s15 = avg(sep, 1979, 1988), avg(sep, 2015, 2024)
print(f"Sept 1979-88 avg {s80:.2f}, 2015-24 avg {s15:.2f}, change {100*(s15/s80-1):.1f}%  min {min(sep, key=sep.get)} {min(sep.values()):.2f}")
yrs = np.array(sorted(sep)); vals = np.array([sep[y] for y in yrs])
b = np.polyfit(yrs, vals, 1)[0]
ref = avg(sep, 1981, 2010)
print(f"trend {b*10:.3f} M km2/decade = {100*b*10/ref:.1f}% per decade of 1981-2010 mean {ref:.2f}")
print(f"March 1979-88 avg {avg(mar,1979,1988):.2f}, 2015-24 avg {avg(mar,2015,2024):.2f}")
