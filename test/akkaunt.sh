#!/bin/bash
# Отправка до 2 ГБ с Telegram-аккаунта на «новом ученике» (поддельный HOME, с нуля) — Mac/Linux. Windows так не проверить.
# Запуск: bash test/akkaunt.sh <пустая папка>
# Без настоящего входа: живая отправка с аккаунта требует номера человека. Проверяется всё до неё: установка Telethon,
# проверка ключей самим Telegram (поддельные — «не подходят»), путь до 50 МБ ботом (поддельный сервер Bot API),
# больше 50 МБ без входа, защита «только свои чаты, без рассылок» на поддельном списке чатов.
set -u
ZAVOD="$(cd "$(dirname "$0")/.." && pwd)"
BAZA="${1:?пустая папка}"; mkdir -p "$BAZA"; BAZA="$(cd "$BAZA" && pwd)"
REAL_HOME="$HOME"
export PIP_CACHE_DIR="$REAL_HOME/Library/Caches/pip"
export HOME="$BAZA/home"; mkdir -p "$HOME"
unset ZAVOD_PROEKTY ZAVOD_PAPKA ZAVOD_TG_AKKAUNT TG_API_ID TG_API_HASH TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID
PY="${PY:-python3}"
ok=0; fail=0
pass() { echo "✓ $1"; ok=$((ok+1)); }
nope() { echo "✗ $1"; fail=$((fail+1)); }
Z="$HOME/.claude/skills/zavod"; A="$Z/бот/akkaunt.py"

echo "== 1. Завод как git clone (только файлы репозитория) и install.py --chasti akkaunt"
mkdir -p "$Z"; (cd "$ZAVOD" && git ls-files -co --exclude-standard -z | rsync -a --from0 --files-from=- ./ "$Z/")
[ ! -e "$Z/.venv" ] && pass "в копии завода нет .venv" || nope "в копии лишнее"
"$PY" "$Z/install.py" --chasti akkaunt > "$BAZA/install.log" 2>&1 && grep -q "аккаунт Telegram: Telethon стоит" "$BAZA/install.log" \
  && pass "install.py --chasti akkaunt" || { nope "install.py"; tail -20 "$BAZA/install.log"; }
grep -q '^TG_API_ID=$' "$HOME/.claude/.env" && grep -q '^TG_API_HASH=$' "$HOME/.claude/.env" && pass "пустые строки TG_API_ID и TG_API_HASH в ~/.claude/.env" || nope "строки ключей"
"$Z/.venv/bin/python3" -c "import telethon, cryptg, hachoir; print('    Telethon', telethon.__version__)" && pass "Telethon + cryptg в .venv завода" || nope "Telethon в .venv"

echo "== 2. Без ключей"
"$PY" "$A" proverka > "$BAZA/p1.log" 2>&1; kod=$?; cat "$BAZA/p1.log"
[ $kod = 1 ] && grep -q "✗ ключи TG_API_ID и TG_API_HASH" "$BAZA/p1.log" && pass "proverka: просит ключи, где взять" || nope "proverka без ключей"
"$PY" "$A" vhod > "$BAZA/v1.log" 2>&1; grep -q "нет ключа TG_API_ID" "$BAZA/v1.log" && pass "vhod без ключей окно не открывает" || { nope "vhod без ключей"; cat "$BAZA/v1.log"; }

echo "== 3. Поддельные ключи — их проверяет сам Telegram"
sed -i '' -e 's/^TG_API_ID=$/TG_API_ID=12345/' -e 's/^TG_API_HASH=$/TG_API_HASH=0123456789abcdef0123456789abcdef/' "$HOME/.claude/.env"
"$PY" "$A" proverka > "$BAZA/p2.log" 2>&1; cat "$BAZA/p2.log"
grep -q "✗ ключи не подходят" "$BAZA/p2.log" && pass "proverka: Telegram не принял поддельные ключи" || nope "проверка ключей"
"$PY" "$Z/klyuchi.py" akkaunt > "$BAZA/k.log" 2>&1; kod=$?; cat "$BAZA/k.log"
[ $kod = 1 ] && grep -q "✗ Telegram-аккаунт, файлы до 2 ГБ: ключи не подходят" "$BAZA/k.log" && pass "klyuchi.py akkaunt" || nope "klyuchi.py akkaunt"
"$PY" "$A" fayl me "$Z/README.md" > "$BAZA/f.log" 2>&1; grep -q "аккаунт не подключён" "$BAZA/f.log" && pass "fayl без входа: просит vhod" || { nope "fayl без входа"; cat "$BAZA/f.log"; }
[ ! -e "$HOME/.claude/telegram-akkaunt/vhod.json" ] && pass "метки входа нет (пустая сессия не считается входом)" || nope "ложная метка входа"
[ "$(stat -f %Lp "$HOME/.claude/telegram-akkaunt")" = 700 ] && pass "папка входа — только владельцу (700)" || nope "права папки входа"
"$PY" "$Z/proverka.py" > "$BAZA/zp.log" 2>&1; grep -q "файлы больше 50 МБ бот не шлёт: подключи свой Telegram-аккаунт" "$BAZA/zp.log" \
  && pass "proverka.py завода подсказывает подключить аккаунт" || nope "proverka.py завода"

echo "== 4. otpravit: до 50 МБ — ботом (поддельный сервер Bot API), больше — без входа не уходит"
"$PY" - "$BAZA" > "$BAZA/server.port" <<'EOF' &
import http.server, json, pathlib, sys, threading
log = pathlib.Path(sys.argv[1]) / "bot-zaprosy.jsonl"
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n)
        with log.open("a") as f:
            f.write(json.dumps({"put": self.path.split("/")[-1], "bayt": n, "chat": b'name="chat_id"\r\n\r\n777' in body or b'"chat_id": "777"' in body}) + "\n")
        out = json.dumps({"ok": True, "result": {"message_id": 1}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H); print(s.server_address[1], flush=True)
threading.Timer(120, s.shutdown).start(); s.serve_forever()
EOF
SRV=$!; sleep 1; PORT="$(head -1 "$BAZA/server.port")"
sed -i '' 's/^TELEGRAM_BOT_TOKEN=$/TELEGRAM_BOT_TOKEN=123:fake/' "$HOME/.claude/.env"; echo "TELEGRAM_CHAT_ID=777" >> "$HOME/.claude/.env"
mkdir -p "$BAZA/f"; head -c 3000000 /dev/urandom > "$BAZA/f/malenkiy.mp4"; mkfile -n 60m "$BAZA/f/bolshoy.mp4"
ZAVOD_TEST_BOT_API="http://127.0.0.1:$PORT" "$PY" "$A" otpravit "$BAZA/f/malenkiy.mp4" --podpis "проба" > "$BAZA/o1.log" 2>&1; cat "$BAZA/o1.log"
grep -q '"put": "sendVideo", "bayt": 300' "$BAZA/bot-zaprosy.jsonl" && grep -q '"chat": true' "$BAZA/bot-zaprosy.jsonl" \
  && pass "3 МБ ушли ботом: sendVideo в чат человека, файл целиком" || nope "путь ботом"
ZAVOD_TEST_BOT_API="http://127.0.0.1:$PORT" "$PY" "$A" otpravit "$BAZA/f/bolshoy.mp4" > "$BAZA/o2.log" 2>&1; kod=$?; cat "$BAZA/o2.log"
[ $kod != 0 ] && grep -q "бот берёт только до 50 МБ. Подключи аккаунт" "$BAZA/o2.log" && [ "$(wc -l < "$BAZA/bot-zaprosy.jsonl")" -eq 1 ] \
  && pass "63 МБ без входа: бот не пытается, говорит подключить аккаунт" || nope "больше 50 МБ без входа"
kill $SRV 2>/dev/null; wait $SRV 2>/dev/null

echo "== 5. Защита: только свои чаты, без рассылок (поддельный список чатов)"
ZAVOD_TG_AKKAUNT="$BAZA/zhurnal" "$Z/.venv/bin/python3" - "$A" > "$BAZA/zashita.log" 2>&1 <<'EOF'
import asyncio, datetime, importlib.util, sys
from types import SimpleNamespace as N
sp = importlib.util.spec_from_file_location("akkaunt", sys.argv[1]); A = importlib.util.module_from_spec(sp); sp.loader.exec_module(A)
t = datetime.datetime(2026, 12, 21, tzinfo=datetime.timezone.utc)
def dlg(i, name, user=False, group=False, channel=False, **e):
    return N(id=i, name=name, date=t, is_user=user, is_group=group, is_channel=channel, entity=N(**e))
CHATY = [dlg(1, "Я", user=True, is_self=True), dlg(2, "Айбек клиент", user=True, username="aibek"), dlg(3, "Мой бот", user=True, bot=True, username="moy_bot"),
         dlg(4, "Моя группа", group=True, channel=True, creator=True, username="moya"), dlg(5, "Семья", group=True),
         dlg(6, "Крипто чат 50к", group=True, channel=True, username="kripto"), dlg(7, "Новости", channel=True, username="news"),
         dlg(8, "Мой канал", channel=True, admin_rights=N(post_messages=True))]
class C:
    async def iter_dialogs(self, limit=None):
        for d in CHATY: yield d
def proba(q):
    try:
        r = asyncio.run(A.nayti(C(), q)); return "ок " + r[1]
    except SystemExit as e:
        return "нет: " + str(e.code)
zhdem = {"me": "ок", "Айбек": "ок", "@aibek": "ок", "Моя группа": "ок", "Семья": "ок", "Мой канал": "ок",
         "Мой бот": "нет: в «Мой бот» не шлю: это бот", "Крипто": "нет: в «Крипто чат 50к» не шлю: чужая публичная группа",
         "Новости": "нет: в «Новости» не шлю: канал не твой", "@chuzhoy": "нет: «@chuzhoy» нет в твоём списке", "+996555000000": "нет: «+996555000000» нет"}
bad = 0
for q, z in zhdem.items():
    r = proba(q); good = r.startswith(z); bad += not good
    print(("✓" if good else "✗"), q, "→", r[:110])
# рассылка: одно и то же — не больше чем в 3 чата за сутки, всего — 10 чатов
for ch in ("a", "b", "c"):
    A.ne_rassylka(ch, "rolik"); A.zapisat(ch, "rolik")
A.ne_rassylka("me", "rolik"); A.ne_rassylka("a", "rolik")
try:
    A.ne_rassylka("d", "rolik"); print("✗ 4-й чат с тем же файлом пропущен"); bad += 1
except SystemExit as e:
    print("✓ 4-й чат с тем же файлом →", str(e.code)[:70])
for i in range(7):
    A.zapisat(f"x{i}", f"drugoe{i}")
try:
    A.ne_rassylka("y", "novoe"); print("✗ 11-й чат за сутки пропущен"); bad += 1
except SystemExit as e:
    print("✓ 11-й чат за сутки →", str(e.code)[:70])
sys.exit(1 if bad else 0)
EOF
kod=$?; cat "$BAZA/zashita.log"; [ $kod = 0 ] && pass "защита чатов и рассылок" || nope "защита"

echo "== 6. Отправка с аккаунта на поддельном клиенте (сеть и вход подменены): otpravit больше 50 МБ, видео с обложкой, длинная подпись"
mkdir -p "$BAZA/obl"; head -c 20000 /dev/urandom > "$BAZA/obl/obl.jpg"
ZAVOD_TG_AKKAUNT="$BAZA/akk6" "$Z/.venv/bin/python3" - "$A" "$BAZA" > "$BAZA/akk6.log" 2>&1 <<'EOF'
import asyncio, datetime, importlib.util, json, pathlib, sys
from types import SimpleNamespace as N
sp = importlib.util.spec_from_file_location("akkaunt", sys.argv[1]); A = importlib.util.module_from_spec(sp); sp.loader.exec_module(A)
B = pathlib.Path(sys.argv[2]); t = datetime.datetime(2026, 12, 21, tzinfo=datetime.timezone.utc)
vyzovy, bot = [], []
class C:  # поддельный Telethon-клиент: записывает, что завод отправил
    async def connect(self): pass
    async def disconnect(self): pass
    async def is_user_authorized(self): return True
    async def iter_dialogs(self, limit=None):
        yield N(id=1, name="Я", date=t, is_user=True, is_group=False, is_channel=False, entity=N(is_self=True))
        yield N(id=9, name="Клиент Айбек", date=t, is_user=True, is_group=False, is_channel=False, entity=N(username="aibek"))
    async def send_file(self, chat, f, **kw): vyzovy.append(("send_file", chat, pathlib.Path(f).name, kw.get("force_document"), kw.get("caption"))); return N(id=5)
    async def send_message(self, chat, text, file=None, reply_to=None):
        vyzovy.append(("send_message", chat, text[:20], type(file).__name__ if file else None, getattr(file, "video_cover", None) is not None)); return N(id=6)
    async def upload_file(self, f, progress_callback=None):
        if progress_callback: progress_callback(100, 100)
        return N(name=pathlib.Path(f).name)
    async def get_input_entity(self, chat): return N()
    async def __call__(self, req): return N(photo=N(id=1, access_hash=2, file_reference=b"x"))
A.klient = lambda: C()
A.bot = lambda metod, polya, fayly=None: bot.append((metod, polya.get("text", ""))) or {"ok": True}
A.PAPKA.mkdir(parents=True, exist_ok=True); A.SESSIYA.with_suffix(".session").write_bytes(b""); A.METKA.write_text("{}")
A.otpravit(B / "f" / "bolshoy.mp4", "подпись к ролику", None)
asyncio.run(A.s_akkaunta("Айбек", [B / "f" / "malenkiy.mp4"], "п" * 1500, True, B / "obl" / "obl.jpg", ""))
for v in vyzovy + bot: print(v)
z = [json.loads(s) for s in A.ZHURNAL.read_text().splitlines()]
proby = [
  (vyzovy[0][:5] == ("send_file", "me", "bolshoy.mp4", False, "подпись к ролику"), "63 МБ ушли с аккаунта в Избранное как видео, с подписью"),
  (bot == [("sendMessage", "📦 bolshoy.mp4 (63 МБ) ушёл в «Избранное» с твоего аккаунта, целиком: бот берёт только до 50 МБ.")], "бот сказал человеку, где файл"),
  (vyzovy[1][3:] == ("InputMediaUploadedDocument", True) and vyzovy[1][2] == "", "видео с обложкой (video_cover), подпись длиннее 1000 — не в подписи"),
  (vyzovy[2][:3] == ("send_message", vyzovy[1][1], "п" * 20), "длинная подпись — отдельным сообщением под видео"),
  ([x["chat"] for x in z] == ["me", "9"], "журнал отправок записан (Избранное и клиент)"),
]
for good, chto in proby: print(("✓ " if good else "✗ ") + chto)
sys.exit(0 if all(g for g, _ in proby) else 1)
EOF
kod=$?; cat "$BAZA/akk6.log"; [ $kod = 0 ] && pass "отправка с аккаунта (поддельный клиент)" || nope "отправка с аккаунта"

echo; echo "ИТОГ: ✓ $ok, ✗ $fail"; [ "$fail" = 0 ]
