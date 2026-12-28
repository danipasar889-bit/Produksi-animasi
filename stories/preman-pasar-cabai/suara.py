from pathlib import Path
from bangku import Suara

S = Suara(Path(__file__).parent)
at, st = S.at, S.st
END = S.N / 48000

t_panas = at(13, "menjerit")
t_rusuh = st[14]

S.bed("ramai.wav", [(0, 0.8), (at(11, "minyak"), 0.25), (t_panas, 0.55), (END, 0.85)], -13)
S.bed("burung.wav", [(0, 0.6), (at(11, "minyak"), 0.15), (t_rusuh, 0.55), (END, 0.6)], -14)
S.bed("angin.wav", [(0, 0.2), (at(11, "minyak"), 0.55), (t_panas, 0.3), (END, 0.25)], -16)
S.bed("api.wav", [(0, 0), (t_panas - 0.1, 0), (t_panas + 0.1, 0.9), (t_rusuh, 0.25), (t_rusuh + 0.5, 0), (END, 0)], -12)
S.tulis([])
