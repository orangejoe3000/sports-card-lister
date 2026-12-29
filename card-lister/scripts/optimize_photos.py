#!/usr/bin/env python3
"""Optimize sports card photos for eBay.

For each input photo: fix phone rotation, find the card, straighten and crop it
with a slim even margin (about 2.5% per side) so all four edges and
corners in frame), resize to 1600 px on the long side (never upscale),
strip all metadata (including phone GPS), and save a high-quality JPEG named in
eBay upload order. Colors are left alone on purpose: changing them could make a
parallel look like a different one.

Usage:
  python3 optimize_photos.py OUT_DIR IMG1 IMG2 [IMG3 ...]
Images are paired in the order given: 1&2 = card 1 (front, back), 3&4 = card 2...
Prints a JSON report: one entry per photo with output path, size, and flags.
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageOps

LONG_SIDE = 1600
MIN_LONG_SIDE = 500          # eBay's minimum
CARD_RATIO = 3.5 / 2.5       # standard card, long/short
BORDER = 0.025               # margin kept around the card (2.5% of card size per side) so edges and corners read clearly


def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".heic", ".heif"):
        try:
            import pillow_heif  # noqa: F401
            pillow_heif.register_heif_opener()
        except ImportError:
            sys.exit("HEIC photo: run  pip install pillow-heif --break-system-packages  and retry")
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)          # apply phone rotation, then metadata is dropped
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def order_pts(pts):
    pts = pts.reshape(4, 2).astype("float32")
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], "float32")


def _quad_from_contour(c):
    rect = cv2.minAreaRect(c)
    rw, rh = rect[1]
    if min(rw, rh) == 0 or abs(max(rw, rh) / min(rw, rh) - CARD_RATIO) / CARD_RATIO > 0.15:
        return None
    approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
    return approx if len(approx) == 4 else cv2.boxPoints(rect)


def _segment_card(small):
    """Card vs plain background by brightness (Otsu). Works on dark cloth or a light table."""
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (9, 9), 0)
    _, m = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    edge = np.concatenate([m[0], m[-1], m[:, 0], m[:, -1]])
    if edge.mean() > 127:          # background is the bright side: flip so the card is white
        m = 255 - m
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    share = cv2.contourArea(c) / (small.shape[0] * small.shape[1])
    if not 0.12 <= share <= 0.95:
        return None
    return _quad_from_contour(c)


def find_card(img):
    """Return 4 corner points of the card, or None."""
    h, w = img.shape[:2]
    scale = 1000 / max(h, w)
    small = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    seg = _segment_card(small)
    if seg is not None:
        return order_pts((np.array(seg).reshape(4, 2) / scale).astype("float32"))
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    area_img = small.shape[0] * small.shape[1]
    best = None
    for lo, hi in ((30, 100), (10, 60), (50, 150)):
        k = np.ones((5, 5), np.uint8)
        edges = cv2.dilate(cv2.Canny(gray, lo, hi), k, iterations=2)
        cnts, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:5]:
            # undo the dilation so the outline sits on the real card edge, not outside it
            m = np.zeros(gray.shape, np.uint8)
            cv2.drawContours(m, [c], -1, 255, -1)
            m = cv2.erode(m, k, iterations=2)
            inner, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not inner:
                continue
            c = max(inner, key=cv2.contourArea)
            a = cv2.contourArea(c)
            if a < 0.12 * area_img:
                break
            rect = cv2.minAreaRect(c)
            rw, rh = rect[1]
            if min(rw, rh) == 0:
                continue
            ratio = max(rw, rh) / min(rw, rh)
            if abs(ratio - CARD_RATIO) / CARD_RATIO > 0.15:   # not card-shaped
                continue
            approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
            pts = approx if len(approx) == 4 else cv2.boxPoints(rect)
            if best is None or a > best[0]:
                best = (a, (pts.reshape(4, 2) / scale).astype("float32"))
        if best:
            break
    return None if best is None else order_pts(best[1])


def straighten(img, pts):
    tl, tr, br, bl = pts
    wid = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    hei = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    bx, by = wid * BORDER, hei * BORDER
    W, H = int(round(wid + 2 * bx)), int(round(hei + 2 * by))
    dst = np.array([[bx, by], [bx + wid, by], [bx + wid, by + hei], [bx, by + hei]], "float32")
    M = cv2.getPerspectiveTransform(pts, dst)
    return cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def sharpness(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (800, int(800 * g.shape[0] / g.shape[1])), interpolation=cv2.INTER_AREA)
    return cv2.Laplacian(g, cv2.CV_64F).var()


def glare_share(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return float(((hsv[..., 2] > 245) & (hsv[..., 1] < 25)).mean())


def process(path, out_path):
    flags = []
    img = load(path)
    src_long = max(img.shape[:2])
    pts = find_card(img)
    if pts is not None:
        img = straighten(img, pts)
        cropped = True
    else:
        cropped = False
        flags.append("card edges not found: kept original framing, crop by hand if the card is small in frame")
    h, w = img.shape[:2]
    if w > h * 1.15 and cropped:
        flags.append("card is landscape (horizontal design?) - check orientation")
    if max(h, w) > LONG_SIDE:
        s = LONG_SIDE / max(h, w)
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    if max(img.shape[:2]) < MIN_LONG_SIDE:
        flags.append(f"only {max(img.shape[:2])} px on the long side; eBay needs 500+, reshoot closer")
    if sharpness(img) < 60:
        flags.append("looks soft or blurry - consider a reshoot")
    g = glare_share(img)
    if g > 0.02:
        flags.append(f"glare on about {g:.0%} of the photo - tilt the card or move the light")
    Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).save(
        out_path, "JPEG", quality=92, subsampling=0)   # no exif/gps written
    return {"source": path, "output": out_path, "source_long_px": src_long,
            "size": f"{img.shape[1]}x{img.shape[0]}", "cropped": cropped, "flags": flags}


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out_dir, paths = sys.argv[1], sys.argv[2:]
    os.makedirs(out_dir, exist_ok=True)
    report = []
    for i, p in enumerate(paths):
        card, side = i // 2 + 1, ("front", "back")[i % 2]
        name = f"card{card:02d}_{i % 2 + 1}_{side}.jpg"
        report.append({"card": card, "side": side, **process(p, os.path.join(out_dir, name))})
    if len(paths) % 2:
        report.append({"warning": "odd number of photos - last card has no back"})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
