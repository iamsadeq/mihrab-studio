import { loadFont } from "@remotion/fonts";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMessiri } from "@remotion/google-fonts/ElMessiri";
import { loadFont as loadAmiri } from "@remotion/google-fonts/Amiri";
import { measureText } from "@remotion/layout-utils";
import { Easing, Img, interpolate, spring, staticFile } from "remotion";

// Quran.com's surah-name font: the text "033" draws surah 33's calligraphic name (ligature), so it works for all 114.
loadFont({ family: "SuraNames", url: staticFile("fonts/sura_names.ttf") });
const { fontFamily: INTER } = loadInter("normal", { weights: ["500", "600"], subsets: ["latin"] });
const { fontFamily: MESSIRI } = loadMessiri("normal", { weights: ["500"], subsets: ["arabic"] });
// the gold initial when a reciter has no photo yet
const { fontFamily: AMIRI } = loadAmiri("normal", { weights: ["700"], subsets: ["arabic"] });

const GOLD = "#E9C979";
const GOLD_LIGHT = "#F3DC9A";
const OUT = Easing.bezier(0.16, 1, 0.3, 1);
const IN = Easing.bezier(0.7, 0, 0.84, 0);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ramp = (t: number, a: number, b: number, ease = OUT) => interpolate(t, [a, b], [0, 1], { ...clamp, easing: ease });

/* ───────────── Surah title: mushaf calligraphy in a gold cartouche ─────────────
   Intro: the two gold knots appear, the frame draws itself out from them, the panel fills, the calligraphy is
   written in right to left (soft blur to sharp), a light sweeps across it once, then the subtitle settles.
   Outro: the reverse, as if the pen lifts: calligraphy wipes away left to right, the frame undraws into the knots. */
const FRAME_OUTER = "M15 85 L45 45 Q60 10 95 10 H665 Q700 10 715 45 L745 85 L715 125 Q700 160 665 160 H95 Q60 160 45 125 Z";
const FRAME_INNER = "M38 85 L63 52 Q76 24 105 24 H655 Q684 24 697 52 L722 85 L697 118 Q684 146 655 146 H105 Q76 146 63 118 Z";

export const SurahTitle: React.FC<{
  number: number; en: string; range: [number, number]; t: number; dur: number;
  top: number; centerX: number; scale?: number;
}> = ({ number, en, range, t, dur, top, centerX, scale = 1 }) => {
  const o = dur - 1.35; // outro start
  const knots = ramp(t, 0.05, 0.35) * (1 - ramp(t, o + 0.95, o + 1.2, IN));
  const drawOuter = ramp(t, 0.2, 1.0) * (1 - ramp(t, o + 0.45, o + 1.05, IN));
  const drawInner = ramp(t, 0.35, 1.1) * (1 - ramp(t, o + 0.35, o + 0.95, IN));
  const fill = ramp(t, 0.35, 0.9) * (1 - ramp(t, o + 0.5, o + 1.0, IN));
  const write = ramp(t, 0.55, 1.45, Easing.bezier(0.45, 0, 0.2, 1));
  const unwrite = ramp(t, o + 0.05, o + 0.6, IN);
  const sweep = interpolate(t, [1.5, 2.4], [-30, 130], { ...clamp, easing: Easing.inOut(Easing.quad) });
  const sub = ramp(t, 1.0, 1.6) * (1 - ramp(t, o, o + 0.35, IN));
  const W = 760, H = 170;
  const glyph = String(number).padStart(3, "0");
  // each path starts at the left knot; drawing half of it covers the top edge, the mirrored copy the bottom edge
  const dash = (p: number) => ({ strokeDasharray: `${p * 0.5} 2` });
  return (
    <div style={{ position: "absolute", top, left: centerX - W / 2, width: W, transform: `scale(${scale})`,
      transformOrigin: "50% 0%" }}>
      <div style={{ position: "relative", width: W, height: H }}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0, overflow: "visible" }}>
          <defs>
            <linearGradient id="cg" x1="0" x2="1">
              <stop offset="0" stopColor="#b8913e" /><stop offset=".5" stopColor={GOLD_LIGHT} /><stop offset="1" stopColor="#b8913e" />
            </linearGradient>
          </defs>
          <path d={FRAME_OUTER} fill="rgba(10,14,20,0.55)" stroke="none" opacity={fill} />
          {/* two half-paths per frame so it draws outwards from both knots at once */}
          {[FRAME_OUTER, FRAME_INNER].map((d, i) => (
            <g key={i}>
              <path d={d} pathLength={1} fill="none" stroke="url(#cg)" strokeWidth={i ? 1.5 : 3} opacity={i ? 0.8 : 1}
                style={dash(i ? drawInner : drawOuter)} />
              <path d={d} pathLength={1} fill="none" stroke="url(#cg)" strokeWidth={i ? 1.5 : 3} opacity={i ? 0.8 : 1}
                transform={`translate(0 ${H}) scale(1 -1)`} style={dash(i ? drawInner : drawOuter)} />
            </g>
          ))}
          {[15, 745].map((cx) => (
            <g key={cx} transform={`translate(${cx} 85) scale(${knots}) rotate(${(1 - knots) * 90})`}>
              <rect x={-6} y={-6} width={12} height={12} fill="url(#cg)" transform="rotate(45)" />
            </g>
          ))}
        </svg>
        <div style={{
          position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
          // write in from the right (Arabic direction), lift away to the left
          clipPath: `inset(-20% ${unwrite * 100}% -20% ${(1 - write) * 100}%)`,
          filter: `blur(${(1 - write) * 6 + unwrite * 6}px)`,
        }}>
          <div style={{
            fontFamily: "SuraNames", fontSize: 118, lineHeight: 1, color: GOLD_LIGHT,
            backgroundImage: `linear-gradient(100deg, ${GOLD_LIGHT} 0%, ${GOLD_LIGHT} ${sweep - 12}%, #fffaf0 ${sweep}%, ${GOLD_LIGHT} ${sweep + 12}%, ${GOLD_LIGHT} 100%)`,
            WebkitBackgroundClip: "text", backgroundClip: "text", WebkitTextFillColor: "transparent",
            filter: "drop-shadow(0 3px 10px rgba(0,0,0,0.45))",
          }}>{glyph}</div>
        </div>
      </div>
      <div style={{
        marginTop: 18, textAlign: "center", fontFamily: INTER, fontWeight: 500, fontSize: 24,
        letterSpacing: interpolate(sub, [0, 1], [16, 6]), color: "rgba(255,255,255,0.78)", opacity: sub,
        textShadow: "0 2px 10px rgba(0,0,0,0.6)", textTransform: "uppercase",
      }}>
        {en} · {number}:{range[0]}{range[1] !== range[0] ? `–${range[1]}` : ""}
      </div>
    </div>
  );
};

/* ───────────── Reciter badge: photo + name pill ─────────────
   Intro: the photo pops in on a spring while a gold ring draws around it, then the pill unrolls out of the photo
   and the names slide in. A slow light keeps circling the ring.
   Outro (different from the title): names slide back, the pill rolls up into the photo, and the photo flips
   away like a coin. */
export const ReciterBadge: React.FC<{
  photo?: string | null; nameEn: string; nameAr: string; t: number; dur: number; fps: number;
  top: number; centerX: number; scale?: number;
}> = ({ photo, nameEn, nameAr, t, dur, fps, top, centerX, scale = 1 }) => {
  const s0 = 0.7;          // intro start
  const o = dur - 1.45;    // outro start
  const pop = spring({ frame: Math.round((t - s0) * fps), fps, config: { damping: 11, stiffness: 140, mass: 0.7 } });
  const ring = ramp(t, s0 + 0.1, s0 + 0.8);
  const unroll = spring({ frame: Math.round((t - s0 - 0.45) * fps), fps, config: { damping: 18, stiffness: 120 } });
  const names = ramp(t, s0 + 0.75, s0 + 1.25);
  const namesOut = ramp(t, o, o + 0.3, IN);
  const rollUp = ramp(t, o + 0.2, o + 0.6, IN);
  const flip = ramp(t, o + 0.6, o + 1.15, Easing.inOut(Easing.cubic));
  const AV = 72, PAD = 10;
  const open = Math.max(0, Math.min(1.04, unroll)) * (1 - rollUp);
  const textW = Math.ceil(Math.max(
    measureText({ text: nameEn.toUpperCase(), fontFamily: INTER, fontSize: 30, fontWeight: "600", letterSpacing: "3px" }).width,
    measureText({ text: nameAr, fontFamily: MESSIRI, fontSize: 26, fontWeight: "500" }).width,
  )) + 30;
  const fullW = AV + PAD * 2 + textW;
  const w = AV + PAD * 2 + textW * open;
  const glow = (t * 70) % 360; // the light that circles the ring
  const avatar = (
    <div style={{
      position: "relative", width: AV, height: AV, flex: "none",
      transform: `scale(${pop}) perspective(400px) rotateY(${flip * 90}deg)`, opacity: flip < 1 ? 1 : 0,
    }}>
      <div style={{
        position: "absolute", inset: -5, borderRadius: "50%",
        background: `conic-gradient(from ${glow}deg, ${GOLD_LIGHT}, #8d6a28 25%, ${GOLD} 50%, #8d6a28 75%, ${GOLD_LIGHT})`,
        WebkitMask: `conic-gradient(#000 ${ring * 360}deg, transparent 0deg)`,
        mask: `conic-gradient(#000 ${ring * 360}deg, transparent 0deg)`,
      }} />
      <div style={{ position: "absolute", inset: -1, borderRadius: "50%", background: "#0a0c10" }} />
      {photo ? (
        <Img src={staticFile(photo)} style={{ position: "absolute", inset: 1, width: AV - 2, height: AV - 2,
          borderRadius: "50%", objectFit: "cover" }} />
      ) : (
        <div style={{ position: "absolute", inset: 1, borderRadius: "50%", display: "flex", alignItems: "center",
          justifyContent: "center", background: `linear-gradient(135deg, ${GOLD_LIGHT}, #a8823a)`, fontFamily: AMIRI,
          fontWeight: 700, fontSize: 46, lineHeight: 1, paddingBottom: 6, color: "#1a1408",
          boxShadow: "inset 0 0 0 2px rgba(26,20,8,0.25)" }}>{nameAr.replace(/^القارئ\s*/, "").slice(0, 1)}</div>
      )}
    </div>
  );
  return (
    <div style={{ position: "absolute", top, left: centerX - fullW / 2, width: fullW, display: "flex",
      justifyContent: "center", transform: `scale(${scale})`, transformOrigin: "50% 0%" }}>
      <div style={{
        position: "relative", width: w, height: AV + PAD * 2, borderRadius: 60, display: "flex", alignItems: "center",
        padding: PAD, gap: 18, overflow: "hidden",
        background: `rgba(10,12,16,${0.62 * Math.min(1, open * 1.6)})`,
        border: `1px solid rgba(233,201,121,${0.45 * Math.min(1, open * 1.6)})`,
        boxShadow: open > 0.05 ? "0 8px 30px rgba(0,0,0,0.35)" : "none",
      }}>
        {avatar}
        <div style={{
          whiteSpace: "nowrap", opacity: names * (1 - namesOut),
          translate: `${(1 - names) * -24 + namesOut * -24}px 0px`,
        }}>
          <div style={{ fontFamily: INTER, fontWeight: 600, fontSize: 30, letterSpacing: 3, color: "white",
            textTransform: "uppercase", lineHeight: 1.15 }}>{nameEn}</div>
          <div dir="rtl" style={{ fontFamily: MESSIRI, fontWeight: 500, fontSize: 26, color: GOLD, textAlign: "left",
            lineHeight: 1.3 }}>{nameAr}</div>
        </div>
      </div>
    </div>
  );
};
