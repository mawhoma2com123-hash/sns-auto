"""카드뉴스 → 릴스(세로 영상 9:16) + 직접 작곡한 배경음.

  python run.py reel --dir posts/폴더 [--mood chill|bright|focus]
→ posts/폴더/reel.mp4
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .common import ROOT
from .music import compose

W, H = 1080, 1920


def _frame(card: Path, out: Path, bg: str = "#4A4540", top_text: str = "", font_path: str = "") -> None:
    img = Image.new("RGB", (W, H), bg)
    c = Image.open(card).convert("RGB")
    cw, ch = 1000, int(1000 * c.height / c.width)
    c = c.resize((cw, ch), Image.LANCZOS)
    x, y = (W - cw) // 2, (H - ch) // 2 - 60   # 아래쪽 인스타 버튼 영역 피해서 살짝 위로
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x, y + 20, x + cw, y + ch + 20), 36, fill=(0, 0, 0, 140))
    img.paste(sh.filter(ImageFilter.GaussianBlur(30)), (0, 0), sh.filter(ImageFilter.GaussianBlur(30)))
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw, ch), 36, fill=255)
    img.paste(c, (x, y), mask)
    if top_text and font_path:
        f = ImageFont.truetype(font_path, 52)
        d = ImageDraw.Draw(img)
        tw = d.textlength(top_text, font=f)
        d.text(((W - tw) / 2, y - 110), top_text, font=f, fill="#FFFFFF")
    img.save(out)


def make_reel(folder: str, mood: str = "chill", seed: int = 7, top_text: str = "끝까지 보면 12월이 달라져요") -> Path:
    d = ROOT / folder if not Path(folder).is_absolute() else Path(folder)
    cards = sorted(d.glob("[0-9][0-9].jpg"))
    if not cards:
        raise RuntimeError("카드 이미지가 없어요 (build 먼저)")
    font = str(ROOT / "assets/fonts/Pretendard-Bold.otf")
    # 장별 보여주는 시간: 표지 짧게, 본문은 읽을 시간, 마지막은 짧게
    durs = [2.2] + [3.2] * (len(cards) - 2) + [2.4]
    tr = 0.35
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames = []
        for i, c in enumerate(cards):
            f = tmp / f"f{i:02d}.png"
            _frame(c, f, top_text=top_text if i == 0 else "", font_path=font)
            frames.append(f)
        total = sum(durs) - tr * (len(cards) - 1)
        wav = compose(str(tmp / "music.wav"), total, mood=mood, seed=seed)
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for f, du in zip(frames, durs):
            cmd += ["-loop", "1", "-t", f"{du}", "-framerate", "30", "-i", str(f)]
        cmd += ["-i", wav]
        # 장 넘김: 왼쪽으로 밀기 전환
        parts, prev, offset = [], "0:v", 0.0
        for i in range(1, len(frames)):
            offset += durs[i - 1] - tr
            out = f"v{i}"
            parts.append(f"[{prev}][{i}:v]xfade=transition=slideleft:duration={tr}:offset={offset:.2f}[{out}]")
            prev = out
        filt = ";".join(parts) + f";[{prev}]format=yuv420p[vout]"
        out_path = d / "reel.mp4"
        cmd += ["-filter_complex", filt, "-map", "[vout]", "-map", f"{len(frames)}:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)]
        subprocess.run(cmd, check=True)
    return out_path
