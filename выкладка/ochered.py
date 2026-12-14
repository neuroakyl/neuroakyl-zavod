#!/usr/bin/env python3
"""Очередь автовыкладки: одобренные ролики выходят сами в заданный час (TikTok, YouTube Shorts, Instagram — через Buffer).

  python3 -I ochered.py dobav РОЛИК.mp4 --text подпись.txt --otvet "слова автора" [--kanaly tiktok,youtube] [--ai] [--title "..."] [--zapas]
                                               --zapas — старый хит: выйдет, когда новых роликов в очереди нет
  python3 -I ochered.py spisok                 что ждёт, что вышло, что не вышло
  python3 -I ochered.py ubrat НОМЕР            снять с очереди
  python3 -I ochered.py vypusk [--proba]       выпустить следующий (это делает расписание); --proba — без сети, только показать
  python3 -I ochered.py raspisanie 19:00       каждый день в это время; несколько: 12:00,19:00. --proba — показать, не ставить
  python3 -I ochered.py stop                   снять расписание

Правила в коде: без слов автора (--otvet) ролик в очередь не встаёт; за один запуск выходит один ролик; в сутки — не больше числа
времён в расписании; площадка, где ролик уже вышел, второй раз не трогается; три неудачи подряд — ролик отложен, автор видит уведомление.
Расписание — для Mac: в этот час он включён или проснётся позже в тот же день, launchd запускает пропущенное после сна.
На Windows очередь та же, а vypusk запускается руками или Планировщиком заданий. Данные — Projects/завод/автовыкладка."""
import argparse, datetime, html, json, os, pathlib, platform, re, shutil, subprocess, sys

ZAVOD = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ZAVOD))
import zavod_obshchee as Z

PAPKA = Z.zavod() / "автовыкладка"
OCH = PAPKA / "ochered.json"
VID = PAPKA / "ролики"
PLIST = pathlib.Path.home() / "Library" / "LaunchAgents" / "com.zavod.ochered.plist"
KANALY = ("tiktok", "youtube", "instagram")
ZHDET, VYSHEL, OTLOZHEN = "ждёт", "вышел", "отложен"


def chitat():
    return json.loads(OCH.read_text(encoding="utf-8")) if OCH.exists() else {"vremya": [], "roliki": []}


def pisat(d):
    PAPKA.mkdir(parents=True, exist_ok=True)
    tmp = OCH.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, OCH)


def skazat(text):
    print(text)
    if platform.system() == "Darwin" and not os.environ.get("ZAVOD_TIHO"):
        subprocess.run(["osascript", "-e", "on run a", "-e", 'display notification (item 1 of a) with title "Контент-завод"', "-e", "end run", text],
                       capture_output=True)


def dobav(a):
    v = pathlib.Path(a.video).expanduser()
    t = pathlib.Path(a.text).expanduser()
    if not v.is_file() or v.stat().st_size < 100_000:
        sys.exit(f"✗ ролика нет или он пустой: {v}")
    if not t.is_file() or not t.read_text(encoding="utf-8").strip():
        sys.exit(f"✗ нет подписи: {t}")
    if len((a.otvet or "").strip()) < 2:
        sys.exit("✗ сначала покажи ролик автору. В --otvet — его слова дословно, например «да, выкладывай»")
    kan = [k.strip() for k in a.kanaly.split(",") if k.strip()]
    chuzhie = [k for k in kan if k not in KANALY]
    if chuzhie or not kan:
        sys.exit(f"✗ не знаю площадку: {', '.join(chuzhie) or '—'}. Есть: {', '.join(KANALY)}")
    d = chitat()
    n = max([r["n"] for r in d["roliki"]] + [0]) + 1
    VID.mkdir(parents=True, exist_ok=True)
    vv, tt = VID / f"{n:03d}{v.suffix.lower()}", VID / f"{n:03d}.txt"
    shutil.copy2(v, vv); shutil.copy2(t, tt)
    nazv = a.title or t.read_text(encoding="utf-8").strip().splitlines()[0][:90]
    d["roliki"].append({"n": n, "nazvanie": nazv, "kanaly": {k: "" for k in kan}, "ai": a.ai, "zapas": a.zapas, "otvet": a.otvet.strip(),
                        "status": ZHDET, "oshibok": 0, "dobavlen": f"{datetime.datetime.now():%Y-%m-%d %H:%M}"})
    pisat(d)
    vperedi = sum(r["status"] == ZHDET and (a.zapas or not r.get("zapas")) for r in d["roliki"]) - 1
    print(f"✓ №{n} в очереди ({', '.join(kan)}), перед ним {vperedi}" + ("" if d["vremya"] else ". Расписания ещё нет: raspisanie 19:00"))


def spisok(_):
    d = chitat()
    print("расписание:", ", ".join(d["vremya"]) or "не стоит")
    for r in d["roliki"][-30:]:
        print(f"№{r['n']} {r['status']}{' (запас)' if r.get('zapas') else ''} · {r['nazvanie']} · " + ", ".join(f"{k}: {u or '—'}" for k, u in r["kanaly"].items()))
    if not d["roliki"]:
        print("очередь пустая")


def ubrat(a):
    d = chitat()
    r = next((x for x in d["roliki"] if x["n"] == a.nomer), None)
    if not r:
        sys.exit(f"✗ №{a.nomer} нет")
    if r["status"] == VYSHEL:
        sys.exit(f"✗ №{a.nomer} уже вышел, удалять надо на площадке")
    r["status"] = OTLOZHEN; pisat(d); print(f"✓ №{a.nomer} снят с очереди")


def vypusk(a):
    d = chitat(); seg = f"{datetime.date.today():%Y-%m-%d}"
    if not a.proba and sum((r.get("vyshel") or "").startswith(seg) for r in d["roliki"]) >= max(1, len(d["vremya"])):
        print("на сегодня всё уже вышло"); return
    zhdut = [x for x in d["roliki"] if x["status"] == ZHDET]
    r = next((x for x in zhdut if not x.get("zapas")), next(iter(zhdut), None))  # новое вперёд, запас — когда нового нет
    if not r:
        skazat("Очередь пустая: сегодня нечего выкладывать"); return
    video = next(VID.glob(f"{r['n']:03d}.[mM]*"), None); text = VID / f"{r['n']:03d}.txt"
    if not video:
        r["status"] = OTLOZHEN; pisat(d); skazat(f"Ролик №{r['n']} пропал из папки, отложил"); return
    plohie = []
    for k, uzhe in r["kanaly"].items():
        if uzhe:
            continue
        kom = [sys.executable, "-I", str(ZAVOD / "выкладка" / "vykladka.py"), "post", str(video), "--text", str(text), "--kanal", k, "--title", r["nazvanie"]]
        if r["ai"]:
            kom.append("--ai")
        if a.proba:
            print("проба:", k, "←", video.name, "·", r["nazvanie"]); continue
        o = subprocess.run(kom, capture_output=True, text=True, timeout=2400)
        m = re.search(r"вышел:\s*(\S+)", o.stdout)
        if o.returncode == 0 and m:
            r["kanaly"][k] = m[1]; pisat(d)
        elif "за 20 минут" in o.stderr:  # Buffer пост принял, ссылки ещё нет: повтор дал бы дубль
            r["kanaly"][k] = "принят, ссылку смотри в Buffer"; pisat(d)
        else:
            plohie.append(f"{k}: {(o.stderr or o.stdout).strip().splitlines()[-1][:160] if (o.stderr or o.stdout).strip() else 'нет ответа'}")
    if a.proba:
        return
    if not plohie:
        r["status"] = VYSHEL; r["vyshel"] = f"{datetime.datetime.now():%Y-%m-%d %H:%M}"; pisat(d)
        ost = sum(x["status"] == ZHDET for x in d["roliki"])
        skazat(f"Вышел ролик №{r['n']}: {r['nazvanie']}. В очереди ещё {ost}" + (". Пора добавить" if ost < 3 else ""))
    else:
        r["oshibok"] += 1
        if r["oshibok"] >= 3:
            r["status"] = OTLOZHEN
        pisat(d); skazat(f"Ролик №{r['n']} не вышел. " + "; ".join(plohie)); sys.exit(1)


def raspisanie(a):
    vr = [v.strip() for v in a.vremya.split(",") if v.strip()]
    for v in vr:
        if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", v):
            sys.exit(f"✗ не понял время: {v}. Пример: 12:00,19:00")
    if platform.system() != "Darwin":
        sys.exit("✗ расписание сделано для Mac. На Windows: Планировщик заданий → ежедневно → "
                 f"{sys.executable} -I \"{pathlib.Path(__file__).resolve()}\" vypusk")
    chasy = "".join(f"<dict><key>Hour</key><integer>{int(v.split(':')[0])}</integer><key>Minute</key><integer>{int(v.split(':')[1])}</integer></dict>" for v in vr)
    me, log = str(pathlib.Path(__file__).resolve()), str(PAPKA / "лог.txt")
    arg = "".join(f"<string>{html.escape(x, quote=False)}</string>" for x in (sys.executable, "-I", me, "vypusk"))
    txt = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.zavod.ochered</string>
<key>ProgramArguments</key><array>{arg}</array>
<key>StartCalendarInterval</key><array>{chasy}</array>
<key>StandardOutPath</key><string>{html.escape(log)}</string><key>StandardErrorPath</key><string>{html.escape(log)}</string>
</dict></plist>
"""
    if a.proba:
        print(txt); return
    d = chitat(); d["vremya"] = vr; pisat(d)
    PLIST.parent.mkdir(parents=True, exist_ok=True); PLIST.write_text(txt, encoding="utf-8")
    uid = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", uid, str(PLIST)], capture_output=True)
    subprocess.run(["launchctl", "bootstrap", uid, str(PLIST)], check=True)
    print(f"✓ стоит: каждый день в {', '.join(vr)}, по одному ролику")


def stop(_):
    if PLIST.exists():
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True); PLIST.unlink()
    d = chitat(); d["vremya"] = []; pisat(d); print("✓ расписание снято, очередь на месте")


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
s = p.add_subparsers(dest="kom", required=True)
q = s.add_parser("dobav"); q.add_argument("video"); q.add_argument("--text", required=True); q.add_argument("--otvet", default=""); q.add_argument("--kanaly", default="tiktok,youtube")
q.add_argument("--ai", action="store_true"); q.add_argument("--zapas", action="store_true"); q.add_argument("--title"); q.set_defaults(f=dobav)
s.add_parser("spisok").set_defaults(f=spisok); s.add_parser("stop").set_defaults(f=stop)
q = s.add_parser("ubrat"); q.add_argument("nomer", type=int); q.set_defaults(f=ubrat)
q = s.add_parser("vypusk"); q.add_argument("--proba", action="store_true"); q.set_defaults(f=vypusk)
q = s.add_parser("raspisanie"); q.add_argument("vremya"); q.add_argument("--proba", action="store_true"); q.set_defaults(f=raspisanie)
A = p.parse_args(); A.f(A)
