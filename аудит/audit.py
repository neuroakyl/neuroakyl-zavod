"""Аудит своего Instagram: рилсы с цифрами → недельный разбор → правки правил завода. Только стандартная библиотека. Mac и Windows.

  py audit.py sbor [--nik НИК] [--rilsov 60] [--da USD] [--fake]   свои рилсы через Apify → <завод>/аудит/reels.json (+ история по дням)
  py audit.py razreshit USD --otvet "да человека дословно"         разрешить сбор по расписанию с потолком USD за запуск
  py audit.py nedelya [--reels файл] [--out папка] [--hit 100000]  разбор недели → <папка>/неделя-ГГГГ-ММ-ДД.md
  py audit.py raspisanie [--den 7] [--chas 9] [--proba]             сбор + разбор раз в неделю (launchd на Mac, Планировщик на Windows)

Почему так (аудит аккаунта автора завода, 11.12.2026, 307 рилсов): без цифр ролики выходят «через раз». Залетает тема про жизнь самого зрителя
(деньги, дом, здоровье, безопасность, обман) и хук, который бьёт по его убеждению; перезалив хита не залетает.
Разбор считает код, «почему» и правки правил пишет Claude по `модули/аудит.md`, правила меняются только после «да» человека.

Формат рилса в reels.json (общий для Apify и ChatPlace): kod, url, data «ГГГГ-ММ-ДД ЧЧ:ММ» (UTC), tema, huk, dlina_s,
prosmotry, laiki, kommenty, format, papka, istoriya {дата: просмотры}, insaity {охват, сохранения, репосты, досмотр, подписки} — если есть.
Деньги: Apify, бесплатный план $5 в месяц; 60 рилсов ≈ $0,16. Без --da или разрешения запуска нет — это в коде.
"""
import argparse, datetime as dt, html, json, pathlib, platform, re, statistics, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "конкуренты"))
import zavod_obshchee as Z  # noqa: E402

PAPKA = Z.zavod() / "аудит"
RAZR = PAPKA / "разрешение.json"
CENA_1000 = 2.60  # apify~instagram-reel-scraper, как в конкуренты/konkurenty.py


def tseli():
    return int(re.sub(r"\D", "", Z.nastroika("Аудит цель просмотров", "")) or 0)


# ---------- сбор ----------
def norm_apify(it):
    t = it.get("timestamp") or ""
    cap = it.get("caption") or ""
    return {"kod": it.get("shortCode") or "", "url": it.get("url") or "",
            "data": t[:16].replace("T", " "), "tema": cap.strip().split("\n")[0][:160], "huk": "",
            "dlina_s": round(it.get("videoDuration") or 0, 1),
            "prosmotry": it.get("videoPlayCount") or it.get("videoViewCount") or 0,
            "laiki": it.get("likesCount"), "kommenty": it.get("commentsCount"), "format": "", "papka": "", "podpis": cap}


def fake_rilsy(n):
    now = dt.datetime.utcnow()
    return [{"shortCode": f"F{i}", "url": f"https://www.instagram.com/reel/F{i}/", "caption": f"Проба {i}: тема про деньги",
             "timestamp": (now - dt.timedelta(hours=12 * i + 30)).strftime("%Y-%m-%dT%H:%M:00.000Z"),
             "videoDuration": 30 + i % 50, "videoPlayCount": 1000 * (1 + (i * 37) % 120), "likesCount": 10 * i, "commentsCount": i}
            for i in range(n)]


def sbor(a):
    nik = (a.nik or Z.nastroika("Instagram", "")).strip().lstrip("@").rstrip("/").split("/")[-1]
    if not nik:
        sys.exit("ник не задан: --nik НИК или строка «- Instagram: ник» в local.md завода")
    smeta = round(max(0.05, a.rilsov * CENA_1000 / 1000), 2)
    potolok = a.da
    if potolok is None and RAZR.exists():
        potolok = json.loads(RAZR.read_text(encoding="utf-8")).get("usd")
    if not a.fake:
        if potolok is None:
            sys.exit(f"смета: {a.rilsov} рилсов ≈ ${smeta}. Запуск только с --da {smeta} после «да» человека "
                     f"(для расписания: razreshit {smeta} --otvet \"…\").")
        if potolok < smeta:
            sys.exit(f"потолок ${potolok} меньше сметы ${smeta}: уменьши --rilsov или подними потолок после «да».")
    if a.fake:
        items = fake_rilsy(a.rilsov)
    else:
        import konkurenty as K
        K.PAPKA = PAPKA  # id запуска и расход — в папке аудита
        items = K.zapusk("sbor", {"username": [nik], "resultsLimit": a.rilsov, "skipPinnedPosts": False}, potolok, f"audit:{nik}")
    PAPKA.mkdir(parents=True, exist_ok=True)
    f = PAPKA / "reels.json"
    staroe = {r["kod"]: r for r in json.loads(f.read_text(encoding="utf-8")).get("reels", [])} if f.exists() else {}
    seg = dt.date.today().isoformat()
    for it in items:
        r = norm_apify(it)
        if not r["kod"]:
            continue
        r["istoriya"] = dict(staroe.get(r["kod"], {}).get("istoriya", {}))
        r["istoriya"][seg] = r["prosmotry"]
        staroe[r["kod"]] = {**staroe.get(r["kod"], {}), **r}
    reels = sorted(staroe.values(), key=lambda r: r["data"], reverse=True)
    f.write_text(json.dumps({"obnovleno": dt.datetime.now().isoformat(timespec="minutes"), "nik": nik, "vsego": len(reels),
                             "reels": reels}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"@{nik}: рилсов в базе {len(reels)} (новых в этом сборе {len(items)}) → {f}")


def razreshit(a):
    if not a.otvet.strip():
        sys.exit("нужен ответ человека дословно: --otvet \"да, до $0.2 в неделю\"")
    PAPKA.mkdir(parents=True, exist_ok=True)
    RAZR.write_text(json.dumps({"usd": a.usd, "otvet": a.otvet.strip(), "data": dt.datetime.now().isoformat(timespec="minutes")},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"разрешено: до ${a.usd} за запуск сбора по расписанию")


# ---------- разбор недели ----------
def vremya(r):
    try:
        return dt.datetime.strptime((r.get("data") or "")[:16].replace("T", " "), "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def med(xs):
    xs = [x for x in xs if x is not None]
    return int(statistics.median(xs)) if xs else 0


def ch(x):
    return f"{x:,}".replace(",", " ") if isinstance(x, (int, float)) else str(x)


INS = [("oxvat", "охват", ("reach",)), ("sohr", "сохр.", ("saved", "saves")), ("rep", "репосты", ("shares", "reposts")),
       ("dosmotr", "ср. досмотр, с", ("ig_reels_avg_watch_time", "avgwatchtime", "avgwatchtimesec", "averagewatchtime", "avg_watch_time")),
       ("polnyi", "досмотр до конца", ("fullwatchrate", "full_watch_rate", "completionrate")),
       ("skip", "пролистали", ("skiprate", "reels_skip_rate", "skip_rate")),
       ("podp", "подписки", ("follows", "followscount", "followers_gained")),
       ("profil", "в профиль", ("profilevisits", "profile_visits"))]


def ins_znach(r, klyuchi):
    """Ключ ищем по последней части имени без регистра: ChatPlace отдаёт метрики вложенно (insta.py их расплющивает)."""
    for k, v in (r.get("insaity") or {}).items():
        if k.split(".")[-1].lower() in klyuchi and isinstance(v, (int, float)):
            return v
    return None


DOLI = ("polnyi", "skip")  # доли 0–1 → проценты


def ins_ch(kod, v):
    if v is None:
        return "—"
    return f"{v * 100:.0f} %" if kod in DOLI else ch(round(v, 1) if isinstance(v, float) else v)


def med_f(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def stroka(r):
    dop = " · ".join(f"{im} {ins_ch(kod, v)}" for kod, im, kl in INS if (v := ins_znach(r, kl)) is not None)
    huk = (r.get("tema") or r.get("huk") or "").replace("\n", " ")[:110]  # первая строка подписи; разбор ChatPlace часто описывает кадр, а не хук
    return (f"| {ch(r.get('prosmotry'))} | {(r.get('data') or '')[:16]} | {r.get('format') or '—'} | {r.get('dlina_s') or '?'} с | "
            f"{huk} | {r.get('papka') or ''} {('· ' + dop) if dop else ''} |")


def nedelya(a):
    f = pathlib.Path(a.reels) if a.reels else PAPKA / "reels.json"
    reels = json.loads(f.read_text(encoding="utf-8"))["reels"]
    hit = a.hit or tseli() or 100_000
    now = dt.datetime.utcnow()
    tv = [(vremya(r), r) for r in reels if vremya(r)]
    okno = lambda ot, do: [r for t, r in tv if dt.timedelta(days=ot) <= now - t < dt.timedelta(days=do)]
    ned = sorted(okno(1, 8), key=lambda r: -(r.get("prosmotry") or 0))      # вышли 1–8 дней назад: у всех есть сутки
    baza = okno(8, 36)                                                       # 4 недели до этого
    mes = okno(1, 31)
    v = lambda rr: [r.get("prosmotry") or 0 for r in rr]
    dolya = lambda rr: f"{sum(1 for x in v(rr) if x >= hit)} из {len(rr)}"
    L = [f"# Аудит недели {dt.date.today():%d.%m.%Y}", "",
         f"Источник: `{f}` (обновлён {json.loads(f.read_text(encoding='utf-8')).get('obnovleno', '?')}). Цель — {ch(hit)} на ролик.",
         "Неделя = рилсы, вышедшие 1–8 дней назад. Пробные рилсы, не показанные подписчикам, в публичных данных не видны.", "",
         "## Итог в цифрах",
         f"- Роликов за неделю: **{len(ned)}** (4 недели до этого: {len(baza)}, в среднем {len(baza) / 4:.0f} в неделю).",
         f"- Медиана недели: **{ch(med(v(ned)))}**, 4 недели до этого: {ch(med(v(baza)))}.",
         f"- ≥{ch(hit)}: неделя {dolya(ned)}, 4 недели до этого {dolya(baza)}.", ""]
    est_ins = any(r.get("insaity") for r in mes)
    L.append("- Приватная статистика (охват, сохранения, репосты, досмотр, подписки): " +
             ("есть — смотри колонку «доп.»" if est_ins else "**нет** — только просмотры, лайки, комменты. Подключить — `модули/аудит.md` §1."))
    if est_ins:
        L.append("- Приватные медианы недели: " + "; ".join(
            f"{im} {ins_ch(kod, med_f([ins_znach(r, kl) for r in ned]))}" for kod, im, kl in INS if any(ins_znach(r, kl) is not None for r in ned)))
    sv = json.loads(f.read_text(encoding="utf-8")).get("insaity_svodka") or {}
    if sv.get("metrics") or sv.get("breakdowns"):
        L += ["", "## Аккаунт за 30 дней (ChatPlace, приватно)", "```", json.dumps({k: sv.get(k) for k in ("metrics", "breakdowns")},
                                                                                     ensure_ascii=False)[:3000], "```"]
    L += ["", "## Ролики недели (лучшие сверху)", "| Просмотры | Дата (UTC) | Формат | Длина | Хук / первая строка | Папка · доп. |",
          "|---|---|---|---|---|---|"] + [stroka(r) for r in ned]
    if not ned:
        L.append("| — | | | | за неделю роликов в профиле нет | |")
    L += ["", "## Срезы за 30 дней (что работает)"]
    po_f = {}
    for r in mes:
        po_f.setdefault(r.get("format") or "без метки", []).append(r.get("prosmotry") or 0)
    L.append("По формату: " + "; ".join(f"{k} — медиана {ch(med(x))} ({len(x)} шт.)" for k, x in sorted(po_f.items(), key=lambda kv: -med(kv[1]))))
    dl = {"<40 с": [], "40–70 с": [], ">70 с": []}
    for r in mes:
        d = r.get("dlina_s") or 0
        dl["<40 с" if d < 40 else ("40–70 с" if d <= 70 else ">70 с")].append(r.get("prosmotry") or 0)
    L.append("По длине: " + "; ".join(f"{k} — {ch(med(x))} ({len(x)})" for k, x in dl.items() if x))
    chas = {}
    for t, r in tv:
        if dt.timedelta(days=1) <= now - t < dt.timedelta(days=31):
            chas.setdefault(f"{t.hour:02d}", []).append(r.get("prosmotry") or 0)
    L.append("По часу выхода (UTC): " + "; ".join(f"{k}ч — {ch(med(x))} ({len(x)})" for k, x in sorted(chas.items())))
    ts = sorted(t for t, r in tv if dt.timedelta(days=1) <= now - t < dt.timedelta(days=8))
    pachki = sum(1 for x, y in zip(ts, ts[1:]) if y - x < dt.timedelta(minutes=10))
    L.append(f"Выложено пачкой (<10 мин между роликами) за неделю: {pachki}.")
    hvost = []
    for r in okno(8, 60):  # старые ролики, которые продолжают набирать: тема живая
        ist = r.get("istoriya") or {}
        dni = sorted(ist)
        if len(dni) >= 2:
            pr = ist[dni[-1]] - ist.get((dt.date.today() - dt.timedelta(days=7)).isoformat(), ist[dni[0]])
            if pr > 0:
                hvost.append((pr, r))
    if hvost:
        L += ["", "## Старые ролики, которые набирают (+ за неделю)"] + \
             [f"- +{ch(p)} — {(r.get('tema') or '')[:90]} ({ch(r.get('prosmotry'))})" for p, r in sorted(hvost, key=lambda x: -x[0])[:5]]
    zh = pathlib.Path(a.out or PAPKA) / "правила-журнал.md"
    if zh.exists():
        L += ["", "## Правки правил прошлых недель (проверить эффект)", zh.read_text(encoding="utf-8")[-2500:]]
    L += ["", "## Для Claude", "Почему залетело и не залетело, 3–5 правок правил — по `модули/аудит.md` §3. Правила меняются только после «да»."]
    out = pathlib.Path(a.out or PAPKA)
    out.mkdir(parents=True, exist_ok=True)
    fo = out / f"неделя-{dt.date.today():%Y-%m-%d}.md"
    fo.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(fo)


# ---------- расписание ----------
def raspisanie(a):
    py = sys.executable
    me = str(pathlib.Path(__file__).resolve())
    if platform.system() == "Darwin":
        plist = pathlib.Path.home() / "Library/LaunchAgents/com.zavod.audit.plist"
        kom = f'"{py}" -I "{me}" sbor && "{py}" -I "{me}" nedelya'
        txt = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.zavod.audit</string>
<key>ProgramArguments</key><array><string>/bin/sh</string><string>-c</string><string>{html.escape(kom, quote=False)}</string></array>
<key>StartCalendarInterval</key><dict><key>Weekday</key><integer>{a.den % 7}</integer><key>Hour</key><integer>{a.chas}</integer><key>Minute</key><integer>0</integer></dict>
<key>StandardOutPath</key><string>{html.escape(str(PAPKA / 'лог.txt'))}</string><key>StandardErrorPath</key><string>{html.escape(str(PAPKA / 'лог.txt'))}</string>
</dict></plist>
"""
        if a.proba:
            print(txt)
            return
        PAPKA.mkdir(parents=True, exist_ok=True)
        plist.write_text(txt, encoding="utf-8")
        subprocess.run(["launchctl", "bootout", f"gui/{subprocess.getoutput('id -u')}", str(plist)], capture_output=True)
        subprocess.run(["launchctl", "bootstrap", f"gui/{subprocess.getoutput('id -u')}", str(plist)], check=True)
        print(f"стоит: каждую неделю, день {a.den} (1 — пн, 7 — вс), {a.chas}:00 → {plist}")
    else:  # Windows (не проверено на живом Windows)
        dni = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][(a.den - 1) % 7]
        kom = f'cmd /c ""{py}" -I "{me}" sbor && "{py}" -I "{me}" nedelya"'
        args = ["schtasks", "/Create", "/F", "/TN", "ZavodAudit", "/SC", "WEEKLY", "/D", dni, "/ST", f"{a.chas:02d}:00", "/TR", kom]
        if a.proba:
            print(" ".join(args))
            return
        subprocess.run(args, check=True)
        print(f"стоит: {dni} {a.chas}:00 (Планировщик заданий, ZavodAudit)")


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("sbor"); x.add_argument("--nik"); x.add_argument("--rilsov", type=int, default=60)
    x.add_argument("--da", type=float); x.add_argument("--fake", action="store_true")
    x = s.add_parser("razreshit"); x.add_argument("usd", type=float); x.add_argument("--otvet", required=True)
    x = s.add_parser("nedelya"); x.add_argument("--reels"); x.add_argument("--out"); x.add_argument("--hit", type=int)
    x = s.add_parser("raspisanie"); x.add_argument("--den", type=int, default=7); x.add_argument("--chas", type=int, default=9)
    x.add_argument("--proba", action="store_true")
    a = p.parse_args()
    {"sbor": sbor, "razreshit": razreshit, "nedelya": nedelya, "raspisanie": raspisanie}[a.cmd](a)


if __name__ == "__main__":
    main()
