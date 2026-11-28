"""배경음악 직접 작곡 (저작권 100% 우리 것, 비용 0원).

잔잔한 로파이 비트: 일렉 피아노 코드 + 베이스 + 드럼 + 바이닐 잡음.
분위기(mood)와 시드(seed)를 바꾸면 매번 다른 곡이 나와요.
  python -c "from snsauto.music import compose; compose('out.wav', 22, mood='chill')"
"""
from __future__ import annotations

import wave

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 44100

MOODS = {
    # bpm, 코드 진행(MIDI 노트), 밝기
    "chill": (84, [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]], 1800),   # Fmaj7 Em7 Dm7 Cmaj7
    "bright": (96, [[48, 52, 55, 59], [45, 48, 52, 55], [53, 57, 60, 64], [55, 59, 62, 65]], 2600),  # Cmaj7 Am7 Fmaj7 G7
    "focus": (78, [[45, 48, 52, 55], [41, 45, 48, 52], [48, 52, 55, 59], [43, 47, 50, 53]], 1500),   # Am7 Fmaj7 Cmaj7 G
}


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a=0.005, d=1.2):
    t = np.arange(n) / SR
    e = np.minimum(t / a, 1.0) * np.exp(-t / d)
    return e


def epiano(freq, dur, vel=0.25, rng=None):
    n = int(dur * SR)
    t = np.arange(n) / SR
    det = 1 + (rng.uniform(-1, 1) * 0.0015 if rng is not None else 0)
    tone = (np.sin(2 * np.pi * freq * det * t) + 0.35 * np.sin(2 * np.pi * freq * 2 * t) * np.exp(-t * 3)
            + 0.12 * np.sin(2 * np.pi * freq * 3 * t) * np.exp(-t * 6))
    trem = 1 + 0.08 * np.sin(2 * np.pi * 4.5 * t)
    return vel * tone * trem * env(n, 0.01, 1.6)


def kick(vel=0.9):
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 120 * np.exp(-t * 18) + 45
    ph = 2 * np.pi * np.cumsum(f) / SR
    return vel * np.sin(ph) * np.exp(-t * 9)


def snare(rng, vel=0.35):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = sosfilt(butter(2, [1200, 6000], "bandpass", fs=SR, output="sos"), noise)
    body = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
    return vel * (0.6 * noise * np.exp(-t * 18) + 0.4 * body)


def hat(rng, vel=0.12):
    n = int(0.06 * SR)
    noise = sosfilt(butter(2, 7000, "highpass", fs=SR, output="sos"), rng.standard_normal(n))
    return vel * noise * np.exp(-np.arange(n) / SR * 60)


def place(buf, clip, start):
    s = int(start * SR)
    if s >= len(buf):
        return
    e = min(len(buf), s + len(clip))
    buf[s:e] += clip[: e - s]


def compose(path: str, seconds: float, mood: str = "chill", seed: int = 7) -> str:
    rng = np.random.default_rng(seed)
    bpm, prog, bright = MOODS.get(mood, MOODS["chill"])
    beat = 60 / bpm
    bar = beat * 4
    total = int((seconds + 2) * SR)
    keys, bass, drums = np.zeros(total), np.zeros(total), np.zeros(total)
    swing = beat * 0.08

    nbars = int(np.ceil((seconds + 2) / bar))
    for b in range(nbars):
        chord = prog[b % len(prog)]
        t0 = b * bar
        # 피아노: 마디 첫 박에 코드 (살짝 흩어서), 3박째 위쪽 음 두 개
        for i, m in enumerate(chord):
            place(keys, epiano(hz(m + 12), bar * 1.1, 0.16, rng), t0 + i * 0.012)
        for m in chord[2:]:
            place(keys, epiano(hz(m + 12), beat * 1.5, 0.08, rng), t0 + beat * 2.5 + swing)
        # 가끔 멜로디 한 음
        if b % 2 == 1:
            mel = chord[rng.integers(1, 4)] + 24
            place(keys, epiano(hz(mel), beat * 2, 0.07, rng), t0 + beat * 3 + swing)
        # 베이스
        root = hz(chord[0] - 12)
        for k, off in enumerate((0, beat * 2.5)):
            n = int(beat * 1.4 * SR)
            tt = np.arange(n) / SR
            place(bass, 0.32 * np.sin(2 * np.pi * root * tt) * env(n, 0.01, 0.6), t0 + off + (swing if k else 0))
        # 드럼 (첫 마디는 피아노만)
        if b == 0:
            continue
        place(drums, kick(), t0)
        place(drums, kick(0.6), t0 + beat * 2.5 + swing)
        place(drums, snare(rng), t0 + beat)
        place(drums, snare(rng), t0 + beat * 3)
        for h in range(8):
            place(drums, hat(rng, 0.10 if h % 2 == 0 else 0.07), t0 + h * beat / 2 + (swing if h % 2 else 0))

    # 피아노 방 울림 + 따뜻하게 (고음 깎기)
    ir_n = int(1.8 * SR)
    ir = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR * 3.0)
    ir = sosfilt(butter(2, 3000, "lowpass", fs=SR, output="sos"), ir)
    wet = fftconvolve(keys, ir)[:total]
    keys = keys + 0.18 * wet / (np.abs(wet).max() + 1e-9) * np.abs(keys).max()
    mix = 0.9 * keys + 0.8 * bass + 0.7 * drums
    mix = sosfilt(butter(2, bright, "lowpass", fs=SR, output="sos"), mix)
    # 바이닐 잡음
    crackle = (rng.random(total) > 0.9993) * rng.uniform(-0.25, 0.25, total)
    hiss = sosfilt(butter(1, 4000, "highpass", fs=SR, output="sos"), rng.standard_normal(total)) * 0.004
    mix = mix + crackle * 0.3 + hiss
    mix = mix[: int(seconds * SR)]
    # 페이드 인/아웃, 음량 정리
    fi, fo = int(0.6 * SR), int(1.8 * SR)
    mix[:fi] *= np.linspace(0, 1, fi)
    mix[-fo:] *= np.linspace(1, 0, fo)
    mix = np.tanh(mix / (np.abs(mix).max() + 1e-9) * 1.4) * 0.7
    stereo = np.stack([mix, np.roll(mix, int(0.0008 * SR))], axis=1)
    data = (stereo * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path
