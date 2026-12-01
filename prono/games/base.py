"""Base commune à tous les mini-jeux.

Principe : on tire d'abord le vainqueur selon la probabilité du match,
puis on cherche une graine (seed) de simulation qui produit naturellement
ce vainqueur. La physique reste 100 % réelle, seule la graine est choisie :
le « prono » colle donc aux stats du match.

Pour créer un jeu, il suffit d'implémenter :
  - simulate(seed) -> (winner, data) ou (None, None) si la partie est ratée
  - draw_frame(surf, data, idx)       dessine l'image n° idx de la partie
  - leader(data, idx)                 0 / 1 / None : qui mène à cette image
data contient "frames" (une entrée par image), "end_frame" (image où le
vainqueur est connu) et, en option :
  - "banners" : [(image, texte, couleur)] pour les moments de tension ;
  - "sfx" : {image: [(son, équipe, volume)]} pour les bruitages
    (sons : bounce, pop, hit, clash, shatter, tick, finish — voir audio.py). L'habillage (intro, 3-2-1, ralenti final,
résultat) est géré ici, identique pour tous les jeux.
"""
import math
import random
from abc import ABC, abstractmethod

import pygame

from .. import hud
from ..audio import Soundtrack
from ..fixtures import Fixture
from ..palette import Palette
from ..video import FPS, HEIGHT, WIDTH

INTRO_S, COUNTDOWN_S, OUTRO_S = 2.5, 2.4, 3.5


def detect_bounces(prev, balls, gravity, frame_dt, threshold=160.0):
    """Repère les rebonds (changement brusque de vitesse, hors gravité) entre deux images.
    Renvoie (événements sonores, vitesses actuelles à passer à l'appel suivant)."""
    events, now = [], []
    for i, b in enumerate(balls):
        v = (b.velocity.x, b.velocity.y)
        if prev is not None:
            dv = math.hypot(v[0] - prev[i][0] - gravity[0] * frame_dt,
                            v[1] - prev[i][1] - gravity[1] * frame_dt)
            if dv > threshold:
                events.append(("bounce", i, min(1.0, 0.35 + dv / 900)))
        now.append(v)
    return events, now
SLOWMO_S = 1.2
# délai minimal entre deux sons d'un même type (évite la bouillie sonore)
SFX_GAPS = {"bounce": 0.07, "pop": 0.11, "hit": 0.05, "clash": 0.12, "shatter": 0.1}           # les dernières secondes avant la victoire passent au ralenti x0.5


class Game(ABC):
    name = "base"
    subtitle = "Qui va gagner ?"
    max_seed_tries = 300

    def __init__(self, fixture: Fixture, palette: Palette, rng: random.Random):
        self.fixture = fixture
        self.palette = palette
        self.rng = rng

    @abstractmethod
    def simulate(self, seed: int):
        ...

    @abstractmethod
    def draw_frame(self, surf, data, idx: int):
        ...

    def leader(self, data, idx: int):
        return None

    # ------------------------------------------------------------------
    def pick_winner(self) -> int:
        return 0 if self.rng.random() < self.fixture.home_win_prob else 1

    def run(self, writer) -> int:
        target = self.pick_winner()
        # Vainqueur imposé (match saisi à la main) : on cherche plus longtemps
        # et on n'accepte jamais une simulation avec le mauvais vainqueur.
        forced = self.fixture.extra.get("forced_winner") is not None
        fallback = None
        for _ in range(self.max_seed_tries * (3 if forced else 1)):
            winner, data = self.simulate(self.rng.randrange(1_000_000_000))
            if winner is None:
                continue
            if winner == target:
                self.render(data, winner, writer)
                return winner
            fallback = fallback or (winner, data)
        if forced:
            raise RuntimeError(f"{self.name} : aucune simulation trouvée avec le vainqueur demandé, "
                               "relance avec un autre jeu (--game)")
        if fallback is None:
            raise RuntimeError(f"{self.name} : aucune simulation exploitable")
        # Très improbable : on garde une simulation valide même si le vainqueur diffère
        self.render(fallback[1], fallback[0], writer)
        return fallback[0]

    def render(self, data, winner, writer):
        fx_, p = self.fixture, self.palette
        surf = pygame.Surface((WIDTH, HEIGHT))
        end = data["end_frame"]
        last = len(data["frames"]) - 1
        banners = data.get("banners", [])
        sfx = data.get("sfx", {})
        banner_frames = {b[0] for b in banners}
        clock = [0]
        self.soundtrack = st = Soundtrack(random.Random(self.rng.random()))
        now = lambda: clock[0] / FPS

        def frame(idx, leader):
            self.draw_frame(surf, data, idx)
            for b_idx, text, color in banners:
                hud.banner(surf, text, color, (idx - b_idx) / FPS)
            hud.header(surf, fx_, p, leader, clock[0] / FPS)

        def out():
            writer.write(surf)
            clock[0] += 1

        st.add(0.05, "whoosh")
        for f in range(int(INTRO_S * FPS)):
            frame(0, None)
            hud.intro(surf, p, self.subtitle, f, fx_)
            out()
        n = int(COUNTDOWN_S * FPS)
        for f in range(n):
            frame(0, None)
            step = f / n * 3
            if f % (n // 3) == 0:
                st.add(now(), "beep")
            hud.countdown(surf, p, 3 - int(step), step - int(step))
            out()
        st.add(now(), "go")
        slow_from = end - int(SLOWMO_S * FPS)
        for idx in range(last + 1):
            frame(idx, self.leader(data, idx) if idx < end else winner)
            for kind, team, vol in sfx.get(idx, []):
                st.add(now(), kind, team, vol, min_gap=SFX_GAPS.get(kind, 0.06))
            if idx in banner_frames:
                st.add(now(), "whoosh", volume=0.6)
            if idx == end:
                st.add(now(), "finish")
            out()
            if slow_from <= idx <= end:      # ralenti : chaque image est montrée 2 fois
                out()
        st.add(now(), "fanfare")
        for f in range(int(OUTRO_S * FPS)):
            frame(last, winner)
            hud.outro(surf, fx_, p, winner, f)
            out()
        self.duration = now()
