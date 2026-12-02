"""Maakt de 8-bit jingles van De Tribunekat (assets/intro.wav, overgang.wav, outro.wav)."""
import os, wave
import numpy as np

RATE = 22050
HERE = os.path.dirname(os.path.abspath(__file__))
NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def freq(n):
    if n is None:
        return 0.0
    name, octave = n[:-1], int(n[-1])
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave + 1) - 69) / 12)


def pulse(f, dur, duty=0.25, vol=0.25):
    n = int(RATE * dur)
    if f == 0:
        return np.zeros(n)
    t = np.arange(n) / RATE
    w = np.where((t * f) % 1 < duty, 1.0, -1.0) * vol
    env = np.minimum(1, np.arange(n) / (RATE * 0.004))            # zachte aanzet
    env *= np.exp(-3.0 * t / max(dur, 0.05))                       # uitsterven
    return w * env


def triangle(f, dur, vol=0.35):
    n = int(RATE * dur)
    if f == 0:
        return np.zeros(n)
    t = np.arange(n) / RATE
    w = (2 * np.abs(2 * ((t * f) % 1) - 1) - 1) * vol
    env = np.minimum(1, np.arange(n) / (RATE * 0.004)) * np.minimum(1, (n - np.arange(n)) / (RATE * 0.01))
    return w * env


def voice(notes, step, fn):
    return np.concatenate([fn(freq(n), step * l) for n, l in notes])


def mix(*tracks):
    n = max(len(t) for t in tracks)
    out = np.zeros(n)
    for t in tracks:
        out[:len(t)] += t
    # zachte laagdoorlaat zodat het niet te scherp klinkt
    y = np.zeros_like(out); a = 0.35
    for i in range(1, len(out)):
        y[i] = y[i - 1] + a * (out[i] - y[i - 1])
    y /= max(np.abs(y).max(), 1e-6)
    fade = int(RATE * 0.25)
    y[-fade:] *= np.linspace(1, 0, fade)
    return y * 0.8


def save(name, a):
    os.makedirs(os.path.join(HERE, "assets"), exist_ok=True)
    with wave.open(os.path.join(HERE, "assets", name), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


s = 0.13  # één stap
intro_mel = [("C5",1),("E5",1),("G5",1),("C6",2),("G5",1),("A5",1),("B5",1),("C6",1),("E6",3),
             ("D6",1),("C6",1),("G5",2),("C6",4)]
intro_harm = [("E4",2),("G4",2),("E4",2),("G4",2),("F4",2),("A4",2),("G4",2),("E4",6)]
intro_bass = [("C3",4),("A2",4),("F2",4),("G2",4),("C3",4)]
save("intro.wav", mix(voice(intro_mel, s, lambda f, d: pulse(f, d, 0.25, 0.30)),
                      voice(intro_harm, s, lambda f, d: pulse(f, d, 0.5, 0.12)),
                      voice(intro_bass, s, triangle)))

over_mel = [("G5",1),("C6",1),("E6",1),("G6",3)]
over_bass = [("C3",2),("G2",2),("C3",2)]
save("overgang.wav", mix(voice(over_mel, s, lambda f, d: pulse(f, d, 0.25, 0.28)),
                         voice(over_bass, s, triangle)))

outro_mel = [("E6",1),("D6",1),("C6",1),("G5",1),("A5",1),("B5",1),("C6",5)]
outro_bass = [("C3",2),("G2",2),("F2",2),("C3",5)]
save("outro.wav", mix(voice(outro_mel, s, lambda f, d: pulse(f, d, 0.25, 0.28)),
                      voice(outro_bass, s, triangle)))
print("jingles klaar")
