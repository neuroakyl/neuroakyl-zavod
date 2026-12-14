// Ролик 117 «Энергетик» — комикс: кадры (public/img/pNN.jpg, higgsfield.ai) сменяются по словам диктора.
// Движение кодом: наезд/отъезд, въезд панели, разделённый экран, тряска на двух ударах, комикс-слова, линии удара.
import React from "react";
import { AbsoluteFill, Audio, Img, Sequence, interpolate, staticFile, useCurrentFrame, Easing } from "remotion";
import { useFonts, fit } from "./fonts";
import { F, words, at, clamp, has, rand } from "./lib";
import { VYBOR } from "./settings";

export const K_FPS = 30;
const LAST = words.at(-1)!.end;
const TAIL = 1.3; // финальный образ без слов
const RING = 0.7; // кольцо: возврат на первый кадр
export const K_DURATION = Math.round((LAST + TAIL + RING) * K_FPS) / K_FPS;

const LIME = "#C6FF1A";
const YEL = "#FFE500";
const MAG = "#FF2E88";
const INK = "#0B0B0D";
const PAPER = "#F3EEDF";
const dbv = (g: number) => Math.pow(10, g / 20);
const out = Easing.bezier(0.16, 1, 0.3, 1);
const back = Easing.bezier(0.34, 1.56, 0.64, 1);
const kk = (t: number, a: number, d = 0.25, e = out) => interpolate(t, [a, a + d], [0, 1], { ...clamp, easing: e });

// ── якоря по словам ──
const T = {
  jeti: at("жети"), kg: at("кыргызстан"), juz: at("жүз"), bul: at("=бул"), on: at("=он"), taksist: at("таксист"), student: at("студент"),
  jarym: at("жарымын"), kalgan: at("калганын"), kazyna: at("казынага"), mlrd: at("=бир", 20), noyabr: at("ноябрда"), tapshyr: at("тапшырды"),
  seg: at("сегизинчи"), alty: at("алты"), emi: at("=эми"), dolboor: at("долбоору"), satkan: at("саткан"), jyiyrma: at("жыйырма", 30),
  iri: at("=ири"), jeti2: at("жети", 30), dolboor2: at("долбоор", 39), talkuu: at("талкууда"), otup: at("өтүп"), kontr: at("контрабандадан"), katuu: at("катуу"),
};
const C = 0.12; // картинка меняется чуть раньше фразы
const END = LAST + TAIL;

type Enter = "cut" | "left" | "right" | "up" | "punch";
type Shot = {
  a: number; b: number; img: string; enter: Enter;
  s: [number, number]; ox?: number; oy?: number; // масштаб от→до и точка наезда (%)
  jump?: { t: number; s: number; ox: number; oy: number; subY?: number }; // subY — субтитр уходит от главного в кадре // жёсткая смена крупности внутри панели (читаем кадр как страницу)
  half?: "top" | "bottom"; // разделённый экран
  lit?: number; // до этой секунды панель тёмная (ждёт своей фразы), потом зажигается
};
const SHOTS: Shot[] = [
  { a: 0, b: T.kg - C, img: "p01", enter: "cut", s: [1.3, 1.1], ox: 56, oy: 62 },
  // сначала человечек у подножия, на «жүз жыйырма тогуз» — отъезд: вся гора
  { a: T.kg - C, b: T.bul - C, img: "p02", enter: "left", s: [1.75, 1.62], ox: 47, oy: 97, jump: { t: T.juz - 0.05, s: 1.0, ox: 50, oy: 50 } },
  // бешик крупно → на «он жети» весь ряд банок и апа
  { a: T.bul - C, b: T.taksist - C, img: "p03", enter: "up", s: [1.55, 1.68], ox: 30, oy: 10, jump: { t: T.on - 0.05, s: 1.0, ox: 50, oy: 60 } },
  { a: T.taksist - C, b: T.student - C, img: "p04", enter: "right", s: [1.05, 1.16], ox: 52, oy: 38 },
  { a: T.student - C, b: T.jarym - C, img: "p05", enter: "cut", s: [1.16, 1.04], ox: 58, oy: 46 },
  { a: T.jarym - C, b: T.kazyna - C, img: "p06a", enter: "left", s: [1.04, 1.14], ox: 40, oy: 60, half: "top" },
  { a: T.jarym - C + 0.12, b: T.kazyna - C, img: "p06b", enter: "right", s: [1.14, 1.04], ox: 35, oy: 50, half: "bottom", lit: T.kalgan - C },
  // банка льёт монеты крупно → на «бир миллиард» весь сундук
  { a: T.kazyna - C, b: T.noyabr - C, img: "p07", enter: "punch", s: [1.5, 1.6], ox: 50, oy: 14, jump: { t: T.mlrd - 0.05, s: 1.0, ox: 50, oy: 60 } },
  { a: T.noyabr - C, b: T.seg - C, img: "p08", enter: "cut", s: [1.04, 1.12], ox: 50, oy: 40, jump: { t: T.tapshyr - 0.05, s: 1.42, ox: 44, oy: 56 } },
  { a: T.seg - C, b: T.emi - C, img: "p09", enter: "left", s: [1.02, 1.1], ox: 55, oy: 50, jump: { t: T.alty - 0.05, s: 1.55, ox: 26, oy: 70 } },
  { a: T.emi - C, b: T.satkan - C, img: "p10a", enter: "punch", s: [1.12, 1.03], ox: 50, oy: 52 },
  { a: T.satkan - C, b: T.iri - C, img: "p10b", enter: "right", s: [1.3, 1.36], ox: 50, oy: 100, jump: { t: T.jyiyrma - 0.05, s: 1.55, ox: 40, oy: 100 } },
  { a: T.iri - C, b: T.dolboor2 - C, img: "p11", enter: "cut", s: [1.02, 1.1], ox: 50, oy: 52, jump: { t: T.jeti2 - 0.05, s: 1.3, ox: 50, oy: 55 } },
  { a: T.dolboor2 - C, b: T.otup - C, img: "p12", enter: "up", s: [1.35, 1.42], ox: 48, oy: 15, jump: { t: T.talkuu - 0.05, s: 1.6, ox: 48, oy: 100, subY: 610 } },
  { a: T.otup - C, b: END, img: "p13", enter: "left", s: [1.0, 1.08], ox: 50, oy: 45, jump: { t: T.katuu - 0.05, s: 1.5, ox: 10, oy: 43 } },
  { a: END, b: K_DURATION + 0.1, img: "p01", enter: "punch", s: [1.3, 1.2], ox: 56, oy: 62 },
];

// ── комикс-слова (только слова сценария) ──
type Big = { a: number; d: number; text: string; y: number; size: number; col?: string; rot?: number; count?: [number, number]; stamp?: boolean; cover?: number }; // cover — сколько слов диктора слово заменяет (в субтитрах их нет)
const BIG: Big[] = [
  { a: T.jeti, d: 1.35, text: "7 ЖЫЛ", y: 300, size: 260, col: YEL, rot: -5, cover: 2 },
  { a: T.juz, d: 2.6, text: "129 МЛН|БАНКА", y: 560, size: 190, col: LIME, rot: -3, count: [0, 129], cover: 5 },
  { a: T.on, d: 1.55, text: "17|БАНКА", y: 260, size: 230, col: YEL, rot: 4, cover: 3 },
  { a: T.mlrd, d: 1.9, text: "1 МЛРД|СОМ", y: 640, size: 200, col: YEL, rot: -4, cover: 3 },
  { a: T.noyabr, d: 1.5, text: "НОЯБРЬ", y: 290, size: 190, col: YEL, rot: -4, cover: 1 },
  { a: T.seg, d: 2.0, text: "8-ДЕКАБРЬ", y: 300, size: 170, col: YEL, rot: 3, cover: 2 },
  { a: T.alty, d: 1.3, text: "6 АЙ", y: 330, size: 230, col: MAG, rot: -5, cover: 2 },
  { a: T.dolboor, d: 0.95, text: "ДОЛБООР", y: 300, size: 170, col: MAG, rot: -12, stamp: true },
  { a: T.jyiyrma, d: 1.45, text: "20 000|СОМ", y: 260, size: 200, col: YEL, rot: 4, cover: 3 },
  { a: T.jeti2, d: 1.75, text: "7 ЖЫЛГА|ЧЕЙИН", y: 260, size: 200, col: YEL, rot: -4, cover: 3 },
  { a: T.talkuu, d: 1.6, text: "ТАЛКУУДА", y: 250, size: 170, col: MAG, rot: 3, cover: 1 },
];
const HITS = [T.jeti, T.jeti2]; // тряска — два главных удара
const FLASH = [T.kazyna - C, T.emi - C, END]; // белая вспышка на смене блока

const Panel: React.FC<{ sh: Shot; t: number }> = ({ sh, t }) => {
  const u = interpolate(t, [sh.a, sh.b], [0, 1], clamp);
  const jumped = sh.jump && t >= sh.jump.t;
  const base = jumped ? sh.jump!.s + 0.05 * interpolate(t, [sh.jump!.t, sh.b], [0, 1], clamp) : sh.s[0] + (sh.s[1] - sh.s[0]) * u;
  const ox = jumped ? sh.jump!.ox : sh.ox ?? 50;
  const oy = jumped ? sh.jump!.oy : sh.oy ?? 50;
  const e = kk(t, sh.a, sh.enter === "punch" ? 0.2 : 0.24);
  const dx = sh.enter === "left" ? (1 - e) * -1080 : sh.enter === "right" ? (1 - e) * 1080 : 0;
  const dy = sh.enter === "up" ? (1 - e) * 1920 : 0;
  const pz = sh.enter === "punch" ? 1 + (1 - e) * 0.16 : 1;
  const jz = jumped ? 1 + (1 - kk(t, sh.jump!.t, 0.18)) * 0.05 : 1;
  const dark = sh.lit !== undefined && t < sh.lit;
  const lz = sh.lit !== undefined && !dark ? 1 + (1 - kk(t, sh.lit, 0.2)) * 0.1 : 1;
  const src = `img/${sh.img}.jpg`;
  const box: React.CSSProperties = sh.half
    ? { position: "absolute", left: 0, width: 1080, height: 972, top: sh.half === "top" ? 0 : 948,
        clipPath: sh.half === "top" ? "polygon(0 0,100% 0,100% 92%,0 100%)" : "polygon(0 8%,100% 0,100% 100%,0 100%)" }
    : { position: "absolute", inset: 0 };
  return (
    <div style={{ ...box, overflow: "hidden", transform: `translate(${dx}px,${dy}px)`, background: INK, boxShadow: sh.enter === "cut" ? undefined : `0 0 0 14px ${INK}` }}>
      {has(src) ? (
        <Img src={staticFile(src)} style={{ width: "100%", height: "100%", objectFit: "cover", transform: `scale(${base * pz * jz * lz})`, transformOrigin: `${ox}% ${oy}%`, filter: dark ? "grayscale(1) brightness(0.3)" : undefined }} />
      ) : (
        <AbsoluteFill style={{ background: `hsl(${(rand(sh.a + 3) * 360) | 0} 45% 28%)`, color: "#fff", fontSize: 120, fontFamily: F.ui, fontWeight: 900, alignItems: "center", justifyContent: "center" }}>{sh.img}</AbsoluteFill>
      )}
    </div>
  );
};

// полутон по краям + линии удара
const Halftone: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: "none", mixBlendMode: "multiply", opacity: 0.5,
    backgroundImage: "radial-gradient(circle, rgba(0,0,0,0.9) 22%, transparent 24%)", backgroundSize: "13px 13px",
    WebkitMaskImage: "radial-gradient(ellipse 78% 70% at 50% 46%, transparent 62%, #000 100%)", maskImage: "radial-gradient(ellipse 78% 70% at 50% 46%, transparent 62%, #000 100%)" }} />
);
const Speed: React.FC<{ t: number; a: number; cy: number }> = ({ t, a, cy }) => {
  const u = interpolate(t, [a, a + 0.5], [0, 1], clamp);
  if (t < a || u >= 1) return null;
  const N = 46;
  return (
    <svg width={1080} height={1920} style={{ position: "absolute", inset: 0, opacity: 1 - u * u }}>
      {Array.from({ length: N }, (_, i) => {
        const ang = (i / N) * Math.PI * 2 + rand(i) * 0.1;
        const r0 = 430 + rand(i + 9) * 170 + u * 120, r1 = 1500;
        const wd = 5 + rand(i + 40) * 16;
        const x0 = 540 + Math.cos(ang) * r0, y0 = cy + Math.sin(ang) * r0 * 1.25, x1 = 540 + Math.cos(ang) * r1, y1 = cy + Math.sin(ang) * r1 * 1.25;
        const nx = -Math.sin(ang) * wd, ny = Math.cos(ang) * wd;
        return <polygon key={i} points={`${x0},${y0} ${x1 + nx},${y1 + ny} ${x1 - nx},${y1 - ny}`} fill={i % 3 === 0 ? INK : "#fff"} />;
      })}
    </svg>
  );
};

const BigWord: React.FC<{ b: Big; t: number }> = ({ b, t }) => {
  if (t < b.a || t > b.a + b.d) return null;
  const e = interpolate(t, [b.a, b.a + 0.2], [0, 1], { ...clamp, easing: back });
  const o = interpolate(t, [b.a + b.d - 0.12, b.a + b.d], [1, 0], clamp);
  let text = b.text;
  if (b.count) {
    const n = Math.round(interpolate(t, [b.a, b.a + 0.9], b.count, { ...clamp, easing: Easing.bezier(0.2, 0.6, 0.3, 1) }));
    text = text.replace(String(b.count[1]), String(n));
  }
  const sc = b.stamp ? 2.2 - 1.2 * e : 0.55 + 0.45 * e;
  const lines = text.split("|");
  const size = Math.min(b.size, ...lines.map((l) => fit(l, F.ui, b.stamp ? 620 : 760, b.size, 900)));
  return (
    <div style={{ position: "absolute", left: 60, right: 150, top: b.y, display: "flex", justifyContent: "center", opacity: o }}>
      <div style={{
        fontFamily: F.ui, fontWeight: 900, fontStyle: "italic", fontSize: size, lineHeight: 0.98, letterSpacing: -2, whiteSpace: "nowrap", textAlign: "center", color: b.col ?? YEL,
        WebkitTextStroke: `${Math.round(size * 0.075)}px ${INK}`, paintOrder: "stroke fill", textShadow: `${Math.round(size * 0.06)}px ${Math.round(size * 0.07)}px 0 ${INK}`,
        transform: `rotate(${b.rot ?? 0}deg) scale(${sc})`,
        ...(b.stamp ? { border: `14px solid ${MAG}`, padding: "10px 36px", borderRadius: 18, WebkitTextStroke: "0", textShadow: "none", background: "rgba(243,238,223,0.9)", fontStyle: "normal" } : {}),
      }}>{lines.map((l, i) => <div key={i}>{l}</div>)}</div>
    </div>
  );
};

// субтитры: 2–3 слова, одно место, звучащее слово лаймом; слова, которые заменило комикс-слово, в субтитры не идут
const GROUPS = (() => {
  const g: { a: number; b: number; ws: typeof words }[] = [];
  let cur: typeof words = [];
  const flush = () => { if (cur.length) { g.push({ a: cur[0].start, b: cur.at(-1)!.end, ws: cur }); cur = []; } };
  const hid = new Set<number>();
  for (const b of BIG) if (b.cover) { const i = words.findIndex((w) => Math.abs(w.start - b.a) < 0.02); if (i >= 0) for (let k = 0; k < b.cover; k++) hid.add(i + k); }
  for (const [wi, x] of words.entries()) {
    if (hid.has(wi)) { flush(); continue; }
    const len = cur.reduce((n, c) => n + c.text.length + 1, 0) + x.text.length;
    if (cur.length >= 3 || (cur.length && len > 19)) flush();
    cur.push(x);
    if (/[.,!?]$/.test(x.text)) flush();
  }
  flush();
  return g.map((x, i) => ({ ...x, b: Math.min(g[i + 1]?.a ?? x.b + 0.4, x.b + 0.4) }));
})();
const Subs: React.FC<{ t: number; top: number }> = ({ t, top }) => {
  const g = GROUPS.find((x) => t >= x.a - 0.03 && t < x.b);
  if (!g) return null;
  const e = kk(t, g.a - 0.03, 0.12);
  return (
    <div style={{ position: "absolute", left: 90, right: 160, top, display: "flex", justifyContent: "center", gap: 20, flexWrap: "wrap", transform: `translateY(${(1 - e) * 16}px)`, opacity: e }}>
      {g.ws.map((x, i) => {
        const on = t >= x.start - 0.02 && t < x.end + 0.06;
        return (
          <span key={i} style={{ fontFamily: F.ui, fontWeight: 900, fontSize: 74, textTransform: "uppercase", letterSpacing: -0.5, color: on ? LIME : "#fff",
            WebkitTextStroke: `10px ${INK}`, paintOrder: "stroke fill", textShadow: `5px 6px 0 ${INK}`, transform: `scale(${on ? 1.04 : 1})` }}>
            {x.text.replace(/[.,]$/, "")}
          </span>
        );
      })}
    </div>
  );
};

// ── звук ──
type S = { t: number; f: string; g: number };
const cuts = SHOTS.slice(1).map((s) => s.a);
const SFX: S[] = [
  { t: 0, f: "sub", g: -9 },
  ...HITS.map((t) => ({ t: t - 0.03, f: "hit", g: -10 })),
  ...cuts.map((t, i) => ({ t: t - 0.1, f: i % 2 ? "whoosh2" : "whoosh1", g: -19 })),
  ...BIG.filter((b) => !HITS.includes(b.a)).map((b) => ({ t: b.a - 0.02, f: b.stamp ? "stamp" : "pop", g: b.stamp ? -11 : -17 })),
  { t: T.kazyna, f: "coins", g: -15 },
  { t: T.tapshyr - 0.02, f: "stamp", g: -12 },
  { t: T.kalgan - C, f: "pop", g: -15 },
  { t: T.iri + 0.1, f: "siren", g: -19 },
  { t: T.seg - 0.1, f: "gate", g: -15 },
  { t: END - 0.03, f: "hit", g: -11 },
];
const musicDb = (t: number) => {
  const base = -15;
  const intro = interpolate(t, [0, 0.25], [-30, 0], clamp);
  const tail = interpolate(t, [LAST + 0.1, LAST + 0.6], [0, 6], clamp); // в финале без слов музыка поднимается
  const fade = interpolate(t, [K_DURATION - 0.35, K_DURATION], [0, -40], clamp);
  return base + intro + tail + fade;
};
const Zvuk: React.FC = () => {
  const st = VYBOR.stem;
  return (
    <>
      {(st === "all" || st === "voice") && has("voice.wav") && <Audio src={staticFile("voice.wav")} volume={dbv(2)} />}
      {(st === "all" || st === "music") && has("music.wav") && <Audio src={staticFile("music.wav")} volume={(f) => dbv(musicDb(f / K_FPS))} />}
      {(st === "all" || st === "sfx") && SFX.filter((s) => has(`sfx/${s.f}.wav`)).map((s, i) => (
        <Sequence key={i} from={Math.max(0, Math.round(s.t * K_FPS))} layout="none">
          <Audio src={staticFile(`sfx/${s.f}.wav`)} volume={dbv(s.g)} />
        </Sequence>
      ))}
    </>
  );
};

export const Komiks: React.FC = () => {
  useFonts();
  const f = useCurrentFrame();
  const t = f / K_FPS;
  const live = SHOTS.filter((s) => t >= s.a - 0.001 && t < s.b + 0.26); // старый кадр держится под въезжающим
  let shx = 0, shy = 0;
  for (const h of HITS) {
    const u = t - h;
    if (u >= 0 && u < 0.4) { const a = 22 * (1 - u / 0.4); shx += Math.sin(u * 95) * a; shy += Math.cos(u * 81) * a; }
  }
  const fl = Math.max(...FLASH.map((x) => interpolate(t, [x - 0.02, x + 0.03, x + 0.2], [0, 0.85, 0], clamp)));
  return (
    <AbsoluteFill style={{ background: INK }}>
      <AbsoluteFill style={{ transform: `translate(${shx}px,${shy}px) scale(1.03)` }}>
        {live.map((s) => <Panel key={s.img + s.a} sh={s} t={t} />)}
      </AbsoluteFill>
      <Halftone />
      <Speed t={t} a={T.jeti} cy={860} />
      <Speed t={t} a={T.jeti2} cy={860} />
      {BIG.map((b, i) => <BigWord key={i} b={b} t={t} />)}
      <Subs t={t} top={(() => { const c = SHOTS.find((s) => t >= s.a && t < s.b && s.jump?.subY && t >= s.jump.t); return c?.jump?.subY ?? 1335; })()} />
      <AbsoluteFill style={{ background: "#fff", opacity: fl, pointerEvents: "none" }} />
      <Zvuk />
    </AbsoluteFill>
  );
};
