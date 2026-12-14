#!/bin/bash
# Живая запись → готовый рилс на чистой установке: слух → нарезка → план → звуки → обложка → сдача. Mac.
# Запуск: bash test/zhivaya-zapis.sh <HOME ученика>   (его оставляет test/chistaya-ustanovka.sh: <папка>/home; он же и зовёт этот тест)
# Голос теста говорит сам мак (say, Milena), картинка — заставка ffmpeg: чужих записей в репозитории нет.
# Модель слуха (2,3 ГБ) берётся ссылкой из ~/.cache/gigaam настоящего HOME, если она там есть; остальное ставится заново.
set -u
export HOME="${1:?папка HOME ученика}"; REAL="${REAL_HOME:-$(eval echo ~"$(id -un)")}"
export PIP_CACHE_DIR="$REAL/Library/Caches/pip" npm_config_cache="$REAL/.npm"
Z="$HOME/.claude/skills/zavod"; M="$HOME/.claude/skills/montazh"; I="$M/инструменты"; LOG="$HOME/../zhivaya.log"; : > "$LOG"
ok=0; fail=0
pass() { echo "✓ $1"; ok=$((ok+1)); }
nope() { echo "✗ $1"; fail=$((fail+1)); tail -15 "$LOG"; }
py() { sh "$HOME/.claude/umnyi/bin/py" "$@" >> "$LOG" 2>&1; }

if [ ! -e "$HOME/.cache/gigaam" ] && [ -d "$REAL/.cache/gigaam" ]; then mkdir -p "$HOME/.cache"; ln -s "$REAL/.cache/gigaam" "$HOME/.cache/gigaam"; echo "  (модель слуха — ссылкой, не скачивалась)"; fi
py "$Z/install.py" --chasti sluh && py "$I/sluh.py" est && pass "слух поставлен" || { nope "слух"; exit 1; }

py "$Z/ролик/rolik.py" new "живая проба" --tip zhivoe --data 2026-01-01; R="$HOME/Projects/завод/ролики/2026-01-01-живая-проба"; D="$R/движок"; W="$R/исходники/words.json"
FF="$M/.venv/bin/ffmpeg"
say -v Milena -o "$R/исходники/golos.aiff" "Восемь лет я стриг людей в барбершопе. [[slnc 1200]] Потом я начал снимать. [[slnc 1200]] Потом я начал снимать ролики на телефон. [[slnc 1200]] Сегодня мои ролики смотрят сто тысяч человек."
"$FF" -v error -y -f lavfi -i "testsrc2=size=1080x1920:rate=25" -i "$R/исходники/golos.aiff" -vf format=yuv420p -c:v libx264 -preset veryfast -colorspace bt709 -color_range tv -c:a aac -shortest "$R/исходники/запись.mp4" \
  && py "$I/rezka.py" slova "$R/исходники/запись.mp4" -o "$W" && [ -s "$W" ] && pass "слова со временем: $(grep -c '"text"' "$W")" || nope "слова"
cat > "$R/исходники/фразы.txt" <<'EOF'
Восемь лет я стриг | людей в барбершопе.
Потом я начал снимать | ролики на телефон.
Сегодня мои ролики | смотрят сто тысяч человек.
EOF
py "$I/recept.py" "$D/src" --ton sredne --name "живая проба"
py "$I/rezka.py" rez "$R/исходники/запись.mp4" "$W" --dvizhok "$D" --frazy "$R/исходники/фразы.txt" && [ -s "$D/public/clips/zapis.mp4" ] && [ -s "$D/src/plan.json" ] \
  && grep -q '"fps": 25' "$D/src/chastota.json" && pass "нарезка: дубль убран, частота ролика из записи (25)" || nope "нарезка"
grep -q "начал снимать ролики" <(python3 -c "import json,sys;print(' '.join(w['text'] for w in json.load(open(sys.argv[1]))))" "$D/src/words.json") && pass "слова ролика — как в фразах" || nope "слова ролика"
python3 - "$D/src/plan.json" <<'EOF'
import json, sys
f = sys.argv[1]; p = json.load(open(f, encoding="utf-8"))
p.update(ideya="из барбера в блогеры", firmennyi_kadr="сто тысяч крупно")
vid = ["bigsmall", "build", "cifra", "scramble", "type"]
for i, q in enumerate(p["frazy"]):
    q.update(krupnost=1 + i % 2, tekst_vid=vid[i % 5], klyuch=q["tekst"].split()[0].strip(".,"), perehod=["pull", "push", "cut"][i % 3], zvuk=[["vzhuh"], ["klik"], ["pop"]][i % 3], zachem="проба")
    if "сто тысяч" in q["tekst"]: q.update(tekst_vid="cifra", klyuch="сто тысяч")
json.dump(p, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
EOF
py "$I/plan.py" proverka "$D/src" && pass "план годен" || nope "план"
py "$I/musiclib.py" fetch net-takogo; grep -q "✗ net-takogo" "$LOG" && pass "музыка: несуществующий раздел — понятная ошибка" || nope "ошибка музыки"
"$FF" -v error -y -f lavfi -i "sine=frequency=220:duration=20" "$R/исходники/muzyka.wav"
py "$I/zvuki.py" "$R" --muzyka "$R/исходники/muzyka.wav" && [ -s "$D/public/music.wav" ] && [ -s "$D/public/sfx/whoosh1.wav" ] && pass "звуки и музыка в ролике" || nope "звуки"
printf '{ "layout": "number", "number": "8 лет", "text": "*БАРБЕР*", "items": [] }' > "$D/src/cover.json"
(cd "$D" && py "$I/oblozhka.py" stil --accent "#0A6E5C" --plate --fon svetlyy && py "$I/oblozhka.py" sdelat) && [ -s "$R/cover.jpg" ] && pass "светлая обложка" || nope "обложка"
py "$Z/ролик/rolik.py" sdat "$R" && [ -s "$R/готово.mp4" ] && pass "сдача: $R/готово.mp4" || nope "сдача"

# цвет: обложка в готовом файле = cover.jpg, кадр ролика = кадр рендера (0–255, среднее расхождение)
raznica() { "$FF" -v error -i "$1" -ss "$2" -frames:v 1 -vf "scale=540:960:flags=accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24" -f rawvideo - 2>/dev/null > "$HOME/../a.rgb"; "$FF" -v error -i "$3" -ss "$4" -frames:v 1 -vf "scale=540:960:flags=accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24" -f rawvideo - 2>/dev/null > "$HOME/../b.rgb"
  python3 -c "import sys;a,b=(open(f,'rb').read() for f in sys.argv[1:]);print(int(sum(abs(x-y) for x,y in zip(a,b))/max(1,len(a))*10) if a and len(a)==len(b) else 999)" "$HOME/../a.rgb" "$HOME/../b.rgb"; }
c=$(raznica "$R/готово.mp4" 0 "$R/cover.jpg" 0); k=$(raznica "$R/готово.mp4" 2 "$R/рендер/видео.mp4" 2)
[ "$c" -lt 30 ] && [ "$k" -lt 30 ] && pass "обложка и ролик одного цвета (расхождение ${c}/10 и ${k}/10 из 255)" || nope "цвет: обложка ${c}/10, ролик ${k}/10"
echo; echo "ИТОГ живой записи: ✓ $ok, ✗ $fail"; [ "$fail" = 0 ]
