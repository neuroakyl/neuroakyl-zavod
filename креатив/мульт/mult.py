"""ИИ-мультфильм: кадры и оживление через Higgsfield CLI. Стиль вшит в код, чтобы не поплыл от кадра к кадру. Mac и Windows, только Python.

  python3 -I mult.py proverka                              CLI стоит, вход выполнен, сколько кредитов
  python3 -I mult.py stili                                 показать стиль-блоки (их текст живёт только здесь)
  python3 -I mult.py new ПАПКА [--format vertical|horizontal] [--stil A|B|V|G|P|S|M|R]   папка проекта и пустой plan.json
  python3 -I mult.py list ПАПКА                            лист раскадровки + нормы эталона (живых ≥90 %, общих ≥40 %, …). Без него kadry/klipy не пойдут
  python3 -I mult.py promty ПАПКА                          готовые промпты кадров и клипов → promty.json (генерация в другом сервисе: ElevenLabs, Kie)
  python3 -I mult.py smeta ПАПКА                           что запустится и сколько стоит. Ничего не тратит
  python3 -I mult.py geroi ПАПКА --da КРЕДИТЫ              паспортные кадры героев (без паспорта кадры с героем не пойдут)
  python3 -I mult.py kadry ПАПКА --da КРЕДИТЫ              кадры всех планов + лист kadry/_list.jpg на проверку
  python3 -I mult.py klipy ПАПКА --da КРЕДИТЫ              оживление планов (klip: true) + лист klipy/_proverka.jpg
                                                           план с "govorit": "<герой>" — говорящий: Wan 2.7, кадр + кусок готового голоса (губы под аудио)
  python3 -I mult.py zamer ПАПКА                           проверка клипов на кашу (живость, смены картинки) — до sobrat
  python3 -I mult.py sobrat ПАПКА --dvizhok ДВИЖОК_РОЛИКА    клипы + куски лица + голос + музыка → montazh.json (композиция Klipy)
  --zanovo 03,07   переделать эти планы (или героев: --zanovo voin) · --fake   бесплатная прогонка на заглушках

Деньги: без --da генерации нет. Перед каждой задачей цена берётся у Higgsfield (generate cost) и складывается; сумма не переходит --da.
Запреты: промпт с пророками и Всевышним не уйдёт в генерацию (ZAPRET, как в kreativ.py) + свои zaprety в plan.json.
Обрыв: id задачи пишется в sostoyanie.json сразу; повторный запуск дожидается её, а не платит второй раз.
Проверено 03.12.2026 на Mac (ролик про Аттилу: GPT Image 2.6 + Kling 3.0 pro / Kling 4.0). Windows не проверяли.
"""
import argparse, json, pathlib, re, shutil, subprocess, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import zavod_obshchee as Z  # UTF-8 на Windows, ffmpeg из монтажа

FORMAT = {"vertical": "9:16", "horizontal": "16:9"}

# Стиль-блоки. Идут в КОНЕЦ каждого промпта кадра дословно. Править только после теста и записи в стили.md.
STIL = {
    # Аниме (основной), v2 от 05.12.2026 — по разбору «до костей» (креатив/мульт/до-костей/кадр.md).
    # Небо, закат и палитры здесь НЕТ: v1 вписывал «golden-hour rim light, violet-blue sky» в каждый кадр и перебивал свет плана —
    # в ролике 103 15 кадров из 18 вышли одним сиреневым закатом. Свет и цвет задаёт план (поле "cvet", словарь CVET ниже).
    # «Japanese anime» убрано: давало анимешные рты, линии скорости, бумагу. Генерацией v2 ещё НЕ проверен — первый ролик начать с проб.
    "A": "2D hand-drawn animated feature film still. Angular simplified adult character design: narrow sharp eyes, heavy brows, strong "
         "cheekbones. Thin dark outlines, large flat color fills, big hard-edged shadow shapes that merge into the dark areas of the frame; "
         "few interior lines. Costumes read as one or two large color masses, ornament only as a few big shapes. Simple painted background, "
         "soft and slightly out of focus behind the subject. No paper texture, no speed lines. Not 3D, not photorealistic, no text, no watermark.",
    # Ретро-иллюстрация, две краски. Тест т3 — средне (без "no border" рисовал рамку-открытку).
    "B": "Vintage 1970s illustrated storybook / retro poster animation still, strict two-tone palette: deep teal-green shadows and glowing "
         "amber-orange light, flat graphic shapes, visible paper grain, strong diagonal shafts of light, full-bleed image with no border, "
         "no frame, no rounded corners. Not 3D, not photorealistic, no text, no watermark.",
    # Современный 2D-мульт для бытовых историй. Собран по кадрам эталона, НЕ тестировали — первый ролик начать с 2 проб.
    "V": "Modern 2D animated feature film still, painterly lighting, large expressive eyes with highlights, thick eyebrows, rosy nose and cheeks, "
         "soft cel shading, detailed cozy real-world interior, cinematic depth of field. Not 3D, not photorealistic, no text, no watermark.",
    # «Разоблачение» (модули/разоблачение.md): рисованная 2D-карикатура (гротеск) + живописные фоны. Проверен 04.12 на ролике из 38 планов.
    # Надписи в мире кадра (плакат, упаковка, вывеска) можно — пиши их в kadr дословно; субтитров и водяных знаков нет.
    "G": "Traditional 2D hand-drawn animated feature film still, late-1980s Eastern European adventure cartoon caricature meets 1990s Western "
         "hand-drawn feature animation: grotesque expressive caricature faces with exaggerated noses, long chins and elongated heads, clean dark "
         "ink outlines, flat color fills with soft cel shadows; richly painted detailed backgrounds, volumetric light shafts through dust, warm "
         "golden-hour light, soft gradients, rich warm palette, cinematic composition. Original characters only, nobody resembles a famous cartoon "
         "character, princess or mascot. Not 3D, not photorealistic, no anime, no subtitles, no watermark, no logo.",
    # 3D-мульт: стилизованная компьютерная анимация «как в большом студийном мультфильме». Названий студий и чужих героев в промпте нет
    # (фильтры моделей и чужой узнаваемый вид). Собран 05.12 по гайдам, генерацией НЕ тестировали — первый ролик начать с 2 проб.
    "P": "Stylized 3D animated feature film still, original character design: smooth rounded appealing shapes, large expressive eyes with "
         "clear highlights, soft skin with subtle subsurface scattering, simplified clean textures, detailed hair and fabric, soft warm key "
         "light with gentle bounce and a clear rim light, saturated warm palette, shallow depth of field with soft bokeh, cinematic "
         "composition. Not live action, not photorealistic, not 2D, no existing franchise characters, no text, no watermark.",
    # Комикс «через вселенные»: чернильный контур, полутона, сдвиг печати, неон. Ритм «на двойках» и RGB-сдвиг добавляет sobrat (POST).
    # Собран 05.12 по гайдам, генерацией НЕ тестировали.
    "S": "Comic-book animated feature film still, original character design: bold black ink outlines of varying weight, thin cross-hatching "
         "in the shadows, halftone dot shading, flat saturated color blocks with a slight print misregistration offset on the edges, dots "
         "and hatching instead of soft glow or blur, neon magenta, cyan and yellow accents against deep shadow, graffiti and street energy, "
         "dynamic tilted graphic composition. Not photorealistic, not smooth 3D render, no existing franchise characters, no speech "
         "bubbles, no text, no watermark.",
    # Стоп-моушн: пластилин и ручная миниатюрная декорация. Бумага / картон / шерсть — через stil_dop (стили.md). «На двойках» добавляет sobrat (POST).
    # Собран 05.12 по гайдам и кадрам эталона, генерацией НЕ тестировали.
    "M": "Stop-motion animation film still, photographed handmade miniature: plasticine clay characters with visible fingerprint ridges, "
         "thumb dents and tool marks, matte waxy surface, slightly asymmetric handmade shapes, exaggerated simple features; miniature "
         "tabletop set built by hand from cardboard, felt, wood and cotton, one warm practical lamp from the side, soft-edged shadows, "
         "macro lens, shallow depth of field. Not smooth 3D render, no CGI polish, no glossy highlights, not photorealistic people, "
         "no text, no watermark.",
    # «Щелчок» (модули/щелчок.md): фотореальное кино с диалогом, квартирный быт, 16:9. Собран 04.12 по разбору 23 роликов эталона, НЕ тестировали —
    # первый ролик начать с пробы одного говорящего плана. Лица держат паспорта героев (geroi), а не описание лица.
    "R": "Photorealistic cinematic film still, shot on 35mm, natural skin texture with pores, soft motivated practical light (warm lamp, "
         "blue window dusk, street light), low saturation, gentle film grain, shallow depth of field, real lived-in everyday place with "
         "concrete details. Not glossy, no HDR look, no plastic skin, not a cartoon, not 3D render, no on-screen text, no subtitles, no watermark.",
}
# Хвост промпта оживления: держит рисовку. Проверен на 16 клипах ролика про Аттилу (Kling 3.0 pro, Kling 4.0).
DVIZH = {
    "A": "Keep the exact 2D hand-drawn cel animation look of the image: thin dark outlines, large flat colors, same light and colors. "
         "Faces, hands and horses stay stable, no deformation, no line boil, no jitter. No 3D, no photorealism, no new characters, no text.",
    "B": "Keep the exact flat two-tone retro illustration look of the image, paper grain, no 3D, no photorealism, no morphing faces, "
         "no new characters, no text. Faces and hands stable, no deformation, no jitter.",
    "V": "Keep the exact 2D animated film look of the image, soft cel shading, no 3D, no photorealism, no morphing faces, "
         "no new characters, no text. Faces and hands stable, no deformation, no jitter.",
    "G": "Keep the exact 2D hand-drawn cartoon look of the image, ink outlines, flat colors, same caricature faces and costumes, no 3D, "
         "no photorealism, no morphing faces, no new characters, no subtitles. Lively cartoon acting, cinematic camera.",
    "P": "Keep the exact stylized 3D animated film look and the exact character design and face of the image, soft shading, rounded "
         "surfacing, same colors. Smooth appealing character animation, slow smooth camera. Not live action, not photorealistic, no 2D, "
         "no morphing faces, no new characters, no text.",
    "S": "Keep the exact comic-book look, design and line weight of the image: bold ink outlines, halftone shading, flat colors. Stepped "
         "hand-drawn motion with strong held poses, no motion blur, offset ghost copies on fast moves. No photorealism, no smooth 3D, "
         "no morphing faces, no new characters, no text.",
    "M": "Keep the exact handmade stop-motion look of the image: clay with fingerprints, miniature set, same lamp light. Stop-motion "
         "animation on twos, poses held, slight frame-to-frame jitter, no motion blur, no smooth interpolation, mostly locked camera. "
         "No smooth 3D render, no CGI polish, no photorealism, no morphing faces, no new characters, no text.",
    "R": "Keep the exact photorealistic look, faces and clothes of the image, natural subtle acting, calm camera (slow push-in or static), "
         "no shaky cam, no morphing faces, no extra people, no text, no subtitles.",
}
# Говорящий план (любой стиль): Wan 2.7 получает ТОЧНЫЙ кадр (start-image) и кусок готового голоса ElevenLabs (audio) и двигает губы под него.
# Свой звук модель не делает — в ролик идёт наш голос. MAGI-2 сюда не годится: с аудио он не берёт start-image (только референсы) и генерирует
# свой звук; Intone — 49 кр. за 4 с. Проверка 03.12.2026 — модули/разоблачение.md, «Проба липсинка».
# Не только губы: без игры телом и камеры план мёртвый (автор 03.12: «двигается только липсинк — не годится»). В dvizhenie — 2–3 действия
# по ходу реплики (жест предметом, поза, эмоция меняется) + реакция второго героя + движение камеры. Проверено 03.12 на Wan 2.7.
GOVORIT = ("Animate this exact image. {kto} speaks the line from the audio with precise lip sync, every syllable matches the audio. "
           "Full-body cartoon acting, not just the mouth: big expressive gestures, posture and emotion change during the line, eyebrows and "
           "eyes act. Only {kto} moves the mouth; everyone else keeps the mouth closed and reacts with face and body. ")
# «Щелчок» (stil R): игра живого актёра, а не мультяшная.
GOVORIT_R = ("Animate this exact image. {kto} speaks the line from the audio with precise lip sync, every syllable matches the audio. "
             "Natural film acting: small real gestures, breathing, eyes and brows carry the emotion. Only {kto} moves the mouth; "
             "everyone else keeps the mouth closed and reacts quietly. ")
# Пост-обработка клипов при sobrat: то, что модель из промпта надёжно не делает. «На двойках» = 12 разных кадров в секунду (fps=12,fps=24),
# S — ещё сдвиг каналов «как брак печати». Выключить у плана: "post": false (панорама на 12 к/с рвётся — такие планы оставляй гладкими).
# Команды ffmpeg проверены 05.12.2026 на клипе; как выглядит на готовом ролике в этих стилях — НЕ проверено.
POST = {"S": "fps=12,fps=24,rgbashift=rh=-4:bh=4", "M": "fps=12,fps=24"}
# Цветовой ключ плана (поле "cvet"): свет и цвет задаёт план, а не стиль. У эталона соседние планы почти всегда разного ключа,
# закат — один ключ из 5–6. Разбор: креатив/мульт/до-костей/кадр.md, «Свет и цветовой сценарий».
CVET = {
    "krasnyy": "COLOR KEY: the whole frame red-orange, figures as near-black silhouettes with a thin hot rim light, half of every face in black shadow.",
    "noch": "COLOR KEY: deep blue night, most of the frame in shadow, one cold moonlight rim on the figure.",
    "lampa": "COLOR KEY: one warm amber pool of lamp or fire light, everything else black-brown.",
    "den": "COLOR KEY: flat daylight, pale cyan sky, green-gold grass, one small red accent.",
    "kholod": "COLOR KEY: grey-white snow and pale blue, low contrast, one small warm accent.",
    "zoloto": "COLOR KEY: low gold sun behind the subject, long shadows, warm haze.",
}
# Крупность плана (поле "krupnost") — какой план увидит зритель. Слова идут в начало промпта: общий без них модель делает средним
# (в 103 модель сама дорисовала лица на передний план общих).
KRUPNOST = {
    "obshchiy": "Wide shot: figures small, no taller than a quarter of the frame, no people in the foreground, at least a third of the frame is sky, land or darkness. ",
    "sredniy": "Medium shot. ",
    "krupnyy": "Close-up: one face or one object fills the frame, background black or plain. ",
    "detal": "Extreme close-up detail of one object or hand filling the frame, background black or plain. ",
}
# Куда движется главное в плане (поле "kuda") и к чему (поле "cel"). Ролик 103 (06.12.2026, Бобби: «идут захватывать крепость, а при анимации
# от неё убегают; люди идут в разные стороны»): картинка ставила цель ЗА спиной героев, лицом в камеру, — модель оживляет как бегство.
# Правило: цель движения всегда ВПЕРЕДИ по ходу — либо со спины (уходят вглубь к цели), либо профилем (цель у края, куда идут).
# Одна сторона конфликта весь ролик идёт в одну сторону экрана (правило 180°) — "storona" плана + "geografiya" в plan.json.
KUDA = {
    "ot_kamery": ("Seen from behind: they face away from the viewer and move into the depth of the frame toward {cel}, which is ahead of them "
                  "in the background. ",
                  "They keep moving away from the camera, deeper into the frame toward {cel}, the whole time; nobody turns back or moves toward "
                  "the camera. "),
    "vpravo": ("Side view: they face and move toward the right edge of the frame, {cel} is on the right side, open empty space in front of them "
               "on the right. ",
               "They move steadily from left to right across the frame toward {cel} on the right, the whole time; nobody turns around or walks left. "),
    "vlevo": ("Side view: they face and move toward the left edge of the frame, {cel} is on the left side, open empty space in front of them "
              "on the left. ",
              "They move steadily from right to left across the frame toward {cel} on the left, the whole time; nobody turns around or walks right. "),
    "k_kamere": ("They face the viewer and come toward the camera; nothing they are heading for is behind them. ",
                 "They move toward the camera the whole time. "),
    "na_meste": ("", "They stay in place: no walking or riding away. "),
}
REF = "Same {kto} as in the reference image, same face, same costume, same drawing style. "
BEZ_LICA = ("Never show {imya}'s face: seen from behind, or face hidden in deep shadow, or cropped out of frame. ")
ZAGOLOVOK = " Leave empty sky or calm empty space in the upper third of the frame for a title."

# Модели (job_type Higgsfield) и параметры. Цена в смете — из `higgsfield generate cost` 03.12.2026, при запуске берётся живая.
KARTINKA = ("gpt_image_2_6", {"resolution": "2k", "quality": "high"}, 2)
KLIP = {
    "obychnyy": ("kling3_0", {"mode": "pro", "sound": "off", "duration": "5"}, 7.5),
    # Главный план (хук, экшн, кульминация) — Seedance 2.0 std: Бобби 06.12.2026 «Сиденс 2.0 может намного лучше, всё зависит от промпта».
    "glavnyy": ("seedance_2_0", {"mode": "std", "resolution": "720p", "generate_audio": "false"}, 4.5),
    "deshevyy": ("kling3_0", {"mode": "std", "sound": "off", "duration": "5"}, 6.25),
    # Seedance 2.0 — цена за СЕКУНДУ, длина = длина плана (4–15 с). Звук модели выключен: в ролик идёт наш голос и наши SFX.
    "seedance": ("seedance_2_0", {"mode": "std", "resolution": "720p", "generate_audio": "false"}, 4.5),
    "seedance_fast": ("seedance_2_0", {"mode": "fast", "resolution": "720p", "generate_audio": "false"}, 2.5),
    "wan": ("wan2_7", {"resolution": "1080p"}, 2.5),
}
POSEK = {"seedance": (4, 15), "seedance_fast": (4, 15), "glavnyy": (4, 15), "wan": (2, 15)}  # режимы с ценой за секунду: (мин, макс) длины; wan — Wan 2.7 1080p без звука, точно держит кадр
# Говорящий: цена за СЕКУНДУ, длина = длина куска голоса плана (generate cost 03.12.2026). Выбор — "govor" в plan.json (по умолчанию wan).
# (модель, параметры, кр./с, мин. длина, флаг аудио). wan: Wan 2.7 1080p, держит кадр точно, 2–15 с. seedance: Seedance 2.0 720p, игра телом
# и камера живее (выбор автора 03.12.2026 после пробы «Wan слева / Seedance справа»), 4–15 с, аудио-референс 2–15 с, первые ~0,5 с уходит от кадра.
GOVOR_M = {
    "wan": ("wan2_7", {"resolution": "1080p"}, 2.5, 2, "audio"),
    "seedance": ("seedance_2_0", {"mode": "std", "resolution": "720p", "generate_audio": "false", "genre": "comedy"}, 4.5, 4, "audio-references"),
    "seedance_fast": ("seedance_2_0", {"mode": "fast", "resolution": "720p", "generate_audio": "false", "genre": "comedy"}, 2.5, 4, "audio-references"),
}


def govor(pl):
    g = pl.get("govor", "wan")
    if g not in GOVOR_M:
        sys.exit(f"✗ plan.json: govor «{g}» — бывает {', '.join(GOVOR_M)}")
    return GOVOR_M[g]
# Религиозный запрет, настройкой не снимается (тот же, что в kreativ.py — менять в обоих)
CLEAN = re.compile(r"[^a-z0-9а-яёңөүәіұқғһ-]")  # как в kreativ.py
ZAPRET = r"пророк|мухамм[аеу]д|мухаммад|магомет|ﷺ|пайгамбар|prophet|muhamm[ae]d|mohamm[ae]d|allah|аллах|кудай"


# ---------- CLI ----------
def cli():
    """Команда запуска CLI. На Windows идём мимо .cmd-обёртки прямо в node: cmd.exe ломает кавычки в промптах."""
    exe = shutil.which("higgsfield")
    if not exe:
        sys.exit("✗ Higgsfield CLI не стоит. Поставь: npm i -g @higgsfield/cli, потом higgsfield auth login (вход в браузере).")
    if Z.WIN:
        js = pathlib.Path(exe).parent / "node_modules" / "@higgsfield" / "cli" / "bin" / "higgsfield.js"
        node = shutil.which("node") or Z.programma("node")
        if js.exists() and node:
            return [str(node), str(js)]
    return [exe]


def hf(*args, timeout=1200):
    r = subprocess.run(cli() + [str(a) for a in args] + ["--json"], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    out = (r.stdout or "").strip()
    if r.returncode != 0:
        msg = (r.stderr or out)[-600:]
        if "auth" in msg.lower() or "login" in msg.lower() or "unauthor" in msg.lower():
            sys.exit("✗ Higgsfield: нет входа. Запусти higgsfield auth login (откроется браузер), потом повтори.")
        raise RuntimeError(f"higgsfield {' '.join(map(str, args[:2]))}: {msg}")
    try:
        return json.loads(out)
    except ValueError:
        return {"text": out}


def jobs_iz(d):
    """Из любого ответа CLI достаём задачи (словари с id и job_type/status)."""
    if isinstance(d, list):
        return [j for x in d for j in jobs_iz(x)]
    if isinstance(d, dict):
        if "id" in d and ("status" in d or "job_type" in d):
            return [d]
        return [j for v in d.values() for j in jobs_iz(v)]
    return []


def ids_iz(d):
    """id созданных задач: create --json отвечает списком id ["…"] (проверено 03.12.2026); на всякий случай и другие формы."""
    if isinstance(d, list) and d and all(isinstance(x, str) for x in d):
        return d
    if isinstance(d, dict):
        if isinstance(d.get("job_ids"), list):
            return [str(x) for x in d["job_ids"]]
        if d.get("job_id"):
            return [str(d["job_id"])]
    return [j["id"] for j in jobs_iz(d)]


def url_iz(job):
    for k in ("result_url", "url", "min_result_url"):
        if isinstance(job.get(k), str) and job[k].startswith("http"):
            return job[k]
    for v in (job.get("results") or job.get("result") or []):
        if isinstance(v, dict) and str(v.get("url", "")).startswith("http"):
            return v["url"]
        if isinstance(v, str) and v.startswith("http"):
            return v
    return None


def plosko(s):
    return re.sub(r'["&|<>^%`]', "'", " ".join(s.split()))


def cena(model, params, prompt):
    try:
        d = hf("generate", "cost", model, "--prompt", "x", *sum(([f"--{k}", v] for k, v in params.items()), []), timeout=60)
        m = re.search(r"[\d.]+", json.dumps(d))
        return float(m.group()) if m else None
    except Exception:
        return None


# ---------- проект ----------
def load(p):
    f = p / "plan.json"
    if not f.exists():
        sys.exit(f"✗ Нет {f}. Сначала: mult.py new {p}")
    for d in ("kadry", "klipy", "geroi", "golos", "muzyka"):
        (p / d).mkdir(exist_ok=True)
    return json.loads(f.read_text(encoding="utf-8"))


def sost(p):
    f = p / "sostoyanie.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def zapisat(p, s):
    (p / "sostoyanie.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def stil(pl):
    s = (pl.get("stil") or "A").upper().replace("В", "V").replace("А", "A").replace("Б", "B").replace("Г", "G").replace("Р", "R").replace("П", "P").replace("С", "S").replace("М", "M")
    if s not in STIL:
        sys.exit(f"✗ stil «{pl.get('stil')}» — бывает A (Аниме), B, V, G (Разоблачение), P (3D-мульт), S (Комикс), M (Стоп-моушн), R (Щелчок) — mult.py stili")
    return s


def check_zapret(pl, text):
    extra = [z for z in pl.get("zaprety", []) if z.strip()]
    m = re.search("|".join([ZAPRET] + [re.escape(z) for z in extra]), text, re.I)
    if m:
        sys.exit(f"✗ Запрет: «{m.group()}» в промпте. Пророков и Всевышнего не изображаем — покажи местом, светом, людьми вокруг.")


def prompt_geroya(pl, gid):
    g = pl["geroi"][gid]
    t = ("Character reference sheet frame, medium shot, three-quarter view, full costume visible, plain flat dark grey background, "
         "no sky, no landscape, light from one side, half the face in shadow. "
         f"HERO: {g['opisanie']}")
    if g.get("lico") is False:
        t += " " + BEZ_LICA.format(imya="this person") + "Show the full costume and silhouette."
    return t + "\n\nSTYLE: " + STIL[stil(pl)] + (" " + pl["stil_dop"] if pl.get("stil_dop") else "")


def prompt_kadra(pl, k):
    gg = [g for g in k.get("geroi", []) if g in pl.get("geroi", {})]
    t = ""
    if gg:
        t += REF.format(kto="character" if len(gg) == 1 else "characters")
    t += KRUPNOST.get(k.get("krupnost"), "") + k["kadr"].strip()
    if k.get("kuda") in KUDA:
        t += " " + KUDA[k["kuda"]][0].format(cel=k.get("cel") or "their goal")
    if k.get("cvet") in CVET:
        t += " " + CVET[k["cvet"]]
    if k.get("zagolovok"):
        t += ZAGOLOVOK
    for g in gg:
        t += f" HERO {g}: " + pl["geroi"][g]["opisanie"]
        if pl["geroi"][g].get("lico") is False:
            t += " " + BEZ_LICA.format(imya=g)
    return t + "\n\nSTYLE: " + STIL[stil(pl)] + (" " + pl["stil_dop"] if pl.get("stil_dop") else "")


# «Замок стиля» первой строкой промпта клипа: без названного стиля видеомодель уходит в живое кино (гайды Seedance, 05.12.2026).
ZAMOK = {"A": "2D hand-drawn cel", "B": "flat two-tone retro illustration", "V": "2D animated film", "G": "2D hand-drawn cartoon",
         "P": "stylized 3D animated feature film", "S": "comic-book", "M": "handmade stop-motion clay"}


def zamok(pl):
    z = ZAMOK.get(stil(pl))
    return f"This must look like {z} animation, not live action, not photorealistic. " if z else ""


def napravlenie(k):
    return KUDA[k["kuda"]][1].format(cel=k.get("cel") or "their goal") if k.get("kuda") in KUDA else ""


def prompt_klipa(pl, k):
    return zamok(pl) + k["dvizhenie"].strip() + " " + napravlenie(k) + DVIZH[stil(pl)]


def prompt_govorit(pl, k):
    kto = k["govorit"]
    kto = f"The character {kto}" if isinstance(kto, str) else "The speaking character"
    return zamok(pl) + (GOVORIT_R if stil(pl) == "R" else GOVORIT).format(kto=kto) + k.get("dvizhenie", "").strip() + " " + DVIZH[stil(pl)]


def rezhim_klipa(pl, k):
    if k.get("govorit"):
        return "govorit"
    return "glavnyy" if k.get("glavnyy") else (k["klip"] if isinstance(k.get("klip"), str) else (pl.get("klip") or "seedance_fast"))  # по умолчанию Seedance 2.0 fast; Kling — только явно "klip": "obychnyy"


def vybrat(spisok, zanovo):
    return [x for x in spisok if not zanovo or x in zanovo]


# ---------- генерация ----------
class Kassa:
    def __init__(self, da, fake):
        if da is None and not fake:
            sys.exit("✗ Нужен --da КРЕДИТЫ: потолок на этот запуск. Сначала mult.py smeta, скажи человеку сумму, получи «да».")
        self.da, self.fake, self.potracheno = da or 0, fake, 0.0

    def mozhno(self, c):
        if self.fake:
            return True
        if self.potracheno + c > self.da + 1e-6:
            print(f"■ Стоп: потолок {self.da} кр. (потрачено {self.potracheno:g}, следующая задача {c:g}). Остальное — новым --da.")
            return False
        return True


def zaglushka(out, video):
    ff = Z.programma("ffmpeg")
    size = "720x1280"
    if video:
        cmd = [ff, "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:d=5", "-pix_fmt", "yuv420p", str(out)]
    else:
        cmd = [ff, "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}", "-frames:v", "1", str(out)]
    subprocess.run(cmd, check=True)


def zapustit(p, s, klyuch, model, params, prompt, media, out, kassa):
    """Одна задача: цена → запуск → id в состояние → ожидание → скачать. Возвращает job id или None."""
    if s.get(klyuch, {}).get("status") == "gotovo" and out.exists():
        print(f"  {klyuch}: уже есть")
        return s[klyuch]["id"]
    if kassa.fake:
        zaglushka(out, out.suffix == ".mp4")
        s[klyuch] = {"id": f"fake-{klyuch}", "status": "gotovo", "fayl": out.name, "kredity": 0}
        zapisat(p, s)
        print(f"  {klyuch}: заглушка {out.name}")
        return s[klyuch]["id"]
    jid = s.get(klyuch, {}).get("id") if s.get(klyuch, {}).get("status") == "zapushen" else None
    if not jid:
        c = cena(model, params, prompt)
        c = c if c is not None else (KARTINKA[2] if model == KARTINKA[0] else 20)
        if not kassa.mozhno(c):
            return None
        args = ["generate", "create", model, "--prompt", plosko(prompt)]
        for k, v in params.items():
            args += [f"--{k}", v]
        for rol, val in media:
            args += [f"--{rol}", val]
        otvet = hf(*args, timeout=180)
        ids = ids_iz(otvet)
        if not ids:
            raise RuntimeError(f"{klyuch}: CLI не вернул id задачи: {json.dumps(otvet)[:300]}. Проверь higgsfield generate list — "
                               "задача могла создаться; впиши её id в sostoyanie.json со статусом zapushen, чтобы не платить дважды")
        jid = ids[0]
        kassa.potracheno += c
        s[klyuch] = {"id": jid, "status": "zapushen", "model": model, "kredity": c, "prompt": prompt}
        zapisat(p, s)
        print(f"  {klyuch}: запущено {model}, {c:g} кр., id {jid}")
    job = None
    for popytka in range(10):  # сеть рвётся на долгом ожидании («no response received») — задача уже оплачена, просто ждём заново
        try:
            jj = jobs_iz(hf("generate", "wait", jid, "--quiet", "--timeout", "20m", timeout=1300))
            job = jj[0] if jj else None
            break
        except subprocess.TimeoutExpired:
            continue
        except RuntimeError as e:
            if "ended with status" in str(e):  # задача упала у Higgsfield — брак этого плана, остальные идут дальше
                job = {"status": str(e).split("status")[-1].strip(' "')}
                break
            if popytka == 9:
                raise
            print(f"  {klyuch}: ожидание сорвалось ({str(e)[:80]}…), жду снова ({popytka + 1}/10)")
            time.sleep(15)
    st = (job or {}).get("status", "")
    url = url_iz(job or {})
    if not url:
        s[klyuch]["status"] = "brak"
        zapisat(p, s)
        print(f"  ✗ {klyuch}: статус «{st}», файла нет. Перезапусти с --zanovo (упавшие задачи Higgsfield обычно не списывает — сверь баланс).")
        return False  # брак: очередь идёт дальше (None — только когда кончился бюджет)
    urllib.request.urlretrieve(url, out)
    s[klyuch].update(status="gotovo", fayl=out.name, url=url)
    zapisat(p, s)
    print(f"  ✓ {klyuch}: {out.name}")
    return jid


def list_kadrov(files, out, vert=True, w=270):
    files = [f for f in files if f.exists()]
    if not files:
        return
    ff = Z.programma("ffmpeg")
    cols = min(4, len(files))
    rows = -(-len(files) // cols)
    args = [ff, "-y", "-v", "error"]
    for f in files:
        args += ["-i", str(f)]
    w, h = (w, int(w * 16 / 9)) if vert else (int(w * 16 / 9), w)
    parts = "".join(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2[s{i}];" for i in range(len(files)))
    if len(files) == 1:
        filt = parts + "[s0]null[out]"
    else:
        lay = "|".join(f"{(i % cols) * w}_{(i // cols) * h}" for i in range(len(files)))
        filt = parts + "".join(f"[s{i}]" for i in range(len(files))) + f"xstack=inputs={len(files)}:layout={lay}:fill=black[out]"
    subprocess.run(args + ["-filter_complex", filt, "-map", "[out]", "-frames:v", "1", "-q:v", "3", str(out)], check=True)
    print(f"  лист: {out}  ({rows}×{cols}) — ПОСМОТРИ его сам до показа человеку")


def kadry_klipa(f, out):
    """Начало, середина, конец клипа в одну строку — ловить поплывшие лица и морфинг."""
    ff, fp = Z.programma("ffmpeg"), Z.programma("ffprobe")
    d = float(subprocess.run([fp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                             capture_output=True, text=True).stdout.strip() or 5)
    tmp = []
    for i, t in enumerate((0.2, d / 2, max(d - 0.3, 0.3))):
        o = out.with_name(f"{out.stem}_{i}.jpg")
        subprocess.run([ff, "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(f), "-frames:v", "1", "-vf", "scale=270:-2", str(o)], check=True)
        tmp.append(o)
    subprocess.run([ff, "-y", "-v", "error"] + sum((["-i", str(o)] for o in tmp), []) +
                   ["-filter_complex", "hstack=inputs=3", str(out)], check=True)
    for o in tmp:
        o.unlink()


# ---------- команды ----------
# Нормы раскадровки — цифры эталона (74 ролика, 1 402 плана; до-костей/движение-и-раскадровка.md). Ролик 103 их нарушил: живых 27 %,
# средних 59 %, 7 средних подряд — Бобби: «мало анимации, фото вместо видео, всё средним планом». Поэтому проверка в коде, а не в тексте:
# kadry и klipy не запустятся, пока лист не прошёл (обход — --prinyat "причина", причина пишется в sostoyanie.json).
NORMY = {"zhivyh": 0.90, "obshchih": 0.35, "obshchih_istoriya": 0.40, "srednih_max": 0.45, "bez_lyudey": 0.20,
         "bez_obshchego_podryad": 5, "srednih_podryad": 3, "zoloto_max": 2, "odin_cvet_podryad": 2, "ekshn_max": 0.15}


def proverit_list(pl, pechat=True):
    """Лист раскадровки + проверка норм. Возвращает список ошибок."""
    P = [k for k in pl["plany"]]
    n = len(P)
    osh = []
    nety = [k["n"] for k in P if k.get("krupnost") not in KRUPNOST or k.get("cvet") not in CVET or "lyudi" not in k]
    if nety:
        osh.append(f"у планов {', '.join(nety)} нет krupnost ({'/'.join(KRUPNOST)}), cvet ({'/'.join(CVET)}) или lyudi (true/false)")
    bez_kuda = [k["n"] for k in P if k.get("kuda") not in KUDA]
    if bez_kuda:
        osh.append(f"у планов {', '.join(bez_kuda)} нет kuda ({'/'.join(KUDA)}): куда движется главное — без этого модель путает направление")
    beg = [k["n"] for k in P if k.get("kuda") == "k_kamere" and k.get("cel")]
    if beg:
        osh.append(f"планы {', '.join(beg)}: идут на камеру, а цель («cel») за спиной — читается как бегство. Снимать со спины (ot_kamery) "
                   "или профилем к цели (vpravo/vlevo)")
    geo = pl.get("geografiya", {})
    for k in P:
        st = k.get("storona")
        if st and geo.get(st) and k.get("kuda") in ("vpravo", "vlevo") and k["kuda"] != geo[st]:
            osh.append(f"план {k['n']}: сторона «{st}» по ролику идёт {geo[st]}, а здесь {k['kuda']} — правило 180°, зритель решит, что они бегут назад")
    zhiv = sum(1 for k in P if k.get("fayl") or k.get("klip", True))
    kr = [k.get("krupnost") for k in P]
    ob, sr = kr.count("obshchiy"), kr.count("sredniy")
    bl = sum(1 for k in P if k.get("lyudi") is False)
    ist = pl.get("zhanr", "istoriya") in ("istoriya", "narod")  # zhanr: istoriya | narod | pritcha | dialog | razoblachenie | pesnya
    run_bez, mx_bez, run_sr, mx_sr = 0, 0, 0, 0
    for x in kr:
        run_bez = 0 if x == "obshchiy" else run_bez + 1
        run_sr = run_sr + 1 if x == "sredniy" else 0
        mx_bez, mx_sr = max(mx_bez, run_bez), max(mx_sr, run_sr)
    cv = [k.get("cvet") for k in P]
    run_c, mx_c = 1, 1
    for a_, b_ in zip(cv, cv[1:]):
        run_c = run_c + 1 if a_ == b_ else 1
        mx_c = max(mx_c, run_c)
    nob = NORMY["obshchih_istoriya"] if ist else NORMY["obshchih"]
    pr = lambda x: f"{round(100 * x / n)} %"
    if n:
        if zhiv / n < NORMY["zhivyh"]:
            osh.append(f"живых {zhiv}/{n} = {pr(zhiv)} (норма ≥ 90 %: без клипа — только вспышка, карта, документ)")
        polnaya = pl.get("zhanr", "istoriya") in ("istoriya", "narod", "pritcha")  # диалог, «Разоблачение», песня — свои пропорции крупностей
        if polnaya and ob / n < nob:
            osh.append(f"общих {ob}/{n} = {pr(ob)} (норма ≥ {round(nob * 100)} %)")
        if polnaya and sr / n > NORMY["srednih_max"]:
            osh.append(f"средних {sr}/{n} = {pr(sr)} (норма ≤ 45 %)")
        if polnaya and bl / n < NORMY["bez_lyudey"]:
            osh.append(f"без людей {bl}/{n} = {pr(bl)} (норма ≥ 20 %: пейзаж, символ, предмет)")
        if polnaya and mx_bez > NORMY["bez_obshchego_podryad"]:
            osh.append(f"{mx_bez} планов подряд без общего (норма ≤ 5)")
        if polnaya and mx_sr > NORMY["srednih_podryad"]:
            osh.append(f"{mx_sr} средних подряд (норма ≤ 3)")
        ek = [k["n"] for k in P if k.get("ekshn")]
        if polnaya and len(ek) / n > NORMY["ekshn_max"]:
            osh.append(f"экшн-планов {len(ek)}/{n} = {pr(len(ek))} (норма ≤ 15 %: событие — символом, масса со спины, лицо; сеча в лоб даёт кашу)")
        if cv.count("zoloto") > NORMY["zoloto_max"]:
            osh.append(f"ключ zoloto у {cv.count('zoloto')} планов (норма ≤ 2: закат — один ключ из 5–6, не цвет всего ролика)")
        if mx_c > NORMY["odin_cvet_podryad"]:
            osh.append(f"{mx_c} плана подряд одного цветового ключа (норма ≤ 2: соседние — разного ключа)")
        if not any(x in ("krupnyy", "detal") for x in kr):
            osh.append("нет ни одного крупного или детали")
    if pechat:
        print("№   крупность  люди  цвет      клип           фраза")
        for k in P:
            kl = "аватар" if k.get("fayl") else ("НЕТ" if not k.get("klip", True) else rezhim_klipa(pl, k))
            print(f"{k['n']:<3} {str(k.get('krupnost', '?')):<10} {'да ' if k.get('lyudi') else 'нет' if k.get('lyudi') is False else '?  '}   "
                  f"{str(k.get('cvet', '?')):<9} {kl:<14} {k.get('tekst', '')[:50]}")
        if n:
            print(f"\nПРОВЕРКА: живых {pr(zhiv)} · общих {pr(ob)} · средних {pr(sr)} · крупных+деталей {pr(kr.count('krupnyy') + kr.count('detal'))} · "
                  f"без людей {pr(bl)} · подряд без общего {mx_bez} · средних подряд {mx_sr} · один цвет подряд {mx_c}")
        print("✓ Лист проходит нормы эталона." if not osh else "✗ Не проходит:\n  - " + "\n  - ".join(osh))
    return osh


def vorota(p, pl, s, a):
    """Кадры и клипы — только после листа, который прошёл нормы (или явное --prinyat)."""
    osh = proverit_list(pl, pechat=False)
    if not osh:
        return
    if getattr(a, "prinyat", None):
        s["prinyato"] = {"prichina": a.prinyat, "oshibki": osh}
        zapisat(p, s)
        print(f"⚠ Лист не проходит нормы, принято: {a.prinyat}")
        return
    sys.exit("✗ Раскадровка не проходит нормы эталона (mult.py list " + str(p) + "):\n  - " + "\n  - ".join(osh) +
             "\nИсправь plan.json или запусти с --prinyat \"причина\".")


def c_list(a):
    p = pathlib.Path(a.papka)
    pl = load(p)
    stil(pl)
    if proverit_list(pl):
        sys.exit(1)



def c_promty(a):
    """Готовые промпты кадров и клипов в promty.json — для генерации в другом сервисе (ElevenLabs-коннектор, Kie). Только после листа."""
    p = pathlib.Path(a.papka)
    pl, s = load(p), sost(p)
    vorota(p, pl, s, a)
    out = {"geroi": {g: prompt_geroya(pl, g) for g in pl.get("geroi", {})}, "plany": []}
    for k in pl["plany"]:
        if k.get("fayl"):
            continue
        pr = prompt_kadra(pl, k)
        check_zapret(pl, pr)
        out["plany"].append({"n": k["n"], "geroi": k.get("geroi", []) + k.get("ref", []), "kadr": pr,
                             "klip": (prompt_klipa(pl, k) if k.get("klip", True) and k.get("dvizhenie") else None),
                             "rezhim": rezhim_klipa(pl, k) if k.get("klip", True) else None})
    f = p / "promty.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✓ {f}: героев {len(out['geroi'])}, кадров {len(out['plany'])}, клипов {sum(1 for x in out['plany'] if x['klip'])}")


def c_proverka(a):
    d = hf("account", "status", timeout=60)
    print(f"✓ Higgsfield CLI: тариф {d.get('subscription_plan_type', '?')}, кредитов {d.get('credits', '?')}")
    ok = shutil.which("ffmpeg") or Z.programma("ffmpeg")
    print("✓ ffmpeg есть" if ok else "✗ ffmpeg не найден — поставь монтаж завода (install.py --chasti montazh)")


def c_stili(a):
    for k in STIL:
        print(f"== СТИЛЬ-{k}\nкадр:  {STIL[k]}\nдвиж.: {DVIZH[k]}\n")


def c_new(a):
    p = pathlib.Path(a.papka)
    for d in ("kadry", "klipy", "geroi", "golos", "muzyka"):
        (p / d).mkdir(parents=True, exist_ok=True)
    f = p / "plan.json"
    if f.exists():
        sys.exit(f"✗ {f} уже есть — не перезаписываю")
    plan = {
        "nazvanie": p.name, "format": a.format, "stil": a.stil, "zhanr": "istoriya", "stil_dop": "", "zaprety": [], "klip": "seedance_fast",
        "geroi": {"voin": {"opisanie": "ЗАМЕНИ: одна неизменная строка — возраст, лицо, волосы, одежда, оружие, цвета", "lico": True}},
        "plany": [
            {"n": "01", "tekst": "фраза диктора", "krupnost": "sredniy", "lyudi": True, "cvet": "krasnyy",
             "kadr": "ЗАМЕНИ: ракурс + где фигура и сколько кадра занимает + кто + ОДНО действие + простой фон", "kuda": "ot_kamery", "cel": "ЗАМЕНИ: куда идут (цель впереди)",
             "geroi": ["voin"], "zagolovok": True, "dvizhenie": "ЗАМЕНИ: одно живое движение + одна камера", "klip": True, "glavnyy": True},
        ],
    }
    f.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✓ {f}\n  Заполни по раскадровка.md, потом mult.py list {p} (нормы эталона) и mult.py smeta {p}")


def c_smeta(a):
    p = pathlib.Path(a.papka)
    pl, s = load(p), sost(p)
    stil(pl)
    g = [x for x in pl.get("geroi", {}) if s.get(f"geroi:{x}", {}).get("status") != "gotovo"]
    k = [x["n"] for x in pl["plany"] if not x.get("fayl") and s.get(f"kadr:{x['n']}", {}).get("status") != "gotovo"]
    kl = [x for x in pl["plany"] if x.get("klip", True) and not x.get("fayl") and s.get(f"klip:{x['n']}", {}).get("status") != "gotovo"]
    kg = sum(1 for x in kl if x.get("glavnyy"))
    sk = KARTINKA[2] * (len(g) + len(k))
    _, words, starts, end = raskladka(p, pl)
    sv, gv = 0.0, 0
    for x in kl:
        if x.get("govorit"):
            i = pl["plany"].index(x)
            dl = ((starts[i + 1] if i + 1 < len(starts) else end) - starts[i]) if words else float(x.get("dlina", 4))
            G = govor(pl)
            sv += G[2] * min(15, max(G[3], int(-(-dl // 1))))
            gv += 1
        else:
            r = rezhim_klipa(pl, x)
            if r in POSEK:
                i = pl["plany"].index(x)
                dl = ((starts[i + 1] if i + 1 < len(starts) else end) - starts[i]) if words else float(x.get("dlina", 4))
                sv += KLIP[r][2] * dlina_posek(r, dl)
            else:
                sv += KLIP.get(r, KLIP["obychnyy"])[2]
    print(f"Стиль {stil(pl)}, формат {pl.get('format')} ({FORMAT[pl.get('format', 'vertical')]}), планов {len(pl['plany'])}")
    print(f"  герои: {len(g)} × {KARTINKA[2]} = {KARTINKA[2] * len(g):g} кр.")
    print(f"  кадры: {len(k)} × {KARTINKA[2]} = {KARTINKA[2] * len(k):g} кр.   (запас на переделки ~+30%)")
    print(f"  клипы: {len(kl)} (из них главных {kg} × {KLIP['glavnyy'][2]}, говорящих {gv} × {govor(pl)[2]} кр./с ({pl.get('govor', 'wan')}), обычный {KLIP['obychnyy'][2]}, "
          f"дешёвый {KLIP['deshevyy'][2]}) = {sv:g} кр.   (запас ~+25%)")
    print(f"  ИТОГО ≈ {sk + sv:g} кр., с запасом ≈ {round(sk * 1.3 + sv * 1.25)} кр.")
    print("Порядок «да»: герои + кадры → лист → «да» на вид → клипы. Цены сверены 03.12.2026, точную каждую задачу скрипт спросит у Higgsfield.")


def c_geroi(a):
    p = pathlib.Path(a.papka)
    pl, s = load(p), sost(p)
    kassa = Kassa(a.da, a.fake)
    zan = set(a.zanovo.split(",")) if a.zanovo else set()
    for gid in vybrat(list(pl.get("geroi", {})), zan):
        if gid in zan:
            s.pop(f"geroi:{gid}", None)
        pr = prompt_geroya(pl, gid)
        check_zapret(pl, pr)
        params = dict(KARTINKA[1], aspect_ratio=FORMAT[pl.get("format", "vertical")])
        if zapustit(p, s, f"geroi:{gid}", KARTINKA[0], params, pr, [], p / "geroi" / f"{gid}.png", kassa) is None:
            break
    list_kadrov([p / "geroi" / f"{g}.png" for g in pl.get("geroi", {})], p / "geroi" / "_list.jpg", pl.get("format", "vertical") == "vertical")
    print(f"Потрачено по смете: {kassa.potracheno:g} кр.")


def c_kadry(a):
    p = pathlib.Path(a.papka)
    pl, s = load(p), sost(p)
    vorota(p, pl, s, a)
    kassa = Kassa(a.da, a.fake)
    zan = set(a.zanovo.split(",")) if a.zanovo else set()
    for k in pl["plany"]:
        if k.get("fayl"):  # кусок лица аватара или своё видео — генерировать нечего
            continue
        if zan and k["n"] not in zan:
            continue
        if k["n"] in zan:
            s.pop(f"kadr:{k['n']}", None)
        pr = prompt_kadra(pl, k)
        check_zapret(pl, pr)
        media = []
        for g in list(dict.fromkeys(k.get("geroi", []) + k.get("ref", []))):  # ref — только картинка-референс, без строки героя
            if g not in pl.get("geroi", {}):
                continue
            gs = s.get(f"geroi:{g}", {})
            if gs.get("status") != "gotovo":
                sys.exit(f"✗ План {k['n']}: у героя «{g}» нет паспорта. Сначала mult.py geroi {p} --da …")
            media.append(("image-references", gs["id"]))
        params = dict(KARTINKA[1], aspect_ratio=FORMAT[pl.get("format", "vertical")])
        if zapustit(p, s, f"kadr:{k['n']}", KARTINKA[0], params, pr, media, p / "kadry" / f"{k['n']}.png", kassa) is None:
            break
    list_kadrov([p / "kadry" / f"{k['n']}.png" for k in pl["plany"] if not k.get("fayl")], p / "kadry" / "_list.jpg", pl.get("format", "vertical") == "vertical")
    print(f"Потрачено по смете: {kassa.potracheno:g} кр.")


def c_klipy(a):
    p = pathlib.Path(a.papka)
    pl, s = load(p), sost(p)
    vorota(p, pl, s, a)
    kassa = Kassa(a.da, a.fake)
    zan = set(a.zanovo.split(",")) if a.zanovo else set()
    gotovye = []
    for k in pl["plany"]:
        if not k.get("klip", True) or k.get("fayl"):
            continue
        if zan and k["n"] not in zan:
            gotovye.append(k["n"])
            continue
        if k["n"] in zan:
            s.pop(f"klip:{k['n']}", None)
        ks = s.get(f"kadr:{k['n']}", {})
        if ks.get("status") != "gotovo":
            sys.exit(f"✗ План {k['n']}: нет одобренного кадра. Сначала mult.py kadry")
        rezhim = rezhim_klipa(pl, k)
        if rezhim == "govorit":
            pr = prompt_govorit(pl, k)
            check_zapret(pl, pr)
            G = govor(pl)
            audio, sek = kusok_golosa(p, pl, pl["plany"].index(k))
            params = dict(G[1], aspect_ratio=FORMAT[pl.get("format", "vertical")], duration=str(sek))
            media = [("start-image", ks["id"]), (G[4], str(audio))] + refy_geroev(pl, s, k, G[0])
            if zapustit(p, s, f"klip:{k['n']}", G[0], params, pr, media, p / "klipy" / f"{k['n']}.mp4", kassa) is None:
                break
            gotovye.append(k["n"])
            continue
        pr = prompt_klipa(pl, k)
        check_zapret(pl, pr)
        if rezhim not in KLIP:
            sys.exit(f"✗ План {k['n']}: klip «{rezhim}» — бывает true/false или {', '.join(KLIP)}")
        vid = KLIP[rezhim]
        params = dict(vid[1], aspect_ratio=FORMAT[pl.get("format", "vertical")])
        if vid[0].startswith("seedance"):
            # Жанр Seedance задаёт характер движения. Было вшито "comedy" для всех (наследство «Разоблачения») — история 103 двигалась
            # как комедия. Теперь: план "genre" → ролик "genre" → по жанру ролика (история/народ — epic, иначе auto).
            params["genre"] = k.get("genre") or pl.get("genre") or ("epic" if pl.get("zhanr", "istoriya") in ("istoriya", "narod") else "auto")
        if rezhim in POSEK:
            _, words, starts, end = raskladka(p, pl)
            i = pl["plany"].index(k)
            dl = ((starts[i + 1] if i + 1 < len(starts) else end) - starts[i]) if words else float(k.get("dlina", 4))
            params["duration"] = str(dlina_posek(rezhim, dl))
        media = [("start-image", ks["id"])] + refy_geroev(pl, s, k, vid[0])
        if zapustit(p, s, f"klip:{k['n']}", vid[0], params, pr, media, p / "klipy" / f"{k['n']}.mp4", kassa) is None:
            break
        gotovye.append(k["n"])
    rows = []
    for n in gotovye:
        f = p / "klipy" / f"{n}.mp4"
        if f.exists():
            o = p / "klipy" / f"_k{n}.jpg"
            kadry_klipa(f, o)
            rows.append(o)
    if rows:
        ff = Z.programma("ffmpeg")
        out = p / "klipy" / "_proverka.jpg"
        if len(rows) == 1:
            shutil.copy(rows[0], out)
        else:
            subprocess.run([ff, "-y", "-v", "error"] + sum((["-i", str(r)] for r in rows), []) +
                           ["-filter_complex", f"vstack=inputs={len(rows)}", str(out)], check=True)
        for r in rows:
            r.unlink()
        print(f"  проверка клипов: {out} — каждая строка: начало / середина / конец. Лицо поплыло, лишние пальцы, 3D-вид — --zanovo")
    print(f"Потрачено по смете: {kassa.potracheno:g} кр.")


def raskladka(p, pl):
    """Голос, слова и начало каждого плана: по первому слову его фразы (s_slova, «слово#2» — второе такое), без голоса — по dlina."""
    golos = next((f for f in (p / "golos" / "voice.mp3", p / "golos" / "voice.wav") if f.exists()), None)
    wf = p / "golos" / "words.json"
    words = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else []
    starts, t = [], 0.0
    for i, k in enumerate(pl["plany"]):
        if words and i and k.get("s_slova"):
            raw, _, nth = k["s_slova"].partition("#")
            key = CLEAN.sub("", raw.lower())
            posle = starts[-1] + 0.2  # ищем после начала прошлого плана, а не после его dlina
            hits = [w for w in words if w["start"] >= posle and CLEAN.sub("", w["text"].lower()).startswith(key)]
            if len(hits) < int(nth or 1):
                sys.exit(f"✗ План {k['n']}: слово «{k['s_slova']}» не найдено в words.json после {posle:.1f} с")
            t = hits[int(nth or 1) - 1]["start"]
        starts.append(t)
        t += float(k.get("dlina", 4))
    end = words[-1]["end"] + 0.9 if words else t
    return golos, words, starts, end


def kusok_golosa(p, pl, i):
    """Кусок голоса плана i (от его начала до начала следующего) → klipy/_aNN.mp3. Возвращает (файл, длина говорящего клипа в секундах)."""
    golos, words, starts, end = raskladka(p, pl)
    if not golos or not words:
        sys.exit("✗ Говорящий план без голоса: сначала golos/voice.mp3 и golos/words.json (dialog.py или golos.py)")
    a, b = starts[i], (starts[i + 1] if i + 1 < len(starts) else end)
    out = p / "klipy" / f"_a{pl['plany'][i]['n']}.mp3"
    out.parent.mkdir(exist_ok=True)
    G = govor(pl)
    if b - a > 15:
        sys.exit(f"✗ План {pl['plany'][i]['n']}: кусок голоса {b - a:.1f} с, модель берёт до 15 с. Раздели план на два")
    # аудио-референс Seedance — от 2 с: короткий кусок добиваем тишиной (губы закроются, лишнее на сборке обрежется)
    # кусок добиваем тишиной до длины клипа: Wan падает, когда аудио короче запрошенной длины (03.12, план 1,7 с при 2 с — failed)
    sek = min(15, max(G[3], int(-(-(b - a) // 1))))
    pad = ["-af", f"apad=whole_dur={sek}"]
    subprocess.run([Z.programma("ffmpeg"), "-y", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(golos)] + pad +
                   ["-b:a", "192k", str(out)], check=True)
    return out, sek


def dlina_posek(rezhim, dl):
    lo, hi = POSEK[rezhim]
    if dl > hi:
        sys.exit(f"✗ План длиной {dl:.1f} с, модель берёт до {hi} с. Раздели план на два")
    return min(hi, max(lo, int(-(-dl // 1))))


def refy_geroev(pl, s, k, model):
    """Seedance держит лица по картинкам-паспортам героев плана (кроме start-image — до 8 штук). Остальным моделям не передаём."""
    if model != "seedance_2_0":
        return []
    out = []
    for g in k.get("geroi", [])[:6]:
        gs = s.get(f"geroi:{g}", {})
        if g in pl.get("geroi", {}) and gs.get("status") == "gotovo":
            out.append(("image-references", gs["id"]))
    return out


# Проверка клипа на «кашу» (разбор @ibrarazminka 06.12.2026): живость = медиана разницы соседних кадров (36×64, серый, 4 к/с),
# смены = сколько раз кадр через 0,5 с не похож на прошлый (корреляция < 0,55). Откалибровано на 103: 9 клипов-каши — живость 14–37
# или смен 4–9; спокойные (и атака конницы со спины) — живость 1–9,3, смен 0. У эталона каша в 12 % планов, у 103 — в 38 %.
KASHA = {"zhivost": 12.0, "smen": 3}


def zamer_klipa(f, ot=0.4, do=None):
    W, H, n = 36, 64, 36 * 64
    cmd = [Z.programma("ffmpeg"), "-v", "error", "-ss", str(ot)] + (["-to", str(do)] if do else []) + \
          ["-i", str(f), "-vf", f"fps=4,scale={W}:{H},format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    F = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    if len(F) < 3:
        return 0.0, 0

    def corr(a, b):
        ma, mb = sum(a) / n, sum(b) / n
        sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        saa, sbb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
        return sab / ((saa * sbb) ** 0.5) if saa and sbb else 1.0

    d = sorted(sum(abs(x - y) for x, y in zip(F[i], F[i + 1])) / n for i in range(len(F) - 1))
    return round(d[len(d) // 2], 1), sum(1 for i in range(2, len(F), 2) if corr(F[i - 2], F[i]) < 0.55)


def kasha(pl, pechat=True):
    """Список планов-каши (клип есть, план не помечен ekshn). Экшн разрешён только на ekshn: true, и их ≤ 15 %."""
    plohie = []
    for k in pl["plany"]:
        f = pathlib.Path(pl["_papka"]) / "klipy" / f"{k['n']}.mp4"
        if k.get("fayl") or not f.exists():
            continue
        zh, sm = zamer_klipa(f, k.get("ot", 0.4))
        plohoy = (zh > KASHA["zhivost"] or sm >= KASHA["smen"]) and not k.get("ekshn")
        if pechat:
            print(f"  {k['n']:<4} живость {zh:>5}  смен {sm}  {'КАША' if plohoy else 'ок'}{' (ekshn)' if k.get('ekshn') else ''}")
        if plohoy:
            plohie.append(k["n"])
    return plohie


def c_zamer(a):
    p = pathlib.Path(a.papka)
    pl = load(p)
    pl["_papka"] = str(p)
    print("Проверка клипов на кашу (норма: живость ≤ 12, смен картинки < 3; экшн только на ekshn: true):")
    pl_ = kasha(pl)
    print("✓ каши нет" if not pl_ else f"✗ каша: {', '.join(pl_)} — перегенерировать спокойнее (одно действие, без камеры) "
          "или поставить ot/do на чистый кусок, или пометить ekshn: true, если это кульминация")


def lufs(f):
    """Интегральная громкость файла (LUFS) через ebur128; None — не вышло."""
    r = subprocess.run([Z.programma("ffmpeg"), "-v", "info", "-nostats", "-i", str(f), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def c_sobrat(a):
    """Клипы, кадры (без клипа — с наездом), куски лица аватара, голос, музыку — в montazh.json движка ролика (композиция Klipy)."""
    p, dv = pathlib.Path(a.papka), pathlib.Path(a.dvizhok or "")
    pl = load(p)
    if not (dv / "src" / "montazh.json").exists():
        sys.exit(f"✗ {dv}: это не папка движка. Сделай ролик: ролик/rolik.py new \"тема\" --tip kreativ, движок — его папка движок/")
    pub = dv / "public" / "klipy"
    pub.mkdir(parents=True, exist_ok=True)
    golos, words, starts, end = raskladka(p, pl)
    wf = p / "golos" / "words.json"
    if golos:
        shutil.copy(golos, dv / "public" / f"voice{golos.suffix}")
    if words:
        shutil.copy(wf, dv / "src" / "words.json")
    out = []
    for i, k in enumerate(pl["plany"]):
        nado = (starts[i + 1] if i + 1 < len(starts) else end) - starts[i]
        if k.get("fayl"):  # кусок лица аватара или своё видео — ставится как есть, без звука (голос сплошной)
            src = pathlib.Path(k["fayl"])
            src = src if src.is_absolute() else p / src
        else:
            src = p / "klipy" / f"{k['n']}.mp4"
            if not src.exists():
                src = p / "kadry" / f"{k['n']}.png"
        if not src.exists():
            sys.exit(f"✗ План {k['n']}: нет ни клипа, ни кадра ({src})")
        dst = pub / (f"{k['n']}-{src.name}" if k.get("fayl") else src.name)
        post = POST.get(stil(pl)) if (src.suffix == ".mp4" and not k.get("fayl") and k.get("post", True)) else None
        if post:
            r = subprocess.run([Z.programma("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-vf", post, "-an", "-c:v", "libx264", "-crf", "16",
                                "-pix_fmt", "yuv420p", str(dst)], capture_output=True, text=True)
            if r.returncode:
                sys.exit(f"✗ План {k['n']}: пост-обработка не прошла: {r.stderr.strip()[-200:]}")
        else:
            shutil.copy(src, dst)
        # Переход: вспышка на смене блока (поле blok), внутри блока склейка — переходы с ролями, как у эталона.
        novyy_blok = i > 0 and k.get("blok") and k.get("blok") != pl["plany"][i - 1].get("blok")
        el = {"src": f"klipy/{dst.name}", "perehod": k.get("perehod") or ("flash" if novyy_blok else "cut")}
        # Камера монтажом на каждом плане: наезд и отъезд по очереди (эталон: камера едет в 71 % планов, ровно 3–7 %/с).
        # Не трогаем, если камеру уже дала модель (в dvizhenie есть движение камеры) или план задал своё kamera.
        kam_v_klipe = re.search(r"\b(camera|dolly|pan|orbit|tracking|push|pull)\b", k.get("dvizhenie", ""), re.I) and \
            not re.search(r"locked|static", k.get("dvizhenie", ""), re.I)
        kam = k.get("kamera") or ("none" if (src.suffix == ".mp4" and kam_v_klipe) else ("in" if i % 2 == 0 else "out"))
        if src.suffix == ".mp4":
            d = float(subprocess.run([Z.programma("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                                     capture_output=True, text=True).stdout or 0)
            # Клип — сырьё: берём чистую середину. Первые 0,4 с модель отходит от кадра, хвост перерисовывает фон (102 K15).
            ot = k.get("ot", 0.4 if d > 3 else 0)
            polezno = max(0.1, (k.get("do") or d - (0.5 if d > 3 else 0)) - ot)
            if polezno / nado < 0.6:
                sys.exit(f"✗ План {k['n']}: чистого клипа {polezno:.1f} с, а на экране {nado:.1f} с. Раздели план на два (новый кадр) — замедлять сильнее нельзя")
            sk = round(min(1.0, polezno / nado), 3)
            el.update(ot=ot, do=round(ot + nado * sk, 3), skorost=sk, zvuk=False, kamera=kam)
        else:
            el.update(dlit=round(nado, 3), kamera=k.get("kamera", "in"))
        out.append(el)
    muz = next((f for f in sorted((p / "muzyka").glob("*")) if f.suffix in (".mp3", ".wav", ".m4a")), None)
    muz_db = -20
    if muz:
        # Громкость по замеру, а не числом: музыка → −16 LUFS, дальше ставим её на 15 LU тише голоса (правило навыка монтажа).
        r = subprocess.run([Z.programma("ffmpeg"), "-y", "-v", "error", "-i", str(muz), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                            "-ar", "48000", str(dv / "public" / "music.wav")], capture_output=True, text=True)
        if r.returncode:
            shutil.copy(muz, dv / "public" / f"music{muz.suffix}")
        else:
            muz = pathlib.Path("music.wav")
            lg = lufs(dv / "public" / f"voice{golos.suffix}") if golos else None
            muz_db = round((lg - 15) - (-16), 1) if lg is not None else -15
    m = {"format": pl.get("format", "vertical"), "klipy": out, "golos": f"voice{golos.suffix}" if golos else None,
         "muzyka": f"music{muz.suffix}" if muz else None, "muzykaDb": muz_db, "subtitry": bool(words)}
    (dv / "src" / "montazh.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    dl = sum(e.get("dlit") or (e["do"] - e["ot"]) / e.get("skorost", 1) for e in out)
    dliny = [e.get("dlit") or (e["do"] - e["ot"]) / e.get("skorost", 1) for e in out]
    if dliny and max(dliny) < 6 and dl > 30:
        print("⚠ Ритм одной скорости: ни одного плана ≥ 6 с. У эталона длинный спокойный план (6–12 с, из 2–3 клипов) → средние → удар 0,3–1 с.")
    pl["_papka"] = str(p)
    ks = kasha(pl, pechat=False)
    if ks:
        print(f"⚠ Каша в клипах: {', '.join(ks)} (mult.py zamer — подробно). Каша по ролику хуже одного брака: перегенерировать или обрезать.")
    print(f"✓ монтаж собран: {len(out)} планов, {dl:.1f} с. Дальше навык montazh: заголовок-хук, субтитры по правилам монтаж в мульт.md, рендер.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["proverka", "stili", "new", "list", "promty", "smeta", "geroi", "kadry", "klipy", "zamer", "sobrat"])
    ap.add_argument("papka", nargs="?")
    ap.add_argument("--format", default="vertical", choices=list(FORMAT))
    ap.add_argument("--stil", default="A")
    ap.add_argument("--da", type=float)
    ap.add_argument("--zanovo", default="")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--prinyat", help="kadry/klipy: запустить, хотя лист не проходит нормы (причина пишется в sostoyanie.json)")
    ap.add_argument("--dvizhok", help="для sobrat: папка движка ролика")
    a = ap.parse_args()
    if a.cmd not in ("proverka", "stili") and not a.papka:
        sys.exit("✗ Укажи папку проекта: Projects/завод/креатив/<проект>")
    {"proverka": c_proverka, "stili": c_stili, "new": c_new, "list": c_list, "promty": c_promty, "smeta": c_smeta,
     "geroi": c_geroi, "kadry": c_kadry, "klipy": c_klipy, "zamer": c_zamer, "sobrat": c_sobrat}[a.cmd](a)


if __name__ == "__main__":
    main()
