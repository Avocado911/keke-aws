#!/usr/bin/env python3
# Genera los SVG del README (docs/assets): banner animado y arquitectura, con los colores de keke?
# SVG a mano para que GitHub los pinte igual en cualquier sitio. Uso: python3 docs/diagrams.py
from pathlib import Path

OUT = Path(__file__).resolve().parent / "assets"
SANS = "Inter, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"
BG, SURFACE, SURFACE2 = "#0b0a10", "#15131c", "#1d1a26"
TEXT, MUTED, LINE = "#f5f2f7", "#a39cb0", "#2c2836"
ROSE, ORANGE, BLUE, GREEN, PURPLE = "#f43f5e", "#fb923c", "#60a5fa", "#4ade80", "#c084fc"

LOGO = ('<path fill="url(#grad)" d="M18 6h28a14 14 0 0 1 14 14v14a14 14 0 0 1-14 14H26l-12 10v-10.6A14 14 0 0 1 4 34V20A14 14 0 0 1 18 6z"/>'
        '<path d="M25 22a7 7 0 1 1 10 6.3c-2 1-3 2.5-3 4.7v1.5" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/>'
        '<circle cx="32" cy="41.5" r="3.2" fill="#fff"/>')
GRAD = (f'<linearGradient id="grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ROSE}"/>'
        f'<stop offset="1" stop-color="{ORANGE}"/></linearGradient>')


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, t, size=13, fill=TEXT, anchor="start", weight="normal", font=SANS, extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" font-family="{font}"{extra}>{esc(t)}</text>')


# ---------------------------------------------------------------- banner
def hero():
    W, H = 1200, 340
    stats = [("10", "Lambdas"), ("23", "API operations"), ("6", "MySQL tables"), ("32", "tests vs. live AWS"), ("0", "frontend deps")]
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
         f'aria-label="keke?: a small social network built on AWS serverless">',
         f'<defs>{GRAD}<radialGradient id="glow1" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" '
         f'gradientTransform="translate(160 40) scale(520 360)"><stop offset="0" stop-color="{ROSE}" stop-opacity=".28"/>'
         f'<stop offset="1" stop-color="{ROSE}" stop-opacity="0"/></radialGradient>'
         f'<radialGradient id="glow2" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" '
         f'gradientTransform="translate(1120 330) scale(560 340)"><stop offset="0" stop-color="{ORANGE}" stop-opacity=".22"/>'
         f'<stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></radialGradient></defs>',
         f'<rect width="{W}" height="{H}" rx="20" fill="{BG}"/>',
         f'<rect width="{W}" height="{H}" rx="20" fill="url(#glow1)"/><rect width="{W}" height="{H}" rx="20" fill="url(#glow2)"/>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="20" fill="none" stroke="{LINE}"/>']
    # logo con un latido suave
    s.append('<g transform="translate(64 58) scale(1.6)"><g>' + LOGO +
             '<animateTransform attributeName="transform" type="scale" values="1;.94;1" keyTimes="0;.5;1" '
             'dur="2.4s" repeatCount="indefinite" additive="sum"/></g></g>')
    s.append(text(190, 128, "keke", 76, weight="800") .replace("</text>", f'<tspan fill="{ORANGE}">?</tspan></text>'))
    s.append(text(66, 196, "A small social network on AWS serverless: sign up, post photos and videos,", 20, MUTED))
    s.append(text(66, 224, "follow people, like and comment. Photos and videos never pass through the backend.", 20, MUTED))
    # tarjetas con las cifras, apareciendo una detras de otra
    x = 66
    for i, (num, label) in enumerate(stats):
        w = 58 + len(num) * 11 + len(label) * 8.4
        s.append(f'<g opacity="0"><set attributeName="opacity" to="1" begin="{0.3 + i * 0.18:.2f}s" fill="freeze"/>'
                 f'<rect x="{x}" y="254" width="{w:.0f}" height="44" rx="22" fill="{SURFACE}" stroke="{LINE}"/>'
                 + text(x + 18, 282, num, 18, ORANGE, weight="800")
                 + text(x + 22 + len(num) * 11, 282, label, 15, TEXT) + "</g>")
        x += w + 12
    # nubes de servicios a la derecha
    for i, (name, color) in enumerate((("EC2", ORANGE), ("Lambda", ORANGE), ("RDS", BLUE), ("S3", GREEN))):
        y = 48 + i * 44
        s.append(f'<rect x="1010" y="{y}" width="126" height="32" rx="8" fill="{SURFACE2}" stroke="{color}" stroke-opacity=".55"/>'
                 + text(1073, y + 21, name, 14, color, "middle", "700", MONO))
    s.append("</svg>\n")
    return "".join(s)


# ---------------------------------------------------------------- arquitectura
def box(x, y, w, h, title, sub=(), stroke=LINE, fill=SURFACE, title_color=TEXT, size=14):
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
    out += text(x + w / 2, y + 26, title, size, title_color, "middle", "700")
    for i, line in enumerate(sub):
        out += text(x + w / 2, y + 46 + i * 17, line, 11.5, MUTED, "middle", font=MONO)
    return out


def arrow(x1, y1, x2, y2, color=MUTED, label=None, lx=None, ly=None, dashed=False, both=False):
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    start = ' marker-start="url(#a0)"' if both else ""
    out = (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.8"{dash}'
           f' marker-end="url(#a1)"{start}/>')
    if label:
        out += text(lx if lx is not None else (x1 + x2) / 2, ly if ly is not None else (y1 + y2) / 2 - 8,
                    label, 11.5, color, "middle", font=MONO)
    return out


def architecture():
    W, H = 1100, 660
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
         f'aria-label="Architecture: browser, EC2, ten Lambdas, RDS MySQL and S3 inside a VPC">',
         f'<defs>{GRAD}<marker id="a1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
         f'<path d="M0 0L10 5L0 10z" fill="context-stroke"/></marker>'
         f'<marker id="a0" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
         f'<path d="M10 0L0 5L10 10z" fill="context-stroke"/></marker></defs>',
         f'<rect width="{W}" height="{H}" rx="18" fill="{BG}"/>']

    # region y vpc
    s.append(f'<rect x="250" y="30" width="830" height="610" rx="16" fill="none" stroke="{LINE}" stroke-width="1.5"/>')
    s.append(text(270, 56, "AWS · us-east-1", 13, MUTED, weight="700", font=MONO))
    s.append(f'<rect x="270" y="70" width="790" height="555" rx="14" fill="none" stroke="{PURPLE}" '
             f'stroke-opacity=".45" stroke-dasharray="7 6"/>')
    s.append(text(290, 94, "default VPC · no NAT gateway · no internet egress for Lambdas", 12, PURPLE, font=MONO))

    # navegador
    s.append('<g transform="translate(70 262) scale(.9)">' + LOGO + "</g>")
    s.append(box(30, 330, 190, 110, "Browser", ("keke? SPA", "vanilla JS, no deps", "token in sessionStorage")))

    # ec2
    s.append(box(320, 120, 230, 96, "EC2 · Apache", ("static web: HTML/CSS/JS", "sg: 80 open · 22 my IP"), ORANGE, title_color=ORANGE))

    # lambdas
    lx, ly, lw, lh = 320, 250, 470, 300
    s.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="14" fill="{SURFACE}" stroke="{ORANGE}" stroke-width="1.3"/>')
    s.append(text(lx + lw / 2, ly + 28, "10 Lambdas · Python 3.12", 15, ORANGE, "middle", "700"))
    s.append(text(lx + lw / 2, ly + 48, "Function URLs (HTTPS) · shared layer p3-layer · sg: no inbound", 11.5, MUTED, "middle", font=MONO))
    core = ["p3-login", "p3-validate-session", "p3-upload-url", "p3-create-post", "p3-get-posts"]
    extra = ["p3-register", "p3-logout", "p3-profile", "p3-social", "p3-interact"]
    for col, (title, names, color) in enumerate((("core", core, TEXT), ("extras", extra, PURPLE))):
        cx = lx + 24 + col * 222
        s.append(text(cx, ly + 80, title, 11, MUTED, weight="700", font=MONO))
        for i, n in enumerate(names):
            y = ly + 92 + i * 36
            s.append(f'<rect x="{cx}" y="{y}" width="200" height="28" rx="8" fill="{SURFACE2}" stroke="{LINE}"/>'
                     + text(cx + 100, y + 19, n, 12.5, color, "middle", font=MONO))

    # rds, endpoint, s3
    s.append(box(860, 130, 180, 150, "RDS · MySQL 8.4", ("6 tables · InnoDB", "TLS + verify identity", "no public access", "sg: 3306 from ec2/λ"), BLUE, title_color=BLUE))
    s.append(box(860, 345, 180, 70, "Gateway endpoint", ("S3 without NAT",), PURPLE, title_color=PURPLE, size=13))
    s.append(box(860, 470, 180, 130, "S3 · private", ("SSE-S3 · public blocked", "users/<id>/<uuid>.ext", "presigned URLs only"), GREEN, title_color=GREEN))

    # flechas
    s.append(arrow(220, 360, 318, 180, ORANGE)); s.append(text(270, 252, "① GET page", 11.5, ORANGE, "end", font=MONO))
    s.append(arrow(220, 395, 318, 395, ROSE, "② API calls", 272, 386))
    s.append(f'<path d="M125 440 V 585 H 856" fill="none" stroke="{GREEN}" stroke-width="1.8" stroke-dasharray="6 5" marker-end="url(#a1)"/>')
    s.append(text(490, 577, "③ files go straight to S3 with presigned PUT / GET URLs", 11.5, GREEN, "middle", font=MONO))
    s.append(arrow(790, 265, 858, 265, BLUE, "SQL/TLS", 824, 257))
    s.append(arrow(790, 380, 858, 380, PURPLE, "S3 API", 824, 372))
    s.append(arrow(950, 415, 950, 468, PURPLE, "Head/Delete", 1010, 448))
    s.append("</svg>\n")
    return "".join(s)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    (OUT / "hero.svg").write_text(hero(), encoding="utf-8")
    (OUT / "architecture.svg").write_text(architecture(), encoding="utf-8")
    print("ok")
