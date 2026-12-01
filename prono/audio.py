"""Bande-son des vidéos : musique de fond + bruitages, entièrement synthétisés.

Aucun fichier audio externe (donc aucun souci de droits) : tout est généré
avec numpy. Les jeux déclarent des événements sonores (« bounce », « hit »,
« clash »…) ; le mixeur les place sur la timeline, ajoute la musique et
écrit un WAV que ffmpeg ajoute à la vidéo.

Les rebonds jouent des notes de la gamme de la musique, en montant :
le jeu devient une petite mélodie (effet « satisfying » des vidéos virales).
"""
import random
import subprocess
import wave
from functools import lru_cache

import numpy as np

SR = 44100
MUSIC_VOLUME = 0.22
SFX_VOLUME = 0.55

# Gammes pentatoniques mineures (en demi-tons depuis la tonique)
PENTA = [0, 3, 5, 7, 10]
# Progressions d'accords (degrés en demi-tons, mineur/majeur)
PROGRESSIONS = [
    [(0, "m"), (8, "M"), (3, "M"), (10, "M")],     # i - VI - III - VII
    [(0, "m"), (5, "m"), (8, "M"), (7, "M")],      # i - iv - VI - V
    [(0, "m"), (10, "M"), (8, "M"), (10, "M")],    # i - VII - VI - VII
]


def midi_hz(n: float) -> float:
    return 440.0 * 2 ** ((n - 69) / 12)


def _t(dur):
    return np.arange(int(dur * SR)) / SR


def _env(n, attack=0.002, decay=0.15):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay)


def _lowpass(x, k):
    if k <= 1:
        return x
    return np.convolve(x, np.ones(k) / k, mode="same")


def _noise(n, seed=0):
    return np.random.default_rng(seed).uniform(-1, 1, n)


# ------------------------------------------------------------------ bruitages
@lru_cache(maxsize=256)
def bounce(note: int):
    """Petit son de marimba : sinus + harmonique, attaque nette."""
    t = _t(0.35)
    f = midi_hz(note)
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.03)
    return x * _env(len(t), 0.001, 0.12) * 0.8


@lru_cache(maxsize=16)
def pop(note: int):
    t = _t(0.12)
    f = midi_hz(note)
    sweep = f * (1 + 0.6 * np.exp(-t / 0.01))
    x = np.sin(2 * np.pi * np.cumsum(sweep) / SR)
    return x * _env(len(t), 0.001, 0.04) * 0.6


@lru_cache(maxsize=4)
def hit():
    t = _t(0.35)
    thump = np.sin(2 * np.pi * np.cumsum(140 * np.exp(-t / 0.05) + 50) / SR) * _env(len(t), 0.001, 0.12)
    crack = _lowpass(_noise(len(t), 1), 3) * _env(len(t), 0.0005, 0.03)
    return 0.9 * thump + 0.6 * crack


@lru_cache(maxsize=4)
def clash():
    t = _t(0.6)
    x = sum(np.sin(2 * np.pi * f * t) * a for f, a in
            ((1870, 0.5), (2930, 0.35), (4410, 0.25), (6120, 0.15)))
    x = x * _env(len(t), 0.001, 0.18) + 0.5 * _noise(len(t), 2) * _env(len(t), 0.0005, 0.02)
    return x * 0.6


@lru_cache(maxsize=4)
def shatter():
    t = _t(0.8)
    n = len(t)
    noise = np.diff(_noise(n + 1, 3)) * _env(n, 0.001, 0.15)
    rng = random.Random(4)
    pings = sum(np.sin(2 * np.pi * rng.uniform(2500, 6000) * t) * _env(n, 0.001, rng.uniform(0.05, 0.2))
                for _ in range(6))
    return 0.5 * noise + 0.25 * pings


@lru_cache(maxsize=4)
def whoosh(dur=0.5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    shape = np.sin(np.pi * t / dur) ** 2
    return _lowpass(_noise(n, 5), 12) * shape * 1.6


@lru_cache(maxsize=8)
def beep(note: int, dur=0.18):
    t = _t(dur)
    f = midi_hz(note)
    x = np.sign(np.sin(2 * np.pi * f * t)) * 0.3 + np.sin(2 * np.pi * f * t) * 0.7
    return _lowpass(x, 4) * _env(len(t), 0.002, dur / 2.5) * 0.7


@lru_cache(maxsize=4)
def tick():
    t = _t(0.06)
    return np.sin(2 * np.pi * 1800 * t) * _env(len(t), 0.0005, 0.012) * 0.6


@lru_cache(maxsize=8)
def fanfare(root: int):
    """Arpège montant puis accord tenu (écran de victoire)."""
    out = np.zeros(int(2.2 * SR))
    notes = [root, root + 4, root + 7, root + 12]
    for i, n in enumerate(notes):
        start = int(i * 0.11 * SR)
        t = _t(0.5 if i < 3 else 1.8)
        f = midi_hz(n)
        tone = sum(np.sin(2 * np.pi * f * k * t) / k for k in (1, 2, 3, 4))
        seg = tone * _env(len(t), 0.005, 0.25 if i < 3 else 0.9) * 0.35
        out[start:start + len(seg)] += seg[: len(out) - start]
    return out


@lru_cache(maxsize=4)
def finish():
    """Gros impact + cymbale (fin de partie)."""
    t = _t(1.6)
    boom = np.sin(2 * np.pi * np.cumsum(90 * np.exp(-t / 0.08) + 40) / SR) * _env(len(t), 0.001, 0.35)
    cym = np.diff(_noise(len(t) + 1, 6)) * _env(len(t), 0.001, 0.5) * 0.35
    return boom + cym


# ------------------------------------------------------------------ musique
def music(duration: float, rng: random.Random, root: int) -> np.ndarray:
    """Boucle électro simple : kick, charleston, basse, nappe, sur 4 accords."""
    bpm = rng.choice([110, 115, 120, 124, 128])
    prog = rng.choice(PROGRESSIONS)
    beat = 60 / bpm
    bar_n = int(4 * beat * SR)
    loop = np.zeros(bar_n * 4)
    tk = _t(0.3)
    kick = np.sin(2 * np.pi * np.cumsum(110 * np.exp(-tk / 0.04) + 45) / SR) * _env(len(tk), 0.001, 0.12)
    th = _t(0.05)
    hat = np.diff(_noise(len(th) + 1, 7)) * _env(len(th), 0.0005, 0.012) * 0.25
    duck = np.ones(bar_n * 4)
    for b, (deg, quality) in enumerate(prog):
        base = b * bar_n
        third = 3 if quality == "m" else 4
        chord = [root + deg, root + deg + third, root + deg + 7]
        # nappe (pad) douce sur toute la mesure
        tp = _t(4 * beat)
        pad = sum(np.sin(2 * np.pi * midi_hz(n + 12) * tp) + 0.3 * np.sin(2 * np.pi * midi_hz(n + 24) * tp)
                  for n in chord) * 0.06
        pad *= np.minimum(1, tp / 0.3) * np.minimum(1, (4 * beat - tp) / 0.3)
        pad = pad[:bar_n]
        loop[base:base + len(pad)] += pad
        for q in range(4):
            s = base + int(q * beat * SR)
            loop[s:s + len(kick)] += kick[: len(loop) - s] * 0.9
            duck[s:s + int(0.18 * SR)] = np.linspace(0.35, 1, int(0.18 * SR))[: len(duck) - s]
            h = s + int(beat / 2 * SR)
            loop[h:h + len(hat)] += hat[: len(loop) - h]
            # basse : croches sur la fondamentale
            for e in range(2):
                bs = s + int(e * beat / 2 * SR)
                tb = _t(beat / 2 * 0.9)
                f = midi_hz(root + deg - 12)
                bass = (np.sign(np.sin(2 * np.pi * f * tb)) * 0.5 + np.sin(2 * np.pi * f * tb))
                bass = _lowpass(bass, 18) * _env(len(tb), 0.004, beat / 3) * 0.28
                loop[bs:bs + len(bass)] += bass[: len(loop) - bs]
    loop *= np.where(duck < 1, np.maximum(duck, 0.6), 1)   # « pompe » légère sur le kick
    reps = int(np.ceil(duration * SR / len(loop))) + 1
    track = np.tile(loop, reps)[: int(duration * SR)]
    fade = int(1.5 * SR)
    track[-fade:] *= np.linspace(1, 0, fade)
    track[: int(0.5 * SR)] *= np.linspace(0, 1, int(0.5 * SR))
    return track


# ------------------------------------------------------------------ mixeur
class Soundtrack:
    """Timeline sonore d'une vidéo. Les jeux y ajoutent des événements."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.root = rng.choice([45, 47, 48, 50, 52, 53])        # tonique (La2 … Fa3)
        self.events: list[tuple[float, str, dict]] = []
        self._melody = [0, 0]                                   # position dans la gamme par équipe
        self._last = {}

    def add(self, t: float, kind: str, team: int | None = None, volume: float = 1.0,
            min_gap: float = 0.0):
        """min_gap : délai minimal entre deux sons du même type (et de la même équipe)."""
        key = (kind, team)
        if min_gap and t - self._last.get(key, -99) < min_gap:
            return
        self._last[key] = t
        self.events.append((t, kind, {"team": team, "volume": volume}))

    def _note(self, team):
        """Note suivante de la mélodie (gamme pentatonique, montante, une octave par équipe)."""
        i = self._melody[team or 0]
        self._melody[team or 0] = (i + 1) % 10
        octave, deg = divmod(i, 5)
        return self.root + 24 + (12 if team == 1 else 0) + PENTA[deg] + 12 * (octave % 2)

    def render(self, duration: float) -> np.ndarray:
        n = int(duration * SR) + SR
        mix = music(duration + 1, self.rng, self.root) * MUSIC_VOLUME
        mix = np.pad(mix, (0, max(0, n - len(mix))))[:n]
        sfx = np.zeros(n)
        for t, kind, kw in sorted(self.events, key=lambda e: e[0]):
            team, vol = kw["team"], kw["volume"]
            if kind == "bounce":
                s = bounce(self._note(team))
            elif kind == "pop":
                s = pop(self.root + 36 + (7 if team == 1 else 0))
            elif kind == "hit":
                s = hit()
            elif kind == "clash":
                s = clash()
            elif kind == "shatter":
                s = shatter()
            elif kind == "whoosh":
                s = whoosh()
            elif kind == "beep":
                s = beep(self.root + 36)
            elif kind == "go":
                s = beep(self.root + 48, 0.45)
            elif kind == "tick":
                s = tick()
            elif kind == "finish":
                s = finish()
            elif kind == "fanfare":
                s = fanfare(self.root + 24)
            else:
                continue
            i = int(t * SR)
            if i >= n:
                continue
            seg = s[: n - i] * vol
            sfx[i:i + len(seg)] += seg
        out = mix + sfx * SFX_VOLUME
        out = np.tanh(out * 1.2) / np.tanh(1.2)                 # limiteur doux
        peak = np.max(np.abs(out)) or 1
        return (out / peak * 0.89)[: int(duration * SR)]


def write_wav(samples: np.ndarray, path: str):
    data = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def mux(video_path: str, wav_path: str, out_path: str):
    """Ajoute la bande-son à la vidéo (vidéo copiée telle quelle, audio en AAC).
    Le volume est normalisé à -14 LUFS, le niveau habituel de TikTok et YouTube."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_path, "-i", wav_path,
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", out_path], check=True)
