import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from identify import identify

key = json.loads(Path("work/answer_key.json").read_text(encoding="utf-8"))["ayah_start_s"]
SHIFT_B = 3.096 + 1.5
tests = {
    "clean":     ("work/tin.wav",        lambda a, t: t),
    "A_echo":    ("work/A_echo.wav",     lambda a, t: t),
    "B_takbeer": ("work/B_takbeer.wav",  lambda a, t: t + SHIFT_B),
    "C_repeat":  ("work/C_repeat.wav",   lambda a, t: t + SHIFT_B + (12.4 if a >= 5 else 0)),
}
report = {}
for name, (path, shift) in tests.items():
    out = identify(Path(path))
    b, res = out["best"], out["result"]
    rows = []
    for a in sorted(res):
        ws = res[a]
        start = ws[0][1] / 1000
        exp = shift(a, key[str(a)]) if str(a) in key else None
        word_ids = [w[0] for w in ws]
        rows.append({"ayah": a, "start": round(start, 2), "expected": round(exp, 2) if exp is not None else None,
                     "err": round(start - exp, 2) if exp is not None else None,
                     "words_heard": word_ids, "low_conf": sum(1 for w in ws if w[3] < 0.5)})
    report[name] = {"best": b, "runner_up_score": out["candidates"][1]["score"] if len(out["candidates"]) > 1 else None, "ayahs": rows}
    print(f"\n== {name}: {b['surah']}:{b['ayahs_found']} score {b['score']} (next {report[name]['runner_up_score']}) median_conf {b['median_conf']}")
    for r in rows:
        print(f"  ayah {r['ayah']}: start {r['start']:6.2f}  key {r['expected']}  err {r['err']:+.2f}  low<0.5: {r['low_conf']}  words {r['words_heard']}")
Path("work/stress_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
