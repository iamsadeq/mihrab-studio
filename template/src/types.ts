export type Word = { t: string; start: number; end: number };

export type Segment = {
  ayah: number;
  line: number;
  lineCount: number;
  words: Word[];
  number: string; // Arabic-digit ayah number, only on the ayah's last line
  en: string;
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
  layout?: "vertical" | "horizontal"; // 1080x1920 reel / 1920x1080 YouTube video
  surah: { number: number; ar: string; en: string };
  range: [number, number];
  reciter: string;
  handle: string;
  confidence: number;
  segments: Segment[];
  credits: string;
};
