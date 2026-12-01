"""Rendu complet d'une vidéo : images (pygame → ffmpeg) puis bande-son."""
import os
import time
from pathlib import Path

from .audio import mux, write_wav
from .video import VideoWriter


def make_video(game, path: Path, with_audio: bool = True) -> int:
    """Génère la vidéo du jeu dans `path` et renvoie l'équipe gagnante (0 ou 1).
    Les images sont d'abord écrites sans son, puis la bande-son est ajoutée."""
    path = Path(path)
    silent = path.with_suffix(".silent.mp4")
    writer = VideoWriter(str(silent))
    try:
        winner = game.run(writer)
    finally:
        writer.close()
    if not with_audio:
        silent.replace(path)
        return winner
    wav = path.with_suffix(".wav")
    try:
        t0 = time.time()
        write_wav(game.soundtrack.render(game.duration), str(wav))
        mux(str(silent), str(wav), str(path))
        print(f"  ♪ bande-son ajoutée ({time.time() - t0:.0f}s)")
        silent.unlink()
    except Exception as exc:                      # le son ne doit jamais bloquer la vidéo
        print(f"  ! bande-son impossible ({exc}) : vidéo gardée sans son")
        silent.replace(path)
    finally:
        if wav.exists():
            os.remove(wav)
    return winner
