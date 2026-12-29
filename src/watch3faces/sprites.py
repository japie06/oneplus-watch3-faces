"""Draws letters and icons as grey pictures (brightness = how solid) with a browser.
A browser is used because it draws any font and any SVG the same way on every computer."""
import base64
import io
import re
from dataclasses import dataclass

from PIL import Image
from playwright.sync_api import Error, sync_playwright

PAGE = r"""
window.fontsReady = {};
window.addFont = async (name, data) => {
  const face = new FontFace(name, `url(data:font/ttf;base64,${data})`, {weight: '1 1000'});
  document.fonts.add(await face.load());
};
window.letters = ({font, weight, size, stretch, outline, cell, texts}) => {
  const css = `${weight} ${size}px ${font}`, probe = document.createElement('canvas').getContext('2d');
  probe.font = css;
  const line = outline ? outline.width / 2 : 0, m = texts.map(t => probe.measureText(t)), zero = probe.measureText('0');
  const up = Math.ceil(Math.max(zero.actualBoundingBoxAscent, ...m.map(x => x.actualBoundingBoxAscent)) + line) + 1;
  const down = Math.ceil(Math.max(0, ...m.map(x => x.actualBoundingBoxDescent)) + line) + 1;
  const left = Math.ceil(Math.max(0, ...m.map(x => x.actualBoundingBoxLeft * stretch - (cell ? (cell - x.width * stretch) / 2 : 0))) + line) + 1;
  return texts.map((text, i) => {
    const adv = m[i].width * stretch, start = cell ? (cell - adv) / 2 : 0, ox = left;
    const c = document.createElement('canvas');
    c.width = Math.ceil(ox + Math.max(cell || 0, start + adv, start + m[i].actualBoundingBoxRight * stretch) + line) + 2;
    c.height = up + down;
    const g = c.getContext('2d');
    g.fillStyle = '#000'; g.fillRect(0, 0, c.width, c.height);
    g.translate(ox + start, up); g.scale(stretch, 1); g.font = css; g.fillStyle = '#fff';
    if (outline) {
      g.lineJoin = 'round'; g.strokeStyle = '#fff'; g.lineWidth = outline.width; g.strokeText(text, 0, 0);
      const v = Math.round(outline.fill * 255); g.fillStyle = `rgb(${v},${v},${v})`;
    }
    g.fillText(text, 0, 0);
    return {png: c.toDataURL().split(',')[1], ox, adv: cell || adv, mid: up - zero.actualBoundingBoxAscent / 2};
  });
};
window.icon = async ({svg, size}) => {
  const img = new Image(); img.src = 'data:image/svg+xml;base64,' + svg; await img.decode();
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); g.fillStyle = '#000'; g.fillRect(0, 0, size, size); g.drawImage(img, 0, 0, size, size);
  return c.toDataURL().split(',')[1];
};
"""


@dataclass
class Sprite:
    image: Image.Image  # mode L
    ox: int             # from the picture's left edge to where the letter starts
    mid: float          # from the picture's top edge to the middle of the digits
    adv: float          # how far the next letter is


class Painter:
    """Use as: with Painter(design.fonts) as painter: ..."""

    def __init__(self, fonts):
        self.fonts = fonts
        self.cache = {}

    def __enter__(self):
        self.playwright = sync_playwright().start()
        self.browser = None
        for options in ({"channel": "chrome"}, {"channel": "msedge"}, {}):
            try:
                self.browser = self.playwright.chromium.launch(**options)
                break
            except Error:
                continue
        if not self.browser:
            self.playwright.stop()
            raise RuntimeError("No browser found. Install Chrome, or run: python -m playwright install chromium")
        self.page = self.browser.new_page()
        self.page.add_script_tag(content=PAGE)
        for n, font in enumerate(self.fonts.values()):
            font["css"] = f"face{n}"
            self.page.evaluate("([n, d]) => addFont(n, d)", [font["css"], base64.b64encode(font["file"].read_bytes()).decode()])
        return self

    def __exit__(self, *_):
        self.browser.close()
        self.playwright.stop()

    def letters(self, style, texts, cell=0):
        """Pictures for all texts, with the same height and baseline. style: font, size, stretch, outline."""
        key = (style["font"], style["size"], style["stretch"], str(style.get("outline")), cell, tuple(texts))
        if key not in self.cache:
            font = self.fonts[style["font"]]
            made = self.page.evaluate("a => letters(a)", {
                "font": font["css"], "weight": font["weight"], "size": style["size"], "stretch": style["stretch"],
                "outline": style.get("outline"), "cell": cell, "texts": list(texts)})
            self.cache[key] = {t: Sprite(decode(m["png"]), m["ox"], m["mid"], m["adv"]) for t, m in zip(texts, made)}
        return self.cache[key]

    def icon(self, file, size, outline=None):
        """One icon. Its empty left and right edges are cut off, so that spacing goes by what you see."""
        full = self.icon_box(file, size, outline)
        box = full.getbbox()
        if not box:
            raise RuntimeError(f"{file.name} is empty. Icons must be drawn in white.")
        image = full.crop((box[0], 0, box[2], full.height))
        return Sprite(image, 0, full.height / 2, image.width)

    def icon_box(self, file, size, outline=None):
        svg = file.read_text("utf8")
        if outline:
            # solid icons become a line drawing with a faint fill
            root = re.search(r"<svg[^>]*>", svg)[0]
            clean = re.sub(r'\s(stroke-width|fill-opacity|stroke)="[^"]*"', "", root)
            svg = svg.replace(root, clean[:-1] + f' stroke="#fff" stroke-width="{outline["width"]}" fill-opacity="{outline["fill"]}">', 1)
        key = (svg, size)
        if key not in self.cache:
            self.cache[key] = decode(self.page.evaluate("a => icon(a)", {"svg": base64.b64encode(svg.encode()).decode(), "size": round(size)}))
        return self.cache[key]


def decode(png):
    return Image.open(io.BytesIO(base64.b64decode(png))).convert("L")
