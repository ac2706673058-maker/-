"""Grade the Natural Earth I raster into a darker, satellite-like globe texture (equirectangular)."""
import sys, numpy as np, cv2, shapefile

src, land_shp, out = sys.argv[1], sys.argv[2], sys.argv[3]
bgr = cv2.imread(src, cv2.IMREAD_COLOR)
H, W = bgr.shape[:2]
rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0

# --- land mask from Natural Earth 10m land polygons
mask = np.zeros((H, W), np.uint8)
sf = shapefile.Reader(land_shp)
for shp in sf.shapes():
    pts = np.array(shp.points)
    parts = list(shp.parts) + [len(pts)]
    for a, b in zip(parts[:-1], parts[1:]):
        p = pts[a:b]
        xy = np.stack([(p[:, 0] + 180) / 360 * W, (90 - p[:, 1]) / 180 * H], 1)
        cv2.fillPoly(mask, [np.round(xy * 8).astype(np.int32)], 255, lineType=cv2.LINE_AA, shift=3)
landf = cv2.GaussianBlur(mask.astype(np.float32) / 255.0, (0, 0), 1.2)[..., None]

# --- ocean: keep NE1 bathymetric shading but map into deep satellite blues
lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
wl = lum[mask == 0]
lo, hi = np.percentile(wl, 2), np.percentile(wl, 98)
s = np.clip((lum - lo) / (hi - lo + 1e-6), 0, 1)[..., None]
deep = np.array([4, 18, 42], np.float32) / 255
shallow = np.array([22, 62, 98], np.float32) / 255
coast = np.array([40, 92, 120], np.float32) / 255
ocean = deep + (shallow - deep) * s ** 1.6
# brighten shelf seas a touch (high lum = shallow in NE1)
ocean = ocean + (coast - ocean) * np.clip((s - 0.85) / 0.15, 0, 1) ** 2 * 0.5

# --- land: darker, richer natural tones; glaciers stay bright
hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)  # H in degrees, S,V 0..1 for float input
sat, val = hsv[..., 1], hsv[..., 2]
ice = np.clip((val - 0.86) / 0.08, 0, 1) * np.clip((0.12 - sat) / 0.08, 0, 1)
hsv2 = hsv.copy()
hsv2[..., 1] = np.clip(sat * 1.35, 0, 1)
hsv2[..., 2] = np.clip(val, 0, 1) ** 1.9 * 0.92
land = cv2.cvtColor(hsv2, cv2.COLOR_HSV2RGB)
icecol = np.clip(rgb * np.array([0.93, 0.97, 1.0], np.float32), 0, 1) ** 1.15
land = land * (1 - ice[..., None]) + icecol * ice[..., None]

tex = ocean * (1 - landf) + land * landf
tex = np.clip(tex, 0, 1)
cv2.imwrite(out, cv2.cvtColor((tex * 255 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR))
cv2.imwrite(out.replace(".png", "_landmask.png"), mask)
prev = cv2.resize((tex * 255).astype(np.uint8), (1600, 800), interpolation=cv2.INTER_AREA)
cv2.imwrite(sys.argv[4], cv2.cvtColor(prev, cv2.COLOR_RGB2BGR))
print("texture", W, H)
