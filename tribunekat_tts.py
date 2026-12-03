"""Tweetalige TTS voor De Tribunekat, met één stem.
Gebruik: python3 tribunekat_tts.py script.txt uit.wav
Engelse stukken staan tussen {accolades}.

Stem: standaard Google Cloud Text-to-Speech (Nederlandse stem; Engelse stukken
via SSML <lang xml:lang="en-US">). De API-sleutel zet de netwerkproxy van de
omgeving in de header X-Goog-Api-Key; lokaal kan ook GOOGLE_TTS_API_KEY.
Stem kiezen: TRIBUNEKAT_STEM (standaard nl-NL-Chirp3-HD-Charon).
Twee sprekers (gesprek): begin een regel met "A: " of "B: ". A is de hoofdstem
(TRIBUNEKAT_STEM), B de tweede stem (TRIBUNEKAT_STEM_B, standaard
nl-NL-Chirp3-HD-Gacrux). Regels zonder A:/B: spreekt de vorige spreker uit
(aan het begin A). Bij de Piper-terugval spreekt één stem alles uit.
Lukt Google niet, of is TRIBUNEKAT_TTS=piper, dan valt hij terug op de lokale
Piper-stem (/tmp/voice/nl-rdh-medium.onnx).
"""
import re, sys, wave, os, json, io, base64, random
import numpy as np

GOOGLE_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
GOOGLE_VOICE = os.environ.get("TRIBUNEKAT_STEM", "nl-NL-Chirp3-HD-Charon")
GOOGLE_VOICE_B = os.environ.get("TRIBUNEKAT_STEM_B", "nl-NL-Chirp3-HD-Gacrux")
GOOGLE_RATE = 24000


def _xml(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def google_audio(sent, spreker="A"):
    """Eén zin via Google TTS; Engelse stukken in <lang>."""
    import requests
    ssml = "<speak>"
    for p in re.split(r"(\{[^}]*\})", sent):
        if not p:
            continue
        if p.startswith("{"):
            ssml += '<lang xml:lang="en-US">' + _xml(p[1:-1]) + "</lang>"
        else:
            ssml += _xml(p)
    ssml += "</speak>"
    headers = {"Content-Type": "application/json"}
    if os.environ.get("GOOGLE_TTS_API_KEY"):
        headers["X-Goog-Api-Key"] = os.environ["GOOGLE_TTS_API_KEY"]
    body = {"input": {"ssml": ssml},
            "voice": {"languageCode": "nl-NL", "name": GOOGLE_VOICE_B if spreker == "B" else GOOGLE_VOICE},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": GOOGLE_RATE}}
    for poging in range(3):
        r = requests.post(GOOGLE_URL, json=body, headers=headers, timeout=60)
        if r.status_code == 200:
            break
        if r.status_code not in (429, 500, 503) or poging == 2:
            raise RuntimeError(f"Google TTS {r.status_code}: {r.text[:300]}")
    data = base64.b64decode(r.json()["audioContent"])
    with wave.open(io.BytesIO(data), "rb") as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    return a


# ---------- Piper (terugvaloptie) ----------
V = None


def load_piper():
    global V, NL_ESPEAK, KNOWN
    from piper import PiperVoice
    V = PiperVoice.load("/tmp/voice/nl-rdh-medium.onnx")
    NL_ESPEAK = V.config.espeak_voice
    # klanken waar de Nederlandse stem echt op getraind is
    KNOWN = set(" !,.:?abdefhijklmnoprstuvwxyzøŋœɑɔəɛɣɪɵʃʊʋʌʒʲˈˌː\u0303") & set(V.config.phoneme_id_map.keys())
    return V.config.sample_rate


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


def piper_audio(sent, spreker="A"):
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


# ---------- keuze ----------
def kies_stem():
    if os.environ.get("TRIBUNEKAT_TTS", "google") != "piper":
        try:
            google_audio("Test.")
            print(f"Stem: Google {GOOGLE_VOICE}", file=sys.stderr)
            return google_audio, GOOGLE_RATE
        except Exception as e:  # geen sleutel, geen netwerk, ...
            print(f"Google TTS niet bruikbaar ({e}); terugval op Piper", file=sys.stderr)
    rate = load_piper()
    print("Stem: Piper nl-rdh-medium", file=sys.stderr)
    return piper_audio, rate


sentence_audio, RATE = None, 22050


def beurten(line, maxb=4000):
    """Google accepteert max. 5000 bytes per aanroep: knip lange beurten op zinsgrenzen."""
    stukken, cur = [], ""
    for z in re.split(r"(?<=[.!?])\s+", line):
        if cur and len((cur + " " + z).encode()) > maxb:
            stukken.append(cur); cur = z
        else:
            cur = (cur + " " + z).strip()
    if cur:
        stukken.append(cur)
    return stukken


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
    global sentence_audio, RATE
    sentence_audio, RATE = kies_stem()
    text = open(src, encoding="utf-8").read()
    speech, chapters, pos = [], [], 0.0
    intro, over, outro = jingle("intro.wav"), jingle("overgang.wav"), jingle("outro.wav")

    def add(arr, is_speech):
        nonlocal pos
        speech.append((arr, is_speech))
        pos += len(arr) / RATE

    add(intro, False); add(sil(0.4), False)
    first = True
    spreker = "A"
    rng = random.Random(src)  # wisselende, maar herhaalbare pauzes
    for line in [l.strip() for l in text.split("\n") if l.strip()]:
        if line.startswith("## "):
            start = 0.0 if first else pos + 0.3
            if not first:
                add(sil(0.3), False); add(over, False); add(sil(0.35), False)
            chapters.append({"startTime": round(start, 2),
                             "title": line[3:].strip().replace("{", "").replace("}", "")})
            first = False
            continue
        m = re.match(r"^([AB]):\s*", line)
        wissel = False
        if m:
            wissel = spreker != m.group(1)
            spreker, line = m.group(1), line[m.end():]
        if sentence_audio is google_audio:
            # hele beurt in één keer: de stem houdt zelf de zinsmelodie en pauzes vast
            add(sil(rng.uniform(0.12, 0.3) if wissel else rng.uniform(0.35, 0.55)), False)
            for stuk in beurten(line):
                add(sentence_audio(stuk, spreker), True)
        else:
            for sent in re.split(r"(?<=[.!?])\s+", line):
                add(sentence_audio(sent, spreker), True)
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
