export type Word = { t: string; start: number; end: number; g?: string; p?: number }; // g/p: QPC V2 glyph + page

export type Segment = {
  ayah: number;
  line: number;
  lineCount: number;
  words: Word[];
  number: string; // Arabic-digit ayah number, only on the ayah's last line
  endGlyph?: { g: string; p: number }; // QPC V2 ayah-number ornament
  en: string;
  enPart?: string; // the part of the translation for this line
  tafsir: string;
  start: number;
  end: number;
  minConf: number;
};

export type ReelProps = {
  job: string;
  audio: string;
  background: string | null; // null: animated gradient
  backgroundDuration: number;
  durationSec: number;
  style: "A" | "B" | "C"; // A English, B Arabic tafsir, C both
  footage?: boolean; // the background is the recording's own video
  backgroundStart?: number; // seconds into that video where this reel starts
  textStyle?: "center" | "pill" | "none";
  enScale?: number; // English size multiplier (1 = default)
  qpcPages?: number[]; // mushaf pages whose fonts this video needs
  layout?: "vertical" | "horizontal"; // 1080x1920 reel / 1920x1080 YouTube video
  surah: { number: number; ar: string; en: string };
  range: [number, number];
  reciter: string;
  reciterEn?: string; // Latin name on the badge
  reciterPhoto?: string | null; // public/ file for the badge photo (default reciter.jpg; null = initial letter)
  handle: string;
  confidence: number;
  segments: Segment[];
  credits: string;
};
