#!/usr/bin/env python3
"""Живая проверка ключей: каждый сервис спрашивается по-настоящему. Денег не тратит, сами ключи не показывает.

  py klyuchi.py                все ключи завода
  py klyuchi.py gemini kie     только эти: kie, elevenlabs, auphonic, gemini, pixabay, apify, buffer, telegram, akkaunt

Ключи лежат в ~/.claude/.env, по одному на строку: ИМЯ=ключ. Claude этот файл не читает, человек вставляет сам.
✓ работает · ! ещё не вставлен · ✗ вставлен, но не работает (рядом — что сделать)
proverka.py смотрит только «есть строка или нет»; здесь видно, живой ли ключ, хватает ли прав и сколько осталось.
"""
import json, os, pathlib, ssl, subprocess, sys, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import zavod_obshchee as Z

BAZY = json.loads(os.environ.get("KLYUCHI_TEST", "{}"))  # только для теста завода: адреса поддельных серверов


def sprosit(servis, adres, golova=None):
    """(код ответа, данные). 0 — нет связи, -1 — система не доверяет сертификату."""
    adres = BAZY[servis] + adres if servis in BAZY else adres
    z = urllib.request.Request(adres, headers={"User-Agent": "zavod-klyuchi", **(golova or {})})
    try:
        with urllib.request.urlopen(z, timeout=25) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except ssl.SSLError:
        return -1, {}
    except (urllib.error.URLError, OSError) as e:
        return (-1 if "CERTIFICATE" in str(e) else 0), {}
    except ValueError:
        return 500, {}


def ne_klyuch(kod):
    """Не ключ виноват: сеть, сертификат, лимит, поломка сервиса. Пусто — виноват ключ."""
    return {0: "нет связи с сервисом: проверь интернет или VPN и запусти ещё раз",
            -1: "система не доверяет сертификату: запусти через Python из навыка montazh (.venv)",
            429: "ключ живой, но лимит на сейчас кончился: попробуй через минуту",
            }.get(kod, f"сервис ответил кодом {kod}: попробуй через пару минут" if kod >= 500 else "")


def kie(k):
    kod, d = sprosit("kie", "https://api.kie.ai/api/v1/chat/credit", {"Authorization": "Bearer " + k})
    if kod == 200 and d.get("code") == 200:
        n = d.get("data") or 0
        return True, f"отвечает, на балансе {n} кредитов" + ("" if n else " — пополни, иначе кадры и клипы не сделаются")
    return False, ne_klyuch(kod) or "ключ неверный: создай новый на kie.ai, раздел API Key"


def pixabay(k):
    kod, d = sprosit("pixabay", "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": k, "q": "city", "per_page": 3}))
    return (True, "бесплатные видео открыты") if kod == 200 else (False, ne_klyuch(kod) or "ключ неверный: войди на pixabay.com и скопируй его заново со страницы pixabay.com/api/docs")


def gemini(k):
    kod, d = sprosit("gemini", "https://generativelanguage.googleapis.com/v1beta/models?pageSize=5", {"x-goog-api-key": k})
    return (True, "отвечает") if kod == 200 else (False, ne_klyuch(kod) or "ключ неверный или отключён: создай новый на aistudio.google.com/apikey")


def elevenlabs(k):
    g = {"xi-api-key": k}
    kod, d = sprosit("elevenlabs", "https://api.elevenlabs.io/v1/voices", g)
    if kod != 200:
        prav = "permission" in json.dumps(d).lower()
        return False, ne_klyuch(kod) or ("ключу не хватает прав: в настройках ключа включи Voices, Text to Speech и User" if prav
                                         else "ключ неверный: создай новый на elevenlabs.io/app/developers/api-keys")
    profi = [v for v in d.get("voices", []) if v.get("category") == "professional"]
    gotov = [v["name"] for v in profi if "fine_tuned" in json.dumps((v.get("fine_tuning") or {}).get("state", {}))]
    golos = f"профессиональный голос готов: {', '.join(gotov)}" if gotov else \
        ("профессиональный голос есть, ещё обучается" if profi else "профессионального голоса пока нет (модули/голос-клон.md)")
    kod, p = sprosit("elevenlabs", "https://api.elevenlabs.io/v1/user/subscription", g)
    if kod == 200:
        golos += f"; тариф {p.get('tier', '?')}, осталось {p.get('character_limit', 0) - p.get('character_count', 0)} кредитов"
    return True, golos


def auphonic(k):
    kod, d = sprosit("auphonic", "https://auphonic.com/api/user.json", {"Authorization": "Bearer " + k})
    return (True, f"отвечает, осталось {(d.get('data') or {}).get('credits', '?')} ч") if kod == 200 else \
        (False, ne_klyuch(kod) or "ключ неверный: auphonic.com → Account → API Key")


def apify(k):
    kod, d = sprosit("apify", "https://api.apify.com/v2/users/me", {"Authorization": "Bearer " + k})
    return (True, "отвечает") if kod == 200 else (False, ne_klyuch(kod) or "токен неверный: создай новый на console.apify.com → Settings → API & Integrations")


def telegram(k):
    kod, d = sprosit("telegram", f"https://api.telegram.org/bot{k}/getMe")
    return (True, "бот @" + (d.get("result") or {}).get("username", "?")) if kod == 200 else (False, ne_klyuch(kod) or "токен неверный: возьми его заново у @BotFather → /mybots → API Token")


def buffer(k):
    r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "выкладка" / "vykladka.py"), "kanaly"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=90)
    tekst = (r.stdout + r.stderr).strip().lower()
    if r.returncode:
        if any(s in tekst for s in ("urlopen", "timed out", "nodename", "getaddrinfo")):
            return False, ne_klyuch(0)
        return False, "ключ не принят: создай новый на publish.buffer.com/settings/api (Personal Access) и оставь включёнными все права"
    est = [n for n in ("Instagram", "TikTok", "YouTube", "Threads", "Facebook") if n.lower() in tekst]
    return (True, "подключены: " + ", ".join(est)) if est else (False, "ключ живой, но площадок нет: подключи их на buffer.com, раздел Channels")


def akkaunt(k):
    """Пару TG_API_ID + TG_API_HASH проверяет сам Telegram (токен входа по QR: никому ничего не шлёт), заодно — есть ли вход."""
    r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "бот" / "akkaunt.py"), "proverka", "--kratko"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=180)
    stroka = (r.stdout.strip().splitlines() or [r.stderr.strip()[-200:] or "?"])[-1]
    return r.returncode == 0, stroka


SPISOK = {
    "kie": ("KIE_API_KEY", "Kie, кадры и клипы", kie),
    "elevenlabs": ("ELEVENLABS_API_KEY", "ElevenLabs, голос", elevenlabs),
    "auphonic": ("AUPHONIC_API_KEY", "Auphonic, чистка записи голоса", auphonic),
    "gemini": ("GEMINI_API_KEY", "Gemini, разбор чужих видео", gemini),
    "pixabay": ("PIXABAY_KEY", "Pixabay, бесплатные кадры", pixabay),
    "apify": ("APIFY_TOKEN", "Apify, цифры Instagram", apify),
    "buffer": ("BUFFER_API_KEY", "Buffer, выкладка", buffer),
    "telegram": ("TELEGRAM_BOT_TOKEN", "Telegram-бот", telegram),
    "akkaunt": ("TG_API_ID", "Telegram-аккаунт, файлы до 2 ГБ", akkaunt),
}


def main():
    vybor = [x.lower() for x in sys.argv[1:]] or list(SPISOK)
    if any(v not in SPISOK for v in vybor):
        sys.exit(__doc__)
    ploho = 0
    for v in vybor:
        imya, nazv, f = SPISOK[v]
        if not Z.est_kluch(imya):
            print(f"! {nazv}: ключ не вставлен, строка {imya}=")
            continue
        try:
            horosho, chto = f(Z.kluch(imya))
        except subprocess.TimeoutExpired:
            horosho, chto = False, ne_klyuch(0)
        ploho += not horosho
        print(("✓ " if horosho else "✗ ") + f"{nazv}: {chto}", flush=True)
    if not sys.argv[1:]:
        print("  HeyGen и Higgsfield ключей не просят: подключаются в Claude → Settings → Connectors")
    sys.exit(1 if ploho else 0)


if __name__ == "__main__":
    main()
