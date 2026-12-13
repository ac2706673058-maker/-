#!/usr/bin/env python3
"""Remove thin vertical colour-column sensor defects from a photo (dust/defect retouch).

A pixel is flagged when it is much more cyan than its horizontal neighbourhood, which
isolates the 1-6 px wide columns without touching genuinely turquoise ice. Flagged pixels
are dilated slightly and filled with OpenCV inpainting. Writes a lossless PNG.

usage: retouch.py IN.jpg OUT.png [x0 y0 x1 y1]   (optional normalized search box)
"""
import sys
import numpy as np, cv2

src, dst = sys.argv[1], sys.argv[2]
box = [float(v) for v in sys.argv[3:7]] if len(sys.argv) >= 7 else [0, 0, 1, 1]
im = cv2.imread(src, cv2.IMREAD_COLOR)
h, w = im.shape[:2]
f = im.astype(np.float32)
c = (f[..., 0] + f[..., 1]) / 2 - f[..., 2]            # cyan-ness: (B+G)/2 - R
bg = cv2.medianBlur(np.clip(c + 128, 0, 255).astype(np.uint8), 15).astype(np.float32) - 128
diff = c - bg
mask = (diff > 18).astype(np.uint8)
strong = (diff > 90).astype(np.uint8)
# keep only vertically elongated components (columns), within the search box
x0, y0, x1, y1 = int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)
roi = np.zeros_like(mask)
roi[y0:y1, x0:x1] = 1
mask &= roi
strong &= roi
n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
keep = np.zeros_like(mask)
for i in range(1, n):
    x, y, ww, hh, area = stats[i]
    comp = lab == i
    if (hh >= 6 and ww <= 8 and hh >= 2 * ww) or (area <= 400 and strong[comp].any()):
        keep[comp] = 1
keep = cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 3)))
out = cv2.inpaint(im, keep, 4, cv2.INPAINT_TELEA)
cv2.imwrite(dst, out)
print(f"{src}: {int(keep.sum())} px retouched in {n - 1} candidate components")
