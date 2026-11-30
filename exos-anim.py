#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Moteur de rendu des animations Exos.

Rig articule : une pose = dictionnaire de points (articulations). Les keyframes sont
interpolees (easing) -> animation fluide a cadence elevee. Dessin PIL avec supersampling.
Options pedagogiques : fleches de sens + surlignage de la zone cible + libelle de vue.

Usage:
    python3 exos-anim.py all       # genere toutes les animations (WebP + GIF de repli)
    python3 exos-anim.py <nom>     # une seule
    python3 exos-anim.py sheet     # planche de controle -> /tmp/exos-sheet.png
"""
import os
import sys
import math
from PIL import Image, ImageDraw

STATIC = os.path.expanduser("~/.hermes/exos-static")
SS = 3
W, H = 340, 230
SW, SH = W * SS, H * SS

COL_FIG = (108, 92, 231, 255)
COL_FIG2 = (146, 132, 255, 255)
COL_DARK = (86, 92, 116, 255)
COL_MAT = (52, 58, 76, 255)
COL_SPINE = (206, 202, 250, 255)
COL_HL = (0, 194, 168, 92)
COL_BLADE = (0, 194, 168, 210)
COL_ARROW = (232, 236, 244, 235)


def S(v):
    return v * SS


def P(pt):
    return (pt[0] * SS, pt[1] * SS)


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


def lerp(a, b, t):
    return a + (b - a) * t


def _interp_pose(pa, pb, t):
    out = dict(pa)
    for k in pb:
        if k in pa:
            ax, ay = pa[k]
            bx, by = pb[k]
            out[k] = (lerp(ax, bx, t), lerp(ay, by, t))
        else:
            out[k] = pb[k]
    return out


def pose_at(kfs, t):
    if t <= kfs[0][0]:
        return dict(kfs[0][1])
    for i in range(len(kfs) - 1):
        f0, p0 = kfs[i]
        f1, p1 = kfs[i + 1]
        if f0 <= t <= f1:
            loc = 0.0 if f1 == f0 else (t - f0) / (f1 - f0)
            return _interp_pose(p0, p1, ease(loc))
    return dict(kfs[-1][1])


def bone(d, p, q, w, fill):
    a, b = P(p), P(q)
    wpx = max(2, int(S(w)))
    d.line([a, b], fill=fill, width=wpx)
    r = wpx / 2.0
    for (x, y) in (a, b):
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def poly_bone(d, pts, w, fill):
    if len(pts) < 2:
        return
    pp = [P(p) for p in pts]
    wpx = max(2, int(S(w)))
    d.line(pp, fill=fill, width=wpx, joint="curve")
    r = wpx / 2.0
    for (x, y) in (pp[0], pp[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def qbez(p0, p1, p2, n=16):
    out = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        out.append((x, y))
    return out


def _head_arrow(d, tip, ang, color, size=9, half=4):
    b = P(tip)
    p1 = (b[0] - S(size) * math.cos(ang) + S(half) * math.sin(ang), b[1] - S(size) * math.sin(ang) - S(half) * math.cos(ang))
    p2 = (b[0] - S(size) * math.cos(ang) - S(half) * math.sin(ang), b[1] - S(size) * math.sin(ang) + S(half) * math.cos(ang))
    d.polygon([b, p1, p2], fill=color)


def arrow(d, start, end, w, color):
    d.line([P(start), P(end)], fill=color, width=max(2, int(S(w))))
    ang = math.atan2(end[1] - start[1], end[0] - start[0])
    _head_arrow(d, end, ang, color)


def arc_arrow(d, center, r, a0, a1, color, w=4):
    steps = 20
    pts = []
    for i in range(steps + 1):
        ang = math.radians(lerp(a0, a1, i / steps))
        pts.append((center[0] + r * math.cos(ang), center[1] + r * math.sin(ang)))
    poly_bone(d, pts, w, color)
    ang = math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0])
    _head_arrow(d, pts[-1], ang, color)


def render_frame(spec, t):
    img = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    pose = pose_at(spec["kf"], t)

    # surlignage (sous la figure)
    hl = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    for h in spec.get("highlight", []):
        if h.get("joint") and h["joint"] in pose:
            x, y = pose[h["joint"]]
            r = h.get("r", 24)
            hd.ellipse([S(x - r), S(y - r), S(x + r), S(y + r)], fill=h.get("color", COL_HL))
    img = Image.alpha_composite(img, hl)

    d = ImageDraw.Draw(img)
    if spec.get("mat"):
        d.rounded_rectangle([P(spec["mat"][0]), P(spec["mat"][1])], radius=S(3), fill=COL_MAT)

    for (a, b, w, col) in spec.get("back_bones", []):
        if a in pose and b in pose:
            bone(d, pose[a], pose[b], w, col)

    if spec.get("spine"):
        a, mid, b = spec["spine"]
        if a in pose and b in pose:
            pts = qbez(pose[a], pose[mid], pose[b]) if mid in pose else [pose[a], pose[b]]
            poly_bone(d, pts, spec.get("spine_w", 16), COL_FIG)

    for (a, b, w) in spec.get("bones", []):
        if a in pose and b in pose:
            bone(d, pose[a], pose[b], w, COL_FIG)

    for (a, b, w, col) in spec.get("lines", []):
        if a in pose and b in pose:
            bone(d, pose[a], pose[b], w, col)

    for (j, rx, ry, col) in spec.get("discs", []):
        if j in pose:
            x, y = pose[j]
            d.ellipse([S(x - rx), S(y - ry), S(x + rx), S(y + ry)], fill=col)

    if "head" in pose:
        hx, hy = pose["head"]
        rw, rh = spec.get("head_r", (17, 19))
        d.ellipse([S(hx - rw), S(hy - rh), S(hx + rw), S(hy + rh)], fill=COL_FIG2)

    for fname in ("eyeL", "eyeR", "nose"):
        if fname in pose:
            fx, fy = pose[fname]
            rr = 3.2 if fname != "nose" else 4.2
            d.ellipse([S(fx - rr), S(fy - rr), S(fx + rr), S(fy + rr)], fill=(15, 17, 21, 255))

    for ar in spec.get("arrows", []):
        if ar[0] == "line":
            _, s, e, w = ar
            arrow(d, s, e, w, COL_ARROW)
        elif ar[0] == "arc":
            _, c, r, a0, a1, w = ar
            arc_arrow(d, c, r, a0, a1, COL_ARROW, w)
        elif ar[0] == "dbl":
            _, s, e, w = ar
            arrow(d, s, e, w, COL_ARROW)
            arrow(d, e, s, w, COL_ARROW)
    return img


def save_anim(name, spec, fps=12, out_scale=1):
    dur = spec.get("dur", 6.0)
    n = int(round(dur * fps))
    imgs = []
    for i in range(n):
        f = render_frame(spec, i / n)
        tgt = (int(W * out_scale), int(H * out_scale))
        if f.size != tgt:
            f = f.resize(tgt, Image.LANCZOS)
        imgs.append(f)
    webp = os.path.join(STATIC, name + ".webp")
    imgs[0].save(webp, save_all=True, append_images=imgs[1:], duration=int(1000 / fps),
                 loop=0, lossless=False, quality=52, method=4)
    step = 2
    gf = imgs[::step]
    bg = Image.new("RGBA", gf[0].size, (30, 34, 43, 255))
    gf = [Image.alpha_composite(bg, f).convert("P", palette=Image.ADAPTIVE) for f in gf]
    gif = os.path.join(STATIC, name + ".gif")
    gf[0].save(gif, save_all=True, append_images=gf[1:], duration=int(step * 1000 / fps),
               loop=0, optimize=True, disposal=2)
    return os.path.getsize(webp), os.path.getsize(gif), n


# ============================ SPECS ============================
MAT = ((58, 198), (284, 206))

# ---- Rotation de nuque (FACE) ----
NUQUE = {
    "dur": 6.0,
    "bones": [("chest", "pelvis", 46), ("neck", "chest", 13),
              ("shoulderL", "elbowL", 12), ("elbowL", "handL", 11),
              ("shoulderR", "elbowR", 12), ("elbowR", "handR", 11)],
    "head_r": (30, 33),
    "highlight": [{"joint": "neck", "r": 22}],
    "arrows": [("arc", (170, 92), 96, 200, 250, 4), ("arc", (170, 92), 96, 340, 290, 4)],
    "kf": [
        (0.00, {"head": (170, 86), "neck": (170, 122), "chest": (170, 156), "pelvis": (170, 206),
                "shoulderL": (139, 150), "elbowL": (131, 180), "handL": (127, 204),
                "shoulderR": (201, 150), "elbowR": (209, 180), "handR": (213, 204),
                "eyeL": (156, 78), "eyeR": (184, 78), "nose": (162, 98)}),
        (0.50, {"head": (170, 86), "neck": (170, 122), "chest": (170, 156), "pelvis": (170, 206),
                "shoulderL": (139, 150), "elbowL": (131, 180), "handL": (127, 204),
                "shoulderR": (201, 150), "elbowR": (209, 180), "handR": (213, 204),
                "eyeL": (168, 78), "eyeR": (196, 78), "nose": (192, 98)}),
        (1.00, {"head": (170, 86), "neck": (170, 122), "chest": (170, 156), "pelvis": (170, 206),
                "shoulderL": (139, 150), "elbowL": (131, 180), "handL": (127, 204),
                "shoulderR": (201, 150), "elbowR": (209, 180), "handR": (213, 204),
                "eyeL": (156, 78), "eyeR": (184, 78), "nose": (162, 98)}),
    ],
}

# ---- Retraction des omoplates (DOS) ----
EPAULES = {
    "dur": 5.0,
    "bones": [("chest", "pelvis", 92), ("neck", "chest", 16),
              ("shoulderL", "elbowL", 12), ("elbowL", "handL", 11),
              ("shoulderR", "elbowR", 12), ("elbowR", "handR", 11)],
    "lines": [("neck", "pelvis", 4, (74, 80, 102, 255))],
    "discs": [("bladeL", 20, 26, COL_BLADE), ("bladeR", 20, 26, COL_BLADE)],
    "head_r": (26, 28),
    "highlight": [],
    "arrows": [("line", (108, 132), (128, 132), 4), ("line", (232, 132), (212, 132), 4)],
    "kf": [
        (0.00, {"head": (170, 52), "neck": (170, 86), "chest": (170, 104), "pelvis": (170, 206),
                "shoulderL": (128, 110), "elbowL": (122, 152), "handL": (118, 188),
                "shoulderR": (212, 110), "elbowR": (218, 152), "handR": (222, 188),
                "bladeL": (146, 132), "bladeR": (194, 132)}),
        (0.40, {"head": (170, 52), "neck": (170, 86), "chest": (170, 104), "pelvis": (170, 206),
                "shoulderL": (128, 110), "elbowL": (122, 152), "handL": (118, 188),
                "shoulderR": (212, 110), "elbowR": (218, 152), "handR": (222, 188),
                "bladeL": (159, 132), "bladeR": (181, 132)}),
        (0.70, {"head": (170, 52), "neck": (170, 86), "chest": (170, 104), "pelvis": (170, 206),
                "shoulderL": (128, 110), "elbowL": (122, 152), "handL": (118, 188),
                "shoulderR": (212, 110), "elbowR": (218, 152), "handR": (222, 188),
                "bladeL": (146, 132), "bladeR": (194, 132)}),
        (1.00, {"head": (170, 52), "neck": (170, 86), "chest": (170, 104), "pelvis": (170, 206),
                "shoulderL": (128, 110), "elbowL": (122, 152), "handL": (118, 188),
                "shoulderR": (212, 110), "elbowR": (218, 152), "handR": (222, 188),
                "bladeL": (146, 132), "bladeR": (194, 132)}),
    ],
}

# ---- Extension lombaire debout (PROFIL) ----
EXT = {
    "dur": 6.0,
    "mat": MAT,
    "bones": [("hip", "knee", 19), ("knee", "ankle", 16),
              ("hip", "chest", 26), ("shoulder", "elbow", 14), ("elbow", "hand", 13),
              ("neck", "head", 14)],
    "head_r": (18, 20),
    "highlight": [{"joint": "lowback", "r": 24}],
    "arrows": [("arc", (168, 150), 74, 250, 300, 4)],
    "kf": [
        (0.00, {"hip": (163, 150), "knee": (163, 176), "ankle": (163, 200),
                "chest": (163, 104), "neck": (163, 96), "head": (163, 78),
                "shoulder": (163, 110), "elbow": (147, 138), "hand": (139, 144), "lowback": (163, 138)}),
        (0.35, {"hip": (163, 150), "knee": (163, 176), "ankle": (163, 200),
                "chest": (156, 106), "neck": (154, 98), "head": (152, 81),
                "shoulder": (157, 112), "elbow": (143, 140), "hand": (136, 147), "lowback": (160, 138)}),
        (0.50, {"hip": (163, 150), "knee": (163, 176), "ankle": (163, 200),
                "chest": (156, 106), "neck": (154, 98), "head": (152, 81),
                "shoulder": (157, 112), "elbow": (143, 140), "hand": (136, 147), "lowback": (160, 138)}),
        (0.85, {"hip": (163, 150), "knee": (163, 176), "ankle": (163, 200),
                "chest": (163, 104), "neck": (163, 96), "head": (163, 78),
                "shoulder": (163, 110), "elbow": (147, 138), "hand": (139, 144), "lowback": (163, 138)}),
        (1.00, {"hip": (163, 150), "knee": (163, 176), "ankle": (163, 200),
                "chest": (163, 104), "neck": (163, 96), "head": (163, 78),
                "shoulder": (163, 110), "elbow": (147, 138), "hand": (139, 144), "lowback": (163, 138)}),
    ],
}

# ---- Chat-vache (PROFIL) ----
KV = {
    "dur": 6.0,
    "mat": MAT,
    "bones": [("shoulder", "elbow", 12), ("elbow", "hand", 11),
              ("hip", "knee", 14), ("knee", "foot", 12), ("neck", "head", 12)],
    "spine": ("hip", "mid", "neck"),
    "spine_w": 17,
    "head_r": (14, 15),
    "highlight": [{"joint": "mid", "r": 24}],
    "arrows": [("dbl", (256, 110), (256, 152), 4)],
    "kf": [
        (0.00, {"hip": (206, 140), "knee": (206, 188), "foot": (238, 194),
                "mid": (170, 106), "neck": (134, 124), "head": (116, 126),
                "shoulder": (124, 128), "elbow": (124, 158), "hand": (124, 190)}),
        (0.35, {"hip": (206, 140), "knee": (206, 188), "foot": (238, 194),
                "mid": (170, 150), "neck": (134, 124), "head": (112, 110),
                "shoulder": (124, 128), "elbow": (124, 158), "hand": (124, 190)}),
        (0.50, {"hip": (206, 140), "knee": (206, 188), "foot": (238, 194),
                "mid": (170, 150), "neck": (134, 124), "head": (112, 110),
                "shoulder": (124, 128), "elbow": (124, 158), "hand": (124, 190)}),
        (0.85, {"hip": (206, 140), "knee": (206, 188), "foot": (238, 194),
                "mid": (170, 106), "neck": (134, 124), "head": (116, 126),
                "shoulder": (124, 128), "elbow": (124, 158), "hand": (124, 190)}),
        (1.00, {"hip": (206, 140), "knee": (206, 188), "foot": (238, 194),
                "mid": (170, 106), "neck": (134, 124), "head": (116, 126),
                "shoulder": (124, 128), "elbow": (124, 158), "hand": (124, 190)}),
    ],
}

# ---- Pont fessier (PROFIL) ----
PONT = {
    "dur": 6.0,
    "mat": MAT,
    "bones": [("shoulder", "pelvis", 18), ("pelvis", "knee", 16), ("knee", "ankle", 14),
              ("neck", "head", 11)],
    "head_r": (15, 16),
    "highlight": [{"joint": "pelvis", "r": 26}],
    "arrows": [("line", (206, 168), (206, 128), 4)],
    "kf": [
        (0.00, {"shoulder": (98, 182), "pelvis": (176, 182), "knee": (214, 152), "ankle": (214, 194),
                "neck": (86, 178), "head": (66, 172)}),
        (0.35, {"shoulder": (98, 182), "pelvis": (176, 128), "knee": (214, 150), "ankle": (214, 194),
                "neck": (86, 178), "head": (66, 172)}),
        (0.50, {"shoulder": (98, 182), "pelvis": (176, 128), "knee": (214, 150), "ankle": (214, 194),
                "neck": (86, 178), "head": (66, 172)}),
        (0.85, {"shoulder": (98, 182), "pelvis": (176, 182), "knee": (214, 152), "ankle": (214, 194),
                "neck": (86, 178), "head": (66, 172)}),
        (1.00, {"shoulder": (98, 182), "pelvis": (176, 182), "knee": (214, 152), "ankle": (214, 194),
                "neck": (86, 178), "head": (66, 172)}),
    ],
}

# ---- Etirement ischio-jambiers (PROFIL) ----
ISCH = {
    "dur": 7.0,
    "mat": MAT,
    "bones": [("hip", "knee", 16), ("knee", "ankle", 14), ("hip", "chest", 22),
              ("shoulder", "elbow", 12), ("elbow", "hand", 11), ("neck", "head", 12)],
    "head_r": (16, 17),
    "highlight": [{"joint": "thigh", "r": 20}],
    "arrows": [("line", (150, 150), (196, 166), 4)],
    "kf": [
        (0.00, {"hip": (112, 186), "knee": (158, 186), "ankle": (198, 184), "thigh": (152, 186),
                "chest": (112, 126), "neck": (112, 118), "head": (112, 100),
                "shoulder": (112, 134), "elbow": (140, 152), "hand": (166, 168)}),
        (0.35, {"hip": (112, 186), "knee": (158, 186), "ankle": (198, 184), "thigh": (152, 186),
                "chest": (146, 172), "neck": (158, 180), "head": (176, 184),
                "shoulder": (124, 146), "elbow": (152, 170), "hand": (184, 182)}),
        (0.50, {"hip": (112, 186), "knee": (158, 186), "ankle": (198, 184), "thigh": (152, 186),
                "chest": (146, 172), "neck": (158, 180), "head": (176, 184),
                "shoulder": (124, 146), "elbow": (152, 170), "hand": (184, 182)}),
        (0.85, {"hip": (112, 186), "knee": (158, 186), "ankle": (198, 184), "thigh": (152, 186),
                "chest": (112, 126), "neck": (112, 118), "head": (112, 100),
                "shoulder": (112, 134), "elbow": (140, 152), "hand": (166, 168)}),
        (1.00, {"hip": (112, 186), "knee": (158, 186), "ankle": (198, 184), "thigh": (152, 186),
                "chest": (112, 126), "neck": (112, 118), "head": (112, 100),
                "shoulder": (112, 134), "elbow": (140, 152), "hand": (166, 168)}),
    ],
}

# ---- Priere (PROFIL) ----
PRIERE = {
    "dur": 8.0,
    "mat": MAT,
    "bones": [("hip", "knee", 16), ("knee", "foot", 14), ("hip", "chest", 22),
              ("shoulder", "elbow", 12), ("elbow", "hand", 11), ("neck", "head", 12)],
    "head_r": (15, 16),
    "highlight": [{"joint": "mid", "r": 26}],
    "arrows": [("line", (188, 118), (232, 150), 4)],
    "kf": [
        (0.00, {"hip": (172, 150), "knee": (172, 190), "foot": (140, 196), "mid": (172, 130),
                "chest": (172, 112), "neck": (172, 104), "head": (172, 88),
                "shoulder": (172, 116), "elbow": (196, 140), "hand": (220, 152)}),
        (0.35, {"hip": (172, 150), "knee": (172, 190), "foot": (140, 196), "mid": (192, 148),
                "chest": (208, 150), "neck": (224, 158), "head": (240, 164),
                "shoulder": (182, 150), "elbow": (214, 166), "hand": (244, 176)}),
        (0.50, {"hip": (172, 150), "knee": (172, 190), "foot": (140, 196), "mid": (192, 148),
                "chest": (208, 150), "neck": (224, 158), "head": (240, 164),
                "shoulder": (182, 150), "elbow": (214, 166), "hand": (244, 176)}),
        (0.85, {"hip": (172, 150), "knee": (172, 190), "foot": (140, 196), "mid": (172, 130),
                "chest": (172, 112), "neck": (172, 104), "head": (172, 88),
                "shoulder": (172, 116), "elbow": (196, 140), "hand": (220, 152)}),
        (1.00, {"hip": (172, 150), "knee": (172, 190), "foot": (140, 196), "mid": (172, 130),
                "chest": (172, 112), "neck": (172, 104), "head": (172, 88),
                "shoulder": (172, 116), "elbow": (196, 140), "hand": (220, 152)}),
    ],
}

SPECS = {
    "nuque-rotation": NUQUE,
    "epaules-retraction": EPAULES,
    "extension-debout": EXT,
    "chat-vache": KV,
    "pont-fessier": PONT,
    "ischios": ISCH,
    "priere": PRIERE,
}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "sheet":
        names = list(SPECS.keys())
        ts = [0.0, 0.2, 0.4, 0.6]
        cw, ch = 340, 230
        sheet = Image.new("RGB", (cw * len(ts), ch * len(names)), (15, 17, 21))
        for r, nm in enumerate(names):
            for c, t in enumerate(ts):
                f = render_frame(SPECS[nm], t).convert("RGB").resize((cw, ch), Image.LANCZOS)
                sheet.paste(f, (c * cw, r * ch))
        sheet.save("/tmp/exos-sheet.png")
        print("planche:", sheet.size, "-> /tmp/exos-sheet.png")
        return
    names = list(SPECS.keys()) if cmd == "all" else [cmd]
    for nm in names:
        w, g, n = save_anim(nm, SPECS[nm])
        print("%-18s webp=%7d o  gif=%7d o  frames=%d" % (nm, w, g, n))


if __name__ == "__main__":
    main()
