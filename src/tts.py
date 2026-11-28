"""日本語の読み上げ(Open JTalk)、シーンごとの長さ、字幕の元データ、BGM・効果音のミックス。"""
import re
import numpy as np, pyopenjtalk
from fractions import Fraction
from scipy.io import wavfile
from scipy.signal import resample_poly, butter, lfilter

SR = 48000
LEAD, TAIL, GAP = 0.4, 0.9, 0.28
MIN_BY_TYPE = {"hook": 4.5, "bignum": 6.5, "steps": 7.0, "compare": 7.0, "timeline": 7.0, "cta": 6.0,
               "engulf": 9.0, "signal": 7.5, "graph": 8.0, "multiply": 8.0}
# シーンの種類ごとの効果音(シーン進行度 0〜1 の位置)
SFX_BY_TYPE = {"hook": [(0.05, "whoosh")], "bignum": [(0.15, "pop")], "steps": [(.2, "pop"), (.45, "pop"), (.7, "pop")],
               "compare": [(.2, "pop"), (.5, "pop")], "timeline": [(.15, "whoosh")], "cta": [(.2, "chime")],
               "engulf": [(.40, "pop"), (.43, "pop"), (.46, "pop"), (.67, "pop")], "signal": [(.23, "pop"), (.66, "chime")],
               "graph": [(.55, "chime")], "multiply": [(.15, "pop"), (.4, "pop"), (.62, "pop")]}


def synth(text, speed=1.12, half_tone=0.0):
    """half_tone: 音程の調整(半音単位、負で低く)。話す速さ(speed)は保ったまま、声を低く深くする。"""
    p = 2 ** (half_tone / 12.0)
    x, sr = pyopenjtalk.tts(text, speed=speed / p)
    assert sr == SR, f"想定外のサンプルレート: {sr}"
    x = np.asarray(x, dtype=np.float32)
    if np.abs(x).max() > 2:
        x = x / 32768.0
    if abs(half_tone) > 1e-6:
        fr = Fraction(1 / p).limit_denominator(200)
        x = resample_poly(x, fr.numerator, fr.denominator).astype(np.float32)
    return x


def split_sentences(text):
    parts = re.findall(r"[^。!?!?]+[。!?!?]?", text)
    return [p.strip() for p in parts if p.strip()]


def sfx(kind):
    t = np.arange(int(SR * .9)) / SR
    if kind == "pop":
        f = 520 * np.exp(-t * 9) + 200; x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 16); x[int(.25 * SR):] = 0
    elif kind == "chime":
        x = (np.sin(2 * np.pi * 880 * t) + .5 * np.sin(2 * np.pi * 1320 * t) + .25 * np.sin(2 * np.pi * 1760 * t)) * np.exp(-t * 4.5)
    else:
        n = np.random.RandomState(1).randn(len(t)); b, a = butter(2, [300 / (SR / 2), 2400 / (SR / 2)], "band")
        x = lfilter(b, a, n) * np.sin(np.pi * np.clip(t / .6, 0, 1)) ** 2; x[int(.6 * SR):] = 0
    return (x / (np.abs(x).max() or 1) * .5).astype(np.float32)


def bgm(total):
    chords = [[110, 164.8, 220, 261.6, 329.6], [87.3, 130.8, 174.6, 220, 261.6], [130.8, 196, 261.6, 329.6, 392], [98, 146.8, 196, 246.9, 293.7]]
    n = int(total * SR) + SR * 2; out = np.zeros(n, dtype=np.float64); seg = 6.0; i = 0; pos = 0.0
    while pos < total + 2:
        fr = chords[i % 4]; L = int((seg + 2) * SR); t = np.arange(L) / SR
        env = np.sin(np.pi * np.clip(t / (seg + 2), 0, 1)) ** 2
        x = sum(np.sin(2 * np.pi * (f + d) * t) * (1.0 / (k + 1) ** .5) for k, f in enumerate(fr) for d in (-.4, .4))
        x = x * env * (1 + .12 * np.sin(2 * np.pi * .15 * t)); i0 = int(pos * SR)
        seg_len = min(L, n - i0)
        if seg_len > 0: out[i0:i0 + seg_len] += x[:seg_len]
        pos += seg; i += 1
    b, a = butter(2, 1400 / (SR / 2)); out = lfilter(b, a, out); out /= (np.abs(out).max() or 1)
    return (out[:int(total * SR) + SR] * .11).astype(np.float32)


def build(scenes, out_wav, speed=1.12, half_tone=0.0):
    """各シーンを文ごとに読み上げ、(開始, 終了, シーン)の一覧と合計秒数を返す。
    シーン辞書に _subs(字幕: [(開始, 終了, 文)])を書き込む。BGMと効果音もミックスして out_wav に保存。"""
    timeline, clips, sfx_events, t0 = [], [], [], 0.0
    for sc in scenes:
        loc = LEAD; subs = []
        for sent in split_sentences(sc["narration"]):
            x = synth(sent, speed, half_tone); d = len(x) / SR
            subs.append((loc, loc + d, sent)); clips.append((t0 + loc, x)); loc += d + GAP
        dur = max(MIN_BY_TYPE.get(sc["type"], 5.0), loc - GAP + TAIL)
        if sc["type"] == "steps":
            dur = max(dur, 2.0 + 1.6 * len(sc["items"][:5]))
        sc["_subs"] = subs
        for u, kind in SFX_BY_TYPE.get(sc["type"], []):
            sfx_events.append((t0 + .3 + u * (dur - 1.0), kind))
        timeline.append((t0, t0 + dur, sc)); t0 += dur
    n = int(t0 * SR) + SR
    voice = np.zeros(n, dtype=np.float32)
    for st, x in clips:
        i0 = int(st * SR); voice[i0:i0 + len(x)] += x
    for dly, g in ((.045, .16), (.09, .09)):          # ほんのり響きを付ける
        d = int(dly * SR); voice[d:] += g * voice[:-d].copy()
    voice *= .80 / (float(np.abs(voice).max()) or 1.0)
    fx = np.zeros(n, dtype=np.float32)
    for st, kind in sfx_events:
        x = sfx(kind); i0 = int(st * SR); fx[i0:i0 + len(x)] += x[:max(0, n - i0)] * .55
    mix = voice + bgm(t0)[:n] + fx
    mix *= .92 / (float(np.abs(mix).max()) or 1.0)
    wavfile.write(out_wav, SR, (mix * 32767).astype(np.int16))
    return timeline, t0
