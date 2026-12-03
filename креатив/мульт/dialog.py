"""Диалог двумя-тремя голосами ElevenLabs → один сплошной голос ролика + слова + кто когда говорит (формат «разоблачение», модули/разоблачение.md).

  python3 -I dialog.py ПАПКА СЦЕНАРИЙ.txt --rol МЫРЗА=<voice_id> --rol САПАР=<voice_id> [--lang ky] [--speed 1.1] [--pauza 0.08] [--fake]
  [--skript МЫРЗА=путь/к/своему/golos.py]   роль озвучивает СВОЙ скрипт голоса (клон автора с зашитыми настройками)
  [--model МЫРЗА=eleven_v3]                  модель роли (по умолчанию eleven_v4). Голосам из Voice Design на ky — eleven_v3:
                                             на v4 они съезжают в казахский акцент (проверено распознаванием 03.12.2026)
  [--stability 0.4]                          живость голосов-персонажей (ниже — эмоциональнее; теги [chuckles] [excited] работают)
  [--tempo 1.1]                              ускорить весь готовый диалог (ffmpeg atempo, тембр не меняется; тайминги пересчитаны).
                                             Норма формата — 124–141 слово в минуту и ≤120 с: eleven_v3 на ky читает ~115 сл./мин
  [--maks 120]                               длиннее N секунд — темп сам поднимается до N (не выше ×1.4)
  [--zanovo 8,14]                            переозвучить только эти реплики; остальные берутся из ПАПКА/golos/_kuski/
                                             (кэш: реплика с тем же текстом, голосом и настройками не озвучивается второй раз)

СЦЕНАРИЙ.txt — реплика на строку: «ИМЯ: текст». Пустые строки и строки с # пропускаются. Имя — как в --rol (регистр не важен).
Каждая реплика озвучивается своим голосом через golos.py навыка montazh (v4; скорость --speed, без неё — его ky ×1.2), потом всё
склеивается с паузой --pauza (паузы у эталона вырезаны: речь сплошная). Роль с --skript идёт через указанный скрипт
(`скрипт ТЕКСТ ПАПКА --voice <voice_id>`, он должен класть ПАПКА/assets/voice.wav и ПАПКА/words.json, как golos.py монтажа):
так клон автора звучит со СВОИМИ настройками (сходство, скорость, без тегов), а не с общими. --speed ставь равной скорости клона,
иначе герои говорят в разном темпе. Результат в ПАПКА/golos/:
  voice.mp3     сплошной голос (громкость −16 LUFS)        words.json   слова [{text,start,end}] — для s_slova и субтитров
  repliki.json  [{n, rol, tekst, start, end}] — кто говорит в каждом месте: по нему ставь "govorit" в plan.json
--fake — без ElevenLabs: тон вместо голоса и равномерные слова (бесплатная прогонка раскладки и сборки).
Ключ ElevenLabs — тот же, что у golos.py. Расход символов пишет golos.py. Проверено вживую 03.12.2026 (клон + голос из библиотеки, ky).
"""
import argparse, json, pathlib, re, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import zavod_obshchee as Z  # noqa: E402


def repliki(f, roli):
    out = []
    for line in pathlib.Path(f).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"([^:]{1,30}):\s*(.+)", line)
        if not m or m.group(1).strip().upper() not in roli:
            sys.exit(f"✗ Строка без роли из --rol: «{line[:60]}». Формат «ИМЯ: текст», роли: {', '.join(roli)}")
        out.append((m.group(1).strip().upper(), m.group(2).strip()))
    if not out:
        sys.exit("✗ В сценарии нет реплик")
    return out


def dlit(f):
    r = subprocess.run([Z.programma("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def ozvuchit(tekst, voice, lang, tmp, fake, skript=None, speed=None, model=None, stability=None):
    """Одна реплика → (wav, слова от 0)."""
    tmp.mkdir(parents=True, exist_ok=True)
    if fake:
        slova = tekst.split()
        d = max(0.8, len(slova) / 2.3)
        wav = tmp / "assets" / "voice.wav"
        wav.parent.mkdir(exist_ok=True)
        subprocess.run([Z.programma("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=220:duration={d:.2f}",
                        "-ar", "48000", "-ac", "2", str(wav)], check=True)
        step = d / len(slova)
        return wav, [{"text": w, "start": round(i * step, 3), "end": round((i + 1) * step - 0.03, 3)} for i, w in enumerate(slova)]
    (tmp / "t.txt").write_text(tekst, encoding="utf-8")
    golos_py = pathlib.Path(skript).expanduser() if skript else Z.MONTAZH / "инструменты" / "golos.py"
    if not golos_py.exists():
        sys.exit(f"✗ Нет {golos_py}" + ("" if skript else ": поставь монтаж (install.py --chasti montazh)"))
    py = Z.venv_bin() / ("python.exe" if Z.WIN else "python")
    cmd = [str(py if py.exists() else sys.executable), "-I", str(golos_py), str(tmp / "t.txt"), str(tmp), "--voice", voice]
    if not skript:  # свой скрипт клона сам знает язык и скорость — ничего ему не навязываем
        cmd += ["--lang", lang] + (["--speed", str(speed)] if speed else []) + (["--model", model] if model else []) + \
               (["--stability", str(stability)] if stability is not None else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not (tmp / "words.json").exists():
        sys.exit(f"✗ golos.py: {(r.stderr or r.stdout).strip()[-400:]}")
    return tmp / "assets" / "voice.wav", json.loads((tmp / "words.json").read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("papka"); ap.add_argument("scenariy")
    ap.add_argument("--rol", action="append", default=[], help="ИМЯ=voice_id (или adam/brian из golos.py)")
    ap.add_argument("--lang", default="ky")
    ap.add_argument("--speed", type=float, default=None, help="скорость голосов монтажа (ky по умолчанию 1.2); ставь как у клона")
    ap.add_argument("--skript", action="append", default=[], help="ИМЯ=путь к своему golos.py (клон автора)")
    ap.add_argument("--model", action="append", default=[], help="ИМЯ=модель ElevenLabs для роли (eleven_v3 / eleven_v4)")
    ap.add_argument("--stability", type=float, default=None)
    ap.add_argument("--tempo", type=float, default=1.0)
    ap.add_argument("--pauza", type=float, default=0.08)
    ap.add_argument("--maks", type=float, default=None)
    ap.add_argument("--zanovo", default="", help="номера реплик через запятую: озвучить заново, остальное из кэша")
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    roli = {}
    for r in a.rol:
        k, _, v = r.partition("=")
        if not k or not v:
            sys.exit(f"✗ --rol «{r}»: нужно ИМЯ=voice_id")
        roli[k.strip().upper()] = v.strip()
    if not roli:
        sys.exit("✗ Нужны роли: --rol МЫРЗА=<voice_id> --rol САПАР=<voice_id>")
    skripty = {}
    for r in a.skript:
        k, _, v = r.partition("=")
        if k.strip().upper() not in roli or not v:
            sys.exit(f"✗ --skript «{r}»: нужно ИМЯ=путь, ИМЯ из --rol")
        skripty[k.strip().upper()] = v.strip()
    modeli = {}
    for r in a.model:
        k, _, v = r.partition("=")
        if k.strip().upper() not in roli or not v:
            sys.exit(f"✗ --model «{r}»: нужно ИМЯ=модель, ИМЯ из --rol")
        modeli[k.strip().upper()] = v.strip()
    rr = repliki(a.scenariy, roli)
    p = pathlib.Path(a.papka)
    (p / "golos").mkdir(parents=True, exist_ok=True)
    ff = Z.programma("ffmpeg")
    words, info, kuski, t = [], [], [], 0.0
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        tishina = td / "pauza.wav"
        subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", f"{a.pauza:.3f}", str(tishina)], check=True)
        zanovo = {int(x) for x in a.zanovo.replace(" ", "").split(",") if x}
        kesh = p / "golos" / "_kuski"
        for n, (rol, tekst) in enumerate(rr, 1):
            meta = {"tekst": tekst, "voice": roli[rol], "lang": a.lang, "skript": skripty.get(rol), "speed": a.speed,
                    "model": modeli.get(rol), "stability": a.stability, "fake": a.fake}
            kd = kesh / f"{n:03d}"
            if n not in zanovo and (kd / "meta.json").exists() and json.loads((kd / "meta.json").read_text(encoding="utf-8")) == meta:
                wav, ww = kd / "voice.wav", json.loads((kd / "words.json").read_text(encoding="utf-8"))
            else:
                wav, ww = ozvuchit(tekst, roli[rol], a.lang, td / f"{n:03d}", a.fake, skripty.get(rol), a.speed, modeli.get(rol), a.stability)
                kd.mkdir(parents=True, exist_ok=True)
                shutil.copy(wav, kd / "voice.wav"); wav = kd / "voice.wav"
                (kd / "words.json").write_text(json.dumps(ww, ensure_ascii=False), encoding="utf-8")
                (kd / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            d = dlit(wav)
            words += [{**w, "start": round(w["start"] + t, 3), "end": round(w["end"] + t, 3)} for w in ww]
            info.append({"n": n, "rol": rol, "tekst": tekst, "start": round(t, 3), "end": round(t + d, 3)})
            kuski += [wav, tishina]
            t += d + a.pauza
            print(f"  {n:>3} {rol}: {d:.1f} с")
        spisok = td / "list.txt"
        spisok.write_text("".join(f"file '{k.as_posix()}'\n" for k in kuski[:-1]), encoding="utf-8")
        sklejka = td / "all.wav"
        subprocess.run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(spisok), "-c", "copy", str(sklejka)], check=True)
        if a.maks and t / a.tempo > a.maks:
            a.tempo = min(1.4, round(t / a.maks + 0.005, 3))
            print(f"  темп поднят до ×{a.tempo}, чтобы уложиться в {a.maks:.0f} с")
        if not 0.8 <= a.tempo <= 1.4:
            sys.exit("✗ --tempo от 0.8 до 1.4")
        subprocess.run([ff, "-y", "-v", "error", "-i", str(sklejka), "-af", f"atempo={a.tempo},loudnorm=I=-16:TP=-1.5:LRA=7", "-ar", "44100", "-b:a", "192k",
                        str(p / "golos" / "voice.mp3")], check=True)
    k = 1 / a.tempo
    words = [{**w, "start": round(w["start"] * k, 3), "end": round(w["end"] * k, 3)} for w in words]
    info = [{**r, "start": round(r["start"] * k, 3), "end": round(r["end"] * k, 3)} for r in info]
    t *= k
    (p / "golos" / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    (p / "golos" / "repliki.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✓ {len(rr)} реплик, {t:.1f} с, {len(words)} слов → {p / 'golos'} (voice.mp3, words.json, repliki.json)")
    if t > 125 and not a.maks:
        print("  ⚠ Длиннее 125 с: у эталона ролики >120 с слабее. Сократи текст.")


if __name__ == "__main__":
    main()
