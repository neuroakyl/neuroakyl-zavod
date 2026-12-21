"""Telegram с аккаунта человека: файлы до 2 ГБ, когда бот (50 МБ) не тянет. Слой поверх бота завода. Mac и Windows.
Порядок — модули/бот.md, раздел «Файлы больше 50 МБ».

  py akkaunt.py proverka                 что есть: Telethon, ключи TG_API_ID и TG_API_HASH (живые ли), вход
  py akkaunt.py postavit                 Telethon в .venv завода (install.py --chasti akkaunt делает то же)
  py akkaunt.py vhod                     вход один раз: откроется окно, человек сам вводит номер, код из Telegram и пароль 2FA
  py akkaunt.py chaty [поиск]            свои чаты, куда можно слать
  py akkaunt.py fayl <чат> <файл> [...] [--podpis "…"] [--video] [--oblozhka obl.jpg] [--tema "…"]
  py akkaunt.py tekst <чат> "текст" [--tema "…"]
  py akkaunt.py otpravit <файл> [--podpis "…"] [--oblozhka obl.jpg]
        готовое человеку: до 50 МБ — ботом в его чат; больше — с аккаунта в «Избранное» (или в чат из local.md,
        строка «Большие файлы в Telegram:»), бот пишет, где искать. Аккаунт не подключён — видео уходит сжатой копией.
  <чат>: me (Избранное) | @ник | +номер | часть названия — только из своего списка чатов
  --video: плеер в чате (без него — файлом, без пережатия); --oblozhka: своя обложка видео; --tema: тема в группе с темами

Защита в коде: только свои чаты (Избранное, люди, с кем уже есть переписка, свои и закрытые группы и каналы; не боты и не
чужие публичные группы), один чат за команду, одно и то же — не больше чем в 3 чата за сутки, всего не больше 10 чатов за сутки.
Ключи — ~/.claude/.env (my.telegram.org → API development tools). Вход — ~/.claude/telegram-akkaunt/akkaunt.session: это полный
доступ к аккаунту — не показывать, не копировать, не коммитить. Номер, код и пароль Claude не вводит и не видит.
"""
import argparse, asyncio, getpass, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request, uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import zavod_obshchee as Z

PAPKA = pathlib.Path(os.environ.get("ZAVOD_TG_AKKAUNT") or Z.HOME / ".claude" / "telegram-akkaunt")  # вне мозга, как ключи
SESSIYA = PAPKA / "akkaunt"                  # Telethon допишет .session
ZHURNAL = PAPKA / "otpravki.jsonl"           # кому что ушло за сутки — защита от рассылки
METKA = PAPKA / "vhod.json"                  # вход сделан (сам файл сессии появляется и без входа)
VENV = ROOT / ".venv"
VPY = VENV / ("Scripts/python.exe" if Z.WIN else "bin/python3")
BOT_API = os.environ.get("ZAVOD_TEST_BOT_API", "https://api.telegram.org")  # переменная — только для теста завода
BOT_LIMIT = 50 * 1000 * 1000                 # бот берёт до 50 МБ
LIMIT = 2000 * 1024 * 1024                   # аккаунт — до 2 ГБ на файл
ODNO_V_CHATOV, CHATOV_V_SUTKI = 3, 10
GDE_KLYUCHI = "my.telegram.org → API development tools → App api_id и App api_hash"


# ---------- окружение: Telethon живёт в .venv завода, сам завод — на стандартной библиотеке ----------

def telethon_est():
    try:
        import telethon  # noqa: F401
        return True
    except ImportError:
        return False


def postavit():
    if not VPY.exists():
        print("ставлю Telethon в .venv завода (один раз, ~15 МБ)…", flush=True)
        r = subprocess.run([sys.executable, "-m", "venv", str(VENV)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode or not VPY.exists():
            sys.exit(f"не вышло создать .venv: {(r.stderr or r.stdout).strip()[-300:]}")
    pip = lambda *p: subprocess.run([str(VPY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--upgrade", *p],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
    r = pip("telethon", "hachoir")
    if r.returncode:
        sys.exit(f"Telethon не встал (нужен интернет): {(r.stderr or r.stdout).strip()[-300:]}")
    uskor = pip("cryptg").returncode == 0  # ускоритель шифрования: без него 2 ГБ уходят в разы дольше
    print("✓ Telethon стоит" + ("" if uskor else " (без ускорителя cryptg: большие файлы уйдут медленнее)"))


def v_venv():
    """Команда с аккаунтом: если в этом Python нет Telethon — тот же вызов в .venv завода (поставит его, если нет)."""
    if telethon_est():
        return
    if os.environ.get("ZAVOD_AKKAUNT_VENV"):
        sys.exit("Telethon не найден и в .venv завода: py akkaunt.py postavit")
    if not VPY.exists() or subprocess.run([str(VPY), "-c", "import telethon"], capture_output=True).returncode:
        postavit()
    sys.stdout.flush()
    r = subprocess.run([str(VPY), "-X", "utf8", str(pathlib.Path(__file__).resolve()), *sys.argv[1:]],
                       env={**os.environ, "ZAVOD_AKKAUNT_VENV": "1"})
    sys.exit(r.returncode)


def klyuchi():
    i = Z.kluch("TG_API_ID", GDE_KLYUCHI)
    h = Z.kluch("TG_API_HASH", GDE_KLYUCHI)
    if not i.isdigit():
        sys.exit("TG_API_ID — только цифры: " + GDE_KLYUCHI)
    return int(i), h


def klient():
    from telethon import TelegramClient
    PAPKA.mkdir(parents=True, exist_ok=True)
    if not Z.WIN:
        os.chmod(PAPKA, 0o700)
    i, h = klyuchi()
    return TelegramClient(str(SESSIYA), i, h, device_model="Контент-завод (Claude Code)", app_version="akkaunt.py",
                          connection_retries=3, timeout=30)


def vhod_est(me):
    """Вход подтверждён: права на сессию только владельцу и метка для proverka.py и otpravit (без сети)."""
    f = SESSIYA.with_suffix(".session")
    if f.exists() and not Z.WIN:
        os.chmod(f, 0o600)
    METKA.write_text(json.dumps({"imya": me.first_name or "", "nik": me.username or "", "t": int(time.time())}, ensure_ascii=False),
                     encoding="utf-8")


def vhoda_net():
    METKA.unlink(missing_ok=True)


async def podklyuchit(c):
    """Подключение с понятной ошибкой. True — вход есть."""
    try:
        await asyncio.wait_for(c.connect(), 60)
    except (OSError, asyncio.TimeoutError):
        sys.exit("нет связи с Telegram: проверь интернет (в КР иногда нужен VPN) и запусти ещё раз")
    return await c.is_user_authorized()


async def nuzhen_vhod(c):
    if not await podklyuchit(c):
        await c.disconnect()
        vhoda_net()
        sys.exit("аккаунт не подключён: сначала `akkaunt.py vhod` (номер, код и пароль человек вводит сам)")


# ---------- защита: только свои чаты, без рассылок ----------

def razreshen(d):
    """(можно, почему нет). d — диалог из своего списка чатов (Telethon Dialog)."""
    e = d.entity
    if d.is_user:
        if getattr(e, "is_self", False):
            return True, ""
        if getattr(e, "bot", False):
            return False, "это бот: с аккаунта в ботов не шлю (свой бот примет файл за новую задачу)"
        if getattr(e, "deleted", False):
            return False, "аккаунт удалён"
        return True, ""
    svoi = bool(getattr(e, "creator", False) or getattr(e, "admin_rights", None))
    if getattr(e, "left", False) or getattr(e, "deactivated", False):
        return False, "тебя нет в этом чате"
    if d.is_channel and not d.is_group and not svoi:
        return False, "канал не твой: писать в нём может только админ"
    if (getattr(e, "username", None) or getattr(e, "usernames", None)) and not svoi:
        return False, "чужая публичная группа: туда с аккаунта не шлю (жалобы на спам → бан аккаунта)"
    return True, ""


def chto_eto(f=None, tekst=None):
    s = f"{f.name}:{f.stat().st_size}" if f else tekst
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def zapisi():
    try:
        z = [json.loads(s) for s in ZHURNAL.read_text(encoding="utf-8").splitlines() if s.strip()]
    except (OSError, ValueError):
        return []
    return [x for x in z if x.get("t", 0) > time.time() - 86400 and x.get("chat") != "me"]


def ne_rassylka(chat, chto):
    """Лимит в коде, а не в промпте: Telegram банит аккаунты за рассылки."""
    if chat == "me":
        return
    z = zapisi()
    chaty = {x["chat"] for x in z}
    tak_zhe = {x["chat"] for x in z if x["chto"] == chto}
    if chat not in tak_zhe and len(tak_zhe) >= ODNO_V_CHATOV:
        sys.exit(f"похоже на рассылку: это уже ушло в {len(tak_zhe)} чата за сутки. Больше {ODNO_V_CHATOV} завод одно и то же не шлёт —"
                 " Telegram за такое банит аккаунт. Нужно многим — канал или группа, туда одним сообщением.")
    if chat not in chaty and len(chaty) >= CHATOV_V_SUTKI:
        sys.exit(f"за сутки уже {len(chaty)} разных чатов — дальше это похоже на рассылку, завод останавливается. Завтра можно снова.")


def zapisat(chat, chto):
    PAPKA.mkdir(parents=True, exist_ok=True)
    with ZHURNAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "chat": chat, "chto": chto}) + "\n")


async def nayti(c, q, forum=False):
    """(чат, имя для вывода, id для журнала). Только из своего списка чатов: незнакомым первым с аккаунта не пишем."""
    if q.strip().lower() in ("me", "избранное", "saved"):
        return "me", "Избранное", "me"
    qq = q.strip().lower().lstrip("@")
    hits = []
    async for d in c.iter_dialogs():
        e = d.entity
        if q.startswith("@"):
            nik = [getattr(e, "username", None)] + [u.username for u in (getattr(e, "usernames", None) or [])]
            sovpal = qq in [n.lower() for n in nik if n]
        elif q.startswith("+"):
            sovpal = bool(getattr(e, "phone", None)) and "+" + e.phone == q.replace(" ", "")
        else:
            sovpal = qq in (d.name or "").lower()
        if sovpal:
            hits.append(d)
    if not hits:
        sys.exit(f"«{q}» нет в твоём списке чатов. С аккаунта шлю только туда, где переписка уже есть: незнакомым первым — риск бана."
                 " Список: akkaunt.py chaty")
    exact = [d for d in hits if (d.name or "").lower() == qq] or (hits if q.startswith(("@", "+")) else [])
    if forum:
        exact = [d for d in exact if getattr(d.entity, "forum", False)] or exact
        hits = [d for d in hits if getattr(d.entity, "forum", False)] or hits
    exact.sort(key=lambda d: d.date.timestamp() if d.date else 0, reverse=True)  # одноимённые — самый свежий
    vybor = exact[0] if exact else (hits[0] if len(hits) == 1 else None)
    if vybor is None:
        print(f"Под «{q}» подходит несколько чатов, уточни название:")
        for d in hits[:15]:
            print("  ", d.name)
        sys.exit(2)
    mozhno, pochemu = razreshen(vybor)
    if not mozhno:
        sys.exit(f"в «{vybor.name}» не шлю: {pochemu}")
    if getattr(vybor.entity, "is_self", False):
        return "me", "Избранное", "me"
    return vybor.entity, vybor.name, str(vybor.id)


async def nayti_temu(c, chat, q):
    from telethon.tl.functions.messages import GetForumTopicsRequest
    r = await c(GetForumTopicsRequest(peer=chat, offset_date=None, offset_id=0, offset_topic=0, limit=100, q=q))
    ts = [t for t in r.topics if getattr(t, "title", None)]
    pick = [t for t in ts if t.title.lower() == q.lower()] or [t for t in ts if q.lower() in t.title.lower()]
    if len(pick) != 1:
        sys.exit(f"тема «{q}»: найдено {len(pick)}. Есть: " + ", ".join(t.title for t in ts))
    return pick[0].id


# ---------- отправка с аккаунта ----------

def video_meta(f):
    """Длительность, размер кадра и превью (иначе плеер покажет 0:00). Нет ffprobe — Telethon узнает сам через hachoir."""
    from telethon.tl.types import DocumentAttributeVideo
    ffprobe, ffmpeg = shutil.which("ffprobe"), shutil.which("ffmpeg")
    if not ffprobe:
        return {}
    r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        j = json.loads(r.stdout)
        w, h, dur = j["streams"][0]["width"], j["streams"][0]["height"], float(j["format"]["duration"])
    except (ValueError, KeyError, IndexError):
        return {}
    out = {"attributes": [DocumentAttributeVideo(duration=dur, w=w, h=h, supports_streaming=True)]}
    if ffmpeg:
        th = pathlib.Path(tempfile.gettempdir()) / (f.stem + "-thumb.jpg")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", "1", "-i", str(f), "-frames:v", "1", "-vf", "scale=320:-2", str(th)])
        if th.exists():
            out["thumb"] = str(th)
    return out


def progress(name):
    last = [-10]

    def p(done, total):
        pct = int(done * 100 / max(1, total))
        if pct >= last[0] + 10:
            last[0] = pct
            print(f"  {name}: {pct}%", flush=True)
    return p


async def s_oblozhkoy(c, chat, f, oblozhka, podpis, tema):
    """Видео со своей обложкой (поле video_cover; send_file так не умеет)."""
    from telethon.tl.functions.messages import UploadMediaRequest
    from telethon.tl.types import (InputMediaUploadedPhoto, InputMediaUploadedDocument, InputPhoto, DocumentAttributeFilename,
                                   DocumentAttributeVideo)
    up = await c(UploadMediaRequest(peer=await c.get_input_entity(chat),
                                    media=InputMediaUploadedPhoto(file=await c.upload_file(str(oblozhka)))))
    cov = InputPhoto(id=up.photo.id, access_hash=up.photo.access_hash, file_reference=up.photo.file_reference)
    meta = video_meta(f)
    attrs = meta.get("attributes") or [DocumentAttributeVideo(duration=0, w=0, h=0, supports_streaming=True)]
    media = InputMediaUploadedDocument(file=await c.upload_file(str(f), progress_callback=progress(f.name)), mime_type="video/mp4",
                                       attributes=attrs + [DocumentAttributeFilename(f.name)],
                                       thumb=await c.upload_file(str(oblozhka)), video_cover=cov)
    return await c.send_message(chat, podpis, file=media, reply_to=tema)


async def poslat_fayly(c, kuda, files, podpis="", video=False, oblozhka=None, tema=""):
    for f in files:
        if not f.is_file():
            sys.exit(f"нет файла: {f}")
        if f.stat().st_size > LIMIT:
            sys.exit(f"больше 2 ГБ — Telegram не примет: {f.name}. Сожми или раздели")
    if oblozhka and (not video or len(files) != 1 or not oblozhka.is_file()):
        sys.exit("обложка — только к одному видео (--video) и файлом jpg/png, который есть на диске")
    chat, imya, cid = await nayti(c, kuda, forum=bool(tema))
    chto = [chto_eto(f) for f in files]
    for x in chto:
        ne_rassylka(cid, x)
    t_id = await nayti_temu(c, chat, tema) if tema else None
    dlinnaya = len(podpis) > 1000  # подпись длиннее лимита — отдельным сообщением под файлом
    for n, (f, x) in enumerate(zip(files, chto)):
        cap = podpis if n == 0 and not dlinnaya else ""
        if video and oblozhka:
            m = await s_oblozhkoy(c, chat, f, oblozhka, cap, t_id)
        else:
            extra = video_meta(f) if video else {}
            m = await c.send_file(chat, str(f), caption=cap, force_document=not video, supports_streaming=video,
                                  progress_callback=progress(f.name), reply_to=t_id, **extra)
        zapisat(cid, x)
        publ = chat != "me" and (getattr(chat, "broadcast", False) or getattr(chat, "megagroup", False))  # ссылка есть только в публичных
        un = getattr(chat, "username", None) if publ else None
        ssylka = f" · https://t.me/{un}/{m.id}" if un and m is not None else ""
        print(f"✓ отправлено: {f.name} ({f.stat().st_size / 1e6:.1f} МБ) → {imya}{ssylka}", flush=True)
    if dlinnaya:
        await c.send_message(chat, podpis, reply_to=t_id)
        print(f"✓ подпись — отдельным сообщением ({len(podpis)} знаков)")
    return imya


# ---------- бот: до 50 МБ ----------

def bot(metod, polya, fayly=None):
    t = Z.kluch("TELEGRAM_BOT_TOKEN", "Telegram → @BotFather → /newbot (модули/бот.md)")
    url = f"{BOT_API}/bot{t}/{metod}"
    if not fayly:
        req = urllib.request.Request(url, json.dumps(polya).encode(), {"Content-Type": "application/json"})
    else:
        b = uuid.uuid4().hex
        telo = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode() for k, v in polya.items())
        for pole, p in fayly.items():
            telo += (f"--{b}\r\nContent-Disposition: form-data; name=\"{pole}\"; filename=\"{p.name}\"\r\n"
                     f"Content-Type: application/octet-stream\r\n\r\n").encode() + p.read_bytes() + b"\r\n"
        telo += f"--{b}--\r\n".encode()
        req = urllib.request.Request(url, telo, {"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=600))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            return {"ok": False, "description": f"код {e.code}"}
    except (urllib.error.URLError, OSError):
        return {"ok": False, "description": "нет связи с Telegram: проверь интернет"}


def bot_gotov():
    return Z.est_kluch("TELEGRAM_BOT_TOKEN") and Z.est_kluch("TELEGRAM_CHAT_ID")


def bot_fayl(f, podpis, oblozhka):
    cid = Z.kluch("TELEGRAM_CHAT_ID", "сначала bot.py nastroit")
    video = f.suffix.lower() in (".mp4", ".mov", ".m4v")
    polya, fayly = {"chat_id": cid}, {("video" if video else "document"): f}
    if podpis and len(podpis) <= 1000:
        polya["caption"] = podpis
    if video:
        polya["supports_streaming"] = "true"
        if oblozhka:
            polya["cover"], fayly["oblozhka"] = "attach://oblozhka", oblozhka
    r = bot("sendVideo" if video else "sendDocument", polya, fayly)
    if not r.get("ok"):
        sys.exit(f"бот не отправил: {r.get('description', '?')}")
    if podpis and len(podpis) > 1000:
        bot("sendMessage", {"chat_id": cid, "text": podpis})
    print(f"✓ отправлено ботом: {f.name} ({f.stat().st_size / 1e6:.1f} МБ)")


# ---------- команды ----------

def otkryt_okno_vhoda():
    """Вход — в отдельном окне: номер, код и пароль видит только человек, в чат Claude они не попадают."""
    sk = pathlib.Path(__file__).resolve()
    if Z.WIN:
        subprocess.Popen(["cmd", "/c", "start", "Telegram vhod", "cmd", "/k", str(VPY), "-X", "utf8", str(sk), "vhod", "--zdes"])
    else:
        PAPKA.mkdir(parents=True, exist_ok=True)
        f = PAPKA / "vhod.command"
        f.write_text(f"#!/bin/bash\n# Вход в Telegram для завода: номер, код и пароль вводишь только здесь\n"
                     f"\"{VPY}\" -X utf8 \"{sk}\" vhod --zdes\necho\nread -p \"Нажми Enter, чтобы закрыть окно\" _\n", encoding="utf-8")
        f.chmod(0o700)
        subprocess.run(["open", "-a", "Terminal", str(f)])


async def vhod(zdes):
    from telethon import errors
    c = klient()
    if await podklyuchit(c):
        me = await c.get_me()
        await c.disconnect()
        print(f"✓ вход уже есть: {me.first_name or ''} (@{me.username or '—'})")
        return
    if not zdes:
        await c.disconnect()
        otkryt_okno_vhoda()
        print("Открыто окно входа. Скажи человеку: «в окне введи номер, потом код, который пришёл в Telegram, и пароль, если он есть;"
              " в чат их не пиши». Когда напишет «готово» — akkaunt.py proverka")
        return
    print("Вход в Telegram для контент-завода. Номер, код и пароль вводишь только здесь, Claude их не видит.\n")
    try:
        await c.start(phone=lambda: input("Номер телефона с кодом страны (+996…): ").strip(),
                      code_callback=lambda: input("Код из Telegram (пришёл в приложение, в чат «Telegram»): ").strip(),
                      password=lambda: getpass.getpass("Пароль двухэтапной проверки (буквы не видны, это нормально): "))
    except errors.ApiIdInvalidError:
        sys.exit("ключи TG_API_ID и TG_API_HASH не подходят: скопируй их заново — " + GDE_KLYUCHI)
    except errors.PhoneNumberInvalidError:
        sys.exit("номер не подошёл: нужен с кодом страны, например +996555123456. Запусти вход ещё раз")
    except errors.FloodWaitError as e:
        sys.exit(f"Telegram просит подождать {e.seconds // 60 + 1} мин перед новым входом")
    me = await c.get_me()
    await c.disconnect()
    vhod_est(me)
    print(f"\n✓ Вход есть: {me.first_name or ''} (@{me.username or '—'}). Теперь завод шлёт большие файлы с твоего аккаунта.\n"
          "В Telegram → Настройки → Устройства появится «Контент-завод» — это он. Окно можно закрыть.")


async def proverka(kratko):
    from telethon import errors, functions
    stroki, vse = [], True

    def s(est, chto, kak=""):
        nonlocal vse
        stroki.append(f"✓ {chto}" if est else f"✗ {chto}" + (f"\n    как: {kak}" if kak else ""))
        vse = vse and bool(est)
    s(True, "Telethon (в .venv завода)")
    if not (Z.est_kluch("TG_API_ID") and Z.est_kluch("TG_API_HASH")):
        s(False, "ключи TG_API_ID и TG_API_HASH", GDE_KLYUCHI + " → вставить в файл ключей")
    else:
        i, h = klyuchi()
        c = klient()
        voshel = await podklyuchit(c)
        try:
            if voshel:
                me = await c.get_me()
                vhod_est(me)
                s(True, f"ключи живые, вход есть: {me.first_name or ''} (@{me.username or '—'}) — файлы до 2 ГБ")
            else:  # токен для входа по QR: проверяет пару ключей, никому ничего не шлёт
                vhoda_net()
                await c(functions.auth.ExportLoginTokenRequest(api_id=i, api_hash=h, except_ids=[]))
                s(True, "ключи живые")
                s(False, "вход в аккаунт", "akkaunt.py vhod — откроется окно, человек сам вводит номер, код и пароль")
        except errors.ApiIdInvalidError:
            s(False, "ключи не подходят", "скопируй заново: " + GDE_KLYUCHI)
        except (errors.AuthKeyUnregisteredError, errors.SessionRevokedError, errors.UserDeactivatedError):
            vhoda_net()
            s(False, "вход сброшен (вышел из устройства в Telegram)", "akkaunt.py vhod заново")
        finally:
            await c.disconnect()
    if kratko:
        print(next((x.splitlines()[0][2:] for x in stroki if x.startswith("✗")), stroki[-1][2:]))
    else:
        print("\n".join(stroki) + ("\n\nАККАУНТ ГОТОВ: файлы до 2 ГБ" if vse else "\n\nЕСТЬ ЧТО ПОДКЛЮЧИТЬ"))
    sys.exit(0 if vse else 1)


async def chaty(q):
    c = klient()
    await nuzhen_vhod(c)
    n = 0
    print("Избранное (me)")
    async for d in c.iter_dialogs(limit=500):
        if getattr(d.entity, "is_self", False) or (q and q.lower() not in (d.name or "").lower()):
            continue
        mozhno, _ = razreshen(d)
        if mozhno:
            tip = "человек" if d.is_user else ("группа" if d.is_group else "канал")
            print(f"{d.name}  · {tip}")
            n += 1
            if n >= 60:
                print("… дальше уточни поиском: akkaunt.py chaty <часть названия>")
                break
    await c.disconnect()


async def s_akkaunta(kuda, files, podpis, video, oblozhka, tema):
    from telethon import errors
    c = klient()
    await nuzhen_vhod(c)
    try:
        return await poslat_fayly(c, kuda, files, podpis, video, oblozhka, tema)
    except errors.FloodWaitError as e:
        sys.exit(f"Telegram просит подождать {e.seconds // 60 + 1} мин: слишком часто. Повтори позже")
    except (errors.AuthKeyUnregisteredError, errors.SessionRevokedError):
        vhoda_net()
        sys.exit("вход сброшен (вышел из устройства в Telegram): akkaunt.py vhod заново")
    finally:
        await c.disconnect()


async def tekst(kuda, txt, tema):
    c = klient()
    await nuzhen_vhod(c)
    try:
        chat, imya, cid = await nayti(c, kuda, forum=bool(tema))
        x = chto_eto(tekst=txt)
        ne_rassylka(cid, x)
        await c.send_message(chat, txt, reply_to=await nayti_temu(c, chat, tema) if tema else None)
        zapisat(cid, x)
        print(f"✓ текст отправлен → {imya}")
    finally:
        await c.disconnect()


def akkaunt_podklyuchen():
    return METKA.exists() and SESSIYA.with_suffix(".session").exists() and Z.est_kluch("TG_API_ID") and Z.est_kluch("TG_API_HASH")


def otpravit(f, podpis, oblozhka):
    """Готовое человеку: до 50 МБ — ботом, больше — с аккаунта целиком; бот говорит, где искать."""
    if not f.is_file():
        sys.exit(f"нет файла: {f}")
    mb = f.stat().st_size / 1e6
    video = f.suffix.lower() in (".mp4", ".mov", ".m4v")
    if f.stat().st_size <= BOT_LIMIT and bot_gotov():
        return bot_fayl(f, podpis, oblozhka)
    if not akkaunt_podklyuchen():
        if not bot_gotov():
            sys.exit("ни бот, ни аккаунт не подключены: сначала bot.py nastroit (модули/бот.md)")
        tg = Z.MONTAZH / "инструменты" / "telegram.py"
        if video and tg.exists():
            print(f"{mb:.0f} МБ — больше, чем берёт бот, а аккаунт не подключён: шлю сжатую копию (720p).", flush=True)
            r = subprocess.run([sys.executable, "-X", "utf8", str(tg), str(f)] + ([podpis] if podpis else []))
            print("Целиком, до 2 ГБ, — после подключения аккаунта: модули/бот.md, раздел «Файлы больше 50 МБ».")
            sys.exit(r.returncode)
        sys.exit(f"{f.name}: {mb:.0f} МБ — бот берёт только до 50 МБ. Подключи аккаунт (akkaunt.py proverka → vhod),"
                 " тогда завод отправит целиком, до 2 ГБ.")
    v_venv()
    kuda = Z.nastroika("Большие файлы в Telegram", "me").split(" (")[0].strip()  # пояснение в скобках — не часть названия
    kuda = "me" if kuda.strip().lower() in ("избранное", "me", "saved") else kuda
    imya = asyncio.run(s_akkaunta(kuda, [f], podpis, video, oblozhka, ""))
    if bot_gotov():  # сам файл — не в чате бота: бот только говорит, где он
        bot("sendMessage", {"chat_id": Z.kluch("TELEGRAM_CHAT_ID"),
                            "text": f"📦 {f.name} ({mb:.0f} МБ) ушёл в «{imya}» с твоего аккаунта, целиком: бот берёт только до 50 МБ."})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("proverka"); p.add_argument("--kratko", action="store_true")
    sub.add_parser("postavit")
    p = sub.add_parser("vhod"); p.add_argument("--zdes", action="store_true", help="сам вход, в окне человека")
    p = sub.add_parser("chaty"); p.add_argument("q", nargs="?", default="")
    p = sub.add_parser("fayl"); p.add_argument("chat"); p.add_argument("files", nargs="+")
    p.add_argument("--podpis", default=""); p.add_argument("--video", action="store_true")
    p.add_argument("--oblozhka", default=""); p.add_argument("--tema", default="")
    p = sub.add_parser("tekst"); p.add_argument("chat"); p.add_argument("text"); p.add_argument("--tema", default="")
    p = sub.add_parser("otpravit"); p.add_argument("file"); p.add_argument("--podpis", default=""); p.add_argument("--oblozhka", default="")
    a = ap.parse_args()
    if not a.cmd:
        sys.exit(__doc__)
    if a.cmd == "postavit":
        return postavit()
    if a.cmd == "otpravit":
        return otpravit(pathlib.Path(a.file).expanduser(), a.podpis, pathlib.Path(a.oblozhka).expanduser() if a.oblozhka else None)
    v_venv()
    if a.cmd == "proverka":
        asyncio.run(proverka(a.kratko))
    elif a.cmd == "vhod":
        asyncio.run(vhod(a.zdes))
    elif a.cmd == "chaty":
        asyncio.run(chaty(a.q))
    elif a.cmd == "fayl":
        asyncio.run(s_akkaunta(a.chat, [pathlib.Path(x).expanduser() for x in a.files], a.podpis, a.video,
                               pathlib.Path(a.oblozhka).expanduser() if a.oblozhka else None, a.tema))
    elif a.cmd == "tekst":
        asyncio.run(tekst(a.chat, a.text, a.tema))


if __name__ == "__main__":
    main()
