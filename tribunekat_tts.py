"""Tweetalige TTS voor De Tribunekat, met één stem.
Gebruik: python3 tribunekat_tts.py script.txt uit.wav
Engelse stukken staan tussen {accolades}. De Nederlandse stem spreekt alles uit,
maar de Engelse stukken krijgen Engelse klanken (via de Engelse espeak-uitspraak),
en elke zin wordt in één keer gesynthetiseerd zodat de zinsmelodie doorloopt.
"""
import re, sys, wave
import numpy as np
from piper import PiperVoice

V = PiperVoice.load("/tmp/voice/nl-rdh-medium.onnx")
NL_ESPEAK = V.config.espeak_voice
ID_MAP = set(V.config.phoneme_id_map.keys())
# klanken waar de Nederlandse stem echt op getraind is
KNOWN = set(" !,.:?abdefhijklmnoprstuvwxyzøŋœɑɔəɛɣɪɵʃʊʋʌʒʲˈˌː\u0303") & ID_MAP
RATE = V.config.sample_rate
# Engelse klanken die de NL-stem niet kent -> dichtstbijzijnde klank
MAP = {"æ": "ɛ", "ð": "d", "ɐ": "ə", "ɚ": "ər", "ɝ": "ər", "ɜ": "ø", "ɡ": "ɣ", "ɹ": "r", "ɾ": "d", "θ": "t", "ᵻ": "ɪ", "ɒ": "ɔ", "ɫ": "l", "ʔ": ""}


def phon(text, english):
    V.config.espeak_voice = "en-us" if english else NL_ESPEAK
    try:
        sents = V.phonemize(text)
    finally:
        V.config.espeak_voice = NL_ESPEAK
    out = []
    for s in sents:
        for ph in s:
            if ph in KNOWN:
                out.append(ph)
            elif ph in MAP:
                out.extend(c for c in MAP[ph] if c in KNOWN)
    if english:
        out = slow_down(out)
    return out


VOWELS = set("aeiouyɑɔəɛɪʊʌøœɵ")


def slow_down(phs):
    """Engelse woorden iets trager: rek klinkers op (ː) waar dat nog niet zo is."""
    res = []
    for i, ph in enumerate(phs):
        res.append(ph)
        nxt = phs[i + 1] if i + 1 < len(phs) else ""
        if ph in VOWELS and nxt not in VOWELS and nxt != "ː":
            res.append("ː")
    return res


def sentence_audio(sent):
    phs = []
    for p in re.split(r"(\{[^}]*\})", sent):
        if not p.strip():
            if phs and p:
                phs.append(" ")
            continue
        eng = p.startswith("{")
        seg = phon(p[1:-1] if eng else p, eng)
        if phs and phs[-1] != " " and seg:
            phs.append(" ")
        phs.extend(seg)
    if not phs:
        return np.zeros(0, dtype=np.float32)
    ids = V.phonemes_to_ids(phs)
    a = V.phoneme_ids_to_audio(ids)
    a = np.asarray(a, dtype=np.float32)
    if np.abs(a).max() <= 1.5:
        a = a * 32767
    return a


def main(src, dst):
    text = open(src, encoding="utf-8").read()
    out = []
    for para in [p.strip() for p in text.split("\n") if p.strip()]:
        for sent in re.split(r"(?<=[.!?])\s+", para):
            out.append(sentence_audio(sent))
            out.append(np.zeros(int(RATE * 0.35), dtype=np.float32))
        out.append(np.zeros(int(RATE * 0.25), dtype=np.float32))
    a = np.concatenate(out)
    a = np.clip(a / max(np.abs(a).max(), 1) * 30000, -32768, 32767).astype(np.int16)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(a.tobytes())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
