"""썸네일(카드뉴스 1장째) 디자인 — 스타일 6종.

피드에서 0.5초 안에 멈추게 만드는 게 목표예요.
- bignum    : 거대한 숫자/금액 + 형광펜 + 스티커   (예: "월 23만 원")
- chat      : 카톡풍 말풍선 대화 + 하단 제목 띠      (공감·상황극)
- notify    : 휴대폰 알림 카드 + 큰 제목             (입금·결제·적금 알림)
- warning   : 노랑 경고 테이프 + 큰 제목 + 스티커     (손해·실수 주의)
- checklist : 노트 종이 + 체크박스 목록               (리스트·체크리스트)
- versus    : 좌우 비교 (X / O)                       (이렇게 vs 저렇게)
- calendar  : 탁상 달력 + 마감일 동그라미 + 지나간 날 X  (기한·소멸·리셋일)
- payslip   : 기울어진 월급명세서 영수증 + 형광펜 친 한 칸  (월급에서 빠지는/더해지는 돈)
- pricetag  : 끈 달린 가격표 두 장 (같은 물건, 다른 값) — 비싼 쪽엔 취소선     (어디서 사느냐로 갈리는 가격)
- envelope  : 부채꼴로 겹친 세로 봉투 2~3장 + 날짜 메모 (경조사·몰리는 지출)

입력(cover dict):
  style, title(**강조**), hook(위 작은 글), big(bignum 숫자), badge(스티커),
  items(말풍선/체크/비교 항목 리스트), sub(아래 작은 글), notify_app(알림 이름), notify_icon(알림 아이콘 한 글자, 기본 ₩),
  cal{year, month, mark(동그라미 날), from(이날부터 마감까지 강조), crossed(이날 전까지 X), label(동그라미 옆 메모)}
  payslip: rows[[항목, 금액]…최대 5], mark(형광펜 줄 번호), total[이름, 금액], slip_title, slip_sub, angle
  pricetag: tags[[위 라벨, 가격, 아래 작은 글]×2] (첫 번째 = 비싼 쪽, 취소선), item(가운데 위 물건 이름)
  envelope: envelopes[[봉투 위 날짜 메모, 봉투 아래 작은 글]…최대 3] (마지막 = 맨 앞), env_text(봉투 세로 글, 기본 '축결혼'), front_note(맨 앞 봉투 금액 칸, 기본 '?')
이모지는 폰트에 없어서 쓰지 않아요. 도형으로 그려요.
"""
from __future__ import annotations

import random
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .common import ROOT

S = 2  # 2배로 그린 뒤 줄여서 테두리를 매끈하게
W, H = 1080, 1350

INK = "#1C1C1C"
CREAM = "#F6F1E7"
ORANGE = "#FF5A36"
YELLOW = "#FFD43B"
MINT = "#2BC48A"
BLUE = "#3D6BFF"
GRAY = "#8E8A83"

STYLES = ["bignum", "chat", "notify", "warning", "checklist", "versus", "calendar", "payslip", "pricetag", "envelope"]


def k(v: float) -> int:
    return int(round(v * S))


class Cover:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.fonts_cfg = cfg["design"]["fonts"]
        self.handle = cfg["account"]["handle"]
        self._f: dict = {}

    # ── 기본 도구 ──────────────────────────────
    def font(self, weight: str, size: int) -> ImageFont.FreeTypeFont:
        key = (weight, size)
        if key not in self._f:
            path = self.fonts_cfg.get(weight) or self.fonts_cfg["extrabold"]
            try:
                self._f[key] = ImageFont.truetype(str(ROOT / path), k(size))
            except OSError:
                self._f[key] = ImageFont.truetype(str(ROOT / self.fonts_cfg["extrabold"]), k(size))
        return self._f[key]

    @staticmethod
    def tokens(text: str):
        """(글자, 강조?, 앞 단어에 붙임?) 목록. '**4,900원**이' 처럼 붙은 건 띄우지 않아요."""
        out = []
        for li, line in enumerate((text or "").split("\n")):
            if li:
                out.append(("\n", False, False))
            emph = False
            # 줄 안에서 강조 표시 위치를 추적하며 띄어쓰기 단위로 자르기
            buf, glue_next = "", False
            parts = line.split("**")
            for pi, part in enumerate(parts):
                if pi:
                    emph = not emph
                words = part.split(" ")
                for wi, w in enumerate(words):
                    if wi:
                        glue_next = False
                    if w:
                        out.append((w, emph, glue_next))
                        glue_next = True
                # 다음 조각이 띄어쓰기 없이 이어지면 붙임 유지
            # 첫 단어는 붙임 없음
        cleaned, prev_nl = [], True
        for w, e, g in out:
            if w == "\n":
                cleaned.append((w, e, g)); prev_nl = True; continue
            cleaned.append((w, e, g and not prev_nl)); prev_nl = False
        return cleaned

    def wrap(self, text, font, max_w):
        sp = font.getlength(" ")
        lines, cur, cw = [], [], 0.0
        for word, emph, glue in self.tokens(text):
            if word == "\n":
                lines.append(cur); cur, cw = [], 0.0
                continue
            w = font.getlength(word)
            if glue and cur:
                if cw + w > max_w and len(cur) > 1:
                    # 붙은 덩어리째 다음 줄로
                    chunk = [cur.pop()]
                    while cur and chunk[0][2]:
                        chunk.insert(0, cur.pop())
                    lines.append(cur); cur = chunk
                    cw = sum(font.getlength(t[0]) for t in cur) + sp * sum(1 for t in cur[1:] if not t[2])
                cur.append((word, emph, True)); cw += w
                continue
            add = w + (sp if cur else 0)
            if cur and cw + add > max_w:
                lines.append(cur); cur, cw = [], 0.0
                add = w
            cur.append((word, emph, False)); cw += add
        if cur:
            lines.append(cur)
        return [l for l in lines if l]

    def lw(self, line, font):
        return sum(font.getlength(t[0]) for t in line) + font.getlength(" ") * sum(1 for t in line[1:] if not t[2])

    def fit(self, text, weight, sizes, max_w, max_lines):
        for s in sizes:
            f = self.font(weight, s)
            lines = self.wrap(text, f, k(max_w))
            orphan = len(lines) > 1 and len(lines[-1]) == 1 and len(lines[-1][0][0]) <= 2
            if len(lines) <= max_lines and not orphan:
                return f
        return self.font(weight, sizes[-1])

    def rich(self, dr, text, font, x, y, max_w, color, emph="marker", emph_color=ORANGE,
             marker=YELLOW, align="left", lh=1.18):
        """**강조** 단어는 형광펜(marker) 또는 색(color)으로. 좌표는 1080 기준, 그린 뒤 y 반환."""
        x, y, max_w = k(x), k(y), k(max_w)
        size = font.size
        for line in self.wrap(text, font, max_w):
            lx = x + ((max_w - self.lw(line, font)) / 2 if align == "center" else 0)
            sp = font.getlength(" ")
            pos, px = [], lx
            for i, (w, e, g) in enumerate(line):
                if i and not g:
                    px += sp
                pos.append(px)
                px += font.getlength(w)
            if emph == "marker":  # 형광펜 먼저 (이어진 강조는 한 번에)
                i = 0
                while i < len(line):
                    if line[i][1]:
                        j = i
                        while j + 1 < len(line) and line[j + 1][1]:
                            j += 1
                        x0, x1 = pos[i], pos[j] + font.getlength(line[j][0])
                        top = y + size * 0.52
                        dr.polygon([(x0 - size * .08, top + size * .06), (x1 + size * .08, top),
                                    (x1 + size * .06, y + size * 1.02), (x0 - size * .06, y + size * 1.06)],
                                   fill=marker)
                        i = j + 1
                    else:
                        i += 1
            for (w, e, g), px in zip(line, pos):
                c = emph_color if (e and emph == "color") else color
                dr.text((px, y), w, font=font, fill=c)
            y += int(size * lh)
        return y / S

    def canvas(self, bg):
        img = Image.new("RGBA", (k(W), k(H)), bg)
        return img, ImageDraw.Draw(img)

    def shadow_card(self, img, box, radius, fill, blur=28, offset=14, alpha=70):
        x0, y0, x1, y1 = [k(v) for v in box]
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + k(offset), x1, y1 + k(offset)), k(radius),
                                             fill=(0, 0, 0, alpha))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(k(blur))))
        ImageDraw.Draw(img).rounded_rectangle((x0, y0, x1, y1), k(radius), fill=fill)

    def sticker(self, img, text, cx, cy, angle=-10, bg=ORANGE, fg="#FFFFFF", size=40, shape="pill"):
        f = self.font("black", size)
        tw = f.getlength(text)
        pad_x, pad_y = k(size * .7), k(size * .45)
        if shape == "circle":
            d = int(max(tw + pad_x, k(size * 2.6)))
            lay = Image.new("RGBA", (d + k(20), d + k(20)), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.ellipse((k(10), k(10), d + k(10), d + k(10)), fill=bg, outline=INK, width=k(5))
            # 두 줄 지원
            parts = text.split("\n")
            th = len(parts) * f.size * 1.1
            ty = (lay.height - th) / 2
            for p in parts:
                ld.text(((lay.width - f.getlength(p)) / 2, ty), p, font=f, fill=fg)
                ty += f.size * 1.1
        else:
            bw, bh = int(tw + pad_x * 2), int(f.size + pad_y * 2)
            lay = Image.new("RGBA", (bw + k(20), bh + k(20)), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.rounded_rectangle((k(10), k(10) + k(6), bw + k(10), bh + k(10) + k(6)), bh // 2, fill=INK)
            ld.rounded_rectangle((k(10), k(10), bw + k(10), bh + k(10)), bh // 2, fill=bg, outline=INK,
                                 width=k(4))
            ld.text((k(10) + pad_x, k(10) + pad_y - f.size * .08), text, font=f, fill=fg)
        lay = lay.rotate(angle, expand=True, resample=Image.BICUBIC)
        img.alpha_composite(lay, (k(cx) - lay.width // 2, k(cy) - lay.height // 2))

    def grain(self, img, amount=10):
        noise = Image.effect_noise(img.size, 40).convert("L")
        noise = noise.point(lambda v: 128 + (v - 128) * amount // 40)
        tex = Image.merge("RGBA", (noise, noise, noise, Image.new("L", img.size, 18)))
        img.alpha_composite(tex)

    def footer(self, dr, color=GRAY, swipe=True):
        f = self.font("bold", 30)
        dr.text((k(80), k(H - 108)), self.handle, font=f, fill=color)
        if swipe:
            t = "넘겨서 확인"
            tw = f.getlength(t)
            x = k(W - 80) - tw - k(56)
            dr.text((x, k(H - 108)), t, font=f, fill=color)
            ax, ay = k(W - 80) - k(40), k(H - 108) + f.size * .55
            dr.line((ax, ay, ax + k(38), ay), fill=color, width=k(5))
            dr.polygon([(ax + k(40), ay), (ax + k(24), ay - k(12)), (ax + k(24), ay + k(12))], fill=color)

    def pill(self, dr, text, x, y, bg=INK, fg="#FFFFFF", size=34):
        f = self.font("bold", size)
        tw = f.getlength(text)
        h = f.size * 1.75
        dr.rounded_rectangle((k(x), k(y), k(x) + tw + k(56), k(y) + h), h / 2, fill=bg)
        dr.text((k(x) + k(28), k(y) + (h - f.size) / 2 - f.size * .08), text, font=f, fill=fg)
        return y + h / S

    def check(self, dr, x, y, s, color):
        dr.line([(k(x), k(y + s * .55)), (k(x + s * .4), k(y + s * .9)), (k(x + s * 1.05), k(y + s * .05))],
                fill=color, width=k(s * .17), joint="curve")

    def cross(self, dr, cx, cy, r, color, width=14):
        dr.line((k(cx - r), k(cy - r), k(cx + r), k(cy + r)), fill=color, width=k(width))
        dr.line((k(cx - r), k(cy + r), k(cx + r), k(cy - r)), fill=color, width=k(width))

    # ── 스타일 ────────────────────────────────
    def bignum(self, c, y0=150):
        img, dr = self.canvas(CREAM)
        # 배경 원 장식
        dr.ellipse((k(620), k(-180), k(1300), k(500)), fill="#FBE3D6")
        dr.ellipse((k(-200), k(1000), k(260), k(1460)), fill="#FBE3D6")
        y = y0
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y) + 40
        big = c.get("big") or ""
        bf = self.fit(big, "black", [300, 260, 230, 200, 170, 150], 920, 1)
        bw = bf.getlength(big)
        by = k(y + 10)
        # 형광펜 밑줄
        dr.rounded_rectangle((k(70), by + bf.size * .62, k(80) + bw + k(14), by + bf.size * 1.02), k(10),
                             fill=YELLOW)
        dr.text((k(80), by), big, font=bf, fill=ORANGE)
        y = (by + bf.size * 1.2) / S + 30
        tf = self.fit(c.get("title", ""), "black", [104, 96, 88, 80, 72], 920, 3)
        y2 = self.rich(dr, c.get("title", ""), tf, 80, y, 920, INK)
        if c.get("sub"):
            y2 = self.rich(dr, c["sub"], self.font("medium", 40), 80, y2 + 30, 920, "#5B5751", emph="color")
        self._end = y2
        if c.get("badge"):
            self.sticker(img, c["badge"], 880, min(y2 + 150, 1090), angle=12, bg=YELLOW, fg=INK, size=40,
                         shape="circle")
        self.footer(dr)
        return img

    def chat(self, c):
        img, dr = self.canvas("#E9E4DA")
        items = (c.get("items") or [])[:4]
        f = self.font("bold", 46)
        y = 120
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y, bg="#FFFFFF", fg=INK) + 40
        for i, t in enumerate(items):
            right = i % 2 == 1
            lines = self.wrap(t, f, k(640))
            tw = max(self.lw(l, f) for l in lines) if lines else 0
            bh = len(lines) * f.size * 1.3 + k(52)
            bw = tw + k(64)
            x0 = k(W - 80) - bw if right else k(150)
            y0 = k(y)
            fill = YELLOW if right else "#FFFFFF"
            if not right:  # 프로필 동그라미
                dr.ellipse((k(70), y0, k(130), y0 + k(60)), fill=ORANGE)
                dr.text((k(84), y0 + k(6)), "₩", font=self.font("black", 40), fill="#FFFFFF")
            dr.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), k(34), fill=fill)
            ty = y0 + k(26)
            for l in lines:
                lx = x0 + k(32)
                for j, (w, e, g) in enumerate(l):
                    if j and not g:
                        lx += f.getlength(" ")
                    dr.text((lx, ty), w, font=f, fill=ORANGE if e else INK)
                    lx += f.getlength(w)
                ty += f.size * 1.3
            y = (y0 + bh) / S + 34
        # 하단 제목 띠
        title = c.get("title", "")
        tf = self.fit(title, "black", [96, 88, 80, 72, 64], 920, 3)
        n = len(self.wrap(title, tf, k(920)))
        band_top = H - 150 - n * tf.size / S * 1.18 - 90
        band_top = max(band_top, y + 20)
        dr.rectangle((0, k(band_top), k(W), k(H)), fill=INK)
        self.rich(dr, title, tf, 80, band_top + 60, 920, "#FFFFFF", emph="color")
        if c.get("badge"):
            self.sticker(img, c["badge"], 860, band_top - 10, angle=-8, size=36)
        self.footer(dr, color="#B9B4AC")
        return img

    def notify(self, c, y0=520):
        img, dr = self.canvas(ORANGE)
        # 은은한 동심원
        for r in (900, 700, 500):
            dr.ellipse((k(W / 2 - r), k(-r * .6), k(W / 2 + r), k(r * 1.4)), outline="#FF7A5C", width=k(3))
        items = (c.get("items") or ["입금 확인이 필요해요"])[:2]
        app = c.get("notify_app") or "내 통장"
        # 뒤 카드(흐릿)
        if len(items) > 1:
            self.shadow_card(img, (130, 170, 950, 330), 36, (255, 255, 255, 150), alpha=30)
        self.shadow_card(img, (90, 200, 990, 420), 40, "#FFFFFF")
        dr = ImageDraw.Draw(img)
        dr.rounded_rectangle((k(126), k(236), k(206), k(316)), k(20), fill=INK)
        icon = c.get("notify_icon") or "₩"
        icf = self.font("black", 50)
        dr.text((k(166) - icf.getlength(icon) / 2, k(246)), icon, font=icf, fill=YELLOW)
        dr.text((k(232), k(240)), app, font=self.font("bold", 34), fill=GRAY)
        tf_ = self.font("medium", 30)
        dr.text((k(950) - tf_.getlength("방금"), k(242)), "방금", font=tf_, fill=GRAY)
        msg_f = self.fit(items[0], "bold", [46, 42, 38], 720, 2)
        self.rich(dr, items[0], msg_f, 232, 292, 720, INK, emph="color", lh=1.25)
        title = c.get("title", "")
        y = y0
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y, bg=INK) + 36
        tf = self.fit(title, "black", [124, 112, 104, 96, 88, 80], 920, 4)
        self._end = self.rich(dr, title, tf, 80, y, 920, "#FFFFFF", emph="marker", marker=INK)
        if c.get("badge"):
            self.sticker(img, c["badge"], 860, min(self._end + 90, 1110), angle=-10, bg=YELLOW, fg=INK, size=40)
        self.footer(dr, color="#FFE0D6")
        return img

    def warning(self, c, y0=300):
        img, dr = self.canvas(YELLOW)

        def tape(y0, angle):
            lay = Image.new("RGBA", (k(W * 1.6), k(110)), INK)
            ld = ImageDraw.Draw(lay)
            for x in range(-k(200), lay.width, k(90)):
                ld.polygon([(x, 0), (x + k(45), 0), (x + k(45) - k(110), k(110)), (x - k(110), k(110))],
                           fill=YELLOW)
            lay = lay.rotate(angle, expand=True, resample=Image.BICUBIC)
            img.alpha_composite(lay, ((k(W) - lay.width) // 2, k(y0) - lay.height // 2))

        tape(130, 4)
        tape(1170, -3)
        dr = ImageDraw.Draw(img)
        y = y0
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y) + 40
        title = c.get("title", "")
        tf = self.fit(title, "black", [124, 112, 104, 96, 88, 80], 920, 4)
        y2 = self.rich(dr, title, tf, 80, y, 920, INK, emph="color", emph_color=ORANGE)
        if c.get("sub"):
            y2 = self.rich(dr, c["sub"], self.font("bold", 42), 80, y2 + 30, 920, "#4A3F00", emph="color")
        self._end = y2
        if c.get("badge"):
            self.sticker(img, c["badge"], 800, min(y2 + 90, 1060), angle=-10, size=44)
        f = self.font("bold", 30)
        dr.text((k(80), k(H - 60) - f.size), self.handle, font=f, fill="#5C4D00")
        return img

    def checklist(self, c, y0=110):
        img, dr = self.canvas("#FBF8F1")
        for yy in range(300, H - 120, 92):
            dr.line((0, k(yy), k(W), k(yy)), fill="#D6E2F2", width=k(2))
        dr.line((k(118), 0, k(118), k(H)), fill="#F2A7A0", width=k(3))
        y = y0
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 150, y, bg=ORANGE) + 30
        title = c.get("title", "")
        tf = self.fit(title, "black", [96, 88, 80, 72], 860, 3)
        y = self.rich(dr, title, tf, 150, y, 860, INK) + 40
        items = (c.get("items") or [])[:5]
        f = self.fit(max(items, key=len) if items else "", "bold", [52, 48, 44, 40], 720, 1)
        for i, t in enumerate(items):
            bx, by = 150, y
            box = f.size / S * 1.05
            dr.rounded_rectangle((k(bx), k(by + 4), k(bx + box), k(by + 4 + box)), k(10), outline=INK, width=k(5))
            done = i < len(items) - 1 or len(items) == 1
            if done:
                self.check(dr, bx + 4, by - 6, box + 6, ORANGE)
                dr.text((k(bx + box + 30), k(by)), t, font=f, fill=INK)
            else:
                dr.text((k(bx + box + 30), k(by)), t, font=f, fill=INK)
                qf = self.font("black", int(box * 0.9))
                dr.text((k(bx + box * .27), k(by)), "?", font=qf, fill=BLUE)
            y += max(92, f.size / S * 1.9)
        self._end = y
        if c.get("badge"):
            self.sticker(img, c["badge"], 870, min(y + 80, 1130), angle=10, bg=BLUE, size=38)
        self.footer(dr)
        return img

    def versus(self, c):
        img, dr = self.canvas(CREAM)
        title = c.get("title", "")
        y = 110
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y) + 30
        tf = self.fit(title, "black", [96, 88, 80, 72], 920, 3)
        y = self.rich(dr, title, tf, 80, y, 920, INK) + 50
        items = (c.get("items") or ["", ""])[:2] + [""] * 2
        top, bot = y, H - 170
        mid = W / 2
        self.shadow_card(img, (60, top, mid - 14, bot), 36, "#DCD7CE", alpha=40)
        self.shadow_card(img, (mid + 14, top, W - 60, bot), 36, ORANGE, alpha=40)
        dr = ImageDraw.Draw(img)
        self.cross(dr, (60 + mid - 14) / 2, top + 120, 44, "#8E8A83")
        oc = (mid + 14 + W - 60) / 2
        dr.ellipse((k(oc - 52), k(top + 68), k(oc + 52), k(top + 172)), outline="#FFFFFF", width=k(14))
        # 두 칸의 글을 아이콘 아래 남은 공간 가운데에 (빈 아랫부분이 템플릿처럼 보이지 않게, 2026-12-20)
        fonts = [self.fit(items[i], "black", [72, 64, 58, 52, 46, 40], mid - 120, 5) for i in range(2)]
        heights = [len(self.wrap(items[i], fonts[i], k(mid - 120))) * fonts[i].size * 1.18 / S for i in range(2)]
        area_top, area_bot = top + 220, bot - 40
        ty = max(area_top, area_top + (area_bot - area_top - max(heights)) / 2 - 40)
        for i, (x0, col) in enumerate([(84, INK), (mid + 38, "#FFFFFF")]):
            f = fonts[i]
            self.rich(dr, items[i], f, x0, ty + (max(heights) - heights[i]) / 2, mid - 120, col,
                      emph="color", emph_color=ORANGE if i == 0 else YELLOW, align="center")
        # VS 동그라미
        dr.ellipse((k(mid - 58), k(top + 62), k(mid + 58), k(top + 178)), fill=INK)
        vf = self.font("black", 46)
        dr.text((k(mid) - vf.getlength("VS") / 2, k(top + 92)), "VS", font=vf, fill=YELLOW)
        if c.get("badge"):
            self.sticker(img, c["badge"], 880, top - 10, angle=10, bg=YELLOW, fg=INK, size=36)
        self.footer(dr)
        return img

    def calendar(self, c):
        import calendar as _cal
        img, dr = self.canvas(CREAM)
        dr.ellipse((k(-220), k(-260), k(420), k(300)), fill="#FBE3D6")
        cal = c.get("cal") or {}
        year, month = int(cal.get("year", 2026)), int(cal.get("month", 12))
        mark = int(cal.get("mark", _cal.monthrange(year, month)[1]))
        hot = int(cal.get("from", mark))
        crossed = int(cal.get("crossed", 0))
        # 탁상 달력 카드 (살짝 기울어진 뒷장 + 앞장)
        x0, y0, x1, y1 = 110, 120, 970, 760
        back = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(back).rounded_rectangle((k(x0 + 14), k(y0 + 26), k(x1 + 14), k(y1 + 26)), k(34),
                                               fill="#E4DCCD")
        img.alpha_composite(back.rotate(-2.2, center=(k(W / 2), k(440)), resample=Image.BICUBIC))
        self.shadow_card(img, (x0, y0, x1, y1), 34, "#FFFFFF", alpha=45)
        dr = ImageDraw.Draw(img)
        # 머리띠
        dr.rounded_rectangle((k(x0), k(y0), k(x1), k(y0 + 120)), k(34), fill=INK)
        dr.rectangle((k(x0), k(y0 + 80), k(x1), k(y0 + 120)), fill=INK)
        for rx in (x0 + 150, x1 - 150):  # 링
            dr.rounded_rectangle((k(rx - 14), k(y0 - 40), k(rx + 14), k(y0 + 30)), k(14), fill="#B9B4AC",
                                 outline=INK, width=k(4))
        mf = self.font("black", 64)
        mt = f"{month}월"
        dr.text((k(x0 + 48), k(y0 + 22)), mt, font=mf, fill="#FFFFFF")
        yf = self.font("bold", 34)
        dr.text((k(x0 + 60) + mf.getlength(mt), k(y0 + 46)), str(year), font=yf, fill=YELLOW)
        # 요일 + 날짜 격자 (일요일 시작)
        gx0, gw = x0 + 40, (x1 - x0 - 80) / 7
        df = self.font("bold", 30)
        for i, d in enumerate("일월화수목금토"):
            cx = gx0 + gw * (i + .5)
            dr.text((k(cx) - df.getlength(d) / 2, k(y0 + 146)), d, font=df, fill=ORANGE if i == 0 else GRAY)
        weeks = _cal.Calendar(firstweekday=6).monthdayscalendar(year, month)
        gy0 = y0 + 200
        gh = (y1 - 30 - gy0) / len(weeks)
        nf = self.font("bold", 40)
        bf = self.font("black", 46)
        mark_xy = None
        for r, wk in enumerate(weeks):
            for i, d in enumerate(wk):
                if not d:
                    continue
                cx, cy = gx0 + gw * (i + .5), gy0 + gh * (r + .5)
                t = str(d)
                if d == mark:
                    mark_xy = (cx, cy)
                    continue
                if hot <= d < mark:
                    dr.rounded_rectangle((k(cx - gw * .42), k(cy - gh * .38), k(cx + gw * .42), k(cy + gh * .38)),
                                         k(16), fill="#FFF1C2")
                f, col = (bf, INK) if hot <= d < mark else (nf, "#C9C3B8" if d < crossed else INK)
                dr.text((k(cx) - f.getlength(t) / 2, k(cy) - f.size * .6), t, font=f, fill=col)
                if d < crossed:
                    s_ = gh * .2
                    dr.line((k(cx - s_), k(cy - s_), k(cx + s_), k(cy + s_)), fill="#D9D3C8", width=k(4))
                    dr.line((k(cx - s_), k(cy + s_), k(cx + s_), k(cy - s_)), fill="#D9D3C8", width=k(4))
        if mark_xy:
            cx, cy = mark_xy
            r_ = min(gw, gh) * .62
            dr.ellipse((k(cx - r_), k(cy - r_), k(cx + r_), k(cy + r_)), fill=ORANGE)
            # 손으로 그린 듯한 겹동그라미
            dr.arc((k(cx - r_ - 12), k(cy - r_ - 8), k(cx + r_ + 10), k(cy + r_ + 12)), 200, 520, fill=INK, width=k(5))
            t = str(mark)
            dr.text((k(cx) - bf.getlength(t) / 2, k(cy) - bf.size * .6), t, font=bf, fill="#FFFFFF")
            if cal.get("label"):
                # 동그라미 오른쪽 빈칸에 메모 스티커 (오른쪽이 좁으면 위로)
                room = x1 - (cx + r_)
                if room > 230:
                    self.sticker(img, cal["label"], cx + r_ + room / 2 - 10, cy + 4, angle=-8, bg=YELLOW, fg=INK, size=34)
                else:
                    self.sticker(img, cal["label"], min(cx, 840), cy - r_ - 64, angle=-8, bg=YELLOW, fg=INK, size=34)
        dr = ImageDraw.Draw(img)
        # 제목
        y = 820
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y) + 28
        title = c.get("title", "")
        tf = self.fit(title, "black", [96, 88, 80, 72], 920, 3)
        y = self.rich(dr, title, tf, 80, y, 920, INK)
        if c.get("sub"):
            y = self.rich(dr, c["sub"], self.font("medium", 38), 80, y + 18, 920, "#5B5751", emph="color")
        self._end = y
        if c.get("badge"):
            self.sticker(img, c["badge"], 880, 795, angle=10, bg=ORANGE, size=34)
        self.footer(dr)
        return img

    def payslip(self, c):
        """월급명세서 영수증 — 기울어진 종이 + 항목 줄 + 형광펜 친 '그 한 칸'(물음표 금액)."""
        img, dr = self.canvas(INK)
        dr.ellipse((k(640), k(-300), k(1400), k(420)), fill="#2A2A2A")
        rows = (c.get("rows") or [["기본급", "3,000,000"], ["소득세", "-"], ["연말정산", "?"]])[:5]
        mark = int(c.get("mark", len(rows) - 1))
        pw, ph = 760, 130 + 92 * len(rows) + 150
        paper = Image.new("RGBA", (k(pw + 40), k(ph + 60)), (0, 0, 0, 0))
        pd = ImageDraw.Draw(paper)
        x0, y0, x1, y1 = k(20), k(20), k(20 + pw), k(20 + ph)
        # 아래쪽 톱니(찢은 영수증)
        teeth, tw_ = [], k(38)
        for i, x in enumerate(range(x0, x1 + 1, tw_ // 2)):
            teeth.append((min(x, x1), y1 + (k(16) if i % 2 else 0)))
        pd.polygon([(x0, y0), (x1, y0)] + teeth[::-1][:0] + [(x1, y1)] + teeth[::-1] + [(x0, y1)], fill="#FFFDF8")
        hf, rf, af = self.font("black", 40), self.font("bold", 40), self.font("black", 42)
        pd.text((x0 + k(50), y0 + k(44)), c.get("slip_title", "급여명세서"), font=hf, fill=INK)
        sf = self.font("medium", 28)
        sub = c.get("slip_sub", "")
        if sub:
            pd.text((x1 - k(50) - sf.getlength(sub), y0 + k(54)), sub, font=sf, fill=GRAY)
        yy = y0 + k(128)
        for xx in range(x0 + k(50), x1 - k(50), k(22)):
            pd.line((xx, yy, xx + k(11), yy), fill="#BDB8AE", width=k(3))
        yy += k(26)
        for i, (name, amt) in enumerate(rows):
            if i == mark:
                pd.rounded_rectangle((x0 + k(34), yy - k(6), x1 - k(34), yy + k(66)), k(10), fill=YELLOW)
            pd.text((x0 + k(56), yy + k(6)), name, font=rf, fill=INK)
            col = ORANGE if i == mark else INK
            f = af if i == mark else rf
            pd.text((x1 - k(56) - f.getlength(amt), yy + k(4)), amt, font=f, fill=col)
            yy += k(92)
        for xx in range(x0 + k(50), x1 - k(50), k(22)):
            pd.line((xx, yy + k(4), xx + k(11), yy + k(4)), fill="#BDB8AE", width=k(3))
        tot = c.get("total")
        if tot:
            pd.text((x0 + k(56), yy + k(30)), tot[0], font=hf, fill=INK)
            pd.text((x1 - k(56) - hf.getlength(tot[1]), yy + k(30)), tot[1], font=hf, fill=INK)
        sh = Image.new("RGBA", paper.size, (0, 0, 0, 0))
        sh.putalpha(paper.split()[3].point(lambda v: v * 90 // 255))
        sh = sh.filter(ImageFilter.GaussianBlur(k(24)))
        ang = c.get("angle", -4)
        paper = paper.rotate(ang, expand=True, resample=Image.BICUBIC)
        sh = sh.rotate(ang, expand=True, resample=Image.BICUBIC)
        px, py = (k(W) - paper.width) // 2, k(70)
        img.alpha_composite(sh, (px + k(10), py + k(24)))
        img.alpha_composite(paper, (px, py))
        dr = ImageDraw.Draw(img)
        y = 70 + (paper.height / S) - 10
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y, bg=ORANGE) + 26
        title = c.get("title", "")
        tf = self.fit(title, "black", [104, 96, 88, 80, 72], 920, 3)
        self._end = self.rich(dr, title, tf, 80, y, 920, "#FFFFFF", emph="marker", marker=ORANGE)
        if c.get("badge"):
            self.sticker(img, c["badge"], 880, 120, angle=12, bg=YELLOW, fg=INK, size=38)
        self.footer(dr, color="#A8A39A")
        return img

    def pricetag(self, c):
        """가격표 두 장 — 같은 물건인데 사는 곳에 따라 값이 다를 때 (2026-12-21 추가)."""
        img, dr = self.canvas(CREAM)
        dr.ellipse((k(560), k(-260), k(1320), k(420)), fill="#FBE3D6")
        tags = (c.get("tags") or [["앱에서", "?", ""], ["웹에서", "?", ""]])[:2]
        if c.get("item"):
            self.pill(dr, c["item"], 80, 80, bg=INK)
        # 맨 위 막대(옷걸이처럼)
        dr.rounded_rectangle((k(70), k(190), k(W - 70), k(206)), k(8), fill=INK)
        specs = [(285, 6, "#FFFDF8", INK, True), (800, -5, ORANGE, "#FFFFFF", False)]
        tw_, th_ = 380, 440
        for (cx, ang, fill, fg, strike), (lab, price, small) in zip(specs, tags):
            lay = Image.new("RGBA", (k(tw_ + 60), k(th_ + 180)), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ox, oy = k(30), k(150)
            cut = k(70)
            poly = [(ox + cut, oy), (ox + k(tw_) - cut, oy), (ox + k(tw_), oy + cut), (ox + k(tw_), oy + k(th_)),
                    (ox, oy + k(th_)), (ox, oy + cut)]
            sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
            ImageDraw.Draw(sh).polygon([(x + k(10), y + k(16)) for x, y in poly], fill=(0, 0, 0, 70))
            lay.alpha_composite(sh.filter(ImageFilter.GaussianBlur(k(18))))
            ld = ImageDraw.Draw(lay)
            ld.polygon(poly, fill=fill, outline=INK, width=k(5))
            hx, hy = ox + k(tw_ / 2), oy + k(62)
            # 끈
            ld.line((hx, hy, hx, 0), fill=INK, width=k(5))
            ld.ellipse((hx - k(20), hy - k(20), hx + k(20), hy + k(20)), fill=CREAM, outline=INK, width=k(5))
            lf = self.font("extrabold", 44)
            ld.text((hx - lf.getlength(lab) / 2, oy + k(115)), lab, font=lf, fill=fg)
            pf = next((self.font("black", z) for z in (96, 88, 80, 72, 64, 56)
                       if self.font("black", z).getlength(price) <= k(tw_ - 60)), self.font("black", 56))
            pw = pf.getlength(price)
            py = oy + k(195)
            ld.text((hx - pw / 2, py), price, font=pf, fill=fg)
            if strike:
                sy = py + pf.size * .66
                ld.line((hx - pw / 2 - k(10), sy + k(6), hx + pw / 2 + k(10), sy - k(6)), fill=ORANGE, width=k(8))
            if small:
                sf = self.font("bold", 34)
                for j, part in enumerate(small.split("\n")):
                    ld.text((hx - sf.getlength(part) / 2, oy + k(320) + j * sf.size * 1.25), part, font=sf,
                            fill=GRAY if fg == INK else "#FFE0D6")
            lay = lay.rotate(ang, expand=True, resample=Image.BICUBIC, center=(hx, k(10)))
            img.alpha_composite(lay, (k(cx) - lay.width // 2, k(198) - k(10) - (lay.height - k(th_ + 180)) // 2))
        dr = ImageDraw.Draw(img)
        y = 900
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y, bg=ORANGE) + 24
        title = c.get("title", "")
        tf = self.fit(title, "black", [96, 88, 80, 72, 64], 920, 2)
        self._end = self.rich(dr, title, tf, 80, y, 920, INK)
        if c.get("badge"):
            self.sticker(img, c["badge"], 870, 120, angle=10, bg=YELLOW, fg=INK, size=36)
        self.footer(dr)
        return img

    def envelope(self, c):
        """세로 봉투 여러 장 — 한 달에 몰리는 경조사 지출 (2026-12-26 추가)."""
        img, dr = self.canvas(CREAM)
        dr.ellipse((k(-240), k(-200), k(460), k(420)), fill="#FBE3D6")
        envs = (c.get("envelopes") or [["", ""], ["", ""], ["", ""]])[:3]
        n = len(envs)
        specs = {1: [(540, 0)], 2: [(390, -8), (690, 7)], 3: [(300, -13), (540, -1), (790, 11)]}[n]
        ew, eh = 330, 560
        vt = c.get("env_text") or "축결혼"
        for i, ((cx, ang), (top, small)) in enumerate(zip(specs, envs)):
            front = i == n - 1
            lay = Image.new("RGBA", (k(ew + 80), k(eh + 80)), (0, 0, 0, 0))
            ox, oy = k(40), k(30)
            sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle((ox + k(10), oy + k(18), ox + k(ew) + k(10), oy + k(eh) + k(18)),
                                                 k(10), fill=(0, 0, 0, 80))
            lay.alpha_composite(sh.filter(ImageFilter.GaussianBlur(k(18))))
            ld = ImageDraw.Draw(lay)
            ld.rounded_rectangle((ox, oy, ox + k(ew), oy + k(eh)), k(10), fill="#FFFDF8", outline=INK, width=k(5))
            # 뚜껑(위쪽 접힌 선)
            ld.line([(ox, oy + k(4)), (ox + k(ew / 2), oy + k(120)), (ox + k(ew), oy + k(4))], fill=INK,
                    width=k(4), joint="curve")
            # 세로 글씨
            vf = self.font("black", 66)
            ty = oy + k(160)
            for ch in vt:
                ld.text((ox + k(ew / 2) - vf.getlength(ch) / 2, ty), ch, font=vf, fill=INK)
                ty += vf.size * 1.12
            # 금액 칸
            if front:
                nf = self.font("black", 54)
                note = c.get("front_note") or "?"
                bw = max(nf.getlength(note) + k(56), k(150))
                bx, by = ox + k(ew / 2) - bw / 2, oy + k(eh - 120)
                ld.rounded_rectangle((bx, by, bx + bw, by + k(84)), k(12), fill=YELLOW, outline=INK, width=k(4))
                ld.text((bx + (bw - nf.getlength(note)) / 2, by + k(10)), note, font=nf, fill=INK)
            elif small:
                sf = self.font("bold", 32)
                ld.text((ox + k(ew / 2) - sf.getlength(small) / 2, oy + k(eh - 90)), small, font=sf, fill=GRAY)
            lay = lay.rotate(ang, expand=True, resample=Image.BICUBIC)
            img.alpha_composite(lay, (k(cx) - lay.width // 2, k(470) - lay.height // 2))
            # 날짜 메모(봉투 위 테이프 메모)
            if top:
                self.sticker(img, top, cx + (ang * 4), 175 + abs(ang) * 2, angle=-ang * .8,
                             bg=ORANGE if front else "#FFFFFF", fg="#FFFFFF" if front else INK, size=34)
        dr = ImageDraw.Draw(img)
        y = 860
        if c.get("hook"):
            y = self.pill(dr, c["hook"], 80, y, bg=ORANGE) + 24
        title = c.get("title", "")
        tf = self.fit(title, "black", [96, 88, 80, 72, 64], 920, 2)
        self._end = self.rich(dr, title, tf, 80, y, 920, INK)
        if c.get("badge"):
            self.sticker(img, c["badge"], 900, 820, angle=8, bg=YELLOW, fg=INK, size=36)
        self.footer(dr)
        return img

    def render(self, c: dict) -> Image.Image:
        style = c.get("style") if c.get("style") in STYLES else "bignum"
        if style == "bignum" and not c.get("big"):
            style = "warning"
        fn = getattr(self, style)
        # 세로 가운데 정렬: (위쪽 한계, 아래쪽 한계, 기본 시작) — 한 번 그려서 높이를 잰 뒤 다시 그려요
        zones = {"bignum": (110, 1150), "warning": (230, 1060), "checklist": (90, 1180), "notify": (470, 1150)}
        if style in zones:
            top, bot = zones[style]
            fn(c, y0=top)
            h = self._end - top
            img = fn(c, y0=max(top, top + (bot - top - h) / 2 - 20))
        else:
            img = fn(c)
        self.grain(img)
        return img.convert("RGB").resize((W, H), Image.LANCZOS)


def pick_style(stats: dict[str, dict], rng: random.Random | None = None, explore: float = 0.25) -> str:
    """성과 좋은 스타일을 더 자주, 가끔은 다른 것도 시험 (탐색 25%).
    stats = {"bignum": {"n": 3, "score": 0.042}, ...} — score는 평균 (저장+공유)/조회."""
    rng = rng or random.Random()
    tried = {s: v for s, v in stats.items() if s in STYLES and v.get("n", 0) > 0}
    untried = [s for s in STYLES if s not in tried]
    if untried and (rng.random() < 0.5 or not tried):
        return rng.choice(untried)
    if rng.random() < explore or not tried:
        return rng.choice(STYLES)
    return max(tried, key=lambda s: tried[s].get("score", 0))
