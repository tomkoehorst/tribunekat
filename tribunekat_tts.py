"""Tweetalige TTS voor De Tribunekat, met één stem.
Gebruik: python3 tribunekat_tts.py script.txt uit.wav
Engelse stukken staan tussen {accolades}. De Nederlandse stem spreekt alles uit,
maar de Engelse stukken krijgen Engelse klanken (via de Engelse espeak-uitspraak),
en elke zin wordt in één keer gesynthetiseerd zodat de zinsmelodie doorloopt.
"""
import re, sys, wave, os, json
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


ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
JINGLE_LEVEL = 0.45  # jingles zachter dan de stem


def jingle(name):
    with wave.open(os.path.join(ASSETS, name), "rb") as r:
        a = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16).astype(np.float32) / 32767
        sr = r.getframerate()
    if sr != RATE:
        a = np.interp(np.linspace(0, len(a), int(len(a) * RATE / sr), endpoint=False), np.arange(len(a)), a)
    return a / max(np.abs(a).max(), 1e-6) * JINGLE_LEVEL


def sil(sec):
    return np.zeros(int(RATE * sec), dtype=np.float32)


def main(src, dst):
    """Regels die beginnen met '## ' zijn hoofdstukken: die worden niet uitgesproken,
    krijgen een korte 8-bit overgang en komen in <dst>.chapters.json."""
    text = open(src, encoding="utf-8").read()
    speech, chapters, pos = [], [], 0.0
    intro, over, outro = jingle("intro.wav"), jingle("overgang.wav"), jingle("outro.wav")

    def add(arr, is_speech):
        nonlocal pos
        speech.append((arr, is_speech))
        pos += len(arr) / RATE

    add(intro, False); add(sil(0.4), False)
    first = True
    for line in [l.strip() for l in text.split("\n") if l.strip()]:
        if line.startswith("## "):
            start = 0.0 if first else pos + 0.3
            if not first:
                add(sil(0.3), False); add(over, False); add(sil(0.35), False)
            chapters.append({"startTime": round(start, 2),
                             "title": line[3:].strip().replace("{", "").replace("}", "")})
            first = False
            continue
        for sent in re.split(r"(?<=[.!?])\s+", line):
            add(sentence_audio(sent), True)
            add(sil(0.35), False)
        add(sil(0.25), False)
    add(sil(0.3), False); add(outro, False); add(sil(0.3), False)

    # stem normaliseren, jingles op vast niveau
    peak = max((np.abs(a).max() for a, s in speech if s and len(a)), default=1)
    parts = [(a / peak * 0.92) if s else a for a, s in speech]
    a = np.clip(np.concatenate(parts) * 32767, -32768, 32767).astype(np.int16)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(a.tobytes())
    if chapters:
        base = re.sub(r"\.wav$", "", dst)
        json.dump({"version": "1.2.0", "chapters": chapters},
                  open(base + ".chapters.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
