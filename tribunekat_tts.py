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
Live-fragmenten (commentatorstijl): begin een regel met "LIVE: " (Nederlands,
hoofdstem) of "LIVE-US: " (Engels, Amerikaanse stem TRIBUNEKAT_STEM_LIVE,
standaard en-US-Chirp3-HD-Sadachbia; alleen voor de Bills). Een uitroepteken na
LIVE ("LIVE!: " / "LIVE-US!: ") markeert het scoremoment: 15 dB harder, en het
publiek barst los. Twee uitroeptekens ("LIVE-US!!: TOUCHDOWN BUFFALO!") is de
top ervan: 20 dB harder. Zet de top in een eigen korte regel. Opeenvolgende LIVE-regels vormen één fragment, met een synthetisch
stadionpubliek eronder dat aanzwelt en weer wegzakt.
Emotie per regel: begin een regel met "BLIJ: ", "SPANNING: ", "ZACHT: " of
"STELLIG: " (alleen het tempo verandert mee; de tekst zelf moet de emotie dragen).
Pauzes: [pauze kort], [pauze] of [pauze lang] in de tekst. Tempo: een regel
"TEMPO: 0.95" geldt tot het volgende hoofdstuk (## ). Na het samenvoegen krijgt
de WAV een lichte radio-afwerking (EQ, compressie, subtiele ruimte).
Lukt Google niet, of is TRIBUNEKAT_TTS=piper, dan valt hij terug op de lokale
Piper-stem (/tmp/voice/nl-rdh-medium.onnx).
"""
import re, sys, wave, os, json, io, base64, random
import numpy as np

GOOGLE_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
GOOGLE_VOICE = os.environ.get("TRIBUNEKAT_STEM", "nl-NL-Chirp3-HD-Charon")
GOOGLE_VOICE_B = os.environ.get("TRIBUNEKAT_STEM_B", "nl-NL-Chirp3-HD-Gacrux")
GOOGLE_VOICE_LIVE = os.environ.get("TRIBUNEKAT_STEM_LIVE", "en-US-Chirp3-HD-Sadachbia")
GOOGLE_RATE = 24000


def _xml(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


PAUZES = {"[pauze lang]": 700, "[pauze kort]": 180, "[pauze]": 380}


def google_audio(sent, spreker="A", tempo=1.0):
    """Eén zin via Google TTS; Engelse stukken in <lang>.
    spreker "LIVE": Amerikaanse commentatorstem, hele tekst in het Engels."""
    import requests
    if spreker == "LIVE":
        sent = sent.replace("{", "").replace("}", "")
    ssml = "<speak>"
    for p in re.split(r"(\{[^}]*\})", sent):
        if not p:
            continue
        if p.startswith("{"):
            ssml += '<lang xml:lang="en-US">' + _xml(p[1:-1]) + "</lang>"
        else:
            t = _xml(p)
            for tag, ms in PAUZES.items():
                t = t.replace(tag, f'<break time="{ms}ms"/>')
            ssml += t
    ssml += "</speak>"
    headers = {"Content-Type": "application/json"}
    if os.environ.get("GOOGLE_TTS_API_KEY"):
        headers["X-Goog-Api-Key"] = os.environ["GOOGLE_TTS_API_KEY"]
    body = {"input": {"ssml": ssml},
            "voice": {"languageCode": "en-US", "name": GOOGLE_VOICE_LIVE} if spreker == "LIVE" else
                     {"languageCode": "nl-NL", "name": GOOGLE_VOICE_B if spreker == "B" else GOOGLE_VOICE},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": GOOGLE_RATE}}
    if tempo != 1.0:
        body["audioConfig"]["speakingRate"] = tempo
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


def piper_audio(sent, spreker="A", tempo=1.0):
    for tag in PAUZES:
        sent = sent.replace(tag, ",")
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


# emotie per regel (Chirp kent geen emotie-instelling): (tempofactor, dB)
EMOTIE = {"BLIJ": (1.07, 0.0), "SPANNING": (0.93, 0.0), "ZACHT": (0.95, 0.0), "STELLIG": (1.0, 0.0)}  # volume bewust gelijk (Tom: harder/zachter klonk onnatuurlijk)
LIVE_TEMPO = 1.13   # commentator praat sneller
CROWD_LEVEL = 0.16  # publiek t.o.v. de piek van de stem


def _band(x, lo, hi):
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    X = np.fft.rfft(x)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x))


def crowd(n, rng):
    """Synthetisch stadionpubliek: geroezemoes van veel stemmen, met een juichpiek
    aan het begin die naar een rumoerig niveau wegzakt."""
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    nr = np.random.default_rng(rng.randrange(1 << 30))
    t = np.arange(n) / RATE
    bed = np.zeros(n)
    for _ in range(24):  # losse 'stemmen' met eigen klankkleur en lettergreepritme
        mid = nr.uniform(300, 1800)
        v = _band(nr.standard_normal(n), mid * 0.7, mid * 1.4)
        am = 0.55 + 0.45 * np.sin(2 * np.pi * nr.uniform(2.5, 6) * t + nr.uniform(0, 6.3))
        bed += v * am
    roar = _band(nr.standard_normal(n), 400, 3500)  # brede juichklank
    bed = bed / (np.abs(bed).max() + 1e-9) + 0.8 * roar / (np.abs(roar).max() + 1e-9)
    env = 0.45 + 0.55 * np.exp(-t / 2.5)          # juichpiek -> rumoer
    fade_in = np.clip(t / 0.5, 0, 1)
    fade_out = np.clip((t[-1] - t) / 1.2, 0, 1)
    out = bed * env * fade_in * fade_out
    return (out / (np.abs(out).max() + 1e-9)).astype(np.float32)


# scoremoment: toonhoogte in halve tonen en extra volume in dB (instelbaar)
JUICH_TOON = 2 ** (float(os.environ.get("TRIBUNEKAT_JUICH_HALVE_TONEN", "0")) / 12)
JUICH_DB = {1: float(os.environ.get("TRIBUNEKAT_JUICH_DB", "15")),       # LIVE!:  scoremoment
            2: float(os.environ.get("TRIBUNEKAT_JUICH_TOP_DB", "20"))}  # LIVE!!: de top ervan
stem_piek = [1.0]  # hoogste piek van gewone spraak (zonder juichmomenten)


def juichen(a, niveau=1):
    """Maak een scoremoment uitbundiger: hogere toon (formanten behouden) en harder."""
    import subprocess
    stem_piek[0] = max(stem_piek[0], float(np.abs(a).max()) if len(a) else 0)
    if abs(JUICH_TOON - 1) < 1e-3:
        return a * 10 ** (JUICH_DB[niveau] / 20)
    try:
        out = subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-",
             "-af", f"rubberband=pitch={JUICH_TOON:.4f}:formant=preserved", "-f", "f32le", "-"],
            input=(a / 32767).astype(np.float32).tobytes(), capture_output=True, check=True).stdout
        a = np.frombuffer(out, dtype=np.float32) * 32767
    except Exception as e:
        print(f"toonhoogte niet aangepast ({e})", file=sys.stderr)
    return a * 10 ** (JUICH_DB[niveau] / 20)


def sil(sec):
    return np.zeros(int(RATE * sec), dtype=np.float32)


# radio-afwerking: warmer, voller en iets minder droog (TRIBUNEKAT_AFWERKING=0 om uit te zetten)
AFWERKING = ("highpass=f=70,"
             "equalizer=f=140:t=q:w=1:g=2,"      # warmte
             "equalizer=f=350:t=q:w=1.2:g=-1.5,"  # minder 'doos'
             "equalizer=f=3200:t=q:w=1.5:g=1.5,"  # aanwezigheid/verstaanbaarheid
             "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2,"
             "aecho=0.9:0.9:23|41:0.07|0.04")      # heel subtiele ruimte


def afwerken(pad):
    if os.environ.get("TRIBUNEKAT_AFWERKING", "1") == "0":
        return
    import subprocess, shutil
    if not shutil.which("ffmpeg"):
        return
    tmp = pad + ".tmp.wav"
    try:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", pad, "-af", AFWERKING, tmp], check=True)
        os.replace(tmp, pad)
    except Exception as e:
        print(f"afwerking overgeslagen ({e})", file=sys.stderr)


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
    tempo = 1.0
    live = []  # (taal, juich, tekst) van regels die samen één fragment vormen

    def flush_live():
        if not live:
            return
        stem, juich = [], []  # juich: (begin, eind) in samples van scoremomenten
        n = 0
        for i, (us, hard, l) in enumerate(live):
            if i:
                stem.append(sil(rng.uniform(0.1, 0.22))); n += len(stem[-1])
            for stuk in beurten(l):
                a = sentence_audio(stuk, "LIVE" if us else "A", LIVE_TEMPO)
                if hard:
                    a = juichen(a, hard)
                    juich.append((n, n + len(a)))
                else:
                    stem_piek[0] = max(stem_piek[0], float(np.abs(a).max()) if len(a) else 0)
                stem.append(a); n += len(a)
        stem = np.concatenate(stem)
        voor, na = int(RATE * 0.7), int(RATE * 1.4)
        mix = np.concatenate([np.zeros(voor, np.float32), stem, np.zeros(na, np.float32)])
        env = np.ones(len(mix), np.float32)
        for b, e in juich:  # publiek barst los bij de score en ebt daarna weg
            b += voor; e += voor
            env[b:] = np.maximum(env[b:], 1 + 1.6 * np.exp(-np.arange(len(mix) - b) / (RATE * 3.0)))
            env[max(0, b - int(RATE * 0.4)):b] = np.maximum(env[max(0, b - int(RATE * 0.4)):b], np.linspace(1, 2.2, b - max(0, b - int(RATE * 0.4))))
        mix += crowd(len(mix), rng) * env * CROWD_LEVEL * stem_piek[0]
        add(sil(0.4), False); add(mix, True); add(sil(0.3), False)
        live.clear()

    for line in [l.strip() for l in text.split("\n") if l.strip()]:
        m = re.match(r"^LIVE(-US)?(!{0,2}):\s*", line)
        if m:
            live.append((bool(m.group(1)), len(m.group(2)), line[m.end():]))
            continue
        flush_live()
        mt = re.match(r"^TEMPO:\s*([0-9.,]+)\s*$", line)
        if mt:
            tempo = float(mt.group(1).replace(",", "."))
            continue
        if line.startswith("## "):
            tempo = 1.0
            start = 0.0 if first else pos + 0.3
            if not first:
                add(sil(0.3), False); add(over, False); add(sil(0.35), False)
            chapters.append({"startTime": round(start, 2),
                             "title": line[3:].strip().replace("{", "").replace("}", "")})
            first = False
            continue
        me = re.match(r"^(BLIJ|SPANNING|ZACHT|STELLIG):\s*", line)
        emotie = None
        if me:
            emotie, line = me.group(1), line[me.end():]
        m = re.match(r"^([AB]):\s*", line)
        wissel = False
        if m:
            wissel = spreker != m.group(1)
            spreker, line = m.group(1), line[m.end():]
        if sentence_audio is google_audio:
            # hele beurt in één keer: de stem houdt zelf de zinsmelodie en pauzes vast
            add(sil(rng.uniform(0.12, 0.3) if wissel else rng.uniform(0.2, 0.34)), False)
            for stuk in beurten(line):
                t_emo, g_emo = EMOTIE.get(emotie, (1.0, 0.0))
                a = sentence_audio(stuk, spreker, round(tempo * t_emo, 3)) * 10 ** (g_emo / 20)
                stem_piek[0] = max(stem_piek[0], float(np.abs(a).max()) if len(a) else 0)
                add(a, True)
        else:
            for sent in re.split(r"(?<=[.!?])\s+", line):
                add(sentence_audio(sent, spreker), True)
                add(sil(0.35), False)
            add(sil(0.25), False)
    flush_live()
    add(sil(0.3), False); add(outro, False); add(sil(0.3), False)

    # stem normaliseren, jingles op vast niveau
    # gewone spraak bepaalt het niveau; juichmomenten mogen er hoorbaar boven uitkomen
    peak = max((np.abs(a).max() for a, s in speech if s and len(a)), default=1)
    if stem_piek[0] <= 1.0:  # (Piper-terugval: geen juichadministratie)
        stem_piek[0] = peak
    luidst = peak / stem_piek[0]  # hoeveel de juichmomenten boven de gewone spraak uitsteken
    schaal = 0.92 / max(luidst, 1.0)
    parts = [(a / stem_piek[0] * schaal) if s else a * min(1.0, schaal / 0.92 * 1.0) for a, s in speech]
    a = np.clip(np.concatenate(parts) * 32767, -32768, 32767).astype(np.int16)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(a.tobytes())
    afwerken(dst)
    if chapters:
        base = re.sub(r"\.wav$", "", dst)
        json.dump({"version": "1.2.0", "chapters": chapters},
                  open(base + ".chapters.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
