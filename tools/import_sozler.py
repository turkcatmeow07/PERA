"""Sözleri `Odak_Saati_v2.html` içinden `pera/data/sozler.json` dosyasına aktarır (tek seferlik, geliştirici aracı; K-15).

Kullanıcı çalıştırmaz; çıktı depoya girer. HTML'deki betik sabitleri (WORK, REST, NOTES, ORIG ve WORK.push ile eklenen çok dilli
sözler) Node ile çalıştırılıp JSON'a dökülür; elle kopyalama yok. Kullanım:

    python3 tools/import_sozler.py /yol/Odak_Saati_v2.html

Şema: {"work": [{"t", "a", "note"?, "orig"?: {"lang", "text", "roman", "read"}}], "rest": [...]}
Beklenen sayılar (doğrulanır): 89 çalışma, 9 mola, 75 not, 57 orijinal (19 Korece, 19 Japonca, 19 Çince).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "pera" / "data" / "sozler.json"
EXPECTED = {"work": 89, "rest": 9, "notes": 75, "orig": 57}

_NODE = """
const vm = require('vm');
const code = require('fs').readFileSync(0, 'utf8');
const result = vm.runInNewContext(code + ';JSON.stringify({WORK, REST, NOTES, ORIG})');
process.stdout.write(result);
"""


def extract_script(html: str) -> str:
    """`const WORK=[` satırından, WORK.push ile biten forEach satırına kadar olan veri bölümü."""
    start = html.index("const WORK=[")
    marker = html.index("WORK.push([t,a])", start)
    end = html.index("\n", marker)
    return html[start:end]


def run_node(code: str) -> dict:
    done = subprocess.run(["node", "-e", _NODE], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    if done.returncode != 0:
        raise SystemExit("Node betiği çalışmadı: " + done.stderr[:500])
    return json.loads(done.stdout)


def build(raw: dict) -> dict:
    notes, orig = raw["NOTES"], raw["ORIG"]

    def item(entry: list) -> dict:
        text, author = entry[0], entry[1]
        out: dict = {"t": text, "a": author}
        if text in notes:
            out["note"] = notes[text]
        if text in orig:
            lang, original, roman, read = orig[text]
            out["orig"] = {"lang": lang, "text": original, "roman": roman, "read": read}
        return out

    data = {"work": [item(e) for e in raw["WORK"]], "rest": [item(e) for e in raw["REST"]]}
    verify(data, len(notes), len(orig))
    return data


def verify(data: dict, notes_total: int, orig_total: int) -> None:
    texts = [s["t"] for s in data["work"] + data["rest"]]
    errors = []
    if len(set(texts)) != len(texts):
        errors.append("tekrar eden söz var")
    if any(not t.strip() for t in texts):
        errors.append("boş söz metni var")
    attached_notes = sum(1 for s in data["work"] + data["rest"] if "note" in s)
    attached_orig = sum(1 for s in data["work"] + data["rest"] if "orig" in s)
    if attached_notes != notes_total:
        errors.append(f"not sayısı uyuşmuyor: {attached_notes} / {notes_total} (bir nota bağlı söz bulunamadı)")
    if attached_orig != orig_total:
        errors.append(f"orijinal sayısı uyuşmuyor: {attached_orig} / {orig_total}")
    langs = Counter(s["orig"]["lang"] for s in data["work"] + data["rest"] if "orig" in s)
    got = {"work": len(data["work"]), "rest": len(data["rest"]), "notes": attached_notes, "orig": attached_orig}
    if got != EXPECTED:
        errors.append(f"sayılar beklenenden farklı: {got} != {EXPECTED}")
    if dict(langs) != {"Korece": 19, "Japonca": 19, "Çince": 19}:
        errors.append(f"dil dağılımı beklenenden farklı: {dict(langs)}")
    if errors:
        raise SystemExit("Doğrulama başarısız: " + "; ".join(errors))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    html = Path(argv[1]).read_text(encoding="utf-8")
    data = build(run_node(extract_script(html)))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Yazıldı: {OUT} ({len(data['work'])} çalışma, {len(data['rest'])} mola sözü)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
