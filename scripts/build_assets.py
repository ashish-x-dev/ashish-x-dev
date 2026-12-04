#!/usr/bin/env python3
"""
Generates every animated / 3D SVG used in the profile README.

    python3 scripts/build_assets.py [path/to/avatar.png]   # defaults to scripts/avatar.jpg

Everything is pure SVG (SMIL + CSS keyframes), so it animates on GitHub
without JavaScript. The 3D shapes are real rotating polyhedra: each frame is
projected with perspective here, and the SVG interpolates between frames.
"""
import base64
import io
import math
import os
import random
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

# ---------- palette ----------
BG = "#0B0F1A"
INDIGO = "#312E81"
VIOLET = "#7C5CFF"
CYAN = "#22D3EE"
TEAL = "#06B6D4"
PINK = "#F472B6"
SANS = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
MONO = "'Fira Code', Consolas, Monaco, 'Liberation Mono', 'DejaVu Sans Mono', monospace"


def f1(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ============================================================
# 3D engine
# ============================================================
PHI = (1 + 5 ** 0.5) / 2


def shape(name):
    if name == "cube":
        V = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        F = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
        return [tuple(c / 3 ** 0.5 for c in v) for v in V], F
    if name == "octa":
        V = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    elif name == "tetra":
        V = [(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]
    elif name == "ico":
        V = []
        for a in (-1, 1):
            for b in (-PHI, PHI):
                V += [(0, a, b), (a, b, 0), (b, 0, a)]
    else:
        raise ValueError(name)
    n = math.sqrt(sum(c * c for c in V[0]))
    V = [tuple(c / n for c in v) for v in V]
    # faces = triangles of the edge graph (true for these convex solids)
    d = min(math.dist(V[0], V[j]) for j in range(1, len(V)))
    E = {(i, j) for i in range(len(V)) for j in range(i + 1, len(V)) if abs(math.dist(V[i], V[j]) - d) < 1e-6}
    F = []
    for i, j in E:
        for k in range(j + 1, len(V)):
            if (i, k) in E and (j, k) in E:
                F.append([i, j, k])
    return V, F


def rot(v, ax, ay, az):
    x, y, z = v
    c, s = math.cos(ax), math.sin(ax)
    y, z = y * c - z * s, y * s + z * c
    c, s = math.cos(ay), math.sin(ay)
    x, z = x * c + z * s, -x * s + z * c
    c, s = math.cos(az), math.sin(az)
    x, y = x * c - y * s, x * s + y * c
    return (x, y, z)


def project(v, cx, cy, size, cam=4.0):
    x, y, z = v
    f = cam / (cam - z)
    return cx + x * size * f, cy - y * size * f, f


def solid(name, cx, cy, size, frames, dur, colors, spin=(1, 2, 0), tilt=(0.45, 0, 0.2),
          glass=(0.10, 0.42), stroke=CYAN, sw=1.6, reverse=False, cam=4.0):
    """Rotating, shaded, convex polyhedron. Back faces fade out, front faces are lit."""
    V, F = shape(name)
    light = (-0.4, 0.6, 0.7)
    ln = math.sqrt(sum(c * c for c in light))
    light = tuple(c / ln for c in light)
    per_face_pts = [[] for _ in F]
    per_face_vis = [[] for _ in F]
    per_face_shade = [[] for _ in F]
    sign = -1 if reverse else 1
    for k in range(frames + 1):
        t = sign * 2 * math.pi * k / frames
        RV = [rot(rot(v, t * spin[0], t * spin[1], t * spin[2]), *tilt) for v in V]
        P = [project(v, cx, cy, size, cam) for v in RV]
        for fi, face in enumerate(F):
            c3 = [sum(RV[i][a] for i in face) / len(face) for a in range(3)]
            nl = math.sqrt(sum(c * c for c in c3))
            normal = [c / nl for c in c3]
            to_cam = [0 - c3[0], 0 - c3[1], cam - c3[2]]
            facing = sum(normal[a] * to_cam[a] for a in range(3)) > 0
            lit = max(0.0, sum(normal[a] * light[a] for a in range(3)))
            per_face_pts[fi].append(" ".join(f"{f1(P[i][0])},{f1(P[i][1])}" for i in face))
            per_face_vis[fi].append(1 if facing else 0)
            per_face_shade[fi].append(glass[0] + (glass[1] - glass[0]) * lit if facing else 0.0)
    out = []
    for fi in range(len(F)):
        col = colors[fi % len(colors)]
        pts = ";".join(per_face_pts[fi])
        so = ";".join("0.95" if v else "0.13" for v in per_face_vis[fi])
        fo = ";".join(f"{s:.2f}" for s in per_face_shade[fi])
        out.append(
            f'<polygon points="{per_face_pts[fi][0]}" fill="{col}" stroke="{stroke}" stroke-width="{sw}" '
            f'stroke-linejoin="round" fill-opacity="{per_face_shade[fi][0]:.2f}" stroke-opacity="{so.split(";")[0]}">'
            f'<animate attributeName="points" dur="{dur}s" repeatCount="indefinite" values="{pts}"/>'
            f'<animate attributeName="fill-opacity" dur="{dur}s" repeatCount="indefinite" values="{fo}"/>'
            f'<animate attributeName="stroke-opacity" dur="{dur}s" repeatCount="indefinite" values="{so}"/>'
            f"</polygon>"
        )
    return "\n".join(out)


def save(name, svg):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    print(f"  {name:28s} {len(svg) / 1024:7.1f} KB")


def extruded_text(text, x, y, size, depth, grad_id, weight=800, anchor="start", family=SANS, spacing=0):
    """Fake 3D extrusion: stacked copies from dark to light, gradient face on top."""
    layers = []
    for i in range(depth, 0, -1):
        mix = i / depth
        col = INDIGO if mix > 0.5 else "#4C3FBF"
        layers.append(
            f'<text x="{x + i * 0.9:.1f}" y="{y + i * 0.9:.1f}" font-size="{size}" font-weight="{weight}" '
            f'font-family="{family}" text-anchor="{anchor}" letter-spacing="{spacing}" fill="{col}">{text}</text>'
        )
    layers.append(
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" font-family="{family}" '
        f'text-anchor="{anchor}" letter-spacing="{spacing}" fill="url(#{grad_id})">{text}</text>'
    )
    return "\n".join(layers)


SHIMMER_GRAD = lambda gid, a=CYAN, b=VIOLET, c=PINK: f"""
<linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="0" gradientUnits="objectBoundingBox">
  <stop offset="0" stop-color="{a}"><animate attributeName="stop-color" values="{a};{b};{c};{a}" dur="6s" repeatCount="indefinite"/></stop>
  <stop offset="0.5" stop-color="#FFFFFF"><animate attributeName="offset" values="-0.2;1.2" dur="3.5s" repeatCount="indefinite"/></stop>
  <stop offset="1" stop-color="{b}"><animate attributeName="stop-color" values="{b};{c};{a};{b}" dur="6s" repeatCount="indefinite"/></stop>
</linearGradient>"""

GLOW = lambda fid, std=4: f"""
<filter id="{fid}" x="-50%" y="-50%" width="200%" height="200%">
  <feGaussianBlur stdDeviation="{std}" result="b"/>
  <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>"""


# ============================================================
# 1. HERO BANNER
# ============================================================
def hero():
    W, H = 1200, 420
    rnd = random.Random(7)
    horizon, vx = 300, 600
    parts = []

    # perspective floor: radiating lines + horizontal lines that move toward the viewer
    floor = []
    for k in range(-16, 17):
        floor.append(f'<line x1="{vx}" y1="{horizon}" x2="{vx + k * 95}" y2="{H}"/>')
    frames = 12
    n_lines = 9
    for j in range(n_lines):
        ys = []
        for fr in range(frames + 1):
            z = (j + fr / frames)  # 0..n_lines
            depth = n_lines - z + 0.4
            ys.append(horizon + (H - horizon) * 0.55 / depth * 1.9)
        ys = [min(H + 2, y) for y in ys]
        vals = ";".join(f1(y) for y in ys)
        floor.append(
            f'<line x1="0" x2="{W}" y1="{f1(ys[0])}" y2="{f1(ys[0])}">'
            f'<animate attributeName="y1" values="{vals}" dur="1.6s" repeatCount="indefinite"/>'
            f'<animate attributeName="y2" values="{vals}" dur="1.6s" repeatCount="indefinite"/></line>'
        )

    stars = []
    for _ in range(70):
        x, y = rnd.uniform(0, W), rnd.uniform(0, horizon - 10)
        r = rnd.choice([0.6, 0.8, 1, 1.3])
        d = rnd.uniform(2, 5)
        stars.append(
            f'<circle cx="{f1(x)}" cy="{f1(y)}" r="{r}" fill="#fff">'
            f'<animate attributeName="opacity" values="0.15;1;0.15" dur="{d:.1f}s" begin="{rnd.uniform(0, 4):.1f}s" repeatCount="indefinite"/></circle>'
        )

    particles = []
    for _ in range(26):
        x = rnd.uniform(20, W - 20)
        d = rnd.uniform(6, 12)
        col = rnd.choice([CYAN, VIOLET, PINK, TEAL])
        particles.append(
            f'<circle cx="{f1(x)}" cy="{H}" r="{rnd.uniform(1.2, 2.6):.1f}" fill="{col}" filter="url(#glow2)">'
            f'<animate attributeName="cy" values="{H + 10};{rnd.uniform(-20, 120):.0f}" dur="{d:.1f}s" begin="-{rnd.uniform(0, d):.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;1;0" dur="{d:.1f}s" begin="-{rnd.uniform(0, d):.1f}s" repeatCount="indefinite"/></circle>'
        )

    # 3D centrepiece: glass icosahedron with an octahedron core rotating the other way
    cx, cy = 945, 178
    core = solid("octa", cx, cy, 46, 72, 9, [PINK, VIOLET], spin=(1, 1, 0), tilt=(0.3, 0, 0.1),
                 glass=(0.25, 0.85), stroke="#FBCFE8", sw=1.2, reverse=True)
    outer = solid("ico", cx, cy, 120, 90, 18, [VIOLET, TEAL, INDIGO, CYAN], spin=(1, 1, 0),
                  tilt=(0.5, 0, 0.25), glass=(0.06, 0.34), stroke=CYAN, sw=1.5)

    orbit1 = f"M {cx - 185} {cy} a 185 46 0 1 0 370 0 a 185 46 0 1 0 -370 0"
    orbit2 = f"M {cx - 165} {cy} a 165 38 0 1 0 330 0 a 165 38 0 1 0 -330 0"

    chips = ["React", "Next.js", "Vue", "Angular", "TypeScript", "Node.js", "Laravel"]
    chip_svg, x = [], 72
    for i, c in enumerate(chips):
        w = len(c) * 8.6 + 26
        chip_svg.append(
            f'<g><animate attributeName="opacity" values="0;0;1" keyTimes="0;{(1.2 + i * 0.15) / (1.7 + i * 0.15):.3f};1" dur="{1.7 + i * 0.15:.2f}s" fill="freeze"/>'
            f'<rect x="{x:.0f}" y="268" rx="13" width="{w:.0f}" height="26" fill="#111827" stroke="url(#chipStroke)" stroke-width="1.2"/>'
            f'<text x="{x + w / 2:.0f}" y="286" font-size="13.5" font-family="{SANS}" font-weight="600" fill="#E5E7EB" text-anchor="middle">{c}</text></g>'
        )
        x += w + 9

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Ashish Chaudhary, Software Developer">
<defs>
  <radialGradient id="sky" cx="0.7" cy="0.35" r="0.9">
    <stop offset="0" stop-color="#1E1B4B"/><stop offset="0.55" stop-color="#0F172A"/><stop offset="1" stop-color="{BG}"/>
  </radialGradient>
  <linearGradient id="floorFade" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="0.35" stop-color="#fff" stop-opacity="0.55"/><stop offset="1" stop-color="#fff" stop-opacity="1"/>
  </linearGradient>
  <mask id="floorMask"><rect x="0" y="{horizon}" width="{W}" height="{H - horizon}" fill="url(#floorFade)"/></mask>
  <linearGradient id="horizonLine" x1="0" x2="1"><stop offset="0" stop-color="{VIOLET}" stop-opacity="0"/><stop offset="0.5" stop-color="{CYAN}"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></linearGradient>
  <linearGradient id="chipStroke" x1="0" x2="1"><stop offset="0" stop-color="{VIOLET}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
  <radialGradient id="blobA"><stop offset="0" stop-color="{VIOLET}" stop-opacity="0.55"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient>
  <radialGradient id="blobB"><stop offset="0" stop-color="{TEAL}" stop-opacity="0.45"/><stop offset="1" stop-color="{TEAL}" stop-opacity="0"/></radialGradient>
  <radialGradient id="shadow"><stop offset="0" stop-color="{CYAN}" stop-opacity="0.55"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></radialGradient>
  {SHIMMER_GRAD("nameGrad")}
  {GLOW("glow", 5)}
  {GLOW("glow2", 2)}
  <clipPath id="frame"><rect width="{W}" height="{H}" rx="22"/></clipPath>
</defs>
<style>
  .floor line {{ stroke: {VIOLET}; stroke-width: 1.3; }}
  .float {{ animation: float 6s ease-in-out infinite; }}
  @keyframes float {{ 0%,100% {{ transform: translateY(0) }} 50% {{ transform: translateY(-12px) }} }}
  .pulse {{ animation: pulse 2s ease-in-out infinite; transform-origin: 82px 336px; }}
  @keyframes pulse {{ 0%,100% {{ opacity: 1 }} 50% {{ opacity: .25 }} }}
  .fadeup {{ animation: fadeup 1.1s cubic-bezier(.2,.8,.2,1) both; }}
  .d1 {{ animation-delay: .25s }} .d2 {{ animation-delay: .55s }}
  @keyframes fadeup {{ from {{ opacity: 0; transform: translateY(18px) }} to {{ opacity: 1; transform: none }} }}
</style>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{H}" fill="url(#sky)"/>
  <circle cx="300" cy="120" r="260" fill="url(#blobA)">
    <animate attributeName="cx" values="300;420;260;300" dur="16s" repeatCount="indefinite"/>
    <animate attributeName="cy" values="120;170;90;120" dur="13s" repeatCount="indefinite"/>
  </circle>
  <circle cx="900" cy="230" r="280" fill="url(#blobB)">
    <animate attributeName="cx" values="900;780;980;900" dur="18s" repeatCount="indefinite"/>
  </circle>
  <g>{''.join(stars)}</g>
  <g class="floor" mask="url(#floorMask)">{''.join(floor)}</g>
  <rect x="0" y="{horizon - 1}" width="{W}" height="2" fill="url(#horizonLine)" filter="url(#glow)"/>
  <ellipse cx="{cx}" cy="345" rx="150" ry="20" fill="url(#shadow)">
    <animate attributeName="rx" values="150;120;150" dur="6s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0.9;0.5;0.9" dur="6s" repeatCount="indefinite"/>
  </ellipse>
  <g>{''.join(particles)}</g>

  <g class="float">
    <g transform="rotate(-14 {cx} {cy})">
      <path d="{orbit1}" fill="none" stroke="{VIOLET}" stroke-opacity="0.55" stroke-width="1.4" stroke-dasharray="4 7">
        <animate attributeName="stroke-dashoffset" values="0;-110" dur="4s" repeatCount="indefinite"/>
      </path>
      <circle r="6" fill="{PINK}" filter="url(#glow)"><animateMotion dur="7s" repeatCount="indefinite" path="{orbit1}"/></circle>
    </g>
    <g transform="rotate(18 {cx} {cy})">
      <path d="{orbit2}" fill="none" stroke="{CYAN}" stroke-opacity="0.45" stroke-width="1.2"/>
      <circle r="4.5" fill="{CYAN}" filter="url(#glow)"><animateMotion dur="5s" repeatCount="indefinite" path="{orbit2}" keyPoints="1;0" keyTimes="0;1" calcMode="linear"/></circle>
    </g>
    <g filter="url(#glow2)">{core}</g>
    <g>{outer}</g>
  </g>

  <g class="fadeup">
    <text x="74" y="104" font-size="16" font-family="{MONO}" fill="{CYAN}" letter-spacing="3">&lt;hello world /&gt;</text>
    {extruded_text("Ashish Chaudhary", 70, 178, 66, 9, "nameGrad")}
  </g>
  <g class="fadeup d1">
    <text x="74" y="228" font-size="22" font-family="{SANS}" font-weight="600" fill="#CBD5E1" letter-spacing="6">SOFTWARE DEVELOPER</text>
    <rect x="74" y="242" width="300" height="3" rx="1.5" fill="url(#horizonLine)">
      <animate attributeName="width" values="0;0;300" keyTimes="0;0.33;1" dur="1.8s" fill="freeze"/>
    </rect>
  </g>
  {''.join(chip_svg)}
  <g class="fadeup d2">
    <circle class="pulse" cx="82" cy="336" r="6" fill="#22C55E"/>
    <circle cx="82" cy="336" r="6" fill="none" stroke="#22C55E">
      <animate attributeName="r" values="6;16" dur="1.8s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="1;0" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="98" y="341" font-size="15" font-family="{SANS}" fill="#E2E8F0">Open to collaboration &amp; exciting opportunities</text>
  </g>
</g>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="22" fill="none" stroke="url(#chipStroke)" stroke-opacity="0.5" stroke-width="1.5"/>
</svg>"""
    save("hero-3d.svg", svg)


# ============================================================
# 2. AVATAR WITH 3D ORBIT RINGS
# ============================================================
def avatar(img_path):
    from PIL import Image

    im = Image.open(img_path).convert("RGB")
    s = min(im.size)
    im = im.crop(((im.width - s) // 2, (im.height - s) // 2, (im.width + s) // 2, (im.height + s) // 2))
    im = im.resize((360, 360), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode()

    W = H = 360
    c = 180
    r = 118

    def orbit(rx, ry):
        return f"M {c - rx} {c} a {rx} {ry} 0 1 0 {2 * rx} 0 a {rx} {ry} 0 1 0 {-2 * rx} 0"

    o1, o2 = orbit(168, 44), orbit(160, 36)

    def ring(path, angle, color, dot, dur, rev, part):
        clip = "url(#backHalf)" if part == "back" else "url(#frontHalf)"
        kp = ' keyPoints="1;0" keyTimes="0;1" calcMode="linear"' if rev else ""
        op = "0.35" if part == "back" else "0.9"
        return (
            f'<g transform="rotate({angle} {c} {c})"><g clip-path="{clip}">'
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-opacity="{op}"/>'
            f'<circle r="{dot}" fill="{color}" filter="url(#g)"><animateMotion dur="{dur}s" repeatCount="indefinite" path="{path}"{kp}/></circle>'
            f"</g></g>"
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Ashish Chaudhary avatar">
<defs>
  <clipPath id="photo"><circle cx="{c}" cy="{c}" r="{r}"/></clipPath>
  <clipPath id="backHalf"><rect x="0" y="0" width="{W}" height="{c}"/></clipPath>
  <clipPath id="frontHalf"><rect x="0" y="{c}" width="{W}" height="{c}"/></clipPath>
  <linearGradient id="ringA" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CYAN}"/><stop offset="0.5" stop-color="{VIOLET}"/><stop offset="1" stop-color="{PINK}"/></linearGradient>
  <radialGradient id="halo"><stop offset="0.55" stop-color="{VIOLET}" stop-opacity="0.65"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient>
  <linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.35"/><stop offset="0.45" stop-color="#fff" stop-opacity="0"/></linearGradient>
  {GLOW("g", 3)}
</defs>
<style>
  .bob {{ animation: bob 5s ease-in-out infinite; }}
  @keyframes bob {{ 0%,100% {{ transform: translateY(0) }} 50% {{ transform: translateY(-8px) }} }}
</style>
<g class="bob">
  <circle cx="{c}" cy="{c}" r="{r + 40}" fill="url(#halo)">
    <animate attributeName="r" values="{r + 30};{r + 48};{r + 30}" dur="4s" repeatCount="indefinite"/>
  </circle>
  {ring(o1, -18, CYAN, 6, 6, False, "back")}
  {ring(o2, 22, PINK, 5, 4.5, True, "back")}
  <circle cx="{c}" cy="{c}" r="{r + 7}" fill="#0B0F1A"/>
  <circle cx="{c}" cy="{c}" r="{r + 7}" fill="none" stroke="url(#ringA)" stroke-width="5" stroke-dasharray="210 40 90 40" stroke-linecap="round">
    <animateTransform attributeName="transform" type="rotate" from="0 {c} {c}" to="360 {c} {c}" dur="8s" repeatCount="indefinite"/>
  </circle>
  <circle cx="{c}" cy="{c}" r="{r + 15}" fill="none" stroke="{CYAN}" stroke-opacity="0.6" stroke-width="1.5" stroke-dasharray="3 9">
    <animateTransform attributeName="transform" type="rotate" from="360 {c} {c}" to="0 {c} {c}" dur="20s" repeatCount="indefinite"/>
  </circle>
  <image xlink:href="data:image/jpeg;base64,{b64}" x="{c - r}" y="{c - r}" width="{2 * r}" height="{2 * r}" clip-path="url(#photo)" preserveAspectRatio="xMidYMid slice"/>
  <ellipse cx="{c}" cy="{c - r * 0.45}" rx="{r * 0.78}" ry="{r * 0.5}" fill="url(#gloss)" clip-path="url(#photo)"/>
  {ring(o1, -18, CYAN, 6, 6, False, "front")}
  {ring(o2, 22, PINK, 5, 4.5, True, "front")}
</g>
</svg>"""
    save("avatar-3d.svg", svg)


# ============================================================
# 3. ROTATING 3D TECH SPHERE
# ============================================================
TECH = [
    ("React", CYAN), ("Next.js", "#F8FAFC"), ("Vue.js", "#4ADE80"), ("Angular", "#F43F5E"),
    ("TypeScript", "#60A5FA"), ("JavaScript", "#FACC15"), ("HTML5", "#FB923C"), ("CSS3", "#38BDF8"),
    ("Redux", "#A78BFA"), ("Nuxt", "#34D399"), ("Tailwind", "#22D3EE"), ("Bootstrap", "#A78BFA"),
    ("Sass", PINK), ("Material UI", "#60A5FA"), ("Figma", "#F472B6"), ("Node.js", "#4ADE80"),
    ("Express", "#E2E8F0"), ("PHP", "#818CF8"), ("Laravel", "#F87171"), ("MongoDB", "#4ADE80"),
    ("MySQL", "#38BDF8"), ("Firebase", "#FBBF24"), ("Git", "#FB923C"), ("GitHub", "#F8FAFC"),
    ("Postman", "#FB923C"), ("Vite", "#C084FC"), ("Webpack", "#7DD3FC"), ("Vercel", "#F8FAFC"),
    ("Netlify", "#2DD4BF"), ("Three.js", "#F8FAFC"), ("GSAP", "#A3E635"), ("Framer Motion", PINK),
    ("WebGL", "#F87171"), ("REST APIs", CYAN), ("JWT", "#F472B6"), ("RxJS", "#E879F9"),
    ("Pinia", "#FDE047"), ("WordPress", "#60A5FA"),
]


def sphere():
    W, H = 900, 470
    cx, cy, R = 450, 240, 185
    frames, dur = 96, 36
    tilt = 0.32
    n = len(TECH)
    pts = []
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        rr = math.sqrt(1 - y * y)
        th = math.pi * (3 - 5 ** 0.5) * i
        pts.append((math.cos(th) * rr, y, math.sin(th) * rr))

    words = []
    for (label, col), p in zip(TECH, pts):
        xs, ys, fs, op = [], [], [], []
        for k in range(frames + 1):
            a = 2 * math.pi * k / frames
            v = rot(rot(p, 0, a, 0), tilt, 0, 0)
            X, Y, f = project(v, cx, cy, R, cam=3.2)
            depth = (v[2] + 1) / 2
            xs.append(f1(X))
            ys.append(f1(Y + 5))
            fs.append(f1(13 + 9 * depth))
            op.append(f"{0.18 + 0.82 * depth ** 1.4:.2f}")
        anim = lambda attr, vals: f'<animate attributeName="{attr}" dur="{dur}s" repeatCount="indefinite" values="{";".join(vals)}"/>'
        words.append(
            f'<text x="{xs[0]}" y="{ys[0]}" font-size="{fs[0]}" opacity="{op[0]}" fill="{col}" text-anchor="middle" '
            f'font-family="{SANS}" font-weight="700">{label}'
            + anim("x", xs) + anim("y", ys) + anim("font-size", fs) + anim("opacity", op) + "</text>"
        )

    # wireframe globe: static latitude rings + rotating meridians
    lat = []
    for la in (-60, -30, 0, 30, 60):
        phi = math.radians(la)
        ring_pts = []
        for s in range(49):
            t = 2 * math.pi * s / 48
            v = (math.cos(t) * math.cos(phi), math.sin(phi), math.sin(t) * math.cos(phi))
            v = rot(v, tilt, 0, 0)
            X, Y, _ = project(v, cx, cy, R, cam=3.2)
            ring_pts.append(f"{f1(X)},{f1(Y)}")
        w = 1.6 if la == 0 else 1
        lat.append(f'<polyline points="{" ".join(ring_pts)}" fill="none" stroke="{VIOLET if la else CYAN}" stroke-opacity="{0.45 if la == 0 else 0.18}" stroke-width="{w}"/>')

    mer = []
    m_count, m_frames = 6, 10
    step = math.pi / m_count
    for m in range(m_count):
        ds = []
        for k in range(m_frames + 1):
            base = m * step + step * k / m_frames
            seg = []
            for s in range(37):
                t = math.pi * 2 * s / 36
                v = (math.cos(t) * math.cos(base), math.sin(t), math.cos(t) * math.sin(base))
                v = rot(v, tilt, 0, 0)
                X, Y, _ = project(v, cx, cy, R, cam=3.2)
                seg.append(f"{f1(X)},{f1(Y)}")
            ds.append("M" + " L".join(seg))
        mdur = dur / (2 * m_count)
        mer.append(
            f'<path d="{ds[0]}" fill="none" stroke="{CYAN}" stroke-opacity="0.13" stroke-width="1">'
            f'<animate attributeName="d" dur="{mdur:.2f}s" repeatCount="indefinite" values="{";".join(ds)}"/></path>'
        )

    core = solid("ico", cx, cy, 34, 60, 10, [VIOLET, PINK, TEAL], spin=(1, 1, 0), glass=(0.3, 0.9), stroke="#E9D5FF", sw=1)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Rotating 3D sphere of technologies">
<defs>
  <radialGradient id="bg" cx="0.5" cy="0.5" r="0.7"><stop offset="0" stop-color="#1E1B4B"/><stop offset="1" stop-color="{BG}"/></radialGradient>
  <radialGradient id="coreGlow"><stop offset="0" stop-color="{VIOLET}" stop-opacity="0.9"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient>
  <linearGradient id="border" x1="0" x2="1"><stop offset="0" stop-color="{VIOLET}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
  {SHIMMER_GRAD("titleGrad")}
  {GLOW("cg", 3)}
</defs>
<rect width="{W}" height="{H}" rx="20" fill="url(#bg)"/>
<circle cx="{cx}" cy="{cy}" r="90" fill="url(#coreGlow)">
  <animate attributeName="r" values="70;100;70" dur="4s" repeatCount="indefinite"/>
</circle>
{''.join(lat)}
{''.join(mer)}
<g filter="url(#cg)">{core}</g>
{''.join(words)}
<text x="28" y="40" font-size="15" font-family="{MONO}" fill="url(#titleGrad)" font-weight="700">tech.sphere()</text>
<text x="{W - 28}" y="{H - 22}" font-size="12" font-family="{MONO}" fill="#64748B" text-anchor="end">// rendered in real 3D, pure SVG</text>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20" fill="none" stroke="url(#border)" stroke-opacity="0.55" stroke-width="1.5"/>
</svg>"""
    save("tech-sphere.svg", svg)


# ============================================================
# 4. TYPING TERMINAL (about me as code)
# ============================================================
def terminal():
    K, S, P, Kw, Cm, Pu = "#7DD3FC", "#A5F3FC", "#F472B6", "#C084FC", "#64748B", "#E2E8F0"
    lines = [
        [("ashish@dev", "#4ADE80"), (":", Pu), ("~", "#60A5FA"), ("$ ", Pu), ("cat about.ts", "#F8FAFC")],
        [],
        [("const ", Kw), ("ashish", "#FBBF24"), (" = {", Pu)],
        [("  role", K), (": ", Pu), ('"Software Developer"', S), (",", Pu)],
        [("  focus", K), (": [", Pu), ('"Frontend"', S), (", ", Pu), ('"Full-Stack"', S), ("],", Pu)],
        [("  frontend", K), (": [", Pu), ('"React"', S), (", ", Pu), ('"Next.js"', S), (", ", Pu), ('"Vue"', S), (", ", Pu), ('"Angular"', S), (", ", Pu), ('"TS"', S), ("],", Pu)],
        [("  backend", K), (": [", Pu), ('"Node.js"', S), (", ", Pu), ('"Express"', S), (", ", Pu), ('"PHP/Laravel"', S), (", ", Pu), ('"REST"', S), ("],", Pu)],
        [("  loves", K), (": [", Pu), ('"UI/UX"', S), (", ", Pu), ('"Animations"', S), (", ", Pu), ('"3D Web"', S), ("],", Pu)],
        [("  domains", K), (": [", Pu), ('"SaaS"', S), (", ", Pu), ('"E-commerce"', S), (", ", Pu), ('"Education"', S), ("],", Pu)],
        [("  learning", K), (": [", Pu), ('"Backend Architecture"', S), (", ", Pu), ('"DSA"', S), (", ", Pu), ('"System Design"', S), ("],", Pu)],
        [("  openTo", K), (": ", Pu), ('"collaboration & exciting opportunities"', P)],
        [("};", Pu), ("  ", Pu), ("// build with curiosity, improve with every commit", Cm)],
    ]
    fs, cw, lh = 15, 9.05, 27
    x0, y0 = 30, 92
    W = 900
    H = y0 + lh * len(lines) + 20
    T = 18.0
    per_char = 0.028
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    t = 0.5
    text_out, clips, cursor_events = [], [], []
    for i, segs in enumerate(lines):
        y = y0 + i * lh
        n = sum(len(s) for s, _ in segs)
        spans = "".join(f'<tspan fill="{c}">{esc(s)}</tspan>' for s, c in segs)
        text_out.append(f'<text x="{x0}" y="{y}" font-size="{fs}" font-family="{MONO}" xml:space="preserve" clip-path="url(#c{i})">{spans}</text>')
        if i == 0:
            per = 0.07
        else:
            per = per_char
        start = t
        if n == 0:
            t += 0.15
            clips.append(f'<clipPath id="c{i}"><rect x="{x0}" y="{y - fs - 4}" height="{lh}" width="0"/></clipPath>')
            continue
        kt, vals = [0.0], [0.0]
        for ch in range(n + 1):
            tk = (start + ch * per) / T
            kt.append(tk)
            vals.append(ch * cw if ch < n else n * cw + 30)
            cursor_events.append((start + ch * per, x0 + ch * cw, y))
        t = start + n * per + (0.6 if i == 0 else 0.12)
        kt.append(1.0)
        vals.append(vals[-1])
        # dedupe monotonic
        kts = ";".join(f"{k:.4f}" for k in kt)
        vs = ";".join(f1(v) for v in vals)
        clips.append(
            f'<clipPath id="c{i}"><rect x="{x0}" y="{y - fs - 4}" height="{lh}" width="{f1(n * cw + 30)}">'
            f'<animate attributeName="width" dur="{T}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{kts}" values="{vs}"/></rect></clipPath>'
        )
    # final cursor rests on a fresh prompt line
    end_y = y0 + len(lines) * lh
    ckt = [0.0] + [e[0] / T for e in cursor_events] + [1.0]
    cx = [x0] + [e[1] for e in cursor_events] + [x0]
    cy = [y0] + [e[2] for e in cursor_events] + [y0]
    ckt_s = ";".join(f"{k:.4f}" for k in ckt)
    cursor = (
        f'<rect x="{x0}" y="{y0 - fs + 1}" width="9" height="{fs + 3}" fill="{CYAN}">'
        f'<animate attributeName="x" dur="{T}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{ckt_s}" values="{";".join(f1(v) for v in cx)}"/>'
        f'<animate attributeName="y" dur="{T}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{ckt_s}" values="{";".join(f1(v - fs + 1) for v in cy)}"/>'
        f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;0.5;0.5;1" dur="0.9s" repeatCount="indefinite"/></rect>'
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="About Ashish, written as a TypeScript object">
<defs>
  <linearGradient id="bar" x1="0" x2="1"><stop offset="0" stop-color="#1E1B4B"/><stop offset="1" stop-color="#0F172A"/></linearGradient>
  <linearGradient id="border" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="{VIOLET}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
  <linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset="0.5" stop-color="{CYAN}" stop-opacity="0.07"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>
  {''.join(clips)}
  <clipPath id="win"><rect width="{W}" height="{H}" rx="16"/></clipPath>
</defs>
<g clip-path="url(#win)">
  <rect width="{W}" height="{H}" fill="#0B1020"/>
  <rect width="{W}" height="46" fill="url(#bar)"/>
  <circle cx="26" cy="23" r="7" fill="#FF5F57"/><circle cx="50" cy="23" r="7" fill="#FEBC2E"/><circle cx="74" cy="23" r="7" fill="#28C840"/>
  <text x="{W / 2}" y="28" font-size="13" font-family="{MONO}" fill="#94A3B8" text-anchor="middle">ashish@dev — about.ts — zsh</text>
  {''.join(text_out)}
  {cursor}
  <rect x="0" y="-120" width="{W}" height="120" fill="url(#scan)">
    <animate attributeName="y" values="-120;{H}" dur="5s" repeatCount="indefinite"/>
  </rect>
</g>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="16" fill="none" stroke="url(#border)" stroke-width="1.5" stroke-opacity="0.7"/>
</svg>"""
    save("terminal-about.svg", svg)


# ============================================================
# 5. SECTION HEADERS (extruded 3D text + spinning cube)
# ============================================================
def header(slug, title, shape_name, accent):
    W, H = 900, 74
    cube = solid(shape_name, 34, 37, 21, 48, 8, [VIOLET, TEAL, accent], glass=(0.25, 0.9), stroke="#E0F2FE", sw=1)
    tw = len(title) * 18.5
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{title}">
<defs>
  {SHIMMER_GRAD("hg", CYAN, VIOLET, accent)}
  <linearGradient id="ul" x1="0" x2="1"><stop offset="0" stop-color="{VIOLET}"/><stop offset="0.6" stop-color="{CYAN}"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>
  {GLOW("hgl", 2.5)}
</defs>
<g filter="url(#hgl)">{cube}</g>
{extruded_text(title, 72, 47, 31, 5, "hg", weight=800)}
<rect x="72" y="60" height="3" rx="1.5" width="{tw:.0f}" fill="url(#ul)">
  <animate attributeName="width" values="0;{tw:.0f};{tw:.0f};0" keyTimes="0;0.25;0.85;1" dur="6s" repeatCount="indefinite"/>
</rect>
<circle cx="72" cy="61.5" r="3.5" fill="{CYAN}" filter="url(#hgl)">
  <animate attributeName="cx" values="72;{72 + tw:.0f};{72 + tw:.0f};72" keyTimes="0;0.25;0.85;1" dur="6s" repeatCount="indefinite"/>
</circle>
</svg>"""
    save(f"h-{slug}.svg", svg)


# ============================================================
# 6. 3D PROJECT CARDS (extruded slab + spinning solid + shine)
# ============================================================
def card(slug, title, desc, lang, lang_col, shape_name, accent):
    W, H = 440, 230
    x, y, w, h, d = 12, 12, 400, 190, 14
    spinner = solid(shape_name, 352, 76, 40, 60, 10, [accent, VIOLET, TEAL], glass=(0.2, 0.85), stroke="#F0F9FF", sw=1.1)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{title}: {desc}">
<defs>
  <linearGradient id="face" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1E1B4B"/><stop offset="1" stop-color="#0B1020"/></linearGradient>
  <linearGradient id="edge" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="{accent}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
  <linearGradient id="shine" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.16"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  {SHIMMER_GRAD("tg", "#F8FAFC", CYAN, accent)}
  <clipPath id="fc"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16"/></clipPath>
  {GLOW("cgl", 3)}
</defs>
<style>
  .lift {{ animation: lift 5s ease-in-out infinite; }}
  @keyframes lift {{ 0%,100% {{ transform: translate(0,0) }} 50% {{ transform: translate(-3px,-5px) }} }}
</style>
<ellipse cx="{x + w / 2 + 10}" cy="{y + h + d + 4}" rx="{w / 2 - 10}" ry="7" fill="#000" opacity="0.45"/>
<g class="lift">
  <!-- extruded side faces -->
  <path d="M{x + w - 16} {y + h} L{x + w - 16 + d} {y + h + d} L{x + 16 + d} {y + h + d} L{x + 16} {y + h} Z" fill="#1E1B4B" stroke="{accent}" stroke-opacity="0.35"/>
  <path d="M{x + w} {y + 16} L{x + w + d} {y + 16 + d} L{x + w + d} {y + h - 16 + d} L{x + w - 16 + d} {y + h + d} L{x + w - 16} {y + h} Z" fill="#251F63" stroke="{accent}" stroke-opacity="0.35"/>
  <rect x="{x + d}" y="{y + d}" width="{w}" height="{h}" rx="16" fill="#17133F"/>
  <!-- front face -->
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="url(#face)"/>
  <g clip-path="url(#fc)">
    <circle cx="352" cy="76" r="70" fill="{accent}" opacity="0.14">
      <animate attributeName="r" values="55;78;55" dur="5s" repeatCount="indefinite"/>
    </circle>
    <g filter="url(#cgl)">{spinner}</g>
    <text x="{x + 24}" y="{y + 44}" font-size="12" font-family="{MONO}" fill="{accent}" letter-spacing="2">PROJECT</text>
    <text x="{x + 24}" y="{y + 78}" font-size="25" font-weight="800" font-family="{SANS}" fill="url(#tg)">{title}</text>
    <text x="{x + 24}" y="{y + 108}" font-size="15" font-family="{SANS}" fill="#CBD5E1">{desc}</text>
    <circle cx="{x + 31}" cy="{y + 152}" r="6" fill="{lang_col}"/>
    <text x="{x + 44}" y="{y + 157}" font-size="14" font-family="{SANS}" fill="#E2E8F0" font-weight="600">{lang}</text>
    <text x="{x + w - 24}" y="{y + 157}" font-size="14" font-family="{MONO}" fill="{CYAN}" text-anchor="end">view repo →</text>
    <rect x="-200" y="0" width="120" height="{H}" fill="url(#shine)" transform="skewX(-20)">
      <animate attributeName="x" values="-200;{W + 200}" dur="3.8s" begin="{random.Random(slug).uniform(0, 2):.1f}s" repeatCount="indefinite"/>
    </rect>
  </g>
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="none" stroke="url(#edge)" stroke-width="1.6"/>
</g>
</svg>"""
    save(f"card-{slug}.svg", svg)


# ============================================================
# 7. NEON DIVIDER
# ============================================================
def divider():
    W, H = 1200, 34
    pts = []
    for i in range(121):
        x = i * 10
        pts.append(f"{x},{17 + 7 * math.sin(i / 120 * 6 * math.pi):.1f}")
    pts2 = []
    for i in range(121):
        x = i * 10
        pts2.append(f"{x},{17 + 7 * math.sin(i / 120 * 6 * math.pi + math.pi):.1f}")
    p1, p2 = "M" + " L".join(pts), "M" + " L".join(pts2)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
  <linearGradient id="l" x1="0" x2="1"><stop offset="0" stop-color="{VIOLET}" stop-opacity="0"/><stop offset="0.2" stop-color="{VIOLET}"/><stop offset="0.5" stop-color="{CYAN}"/><stop offset="0.8" stop-color="{PINK}"/><stop offset="1" stop-color="{PINK}" stop-opacity="0"/></linearGradient>
  {GLOW("dg", 2.5)}
</defs>
<path d="{p1}" fill="none" stroke="url(#l)" stroke-width="2" filter="url(#dg)">
  <animate attributeName="d" dur="4s" repeatCount="indefinite" values="{p1};{p2};{p1}"/>
</path>
<path d="{p2}" fill="none" stroke="url(#l)" stroke-width="1.2" stroke-opacity="0.5">
  <animate attributeName="d" dur="4s" repeatCount="indefinite" values="{p2};{p1};{p2}"/>
</path>
<circle r="4" fill="#fff" filter="url(#dg)"><animateMotion dur="4s" repeatCount="indefinite" path="M0 17 L1200 17"/></circle>
</svg>"""
    save("divider.svg", svg)


if __name__ == "__main__":
    avatar_src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatar.jpg")
    print("Building assets ->", os.path.normpath(OUT))
    hero()
    avatar(avatar_src)
    sphere()
    terminal()
    for slug, title, shp, acc in [
        ("about", "About Me", "cube", PINK),
        ("stack", "Tech Universe", "octa", VIOLET),
        ("skills", "What I Know", "cube", TEAL),
        ("projects", "Featured Projects", "ico", PINK),
        ("stats", "GitHub Stats", "octa", CYAN),
        ("contrib", "3D Contribution Skyline", "cube", VIOLET),
        ("learning", "Currently Learning", "tetra", PINK),
        ("connect", "Let's Connect", "ico", CYAN),
    ]:
        header(slug, title, shp, acc)
    card("helmet", "3D Helmet Showcase", "Interactive 3D web experience", "TypeScript", "#3178C6", "ico", CYAN)
    card("freshcart", "Home FreshCart", "E-commerce storefront", "HTML", "#E34F26", "cube", "#4ADE80")
    card("dashboard", "Dashboard Template", "Dashboard UI", "HTML", "#E34F26", "octa", VIOLET)
    card("mainpage", "Project Main Page", "Landing page design", "HTML", "#E34F26", "tetra", PINK)
    divider()
