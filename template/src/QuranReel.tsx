import { Audio, Video } from "@remotion/media";
import { loadFont } from "@remotion/fonts";
import { fitText } from "@remotion/layout-utils";
import { loadFont as loadNaskh } from "@remotion/google-fonts/NotoNaskhArabic";
import { loadFont as loadCrimson } from "@remotion/google-fonts/CrimsonPro";
import { useEffect, useMemo, useState } from "react";
import {
  AbsoluteFill,
  cancelRender,
  continueRender,
  delayRender,
  Easing,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { ReelProps, Segment } from "./types";
import { ReciterBadge, SurahTitle } from "./Branding";

// Quran text font: KFGQPC UthmanicHafs v18, the matched pair for text_qpc_hafs.
loadFont({ family: "UthmanicHafs", url: staticFile("fonts/UthmanicHafs1Ver18.woff2") });
const { fontFamily: NASKH } = loadNaskh("normal", { weights: ["400", "500"], subsets: ["arabic"] });
const { fontFamily: CRIMSON } = loadCrimson("normal", { weights: ["500", "600"], subsets: ["latin"] });

/** QPC V2 mushaf fonts: one per page; each word is a single glyph drawn in its page's font. */
const usePageFonts = (pages: number[]) => {
  const [ready, setReady] = useState(pages.length === 0);
  const [handle] = useState(() => (pages.length ? delayRender("QPC page fonts") : null));
  useEffect(() => {
    if (!pages.length || handle === null) return;
    Promise.all(pages.map((p) => loadFont({ family: `qpc${p}`, url: staticFile(`fonts/v2/p${p}.woff2`) })))
      .then(() => {
        setReady(true);
        continueRender(handle);
      })
      .catch((err) => cancelRender(err));
  }, [handle, pages]);
  return ready;
};

const GOLD = "#F1D48A";

// Vertical follows the 1080x1920 Reels safe zone: nothing in the top 220 px or bottom 450 px,
// and the column stays left of the like/comment buttons (x <= 980).
const LAYOUTS = {
  vertical: { side: 100, centerTop: 600, centerH: 700, ayahMinH: 230, fitW: 860, maxAyah: 112,
    en: 37, enLong: 32 },
  horizontal: { side: 220, centerTop: 250, centerH: 600, ayahMinH: 210, fitW: 1380, maxAyah: 118,
    en: 35, enLong: 30 },
  // original footage, text in a frosted pill over the lower part (above Instagram's bottom 450 px)
  pill: { side: 110, centerTop: 1078, centerH: 330, ayahMinH: 150, fitW: 780, maxAyah: 84,
    en: 32, enLong: 28 },
} as const;
type Layout = (typeof LAYOUTS)[keyof typeof LAYOUTS];

// where the surah cartouche and the reciter badge sit (top-left anchored, centred on cx)
const BRAND = {
  vertical: { cx: 540, titleTop: 250, titleScale: 1, badgeTop: 1335, badgeScale: 1 },
  horizontal: { cx: 960, titleTop: 34, titleScale: 0.78, badgeTop: 935, badgeScale: 0.9 },
  footage: { cx: 540, titleTop: 250, titleScale: 0.82, badgeTop: 1335, badgeScale: 0.95 },
  // footage + pill: text pill takes the bottom, so the badge sits under the title
  pill: { cx: 540, titleTop: 250, titleScale: 0.82, badgeTop: 470, badgeScale: 0.85 },
} as const;
const EASE = Easing.bezier(0.16, 1, 0.3, 1);
const AR_TO_EN = (s: string) => s.replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)));

const fade = (t: number, start: number, end: number, inS = 0.35, outS = 0.25) =>
  interpolate(t, [start, start + inS, end - outS, end], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: [EASE, Easing.linear, Easing.in(Easing.quad)],
  });

/** Consecutive segments of the same ayah, so the translation stays put while the Arabic lines change. */
const ayahBlocks = (segs: Segment[]) => {
  const out: { seg: Segment; start: number; end: number }[] = [];
  for (const s of segs) {
    const last = out[out.length - 1];
    if (last && last.seg.ayah === s.ayah) last.end = s.end;
    else out.push({ seg: s, start: s.start, end: s.end });
  }
  return out;
};

const AyahNumber: React.FC<{ n: string; size: number }> = ({ n, size }) => (
  <span
    style={{
      display: "inline-flex",
      alignItems: "center",
      justifyContent: "center",
      width: size * 0.78,
      height: size * 0.78,
      marginInline: size * 0.12,
      borderRadius: "50%",
      border: `${Math.max(2, size * 0.035)}px solid ${GOLD}`,
      boxShadow: `inset 0 0 0 ${size * 0.05}px rgba(241,212,138,0.25)`,
      fontFamily: NASKH,
      fontSize: size * 0.34,
      color: GOLD,
      verticalAlign: "middle",
      lineHeight: 1,
      translate: `0px ${size * 0.06}px`,
    }}
  >
    {n}
  </span>
);

/** The width-fitting size of one line, measured with its own (loaded) Quran font. */
const lineFitSize = (seg: Segment, L: Layout) => {
  const mushaf = seg.words.every((w) => w.g && w.p);
  const text = mushaf
    ? seg.words.map((w) => w.g).join(" ") + (seg.endGlyph ? " " + seg.endGlyph.g : "")
    : seg.words.map((w) => w.t).join(" ") + (seg.number ? " ۝۝" : "");
  return fitText({ text, withinWidth: L.fitW, fontFamily: mushaf ? `qpc${seg.words[0].p}` : "UthmanicHafs" }).fontSize;
};

const AyahLine: React.FC<{ seg: Segment; t: number; L: Layout; size: number }> = ({ seg, t, L, size }) => {
  const mushaf = seg.words.every((w) => w.g && w.p);
  const fam = (p?: number) => (mushaf && p ? `qpc${p}` : "UthmanicHafs");
  void L;
  const appear = fade(t, seg.start, seg.end);
  return (
    <div
      dir="rtl"
      style={{
        opacity: appear,
        translate: `0px ${interpolate(t, [seg.start, seg.start + 0.45], [26, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: EASE,
        })}px`,
        fontFamily: "UthmanicHafs",
        fontSize: size,
        lineHeight: 1.55,
        color: "white",
        textAlign: "center",
        textShadow: "0 4px 24px rgba(0,0,0,0.55)",
      }}
    >
      {seg.words.map((w, i) => {
        const lit = interpolate(t, [w.start - 0.05, w.start + 0.12], [0.42, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        const active = t >= w.start && t < w.end;
        return (
          <span
            key={i}
            style={{
              fontFamily: fam(w.p),
              opacity: lit,
              textShadow: active
                ? `0 0 28px rgba(241,212,138,0.55), 0 4px 24px rgba(0,0,0,0.55)`
                : undefined,
            }}
          >
            {mushaf ? w.g : w.t}
            {i < seg.words.length - 1 ? " " : ""}
          </span>
        );
      })}
      {mushaf && seg.endGlyph ? (
        <span style={{ fontFamily: fam(seg.endGlyph.p), color: GOLD }}> {seg.endGlyph.g}</span>
      ) : seg.number ? (
        <AyahNumber n={seg.number} size={size} />
      ) : null}
    </div>
  );
};

export const QuranReel: React.FC<ReelProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = frame / fps;
  const seg = props.segments.find((s) => t >= s.start && t < s.end);
  const block = ayahBlocks(props.segments).find((b) => t >= b.start && t < b.end);
  const showEn = props.style !== "B";
  const showTafsir = props.style !== "A";
  const footage = !!props.footage;
  const textStyle = props.textStyle ?? "center";
  const pill = footage && textStyle === "pill";
  const L = pill ? LAYOUTS.pill : LAYOUTS[props.layout ?? "vertical"];
  const fontsReady = usePageFonts(props.qpcPages ?? []);
  const B = BRAND[pill ? "pill" : footage ? "footage" : (props.layout ?? "vertical")];
  const dur = durationInFrames / fps;
  // one Arabic size for the whole video: the size at which its longest line still fits (no jumping sizes)
  const ayahSize = useMemo(
    () => (fontsReady && props.segments.length
      ? Math.round(Math.min(L.maxAyah, Math.max(56, Math.min(...props.segments.map((sg) => lineFitSize(sg, L))))))
      : L.maxAyah),
    [fontsReady, props.segments, L],
  );
  const intro = interpolate(frame, [0, 0.8 * fps], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE,
  });
  const outro = interpolate(frame, [durationInFrames - 0.6 * fps, durationInFrames], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ backgroundColor: "#05070a" }}>
      <AbsoluteFill
        style={{
          scale: interpolate(frame, [0, durationInFrames], footage ? [1.0, 1.06] : [1.04, 1.14]),
        }}
      >
        {props.background ? (
          <Video
            src={staticFile(props.background)}
            loop={!footage}
            trimBefore={footage ? Math.round((props.backgroundStart ?? 0) * fps) : undefined}
            muted
            objectFit="cover"
            style={{ width: "100%", height: "100%" }}
          />
        ) : (
          <AbsoluteFill
            style={{
              background: `radial-gradient(120% 80% at ${interpolate(frame, [0, durationInFrames], [30, 70])}% 35%, #1d3b4a 0%, #0c1a24 45%, #05080c 100%)`,
            }}
          />
        )}
      </AbsoluteFill>

      {/* readability: darker top, centre band and bottom (footage: keep the imam clear, darken the bottom) */}
      <AbsoluteFill
        style={{
          background: footage
            ? "linear-gradient(180deg, rgba(0,0,0,0.25) 0%, rgba(0,0,0,0) 25%, rgba(0,0,0,0) 48%, rgba(0,0,0,0.55) 70%, rgba(0,0,0,0.88) 100%)"
            : "linear-gradient(180deg, rgba(0,0,0,0.62) 0%, rgba(0,0,0,0.18) 22%, rgba(0,0,0,0.42) 40%, rgba(0,0,0,0.5) 55%, rgba(0,0,0,0.2) 72%, rgba(0,0,0,0.75) 100%)",
        }}
      />

      {pill ? (
        <div style={{
          position: "absolute", top: 1040, left: 70, right: 70, height: 440, borderRadius: 40,
          background: "rgba(8,10,14,0.68)", backdropFilter: "blur(18px)", opacity: intro * outro,
          boxShadow: "0 10px 40px rgba(0,0,0,0.35)", border: "1px solid rgba(241,212,138,0.18)",
        }} />
      ) : null}

      <AbsoluteFill style={{ opacity: intro * outro }}>
        {/* centre: ayah line + translation */}
        {textStyle === "none" ? null : (
        <div
          style={{
            position: "absolute",
            top: L.centerTop,
            left: L.side,
            right: L.side,
            height: L.centerH,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "flex-start",
          }}
        >
          <div style={{ height: L.ayahMinH, display: "flex", alignItems: "flex-end", justifyContent: "center", width: "100%" }}>
            {seg && fontsReady ? <AyahLine key={`${seg.ayah}-${seg.line}-${seg.start}`} seg={seg} t={t} L={L} size={ayahSize} /> : null}
          </div>
          {block && seg ? (
            <div style={{ opacity: fade(t, seg.start, seg.end, 0.35, 0.25), width: "100%", textAlign: "center" }}>
              {showEn ? (
                <div
                  style={{
                    fontFamily: CRIMSON,
                    fontWeight: 500,
                    fontSize: Math.round(((seg.enPart ?? seg.en).length > 140 ? L.enLong : L.en) * (props.enScale ?? 1)),
                    lineHeight: 1.3,
                    color: "rgba(255,255,255,0.93)",
                    textShadow: "0 2px 14px rgba(0,0,0,0.7)",
                    marginTop: 0,
                  }}
                >
                  {(() => {
                    // keep the ayah number on the same line as the last word
                    const text = seg.enPart ?? seg.en;
                    const cut = text.lastIndexOf(" ");
                    const last = seg.line === seg.lineCount - 1;
                    return (
                      <>
                        {last && cut > 0 ? text.slice(0, cut + 1) : text}
                        {last ? (
                          <span style={{ whiteSpace: "nowrap" }}>
                            {cut > 0 ? text.slice(cut + 1) : ""}
                            <span style={{ color: GOLD, opacity: 0.85, fontSize: "0.7em", marginLeft: 10 }}>
                              ({AR_TO_EN(String(seg.ayah))})
                            </span>
                          </span>
                        ) : null}
                      </>
                    );
                  })()}
                </div>
              ) : null}
              {showTafsir ? (
                <div
                  dir="rtl"
                  style={{
                    fontFamily: NASKH,
                    fontSize: 30,
                    lineHeight: 1.6,
                    color: "rgba(255,255,255,0.72)",
                    textShadow: "0 2px 12px rgba(0,0,0,0.7)",
                    marginTop: showEn ? 22 : 8,
                    display: "-webkit-box",
                    WebkitLineClamp: 4,
                    WebkitBoxOrient: "vertical",
                    overflow: "hidden",
                  }}
                >
                  {block.seg.tafsir}
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
        )}

      </AbsoluteFill>

      <SurahTitle number={props.surah.number} en={props.surah.en} range={props.range} t={t} dur={dur}
        top={B.titleTop} centerX={B.cx} scale={B.titleScale} />
      {props.reciter ? (
        <ReciterBadge photo={props.reciterPhoto === undefined ? "reciter.jpg" : props.reciterPhoto}
          nameEn={props.reciterEn ?? "Khalid Albaloushi"} nameAr={props.reciter} t={t} dur={dur} fps={fps}
          top={B.badgeTop} centerX={B.cx} scale={B.badgeScale} />
      ) : null}

      <Audio src={staticFile(props.audio)} />
    </AbsoluteFill>
  );
};
