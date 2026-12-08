#!/usr/bin/env python3
"""Genera y publica las tasas diarias de Qambio en Instagram (Feed + Historia)."""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FONTS_DIR = ASSETS / "fonts"
OUT_DIR = ROOT / "out"

API_BASE = os.environ.get("QAMBIO_API_BASE", "").strip().rstrip("/")


def graph_base(token: str) -> str:
    host = "graph.instagram.com" if token.startswith("IG") else "graph.facebook.com"
    return f"https://{host}/v22.0"

PURPLE = (0x43, 0x30, 0xA6)
DEEP = (0x2A, 0x21, 0x63)
INK = (0x19, 0x15, 0x26)
SOFT = (0xEF, 0xEB, 0xFC)
MUTED = (0x5E, 0x58, 0x73)
LAV = (0xC9, 0xC0, 0xF2)
WHITE = (255, 255, 255)

UP_FG = (0xB9, 0x1C, 0x1C)
UP_BG = (0xFE, 0xE2, 0xE2)
DOWN_FG = (0x15, 0x80, 0x3D)
DOWN_BG = (0xDC, 0xFC, 0xE7)
FLAT_FG = MUTED
FLAT_BG = SOFT

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def load_font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    names = {
        "bold": "InterDisplay-Bold.otf",
        "xbold": "InterDisplay-ExtraBold.otf",
        "semi": "InterDisplay-SemiBold.otf",
        "med": "InterDisplay-Medium.otf",
        "reg": "InterDisplay-Regular.otf",
    }
    return ImageFont.truetype(str(FONTS_DIR / names[weight]), size)


def http_json(url: str, data: dict | None = None, timeout: int = 20) -> dict:
    body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "qambio-social/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} en {url.split('?')[0]}: {err_body}") from exc


def fmt_bs(value: float) -> str:
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_pct(pct: float) -> str:
    sign = "+" if pct > 0.005 else ("-" if pct < -0.005 else "")
    return f"{sign}{abs(pct):.2f}".replace(".", ",") + " %"


def calc_delta(code: str, current_v: float, range_str: str) -> float | None:
    try:
        hist = http_json(f"{API_BASE}/v1/history?code={code}&range={range_str}")
        pts = hist.get("points") or []
        if len(pts) >= 2:
            prev_v = pts[0][1] if range_str == "24h" else pts[-2][1]
            if prev_v and prev_v > 0:
                return (current_v - prev_v) / prev_v * 100.0
    except Exception:
        pass
    return None


def grad(w: int, h: int, top: tuple, bottom: tuple) -> Image.Image:
    g = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / (h - 1)
        g.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return g.resize((w, h)).convert("RGBA")


def rmask(size: tuple[int, int], r: int) -> Image.Image:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], r, fill=255)
    return m


def load_icon(size: int) -> Image.Image:
    ic = Image.open(ASSETS / "icono-512.png").convert("RGBA").resize((size, size), Image.LANCZOS)
    m = rmask((size, size), int(size * 0.23))
    alpha = Image.new("L", (size, size), 0)
    alpha.paste(ic.getchannel("A"), (0, 0), m)
    ic.putalpha(alpha)
    return ic


def add_rings(base: Image.Image) -> None:
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    w, h = base.size
    od.ellipse([w - 380, -180, w + 220, 420], outline=(255, 255, 255, 16), width=64)
    od.ellipse([-240, h - 420, 360, h + 180], outline=(255, 255, 255, 14), width=64)
    base.alpha_composite(ov)


def draw_delta_badge(d: ImageDraw.ImageDraw, right_x: int, cy: int, delta: float | None) -> None:
    if delta is None:
        return
    if delta > 0.005:
        fg, bg, arrow = UP_FG, UP_BG, "▲ "
    elif delta < -0.005:
        fg, bg, arrow = DOWN_FG, DOWN_BG, "▼ "
    else:
        fg, bg, arrow = FLAT_FG, FLAT_BG, ""
    label = arrow + fmt_pct(delta)
    font = load_font("bold", 26)
    pw = int(d.textlength(label, font=font) + 32)
    ph = 44
    x0 = right_x - pw
    y0 = int(cy - ph / 2)
    d.rounded_rectangle([x0, y0, right_x, y0 + ph], ph // 2, fill=bg)
    d.text((x0 + pw / 2, cy), label, font=font, fill=fg, anchor="mm")


def draw_rate_card(
    base: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    tag: str,
    title: str,
    subtitle: str,
    value_bs: float,
    delta: float | None,
    accent: tuple[int, int, int],
) -> None:
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x, y + 10, x + w, y + h + 10], 34, fill=(14, 8, 42, 70))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)))

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([x, y, x + w, y + h], 34, fill=WHITE)
    d.rounded_rectangle([x + 18, y + 26, x + 28, y + h - 26], 5, fill=accent)

    lx = x + 54
    d.text((lx, y + 36), tag.upper(), font=load_font("bold", 24), fill=accent)
    d.text((lx, y + 72), title, font=load_font("bold", 42), fill=INK)
    d.text((lx, y + 126), subtitle, font=load_font("med", 26), fill=MUTED)

    rx = x + w - 42
    val_str = fmt_bs(value_bs)
    f_val = load_font("xbold", 66)
    f_unit = load_font("bold", 34)
    uw = d.textlength(" Bs", font=f_unit)
    d.text((rx - uw, y + 72), val_str, font=f_val, fill=INK, anchor="rm")
    d.text((rx, y + 80), " Bs", font=f_unit, fill=MUTED, anchor="rm")
    draw_delta_badge(d, rx, y + 142, delta)


def draw_brecha_bar(base: Image.Image, x: int, y: int, w: int, h: int, brecha_pct: float, brecha_bs: float) -> None:
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle(
        [x, y, x + w, y + h], 28, fill=(255, 255, 255, 28), outline=(255, 255, 255, 65), width=2
    )
    base.alpha_composite(ov)

    d = ImageDraw.Draw(base)
    cy = y + h // 2
    d.text((x + 36, cy), "Brecha USDT vs. Dólar BCV", font=load_font("semi", 30), fill=LAV, anchor="lm")
    sign = "+" if brecha_pct >= 0 else ""
    right_txt = f"{sign}{brecha_pct:.1f}".replace(".", ",") + f" %   ({sign}{fmt_bs(brecha_bs)} Bs)"
    d.text((x + w - 36, cy), right_txt, font=load_font("bold", 34), fill=WHITE, anchor="rm")


def render_feed(data: dict, fecha_larga: str, hora_str: str) -> Path:
    w_img, h_img, margin = 1080, 1350, 76
    base = grad(w_img, h_img, PURPLE, DEEP)
    add_rings(base)
    d = ImageDraw.Draw(base)

    base.alpha_composite(load_icon(68), (margin, 66))
    d.text((margin + 86, 100), "Qambio", font=load_font("bold", 42), fill=WHITE, anchor="lm")

    f_date = load_font("semi", 26)
    date_txt = fecha_larga.upper()
    tw = d.textlength(date_txt, font=f_date)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle([w_img - margin - tw - 44, 74, w_img - margin, 126], 26, fill=(255, 255, 255, 34))
    base.alpha_composite(ov)
    d = ImageDraw.Draw(base)
    d.text((w_img - margin - 22, 100), date_txt, font=f_date, fill=WHITE, anchor="rm")

    d.text((margin, 178), "Tasas del día", font=load_font("xbold", 78), fill=WHITE)
    d.text((margin, 272), f"BCV vigente hoy · USDT P2P actualizado {hora_str}", font=load_font("med", 30), fill=LAV)

    cw, ch, y = w_img - 2 * margin, 192, 346
    draw_rate_card(base, margin, y, cw, ch, "Oficial BCV", "Dólar BCV", "Tasa oficial vigente", data["usd"], data["d_usd"], PURPLE)
    y += ch + 26
    draw_rate_card(base, margin, y, cw, ch, "Oficial BCV", "Euro BCV", "Tasa oficial vigente", data["eur"], data["d_eur"], (0x5B, 0x45, 0xC6))
    y += ch + 26
    draw_rate_card(base, margin, y, cw, ch, "Binance P2P", "USDT", "Referencia del mercado", data["usdt"], data["d_usdt"], (0x0F, 0x76, 0x6E))

    y += ch + 30
    draw_brecha_bar(base, margin, y, cw, 92, data["brecha_pct"], data["brecha_bs"])

    d = ImageDraw.Draw(base)
    d.text((margin, h_img - 122), "Convierte al instante sin anuncios invasivos", font=load_font("semi", 28), fill=WHITE)
    d.text((margin, h_img - 86), "Gratis en Google Play  ·  Link en la bio", font=load_font("med", 25), fill=LAV)
    d.text((w_img - margin, h_img - 104), "@qambio.app", font=load_font("bold", 30), fill=WHITE, anchor="rm")
    d.text(
        (w_img / 2, h_img - 34),
        "Valores referenciales tomados de sus fuentes · Qambio no fija ni controla tasas.",
        font=load_font("reg", 21),
        fill=(186, 178, 224),
        anchor="mm",
    )

    path = OUT_DIR / "diario-feed.jpg"
    base.convert("RGB").save(path, format="JPEG", quality=95, optimize=True)
    return path


def render_story(data: dict, fecha_larga: str, hora_str: str) -> Path:
    w_img, h_img, margin = 1080, 1920, 76
    base = grad(w_img, h_img, PURPLE, DEEP)
    add_rings(base)
    d = ImageDraw.Draw(base)

    tw_brand = d.textlength("Qambio", font=load_font("bold", 42))
    bx0 = int((w_img - (64 + 18 + tw_brand)) / 2)
    base.alpha_composite(load_icon(64), (bx0, 225))
    d.text((bx0 + 82, 257), "Qambio", font=load_font("bold", 42), fill=WHITE, anchor="lm")

    f_date = load_font("semi", 28)
    date_txt = fecha_larga.upper()
    tw = d.textlength(date_txt, font=f_date)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    px0 = int((w_img - (tw + 52)) / 2)
    ImageDraw.Draw(ov).rounded_rectangle([px0, 326, px0 + tw + 52, 382], 28, fill=(255, 255, 255, 34))
    base.alpha_composite(ov)
    d = ImageDraw.Draw(base)
    d.text((w_img / 2, 354), date_txt, font=f_date, fill=WHITE, anchor="mm")

    d.text((w_img / 2, 460), "Tasas de hoy", font=load_font("xbold", 84), fill=WHITE, anchor="mm")
    d.text((w_img / 2, 536), f"BCV vigente · USDT P2P ({hora_str})", font=load_font("med", 30), fill=LAV, anchor="mm")

    cw, ch, y = w_img - 2 * margin, 204, 610
    draw_rate_card(base, margin, y, cw, ch, "Oficial BCV", "Dólar BCV", "Tasa oficial vigente", data["usd"], data["d_usd"], PURPLE)
    y += ch + 30
    draw_rate_card(base, margin, y, cw, ch, "Oficial BCV", "Euro BCV", "Tasa oficial vigente", data["eur"], data["d_eur"], (0x5B, 0x45, 0xC6))
    y += ch + 30
    draw_rate_card(base, margin, y, cw, ch, "Binance P2P", "USDT", "Referencia del mercado", data["usdt"], data["d_usdt"], (0x0F, 0x76, 0x6E))

    y += ch + 36
    draw_brecha_bar(base, margin, y, cw, 98, data["brecha_pct"], data["brecha_bs"])

    d = ImageDraw.Draw(base)
    d.text((w_img / 2, 1510), "Calcula y convierte en segundos", font=load_font("bold", 34), fill=WHITE, anchor="mm")
    d.text((w_img / 2, 1562), "Descarga Qambio gratis en Google Play · @qambio.app", font=load_font("med", 28), fill=LAV, anchor="mm")
    d.text(
        (w_img / 2, 1624),
        "Valores referenciales tomados de sus fuentes · Qambio no fija ni controla tasas.",
        font=load_font("reg", 22),
        fill=(186, 178, 224),
        anchor="mm",
    )

    path = OUT_DIR / "diario-historia.jpg"
    base.convert("RGB").save(path, format="JPEG", quality=95, optimize=True)
    return path


def cmd_generate() -> None:
    if not API_BASE:
        sys.exit("Falta variable de entorno QAMBIO_API_BASE.")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rates = http_json(f"{API_BASE}/v1/rates")
    usd = rates["usd"]["v"]
    eur = rates["eur"]["v"]
    usdt = rates["usdt"]["v"]

    tz_ve = timezone(timedelta(hours=-4))
    now_ve = datetime.now(tz_ve)
    fecha_larga = f"{DIAS[now_ve.weekday()]} {now_ve.day} de {MESES[now_ve.month]}"
    hora_str = now_ve.strftime("%I:%M %p").lstrip("0").lower()

    data = {
        "date_ve": now_ve.strftime("%Y-%m-%d"),
        "bcv_date": rates["usd"].get("d"),
        "usd": usd,
        "eur": eur,
        "usdt": usdt,
        "d_usd": calc_delta("usd", usd, "7d"),
        "d_eur": calc_delta("eur", eur, "7d"),
        "d_usdt": calc_delta("usdt", usdt, "24h"),
        "brecha_pct": (usdt - usd) / usd * 100.0,
        "brecha_bs": usdt - usd,
    }

    feed_path = render_feed(data, fecha_larga, hora_str)
    story_path = render_story(data, fecha_larga, hora_str)

    def delta_suffix(val: float | None) -> str:
        return f" ({fmt_pct(val)})" if val is not None else ""

    brecha_pct_str = f"{data['brecha_pct']:.1f}".replace(".", ",")
    caption = (
        f"Tasas de hoy · {fecha_larga} ({hora_str})\n\n"
        f"• Dólar BCV: {fmt_bs(usd)} Bs{delta_suffix(data['d_usd'])}\n"
        f"• Euro BCV: {fmt_bs(eur)} Bs{delta_suffix(data['d_eur'])}\n"
        f"• USDT (P2P): {fmt_bs(usdt)} Bs{delta_suffix(data['d_usdt'])}\n"
        f"• Brecha: +{brecha_pct_str} % (+{fmt_bs(data['brecha_bs'])} Bs)\n\n"
        f"Convierte montos al instante y ve las tasas desde tu pantalla de inicio con Qambio. "
        f"Gratis en Google Play (link en la bio @qambio.app).\n\n"
        f"Valores referenciales tomados de sus fuentes (BCV y Binance P2P). "
        f"Qambio es una calculadora informativa: no fija ni controla tasas ni compra o vende divisas.\n\n"
        f"#DolarBCV #DolarHoy #TasaBCV #EuroBCV #USDT #Bolivares #Venezuela"
    )
    (OUT_DIR / "diario-caption.txt").write_text(caption + "\n", encoding="utf-8")
    (OUT_DIR / "meta.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Generado: {feed_path.name}, {story_path.name} ({fecha_larga} {hora_str})")


def wait_container(container_id: str, token: str) -> None:
    base = graph_base(token)
    for _ in range(15):
        st = http_json(f"{base}/{container_id}?fields=status_code&access_token={urllib.parse.quote(token)}")
        code = st.get("status_code")
        if code in ("FINISHED", "PUBLISHED", None):
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Contenedor {container_id} falló con estado {code}: {st}")
        time.sleep(2)


def publish_media(ig_user_id: str, token: str, payload: dict) -> str:
    base = graph_base(token)
    payload = {**payload, "access_token": token}
    created = http_json(f"{base}/{ig_user_id}/media", data=payload)
    cid = created["id"]
    wait_container(cid, token)
    published = http_json(
        f"{base}/{ig_user_id}/media_publish",
        data={"creation_id": cid, "access_token": token},
    )
    return published["id"]


def cmd_publish(base_url: str, skip_feed: bool, skip_story: bool) -> None:
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not token:
        sys.exit("Faltan variables de entorno IG_USER_ID o IG_ACCESS_TOKEN.")

    base_url = base_url.rstrip("/")
    caption = (OUT_DIR / "diario-caption.txt").read_text(encoding="utf-8").strip()

    if not skip_feed:
        feed_id = publish_media(
            ig_user_id,
            token,
            {"image_url": f"{base_url}/diario-feed.jpg", "caption": caption},
        )
        print(f"Feed publicado: {feed_id}")

    if not skip_story:
        story_id = publish_media(
            ig_user_id,
            token,
            {"image_url": f"{base_url}/diario-historia.jpg", "media_type": "STORIES"},
        )
        print(f"Historia publicada: {story_id}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true", help="Genera imágenes y caption en out/")
    parser.add_argument("--publish", action="store_true", help="Publica en Instagram vía Graph API")
    parser.add_argument("--base-url", default="", help="URL pública HTTPS base donde viven los JPG")
    parser.add_argument("--skip-feed", action="store_true")
    parser.add_argument("--skip-story", action="store_true")
    args = parser.parse_args()

    if not args.generate and not args.publish:
        parser.error("Usa --generate, --publish o ambos.")
    if args.generate:
        cmd_generate()
    if args.publish:
        if not args.base_url:
            parser.error("--publish requiere --base-url.")
        cmd_publish(args.base_url, args.skip_feed, args.skip_story)


if __name__ == "__main__":
    main()
