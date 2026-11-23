"""Generates assets/icon.png, icon.ico and icon.svg (run once; the results are committed)."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "assets"
S, K = 1024, 4                                  # final size, supersampling


def gradient(size, top=(124, 108, 240), bottom=(76, 56, 200)):
    g = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / (size - 1)
        g.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return g.resize((size, size))


def render() -> Image.Image:
    n = S * K
    bg = gradient(n).convert("RGBA")
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, n - 1, n - 1), radius=int(n * 0.225), fill=255)
    tile = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    tile.paste(bg, mask=mask)
    d = ImageDraw.Draw(tile)
    u = n / 100
    x0, y0, x1, y1 = 22 * u, 27 * u, 78 * u, 73 * u            # photo frame
    white = (255, 255, 255, 255)
    d.rounded_rectangle((x0, y0, x1, y1), radius=7 * u, outline=white, width=int(4.2 * u))
    d.ellipse((60 * u, 36 * u, 69 * u, 45 * u), fill=white)    # sun
    d.polygon([(30 * u, 66 * u), (43 * u, 48 * u), (52 * u, 59.5 * u), (58 * u, 53 * u), (70 * u, 66 * u)],
              fill=white)                                       # mountains
    return tile.resize((S, S), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    img = render()
    img.save(OUT / "icon.png")
    img.save(OUT / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    (OUT / "icon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7C6CF0"/>'
        '<stop offset="1" stop-color="#4C38C8"/></linearGradient></defs>'
        '<rect width="100" height="100" rx="22.5" fill="url(#g)"/>'
        '<rect x="24.1" y="29.1" width="51.8" height="41.8" rx="5" fill="none" stroke="#fff" stroke-width="4.2"/>'
        '<circle cx="64.5" cy="40.5" r="4.5" fill="#fff"/>'
        '<path d="M30 66 43 48l9 11.5 6-6.5L70 66z" fill="#fff"/></svg>', "utf-8")
    print("icons written to", OUT)
