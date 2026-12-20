"""Build the Team 12 presentation (presentation.pptx) from the saved figures.

    python presentation/build_presentation.py            # writes presentation/presentation.pptx
    python presentation/build_presentation.py --preview  # also renders PNG previews + fit check

Only python-pptx, matplotlib and Pillow are needed. Every shape is placed through the
small ``Deck`` helper, which also records it so that a preview can be rendered with the
real Calibri/Cambria metrics. The same metrics are used to check that no text
overflows its box.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu, Inches, Pt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIGS = ROOT / "results" / "figures"
OUT_DIR = ROOT / "presentation"
ASSETS = OUT_DIR / "figures"

# ---- theme ----------------------------------------------------------------
INK = "12323B"        # dominant deep teal (title / conclusion backgrounds)
TEXT = "12323B"
MUTED = "5E7077"
CREAM = "F8F4EC"     # slide background
WHITE = "FFFFFF"
BLUE = "257DE0"       # Level 1 / S
ORANGE = "F47230"     # Level 2 / E
TEAL = "00B894"       # I
YELLOW = "F2A600"     # R
GREY = "4D4D4D"       # SD model / V
TINT_BLUE, TINT_ORANGE, TINT_TEAL, TINT_GREY = "E3EEF4", "F7E7DC", "E1F0EA", "F0EADB"
HEAD_FONT, BODY_FONT = "Arial", "Arial"
W, H = 13.333, 7.5

FONT_FILES = {
    ("Arial", False): "C:/Windows/Fonts/arial.ttf",
    ("Arial", True): "C:/Windows/Fonts/arialbd.ttf",
    ("Calibri", False): "C:/Windows/Fonts/calibri.ttf",
    ("Calibri", True): "C:/Windows/Fonts/calibrib.ttf",
    ("Cambria", False): "C:/Windows/Fonts/cambria.ttc",
    ("Cambria", True): "C:/Windows/Fonts/cambriab.ttf",
    ("Consolas", False): "C:/Windows/Fonts/consola.ttf",
    ("Consolas", True): "C:/Windows/Fonts/consolab.ttf",
}
PX = 110  # preview pixels per inch


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


def _font(face: str, bold: bool, size_pt: float):
    path = FONT_FILES.get((face, bold)) or FONT_FILES[("Calibri", bold)]
    return ImageFont.truetype(path, max(1, int(round(size_pt / 72 * PX))))


def _wrap(text: str, font, width_px: float) -> list[str]:
    lines = []
    for raw in text.split("\n"):
        words, cur = raw.split(" "), ""
        for w in words:
            trial = w if not cur else cur + " " + w
            if font.getlength(trial) <= width_px or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


# ---------------------------------------------------------------------------
class Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(W), Inches(H)
        self.blank = self.prs.slide_layouts[6]
        self.slides: list[dict] = []          # preview records
        self.warnings: list[str] = []

    # -- slide ---------------------------------------------------------------
    def new_slide(self, bg: str = WHITE):
        if bg == WHITE:
            bg = CREAM
        slide = self.prs.slides.add_slide(self.blank)
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = rgb(bg)
        self.cur = slide
        self.rec = {"bg": bg, "ops": [], "n": len(self.slides) + 1}
        self.slides.append(self.rec)
        return slide

    # -- primitives ------------------------------------------------------------
    def rect(self, x, y, w, h, fill, line=None, rounded=False, name=None):
        shp = self.cur.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else
                                        MSO_SHAPE.RECTANGLE, Inches(x), Inches(y),
                                        Inches(w), Inches(h))
        if rounded:
            shp.adjustments[0] = min(0.5, 0.12 / min(w, h))
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
        if line:
            shp.line.color.rgb = rgb(line)
            shp.line.width = Pt(1.25)
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        if name:
            shp.name = name
        self.rec["ops"].append(("rect", x, y, w, h, fill, line, rounded))
        return shp

    def circle(self, x, y, d, fill, label="", size=16, color=WHITE):
        shp = self.cur.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d),
                                        Inches(d))
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
        shp.line.fill.background()
        shp.shadow.inherit = False
        tf = shp.text_frame
        for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, m, 0)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = label
        r.font.size, r.font.bold, r.font.name = Pt(size), True, BODY_FONT
        r.font.color.rgb = rgb(color)
        self.rec["ops"].append(("circle", x, y, d, fill, label, size, color))

    def arrow(self, x1, y1, x2, y2, color=MUTED, width=2.0):
        c = self.cur.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1),
                                          Inches(x2), Inches(y2))
        c.line.color.rgb = rgb(color)
        c.line.width = Pt(width)
        ln = c.line._get_or_add_ln()
        tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
        ln.append(tail)
        self.rec["ops"].append(("arrow", x1, y1, x2, y2, color, width))

    def text(self, x, y, w, h, paras, anchor="top", margin=0.08, name=None):
        """``paras``: list of dicts with keys text, size, bold, color, font, align,
        bullet, space_after, italic. A plain string is one paragraph."""
        if isinstance(paras, (str, dict)):
            paras = [paras]
        paras = [{"text": p} if isinstance(p, str) else p for p in paras]
        tb = self.cur.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if name:
            tb.name = name
        tf = tb.text_frame
        tf.word_wrap = True
        tf.auto_size = None
        for m in ("margin_left", "margin_right"):
            setattr(tf, m, Inches(margin))
        tf.margin_top = tf.margin_bottom = Inches(0.04)
        tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE,
                              "bottom": MSO_ANCHOR.BOTTOM}[anchor]
        rec_paras = []
        for i, pd in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            size = pd.get("size", 16)
            p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
                           "right": PP_ALIGN.RIGHT}[pd.get("align", "left")]
            p.space_after = Pt(pd.get("space_after", 4))
            font = pd.get("font", BODY_FONT)
            runs = pd.get("runs") or [(pd["text"], {})]
            for txt, ro in runs:
                r = p.add_run()
                r.text = txt
                r.font.size = Pt(ro.get("size", size))
                r.font.bold = ro.get("bold", pd.get("bold", False))
                r.font.italic = ro.get("italic", pd.get("italic", False))
                r.font.name = ro.get("font", font)
                r.font.color.rgb = rgb(ro.get("color", pd.get("color", TEXT)))
                if pd.get("spacing"):
                    r._r.get_or_add_rPr().set("spc", str(pd["spacing"]))
            if pd.get("bullet"):
                pPr = p._p.get_or_add_pPr()
                indent = Emu(Inches(0.22))
                pPr.set("marL", str(indent))
                pPr.set("indent", str(-indent))
                bu = pPr.makeelement(qn("a:buChar"), {"char": "\u2022"})
                pPr.append(bu)
            rec_paras.append({**pd, "runs": runs, "font": font, "size": size})
        self.rec["ops"].append(("text", x, y, w, h, rec_paras, anchor, margin))
        self._check_fit(x, y, w, h, rec_paras, margin)
        return tb

    def image(self, path, x, y, w=None, h=None):
        im = Image.open(path)
        ar = im.size[0] / im.size[1]
        if w is not None and h is not None:       # fit inside the box, keep aspect
            if w / h > ar:
                w2, h2 = h * ar, h
            else:
                w2, h2 = w, w / ar
            x, y, w, h = x + (w - w2) / 2, y + (h - h2) / 2, w2, h2
        elif w is not None:
            h = w / ar
        else:
            w = h * ar
        self.cur.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
        self.rec["ops"].append(("image", str(path), x, y, w, h))
        return x, y, w, h

    def table(self, x, y, w, col_w, rows, header_fill=INK, size=13, row_h=0.36,
              fills=None):
        """``rows``: list of lists of strings; first row is the header."""
        nr, nc = len(rows), len(rows[0])
        gt = self.cur.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w),
                                       Inches(row_h * nr)).table
        for j, cw in enumerate(col_w):
            gt.columns[j].width = Inches(cw)
        heights = []
        for i, row in enumerate(rows):
            hmax = row_h
            for j, val in enumerate(row):
                cell = gt.cell(i, j)
                cell.margin_left = cell.margin_right = Inches(0.07)
                cell.margin_top = cell.margin_bottom = Inches(0.03)
                cell.fill.solid()
                if i == 0:
                    fill = header_fill if not isinstance(header_fill, list) else header_fill[j]
                else:
                    fill = (fills[i][j] if fills and fills[i] and fills[i][j]
                            else (WHITE if i % 2 else TINT_GREY))
                cell.fill.fore_color.rgb = rgb(fill)
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                r = p.add_run()
                r.text = val
                r.font.size = Pt(size)
                r.font.bold = i == 0 or j == 0
                r.font.name = BODY_FONT
                r.font.color.rgb = rgb(WHITE if i == 0 else TEXT)
                f = _font(BODY_FONT, i == 0 or j == 0, size)
                lines = _wrap(val, f, (col_w[j] - 0.14) * PX)
                hmax = max(hmax, len(lines) * size * 1.2 / 72 + 0.08)
            gt.rows[i].height = Inches(hmax)
            heights.append(hmax)
        self.rec["ops"].append(("table", x, y, col_w, rows, heights, header_fill, size, fills))
        if y + sum(heights) > H - 0.25:
            self.warnings.append(f"slide {self.rec['n']}: table bottom at {y + sum(heights):.2f} in")
        return sum(heights)

    # -- composite helpers ------------------------------------------------------
    SECTIONS = {2: ("PROBLEM", "WHY THIS PROJECT"), 3: ("BACKGROUND", "LITERATURE REVIEW"),
                4: ("MODELS", "HIERARCHY"), 5: ("MODELS", "SYSTEM DYNAMICS"),
                6: ("MODELS", "AGENT-BASED"), 7: ("MODELS", "ASSUMPTIONS"),
                8: ("RESULTS", "VERIFICATION"), 9: ("RESULTS", "VACCINATION SCENARIOS"),
                10: ("RESULTS", "COVERAGE THRESHOLD"), 11: ("RESULTS", "TRANSMISSION"),
                12: ("RESULTS", "SENSITIVITY"), 13: ("RESULTS", "INTERVENTIONS"),
                14: ("WRAP-UP", "DISCUSSION"), 15: ("WRAP-UP", "CONCLUSIONS"),
                16: ("WRAP-UP", "REFERENCES")}

    def title(self, text, color=TEXT, y=0.64, size=28):
        dark = color == WHITE
        tag, eyebrow = self.SECTIONS.get(len(self.slides), ("", ""))
        if tag:
            pw = 0.2 + 0.105 * len(tag)
            self.rect(0.6, 0.27, pw, 0.32, "FFFFFF" if dark else INK, rounded=True)
            self.text(0.6, 0.27, pw, 0.32, {"text": tag, "size": 10, "bold": True,
                                           "color": INK if dark else WHITE, "align": "center",
                                           "spacing": 150}, anchor="middle", margin=0)
            self.text(0.6 + pw + 0.15, 0.27, 6, 0.32, {"text": eyebrow, "size": 10,
                      "bold": True, "color": "9CC3CC" if dark else MUTED, "spacing": 200},
                      anchor="middle", margin=0)
        self.text(0.6, y, W - 1.2, 0.62, {"text": text, "size": size, "bold": True,
                                          "font": HEAD_FONT, "color": color}, anchor="middle",
                  margin=0, name="Title")

    def card(self, x, y, w, h, heading, body, accent=BLUE, tint=TINT_BLUE, size=15,
             badge=None, head_size=18):
        self.rect(x, y, w, h, tint, rounded=True)
        tx = x + 0.25
        if badge is not None:
            self.circle(x + 0.22, y + 0.22, 0.5, accent, badge, size=16)
            tx = x + 0.88
        self.text(tx, y + 0.18, x + w - tx - 0.15, 0.6,
                  {"text": heading, "size": head_size, "bold": True, "color": TEXT},
                  anchor="middle", margin=0)
        body_paras = [{"text": b, "size": size, "bullet": True, "space_after": 9}
                      if isinstance(b, str) else b for b in body]
        self.text(x + 0.22, y + 0.88, w - 0.4, h - 1.0, body_paras, margin=0.02)

    def stat(self, x, y, w, value, label, color=ORANGE, value_size=40, label_size=14,
             label_color=TEXT):
        self.text(x, y, w, 0.8, {"text": value, "size": value_size, "bold": True,
                                 "color": color, "font": HEAD_FONT}, margin=0)
        self.text(x, y + 0.8, w, 0.9, {"text": label, "size": label_size,
                                       "color": label_color}, margin=0)

    def seir_motif(self, x, y, d=0.42, gap=0.16):
        for k, (lab, col) in enumerate((("S", BLUE), ("E", ORANGE), ("I", TEAL),
                                        ("R", YELLOW))):
            self.circle(x + k * (d + gap), y, d, col, lab, size=14)

    def footer(self, n=None, dark=False):
        col = "9CC3CC" if dark else MUTED
        self.text(0.6, H - 0.45, 9, 0.3, {"text": "TEAM 12  \u00b7  INFECTIOUS DISEASE OUTBREAK "
                                                  "SIMULATION", "size": 9, "bold": True,
                                          "color": col, "spacing": 150}, margin=0)
        self.text(W - 1.6, H - 0.45, 1.0, 0.3, {"text": str(len(self.slides)), "size": 10,
                                                "bold": True, "color": col, "align": "right"},
                  margin=0)

    # -- QA ----------------------------------------------------------------------
    def _check_fit(self, x, y, w, h, paras, margin):
        need = 0.08
        for pd in paras:
            for txt, ro in pd["runs"][:1]:
                size = ro.get("size", pd["size"])
                f = _font(ro.get("font", pd["font"]), ro.get("bold", pd.get("bold", False)), size)
                full = "".join(t for t, _ in pd["runs"])
                indent = 0.22 if pd.get("bullet") else 0
                lines = _wrap(full, f, (w - 2 * margin - indent) * PX)
                need += len(lines) * size * 1.2 / 72 + pd.get("space_after", 4) / 72
        if need > h + 0.02:
            first = paras[0]["runs"][0][0][:40]
            self.warnings.append(f"slide {self.rec['n']}: text '{first}' needs {need:.2f} in, "
                                 f"box {h:.2f} in")
        if x < 0 or y < 0 or x + w > W + 0.01 or y + h > H + 0.01:
            self.warnings.append(f"slide {self.rec['n']}: box outside slide at ({x},{y})")

    def render_previews(self, out_dir: Path) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for rec in self.slides:
            img = Image.new("RGB", (int(W * PX), int(H * PX)), "#" + rec["bg"])
            d = ImageDraw.Draw(img)
            for op in rec["ops"]:
                kind = op[0]
                if kind == "rect":
                    _, x, y, w, h, fill, line, rounded = op
                    box = [x * PX, y * PX, (x + w) * PX, (y + h) * PX]
                    if rounded:
                        d.rounded_rectangle(box, radius=0.12 * PX, fill="#" + fill,
                                            outline="#" + line if line else None, width=2)
                    else:
                        d.rectangle(box, fill="#" + fill,
                                    outline="#" + line if line else None, width=2)
                elif kind == "circle":
                    _, x, y, dd, fill, label, size, color = op
                    d.ellipse([x * PX, y * PX, (x + dd) * PX, (y + dd) * PX], fill="#" + fill)
                    f = _font(BODY_FONT, True, size)
                    d.text(((x + dd / 2) * PX, (y + dd / 2) * PX), label, font=f,
                           fill="#" + color, anchor="mm")
                elif kind == "arrow":
                    _, x1, y1, x2, y2, color, width = op
                    d.line([x1 * PX, y1 * PX, x2 * PX, y2 * PX], fill="#" + color, width=3)
                    d.ellipse([x2 * PX - 5, y2 * PX - 5, x2 * PX + 5, y2 * PX + 5],
                              fill="#" + color)
                elif kind == "image":
                    _, path, x, y, w, h = op
                    im = Image.open(path).convert("RGB").resize((int(w * PX), int(h * PX)))
                    img.paste(im, (int(x * PX), int(y * PX)))
                elif kind == "text":
                    _, x, y, w, h, paras, anchor, margin = op
                    blocks, total = [], 0.0
                    for pd in paras:
                        size = pd["size"]
                        bold = pd["runs"][0][1].get("bold", pd.get("bold", False))
                        f = _font(pd["font"], bold, size)
                        indent = 0.22 if pd.get("bullet") else 0
                        full = "".join(t for t, _ in pd["runs"])
                        lines = _wrap(full, f, (w - 2 * margin - indent) * PX)
                        color = pd["runs"][0][1].get("color", pd.get("color", TEXT))
                        lh = size * 1.2 / 72
                        blocks.append((lines, f, lh, indent, pd, color))
                        total += len(lines) * lh + pd.get("space_after", 4) / 72
                    cy = y + 0.04
                    if anchor == "middle":
                        cy = y + (h - total) / 2
                    elif anchor == "bottom":
                        cy = y + h - total
                    for lines, f, lh, indent, pd, color in blocks:
                        for k, line in enumerate(lines):
                            tx = x + margin + indent
                            if pd.get("align") == "center":
                                tx = x + w / 2 - f.getlength(line) / PX / 2
                            elif pd.get("align") == "right":
                                tx = x + w - margin - f.getlength(line) / PX
                            if pd.get("bullet") and k == 0:
                                d.text(((x + margin) * PX, cy * PX), "\u2022", font=f,
                                       fill="#" + color)
                            d.text((tx * PX, cy * PX), line, font=f, fill="#" + color)
                            cy += lh
                        cy += pd.get("space_after", 4) / 72
                elif kind == "table":
                    _, x, y, col_w, rows, heights, header_fill, size, fills = op
                    cy = y
                    for i, row in enumerate(rows):
                        cx = x
                        for j, val in enumerate(row):
                            if i == 0:
                                fill = header_fill if not isinstance(header_fill, list) \
                                    else header_fill[j]
                            else:
                                fill = (fills[i][j] if fills and fills[i] and fills[i][j]
                                        else (WHITE if i % 2 else TINT_GREY))
                            d.rectangle([cx * PX, cy * PX, (cx + col_w[j]) * PX,
                                         (cy + heights[i]) * PX], fill="#" + fill,
                                        outline="#FFFFFF")
                            f = _font(BODY_FONT, i == 0 or j == 0, size)
                            ty = cy + 0.03
                            for line in _wrap(val, f, (col_w[j] - 0.14) * PX):
                                d.text(((cx + 0.07) * PX, ty * PX), line, font=f,
                                       fill="#" + (WHITE if i == 0 else TEXT))
                                ty += size * 1.2 / 72
                            cx += col_w[j]
                        cy += heights[i]
            path = out_dir / f"slide_{rec['n']:02d}.png"
            img.save(path)
            paths.append(path)
        return paths


# ---------------------------------------------------------------------------
def render_equations() -> dict[str, Path]:
    """Equations rendered with matplotlib mathtext (no LaTeX needed)."""
    ASSETS.mkdir(parents=True, exist_ok=True)
    eqs = {
        "eq_ode": [r"$\dfrac{dS}{dt}=-\beta\,\dfrac{S\,I}{N}$",
                   r"$\dfrac{dE}{dt}=\beta\,\dfrac{S\,I}{N}-\sigma E$",
                   r"$\dfrac{dI}{dt}=\sigma E-\gamma I$",
                   r"$\dfrac{dR}{dt}=\gamma I$"],
        "eq_methods": [r"Euler:   $y_{n+1}=y_n+h\,f(t_n,y_n)$",
                       r"RK2 (Heun):   $k_1=f(t_n,y_n),\;\; k_2=f(t_n+h,\,y_n+h k_1)$",
                       r"$y_{n+1}=y_n+\frac{h}{2}\,(k_1+k_2)$"],
        "eq_pinf": [r"$P_i(t)=1-\exp\left(-p\sum_k \dfrac{\min(c_k,\,n_g-1)}{n_g-1}\,"
                    r"I_{k,g(i)}(t)\right)$"],
        "eq_threshold": [r"$R_0=\beta/\gamma,\qquad R_v=R_0(1-v\,\varepsilon),\qquad "
                         r"v_c=\dfrac{1-1/R_0}{\varepsilon}=0.945$"],
    }
    out = {}
    for name, lines in eqs.items():
        n = len(lines)
        fig = plt.figure(figsize=(7, 0.62 * n + 0.1))
        for k, line in enumerate(lines):
            fig.text(0.0, 1 - (k + 0.5) / n, line, fontsize=19, va="center", ha="left",
                     color="#" + TEXT)
        path = ASSETS / f"{name}.png"
        fig.savefig(path, dpi=250, bbox_inches="tight", pad_inches=0.05, transparent=True)
        plt.close(fig)
        out[name] = path
    return out


def fig(name: str) -> Path:
    return FIGS / f"{name}.png"


# ---------------------------------------------------------------------------
def build(preview: bool = False) -> Path:
    eq = render_equations()
    D = Deck()

    # 1 ── Title ----------------------------------------------------------------
    D.new_slide(INK)
    D.text(0.8, 0.8, 11, 0.4, {"text": "SBE4140 Biomedical Modeling and Simulation | Course "
                                       "Project 3", "size": 16, "color": "8FD6C4"}, margin=0)
    D.text(0.8, 1.3, 11.6, 2.1, {"text": "Agent-Based Modeling and Simulation of Infectious "
                                          "Disease Spread Using the SEIR Framework",
                                  "size": 38, "bold": True, "font": HEAD_FONT, "color": WHITE},
           margin=0)
    D.text(0.8, 3.45, 11, 0.5, {"text": "Model to Simulate Infectious Disease Outbreaks",
                               "size": 22, "italic": True, "color": "F9A77C"}, margin=0)
    D.text(0.8, 4.2, 7.4, 2.3, [
        {"text": "Team 12", "size": 18, "bold": True, "color": WHITE, "space_after": 6},
        *[{"text": n, "size": 15, "color": "D5DBE5", "space_after": 2} for n in (
            "Ahmed Salah Geoushy El-Shennawy", "Ahmed Wael Sheneif Mahmoud",
            "Ahmed Hashem Ahmed Saleh", "Mohamed El-Sayed Abdelaziz",
            "Mostafa Ayman Mohamed El-Sayed")]], margin=0)
    D.seir_motif(8.95, 5.0, d=0.62, gap=0.22)
    D.text(8.9, 5.8, 3.8, 0.4, {"text": "Cairo University | December 2026", "size": 13,
                                "color": "9AA5B8"}, margin=0)

    # 2 ── Problem and objectives -------------------------------------------------
    D.new_slide(WHITE)
    D.title("Why simulate measles outbreaks?")
    D.stat(0.6, 1.55, 3.6, "12-18", "commonly quoted basic reproduction number R0 of measles")
    D.stat(0.6, 3.25, 3.6, "94.5%", "coverage needed for herd immunity (R0 = 12, vaccine 97% "
                                    "effective)", color=BLUE)
    D.stat(0.6, 4.95, 3.6, "1 case", "is enough to start an outbreak, so chance matters",
           color=TEAL)
    D.card(4.6, 1.55, 8.15, 2.05, "Problem statement", [
        "Predict the probability, size, peak and timing of an outbreak in a town started by "
        "one infectious person, and how they depend on transmission probability p, "
        "coverage v, progression rate \u03c3 and recovery rate \u03b3"],
        accent=ORANGE, tint=TINT_ORANGE, size=16)
    D.card(4.6, 3.8, 8.15, 3.05, "Objectives", [
        "Formulate SEIR in system-dynamics and agent-based frameworks",
        "Build two explicit levels of ABM refinement and verify the simpler one",
        "Solve with Euler / RK2 and Monte Carlo simulation",
        "Run vaccination, transmission and sensitivity experiments",
        "Identify which assumptions change the policy conclusions"],
        accent=BLUE, tint=TINT_BLUE, size=16)
    D.footer(2)

    # 3 ── Literature review ----------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Literature review: from compartments to agents")
    cw = 3.95
    D.card(0.6, 1.45, cw, 4.25, "Compartmental models", [
        "Kermack & McKendrick 1927: threshold and final size",
        "Hethcote 2000: SEIR, vaccination thresholds",
        "Lin et al. 2020: causal loops become SD stocks and flows",
        "Wearing 2005, Lloyd 2001: exponential durations distort timing"],
        accent=GREY, tint=TINT_GREY, badge="1", size=15, head_size=16)
    D.card(0.6 + cw + 0.25, 1.45, cw, 4.25, "Agent-based models", [
        "EpiSims (Eubank 2004); influenza (Ferguson, Longini 2005; Germann 2006)",
        "Covasim (Kerr 2021); POLYMOD contacts (Mossong 2008)",
        "ABM vs ODE (Rahmandad & Sterman 2008)",
        "Clustered refusal (Salath\u00e9 & Bonhoeffer 2008)"],
        accent=BLUE, tint=TINT_BLUE, badge="2", size=15, head_size=16)
    D.card(0.6 + 2 * (cw + 0.25), 1.45, cw, 4.25, "Primary: Hunter et al. 2018", [
        "Measles, Schull 2012 outbreak + 32 Irish towns",
        "NetLogo; 2011 census agents; GIS; 2-hour steps",
        "SEIR: latent N(10, 0.5\u00b2) d, infectious N(8, 0.5\u00b2) d",
        "R0 = 12; vaccine immunity 97%"],
        accent=ORANGE, tint=TINT_ORANGE, badge="3", size=15, head_size=16)
    D.rect(0.6, 5.9, W - 1.2, 0.95, INK, rounded=True)
    D.text(0.85, 5.95, W - 1.7, 0.85, {"runs": [
        ("Our adaptation: ", {"bold": True, "color": "F9A77C"}),
        ("we keep their natural history, R0, vaccine effectiveness and household / school / "
         "work / community structure, and replace census + GIS with a synthetic town and "
         "daily contact layers in Python. We add SD and homogeneous levels to isolate each "
         "assumption.", {"color": WHITE})], "size": 14}, anchor="middle", margin=0)
    D.footer(3)

    # 4 ── Model hierarchy -----------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Model hierarchy: one SD model, two levels of refinement")
    bx = [(0.6, GREY, TINT_GREY, "SD reference model", "System dynamics", [
        "Aggregate SEIR ODEs", "Deterministic, homogeneous", "Euler / RK2 (RK4 check)"],
        "Tests: analytical baseline, final-size check"),
          (4.85, BLUE, TINT_BLUE, "Level 1 ABM", "Refinement 1: individuals + chance", [
              "5000 agents, daily steps", "Homogeneous random mixing",
              "Exponential stage durations", "Random vaccination"],
           "Tests: mean-field limit = SD (verification)"),
          (9.1, ORANGE, TINT_ORANGE, "Level 2 ABM", "Refinement 2: structure + heterogeneity", [
              "Households, classes, schools, work, community",
              "Weekday / weekend schedule",
              "Durations N(10, 0.5\u00b2), N(8, 0.5\u00b2) d",
              "Vaccination from age 1, maternal immunity",
              "Clustered refusal, case isolation"],
           "Tests: do structure and durations change conclusions?")]
    for x, col, tint, head, sub, items, tests in bx:
        D.rect(x, 1.5, 3.65, 4.3, tint, rounded=True)
        D.text(x + 0.2, 1.62, 3.3, 0.5, {"text": head, "size": 20, "bold": True,
                                         "color": col, "font": HEAD_FONT}, margin=0)
        D.text(x + 0.2, 2.12, 3.3, 0.4, {"text": sub, "size": 13, "italic": True,
                                         "color": MUTED}, margin=0)
        D.text(x + 0.2, 2.6, 3.3, 3.1, [{"text": t, "size": 16, "bullet": True,
                                         "space_after": 6} for t in items], margin=0)
        D.rect(x, 5.95, 3.65, 0.8, col, rounded=True)
        D.text(x + 0.15, 5.95, 3.35, 0.8, {"text": tests, "size": 13, "bold": True,
                                           "color": WHITE}, anchor="middle", margin=0)
    D.arrow(4.3, 3.6, 4.8, 3.6)
    D.arrow(8.55, 3.6, 9.05, 3.6)
    D.footer(4)

    # 5 ── SD model & numerics --------------------------------------------------------
    D.new_slide(WHITE)
    D.title("System-dynamics SEIR model and its numerical solution")
    D.rect(0.6, 1.45, 5.75, 5.35, TINT_GREY, rounded=True)
    D.image(eq["eq_ode"], 0.85, 1.6, w=None, h=2.3)
    D.text(0.85, 4.0, 5.3, 0.9, [
        {"text": "\u03b2 = R0\u03b3 = 1.5 d\u207b\u00b9,  \u03c3 = 1/10 d\u207b\u00b9,  "
                 "\u03b3 = 1/8 d\u207b\u00b9,  N = 5000", "size": 14, "color": TEXT},
        {"text": "V = v\u03b5N persons immune at t = 0;  S+E+I+R+V = N", "size": 14,
         "color": MUTED}], margin=0)
    D.image(eq["eq_methods"], 0.85, 4.95, w=5.3)
    D.image(fig("fig02b_convergence_single"), 6.7, 1.45, w=6.0, h=4.05)
    D.stat(6.8, 5.55, 2.0, "1.00", "Euler order", color=BLUE, value_size=30, label_size=13)
    D.stat(8.85, 5.55, 2.0, "1.98", "RK2 order", color=ORANGE, value_size=30, label_size=13)
    D.stat(10.9, 5.55, 2.0, "3.99", "RK4 order", color=TEAL, value_size=30, label_size=13)
    D.footer(5)

    # 6 ── ABM formulation -------------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Agent-based formulation: rules to SEIR dynamics")
    D.image(fig("fig01_model_schematic"), 1.4, 1.3, w=W - 2.8)
    y0 = 1.3 + (W - 2.8) / 3.324 + 0.12
    hh = H - 0.55 - y0
    D.card(0.6, y0, 3.95, hh, "Agent attributes", [
        "State, stage timer, exposure and onset day",
        "Infection setting, vaccinated, age, household"], accent=GREY, tint=TINT_GREY,
        size=14, head_size=17)
    D.card(4.8, y0, 3.95, hh, "Daily update", [
        "Hazards from start-of-day states", "Draw infections, then E\u2192I, I\u2192R timers"],
        accent=BLUE, tint=TINT_BLUE, size=14, head_size=17)
    D.card(9.0, y0, 3.75, hh, "Link to the ODE", [
        "One layer: E[new] \u2248 pcSI/N", "\u03b2 = pc,  R0 = pcD_I"],
        accent=ORANGE, tint=TINT_ORANGE, size=14, head_size=17)

    # 7 ── Assumptions & parameters -----------------------------------------------------
    D.new_slide(WHITE)
    D.title("Simplifying assumptions and parameters")
    D.card(0.6, 1.45, 5.2, 5.4, "Assumptions", [
        "A1 Closed population, one season",
        "A2 Lifelong immunity after recovery",
        "A3 All cases equally infectious",
        "A4 Contacts re-drawn every day",
        "A5 All-or-nothing vaccine",
        "A6 Synthetic town (illustrative distributions)",
        "A7 One index case, random weekday"], accent=ORANGE, tint=TINT_ORANGE, size=19)
    D.table(6.1, 1.5, 6.65, [1.25, 2.6, 1.6, 1.2], [
        ["Symbol", "Meaning", "Value", "Source"],
        ["R0", "basic reproduction number", "12", "Hunter 2018"],
        ["D_E = 1/\u03c3", "latent period", "10 d (SD 0.5)", "Hunter 2018"],
        ["D_I = 1/\u03b3", "infectious period", "8 d (SD 0.5)", "Hunter 2018"],
        ["\u03b5", "vaccine effectiveness", "0.97", "Hunter 2018"],
        ["v", "vaccination coverage", "0-1 (base 0.85)", "scenario"],
        ["p", "transmission prob. / contact", "L1 0.130, L2 0.161", "calibrated"],
        ["c_k", "contacts/day: class, school, work, community", "10, 3, 6, 3 (6 wkend)",
         "assumed"],
        ["N", "agents in the town", "5000", "assumed"]], size=13)
    D.footer(7)

    # 10 ── Results: verification + dynamics --------------------------------------------
    D.new_slide(WHITE)
    D.title("Level 1 matches the SD model; Level 2 peaks later")
    D.image(fig("fig03_seir_dynamics"), 0.6, 1.35, w=W - 1.2)
    ys = 1.35 + (W - 1.2) / 3.411 + 0.25
    D.stat(0.7, ys, 3.9, "0.145 = 0.145", "Level-1 final size (major outbreaks) equals the "
                                          "SD final size at 85% coverage", color=BLUE,
           value_size=30)
    D.stat(4.9, ys, 3.9, "0.515 vs 0.525", "P(major) at 85%: Level 1 vs branching theory "
                                           "1 - 1/R_v", color=GREY, value_size=30)
    D.stat(9.1, ys, 3.7, "+58%", "higher and later Level-2 peak (2210 vs 1402 agents, day 56 "
                                 "vs 43)", color=ORANGE, value_size=30)
    D.footer(10)

    # 11 ── Results: vaccination scenarios -----------------------------------------------
    D.new_slide(WHITE)
    D.title("Vaccination scenarios: infection curves, peak and total")
    D.image(fig("fig04_vaccination_curves"), 0.5, 1.3, w=8.35)
    D.image(fig("fig05_peak_total_comparison"), 0.5, 1.3 + 8.35 / 3.297 + 0.1, w=8.35)
    D.card(9.1, 1.45, 3.65, 5.4, "Key numbers", [
        {"text": "0%: 99% infected (Level 2)", "size": 18, "bullet": True, "space_after": 8},
        {"text": "50%: about half infected", "size": 18, "bullet": True, "space_after": 8},
        {"text": "85%: mean attack 7.5% (L1) vs 11.5% (L2)", "size": 18, "bullet": True,
         "space_after": 8},
        {"text": "95%: below threshold, yet 8.5% of Level-2 runs reach \u2265 50 cases",
         "size": 18, "bullet": True}], accent=ORANGE, tint=TINT_ORANGE)

    # 12 ── Results: coverage sweep ------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Coverage threshold and probability of a major outbreak")
    D.image(fig("fig06_coverage_sweep"), 0.6, 1.4, w=W - 1.2)
    ys = 1.4 + (W - 1.2) / 3.798 + 0.3
    D.stat(0.7, ys, 3.9, "v_c = 0.945", "herd-immunity coverage for R0 = 12, \u03b5 = 0.97; "
                                        "attack rate is close to 0 beyond it", color=GREY,
           value_size=30)
    D.stat(4.9, ys, 3.9, "0.52 to 0.80", "P(major) at 85% coverage: Level 1 to Level 2",
           color=ORANGE, value_size=30)
    D.stat(9.1, ys, 3.7, "Theory fits", "geometric (L1) and Poisson (L2) branching "
                                        "predictions", color=BLUE, value_size=30)
    D.footer(12)

    # 13 ── Results: transmission probability ---------------------------------------------
    D.new_slide(WHITE)
    D.title("Transmission probability: R0(p) and the p x v plane")
    D.image(fig("fig07_transmission_probability"), 0.5, 1.45, w=8.4)
    D.image(fig("fig08_heatmap_p_coverage"), 9.05, 1.35, w=3.8)
    D.card(0.6, 4.25, 8.2, 2.6, "What it shows", [
        "Level 2: R0 grows sublinearly with p (3.5 to 16.7) because household contacts "
        "saturate",
        "Critical coverage rises from 0.74 (p = 0.04) to 0.97 (p = 0.24)"],
        accent=BLUE, tint=TINT_BLUE, size=18)
    D.text(9.05, 4.35, 3.8, 1.2, {"text": "Level 2 mean attack rate over p and v (40 runs per "
                                          "cell); curve: v_c = (1 - 1/R0(p))/\u03b5",
                                  "size": 12, "color": MUTED}, margin=0)
    D.footer(13)

    # 14 ── Results: sensitivity ----------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Sensitivity analysis (one-at-a-time, \u00b120%)")
    D.image(fig("fig09_sensitivity_tornado"), 0.5, 1.3, w=8.9)
    D.card(9.6, 1.45, 3.15, 5.4, "Findings", [
        {"text": "Coverage and vaccine effectiveness dominate", "size": 18, "bullet": True,
         "space_after": 8},
        {"text": "\u03b3 \u00d70.8: R0 rises, peak +67%", "size": 18, "bullet": True,
         "space_after": 8},
        {"text": "\u03c3: same final size; timing and peak shift", "size": 18,
         "bullet": True, "space_after": 8},
        {"text": "Community contacts matter more than class contacts", "size": 18,
         "bullet": True}], accent=TEAL, tint=TINT_TEAL)

    # 15 ── Results: interventions ---------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Interventions: clustered refusal and case isolation")
    D.image(fig("fig10_interventions"), 0.6, 1.35, w=W - 1.2)
    ys = 1.35 + (W - 1.2) / 3.514 + 0.25
    D.stat(0.7, ys, 3.9, "4.4% to 10.0%", "attack rate at 90% coverage: random vs "
                                          "household-clustered refusal", color=VIOLET_HEX,
           value_size=30)
    D.stat(4.9, ys, 3.9, "0.15 to 0.62", "P(major) at 95% coverage with clustered refusal",
           color=VIOLET_HEX, value_size=30)
    D.stat(9.1, ys, 3.7, "11.1% to 3.5%", "attack rate at 85% with 75% isolation compliance",
           color=BLUE, value_size=30)
    D.footer(15)

    # 16 ── Discussion, limitations, future work ---------------------------------------------
    D.new_slide(WHITE)
    D.title("Discussion, limitations and future work")
    D.card(0.6, 1.45, 3.95, 5.4, "What we learned", [
        "Chance (L1) changes risk, not the mean dynamics",
        "Durations and structure (L2) change curve shape and outbreak probability",
        "Clustered refusal keeps outbreaks going above v_c"],
        accent=BLUE, tint=TINT_BLUE, badge="1", size=18)
    D.card(4.8, 1.45, 3.95, 5.4, "Limitations", [
        "Synthetic town, illustrative contact numbers",
        "p calibrated to an assumed R0, not to data",
        "Daily re-drawn contacts; no waning or asymptomatic cases",
        "One-at-a-time sensitivity"], accent=ORANGE, tint=TINT_ORANGE, badge="2", size=18)
    D.card(9.0, 1.45, 3.75, 5.4, "Future work", [
        "Census-based towns (e.g. CAPMAS)",
        "Calibration to surveillance data (ABC)",
        "Global (Sobol) sensitivity",
        "Networks, commuting, two-dose vaccine"], accent=TEAL, tint=TINT_TEAL, badge="3",
        size=18)
    D.footer(16)

    # 17 ── Conclusions (dark) -------------------------------------------------------------
    D.new_slide(INK)
    D.title("Conclusions", color=WHITE)
    items = [
        ("1", BLUE, "Three SEIR models were formulated and solved: an SD model with Euler / "
                    "RK2 (orders 1 and 2 confirmed) and two ABM levels with Monte Carlo"),
        ("2", TEAL, "Level 1 matches the SD model and branching theory, which verifies the "
                    "ABM engine"),
        ("3", ORANGE, "At equal R0, Level-2 structure raises the major-outbreak probability "
                      "at 85% coverage from 0.52 to 0.80"),
        ("4", YELLOW, "Coverage near v_c = 94.5% is the dominant lever; local clustering of "
                      "refusal can undo it")]
    for k, (n, col, txt) in enumerate(items):
        y = 1.55 + k * 1.3
        D.circle(0.8, y + 0.1, 0.7, col, n, size=22, color=INK if col == YELLOW else WHITE)
        D.text(1.75, y, 10.8, 1.0, {"text": txt, "size": 19, "color": WHITE},
               anchor="middle", margin=0)
    D.footer(17, dark=True)

    # 18 ── References & questions -----------------------------------------------------------
    D.new_slide(WHITE)
    D.title("Key references")
    refs = [
        "E. Hunter, B. Mac Namee, J. Kelleher, An open-data-driven agent-based model to "
        "simulate infectious disease outbreaks, PLOS ONE 13(12):e0208775, 2018.",
        "W. O. Kermack, A. G. McKendrick, Proc. R. Soc. Lond. A 115:700-721, 1927.",
        "H. W. Hethcote, The mathematics of infectious diseases, SIAM Review 42(4), 2000.",
        "G. Lin et al., From causal loop diagrams to system dynamics models, Springer, 2020.",
        "H. J. Wearing et al., Appropriate models for the management of infectious "
        "diseases, PLoS Med 2(7):e174, 2005.",
        "H. Rahmandad, J. Sterman, Heterogeneity and network structure..., Manag. Sci. "
        "54(5), 2008.",
        "M. Salath\u00e9, S. Bonhoeffer, The effect of opinion clustering on disease "
        "outbreaks, J. R. Soc. Interface 5(29), 2008.",
        "F. M. Guerra et al., The basic reproduction number of measles, Lancet Infect. Dis. "
        "17(12), 2017.",
        "J. C. Butcher, Numerical Methods for Ordinary Differential Equations, Wiley, 2016."]
    D.text(0.6, 1.4, 8.4, 5.5, [{"text": r, "size": 14, "bullet": True, "space_after": 6,
                                 "color": TEXT} for r in refs], margin=0)
    D.rect(9.4, 1.45, 3.35, 5.4, INK, rounded=True)
    D.text(9.6, 2.3, 2.95, 1.0, {"text": "Questions?", "size": 34, "bold": True,
                                 "font": HEAD_FONT, "color": WHITE, "align": "center"},
           margin=0)
    D.seir_motif(9.85, 3.7, d=0.5, gap=0.16)
    D.text(9.6, 4.6, 2.95, 1.6, {"text": "Full reference list in the IEEE report "
                                         "(25 sources, DOIs verified)", "size": 13,
                                 "color": "D5DBE5", "align": "center"}, margin=0)
    D.footer(18)

    out = OUT_DIR / "presentation.pptx"
    D.prs.save(out)
    print(f"wrote {out} ({len(D.slides)} slides)")
    for w in D.warnings:
        print("[fit]", w)
    if preview:
        prev = OUT_DIR / "preview"
        for p in D.render_previews(prev):
            print("[preview]", p)
    return out


VIOLET_HEX = "6A4CE2"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    sys.exit(0 if build(ap.parse_args().preview) else 1)
