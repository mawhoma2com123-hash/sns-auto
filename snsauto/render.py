"""카드뉴스 이미지 만들기 (Canva 없이 직접 그려요).

표지 1장 + 본문 N장 + 마지막 1장 → JPEG (인스타는 JPEG만 받아요).
색·폰트는 config.yaml 의 design 에서 바꿀 수 있어요.
**두 별표**로 감싼 글자는 포인트 색으로 칠해져요.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .common import ROOT, Slide

MARGIN = 96


class Painter:
    def __init__(self, cfg: dict):
        self.d = cfg["design"]
        self.acc = cfg["account"]
        self.W, self.H = self.d["size"]
        self._fonts: dict = {}

    def font(self, weight: str, size: int) -> ImageFont.FreeTypeFont:
        key = (weight, size)
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(str(ROOT / self.d["fonts"][weight]), size)
        return self._fonts[key]

    # ── 글자 줄바꿈 (한글은 띄어쓰기 기준, 너무 긴 단어는 글자 단위) ──
    @staticmethod
    def tokens(text: str) -> list[tuple[str, bool]]:
        out, emph = [], False
        for part in re.split(r"(\*\*)", text):
            if part == "**":
                emph = not emph
                continue
            for w in part.split(" "):
                if w:
                    out.append((w, emph))
        # "1." 같은 앞 번호는 자동으로 포인트 색
        if out and re.fullmatch(r"\d+[.)]", out[0][0]):
            out[0] = (out[0][0], True)
        return out

    def wrap(self, text: str, font, max_w: int) -> list[list[tuple[str, bool]]]:
        space = font.getlength(" ")
        lines, cur, cur_w = [], [], 0.0
        for word, emph in self.tokens(text):
            w = font.getlength(word)
            if w > max_w:  # 단어 하나가 너무 길면 글자 단위로 쪼개기
                for ch in word:
                    cw = font.getlength(ch)
                    if cur and cur_w + cw > max_w:
                        lines.append(cur); cur, cur_w = [], 0.0
                    if cur and cur[-1][1] == emph and not cur[-1][0].endswith(" "):
                        cur[-1] = (cur[-1][0] + ch, emph)
                    else:
                        cur.append((ch, emph))
                    cur_w += cw
                continue
            add = w + (space if cur else 0)
            if cur and cur_w + add > max_w:
                lines.append(cur); cur, cur_w = [], 0.0
                add = w
            cur.append((word, emph)); cur_w += add
        if cur:
            lines.append(cur)
        return lines

    def line_width(self, line, font) -> float:
        return sum(font.getlength(w) for w, _ in line) + font.getlength(" ") * (len(line) - 1)

    def draw_text(self, draw, text, font, x, y, max_w, color, emph_color,
                  line_h: float = 1.3, align: str = "left") -> int:
        """여러 줄 글자를 그리고, 다 그린 뒤의 y 좌표를 돌려줘요."""
        size = font.size
        for line in self.wrap(text, font, max_w):
            lx = x
            if align == "center":
                lx = x + (max_w - self.line_width(line, font)) / 2
            for i, (word, emph) in enumerate(line):
                if i:
                    lx += font.getlength(" ")
                draw.text((lx, y), word, font=font, fill=emph_color if emph else color)
                lx += font.getlength(word)
            y += int(size * line_h)
        return y

    def fit(self, text: str, weight: str, sizes: list[int], max_w: int, max_lines: int):
        for s in sizes:
            f = self.font(weight, s)
            if len(self.wrap(text, f, max_w)) <= max_lines:
                return f
        return self.font(weight, sizes[-1])

    def body_font(self, slide: Slide, w: int, y0: int, bullets: bool):
        """설명 글씨는 가능한 크게, 아래 점 표시(페이지 표시)에 닿지 않게."""
        limit = self.H - 170
        for s in (58, 54, 50, 46, 42, 38):
            f = self.font("regular", s)
            y = y0
            for line in slide.body:
                n = len(self.wrap(line, f, w - (40 if bullets else 0)))
                y += int(s * 1.45) * n + int(s * 0.55)
            if y <= limit:
                return f
        return self.font("regular", 38)

    def canvas(self, bg: str):
        img = Image.new("RGB", (self.W, self.H), bg)
        return img, ImageDraw.Draw(img)

    def dots(self, draw, idx: int, total: int, on: str, off: str):
        r, gap = 7, 26
        x0 = self.W / 2 - (total - 1) * gap / 2
        y = self.H - 92
        for i in range(total):
            cx = x0 + i * gap
            fill = on if i == idx else off
            draw.ellipse((cx - r, y - r, cx + r, y + r), fill=fill)

    # ── 장별 디자인 ──────────────────────────────
    def cover(self, title: str, total: int) -> Image.Image:
        d = self.d
        img, dr = self.canvas(d["cover_background"])
        w = self.W - MARGIN * 2
        dr.rectangle((MARGIN, 168, MARGIN + 56, 176), fill=d["accent"])
        dr.text((MARGIN, 196), self.acc["kicker"], font=self.font("bold", 38), fill=d["accent"])
        f = self.fit(title, "extrabold", [112, 104, 96, 88, 80, 72], w, 4)
        lines = len(self.wrap(title, f, w))
        y = int(self.H * 0.56 - lines * f.size * 1.22 / 2)
        self.draw_text(dr, title, f, MARGIN, y, w, d["cover_text"], d["accent"], line_h=1.22)
        small = self.font("medium", 30)
        dr.text((MARGIN, self.H - 132), self.acc["handle"], font=small, fill="#9A968F")
        hint = "옆으로 넘겨보세요  →"
        dr.text((self.W - MARGIN - small.getlength(hint), self.H - 132), hint, font=small, fill="#9A968F")
        return img

    def body(self, slide: Slide, idx: int, total: int, bullets: bool = False) -> Image.Image:
        d = self.d
        img, dr = self.canvas(d["background"])
        w = self.W - MARGIN * 2
        dr.text((MARGIN, 120), f"{idx + 1:02d}", font=self.font("extrabold", 44), fill=d["accent"])
        small = self.font("medium", 28)
        dr.text((self.W - MARGIN - small.getlength(self.acc["handle"]), 132), self.acc["handle"],
                font=small, fill=d["sub_text"])

        hf = self.fit(slide.headline, "bold", [100, 92, 84, 76, 68], w, 3)
        y = self.draw_text(dr, slide.headline, hf, MARGIN, 320, w, d["text"], d["accent"], line_h=1.25)
        y += 44
        dr.rectangle((MARGIN, y, MARGIN + 80, y + 10), fill=d["accent"])
        y += 84

        bf = self.body_font(slide, w, y, bullets)
        for line in slide.body:
            if bullets:
                cy = y + bf.size * 0.62
                dr.ellipse((MARGIN, cy - 9, MARGIN + 18, cy + 9), fill=d["accent"])
                y = self.draw_text(dr, line, bf, MARGIN + 40, y, w - 40, d["text"], d["accent"], 1.45)
            else:
                y = self.draw_text(dr, line, bf, MARGIN, y, w, d["sub_text"], d["accent"], 1.45)
            y += int(bf.size * 0.55)
        self.dots(dr, idx, total, d["accent"], "#D9D3C7")
        return img

    def last(self, cta: str, total: int) -> Image.Image:
        d = self.d
        img, dr = self.canvas(d["last_background"])
        w = self.W - MARGIN * 2
        f = self.fit(cta, "extrabold", [88, 80, 72, 64], w, 4)
        lines = len(self.wrap(cta, f, w))
        y = int(self.H * 0.42 - lines * f.size * 1.25 / 2)
        y = self.draw_text(dr, cta, f, MARGIN, y, w, d["last_text"], d["last_text"], 1.25, align="center")

        # 저장 · 공유 버튼 모양
        bf = self.font("bold", 40)
        labels = ["저장하기", "친구에게 공유"]
        widths = [bf.getlength(t) + 96 for t in labels]
        gap = 28
        x = (self.W - sum(widths) - gap) / 2
        by = y + 90
        for t, bw in zip(labels, widths):
            dr.rounded_rectangle((x, by, x + bw, by + 96), radius=48, outline=d["last_text"], width=4)
            dr.text((x + 48, by + 24), t, font=bf, fill=d["last_text"])
            x += bw + gap

        small = self.font("medium", 34)
        follow = f"팔로우하면 매주 받아봐요  {self.acc['handle']}"
        dr.text(((self.W - small.getlength(follow)) / 2, self.H - 190), follow, font=small, fill=d["last_text"])
        return img


def render_card_news(title: str, slides: list[Slide], cta: str, cfg: dict, out_dir: Path,
                     cover: dict | None = None) -> list[Path]:
    """카드뉴스 전체를 그려서 out_dir 에 01.jpg, 02.jpg … 로 저장.
    cover(dict)가 있으면 썸네일 스타일 6종(covers.py) 중 하나로 1장째를 그려요."""
    p = Painter(cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.jpg"):
        old.unlink()
    total = len(slides) + 2
    if cover:
        from .covers import Cover
        pages = [Cover(cfg).render({"title": title, **cover})]
    else:
        pages = [p.cover(title, total)]
    pages += [p.body(s, i + 1, total, bullets=(i == 0)) for i, s in enumerate(slides)]
    pages.append(p.last(cta, total))
    paths = []
    for i, img in enumerate(pages, start=1):
        path = out_dir / f"{i:02d}.jpg"
        img.save(path, "JPEG", quality=92)
        paths.append(path)
    return paths
