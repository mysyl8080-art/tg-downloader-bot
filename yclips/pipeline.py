#!/usr/bin/env python3
"""Daily black-screen Quran clips for the قرآن آيات YouTube channel.

One clip per reciter per day. Each reciter has his OWN cursor walking the
Quran sequentially, staggered at different surahs, so the 5 daily clips are
5 different passages and no ayah repeats within a reciter's run (staggering
keeps reciters apart for years). Pure black 1080x1920 (Shorts) video +
reciter audio, ~30s, always ending on a complete ayah.
State in state.json; every clip logged in used_log.json; per-day manifest in
out/<day>_manifest.json.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "out")
CACHE = os.path.join(BASE, "audio_cache")
IDX = json.load(open(os.path.join(BASE, "surah_index.json"), encoding="utf-8"))
AUDIO_URL = "https://everyayah.com/data/{folder}/{sss:03d}{aaa:03d}.mp3"

RECITERS = [  # MO's order
    ("Alafasy_128kbps", "مشاري العفاسي"),
    ("Husary_128kbps", "محمود خليل الحصري"),
    ("Minshawy_Murattal_128kbps", "محمد صديق المنشاوي"),
    ("Saood_ash-Shuraym_128kbps", "سعود الشريم"),
    ("Abdurrahmaan_As-Sudais_192kbps", "عبد الرحمن السديس"),
]

# Staggered starting points (surah, ayah) per reciter folder, used only when
# state.json has no cursor for that reciter yet. Alafasy continues from the
# batch-1 shared passage (Fatiha 1-6).
DEFAULT_CURSORS = {
    "Alafasy_128kbps": {"surah": 1, "ayah": 7},
    "Husary_128kbps": {"surah": 19, "ayah": 1},
    "Minshawy_Murattal_128kbps": {"surah": 36, "ayah": 1},
    "Saood_ash-Shuraym_128kbps": {"surah": 55, "ayah": 1},
    "Abdurrahmaan_As-Sudais_192kbps": {"surah": 78, "ayah": 1},
}

AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
TARGET_MIN = 28.0   # aim for at least this per clip
MAX_CLIP = 45.0     # never exceed this


def ar_num(n):
    return str(n).translate(AR)


def run(cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def ffprobe_dur(path):
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def ayah_path(folder, s, a):
    d = os.path.join(CACHE, folder)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{s:03d}{a:03d}.mp3")


def fetch_ayah(folder, s, a):
    """Cached download of one ayah mp3. Returns path."""
    p = ayah_path(folder, s, a)
    if os.path.exists(p) and os.path.getsize(p) > 1000:
        return p
    url = AUDIO_URL.format(folder=folder, sss=s, aaa=a)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(p, "wb") as f:
                f.write(r.read())
            if os.path.getsize(p) > 1000:
                return p
        except Exception as e:
            if attempt == 2:
                raise RuntimeError(f"fetch failed {url}: {e}")
            time.sleep(2)
    raise RuntimeError(f"fetch too small {url}")


def load_state():
    p = os.path.join(BASE, "state.json")
    if os.path.exists(p):
        return json.load(open(p))
    return {"cursors": {}}


def save_state(st):
    json.dump(st, open(os.path.join(BASE, "state.json"), "w"))


def cursor_for(st, folder):
    return st.setdefault("cursors", {}).get(folder) or dict(DEFAULT_CURSORS[folder])


def pick_segments(folder, cur):
    """Choose [(surah, a1, a2), ...] for one reciter from his cursor.
    Rolls into the next surah when the tail of the current one is too short,
    so no ayah is ever stranded."""
    s, a = cur["surah"], cur["ayah"]
    segs, total = [], 0.0
    while total < TARGET_MIN:
        n_ayahs = IDX[str(s)]["ayahs"]
        # skip an opening ayah that alone blows far past the cap (>60s)
        while a <= n_ayahs and ffprobe_dur(fetch_ayah(folder, s, a)) > 60.0:
            a += 1
        if a > n_ayahs:
            s = s + 1 if s < 114 else 1
            a = 1
            continue
        a1 = a
        a2 = a1 - 1
        for a in range(a1, n_ayahs + 1):
            d = ffprobe_dur(fetch_ayah(folder, s, a))
            if a2 >= a1 and total + d > MAX_CLIP:
                break
            total += d
            a2 = a
            if total >= TARGET_MIN:
                break
        if a2 < a1:
            a2 = a1  # single long ayah (e.g. Ayat al-Kursi) is acceptable
            total += ffprobe_dur(fetch_ayah(folder, s, a1))
        segs.append((s, a1, a2))
        if a2 < n_ayahs:
            break
        s = s + 1 if s < 114 else 1
        a = 1
    return segs, total


def advance(segs):
    s, _, a2 = segs[-1]
    n_ayahs = IDX[str(s)]["ayahs"]
    if a2 >= n_ayahs:
        return {"surah": s + 1 if s < 114 else 1, "ayah": 1}
    return {"surah": s, "ayah": a2 + 1}


def render_clip(folder, segs, day, idx_no):
    s, a1, _ = segs[0]
    _, _, a2 = segs[-1]
    work = os.path.join(BASE, "tmp_build", f"{folder}_{s}_{a1}_{a2}")
    os.makedirs(work, exist_ok=True)
    parts = []
    for ss, aa1, aa2 in segs:
        parts.extend(fetch_ayah(folder, ss, a) for a in range(aa1, aa2 + 1))
    lst = os.path.join(work, "concat.txt")
    with open(lst, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")
    audio = os.path.join(work, "audio.m4a")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-vn", "-c:a", "aac", "-b:a", "192k", audio])  # -vn: some mp3s embed cover art
    dur = ffprobe_dur(audio)
    name = f"{day}_{idx_no}_{folder.split('_')[0]}_s{s:03d}_{a1:03d}-{a2:03d}.mp4"
    out = os.path.join(OUT, name)
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:size=1080x1920:rate=30",
         "-i", audio, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-t", f"{dur + 0.3:.2f}", "-shortest", out])
    return out, dur


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y-%m-%d")
    st = load_state()
    results = []
    for i, (folder, reciter_ar) in enumerate(RECITERS, 1):
        cur = cursor_for(st, folder)
        segs, _ = pick_segments(folder, cur)
        out, dur = render_clip(folder, segs, day, i)
        title = f"مقطع قرآن بصوت القارئ {reciter_ar}"
        range_lines = []
        for ss, aa1, aa2 in segs:
            nm = IDX[str(ss)]["name"]
            if aa1 == aa2:
                range_lines.append(f"سورة {nm}، الآية {ar_num(aa1)}")
            else:
                range_lines.append(f"سورة {nm}، الآيات {ar_num(aa1)}-{ar_num(aa2)}")
        first_name = IDX[str(segs[0][0])]["name"]
        desc = ("\n".join(range_lines) + "\n"
                f"القارئ: {reciter_ar}\n\n"
                f"قناة قرآن آيات: آيات من القرآن الكريم بتصميم هادئ وراقٍ.\n"
                f"#قرآن #قرآن_آيات #{first_name}")
        results.append({"reciter": reciter_ar, "folder": folder, "file": out,
                        "duration": round(dur, 1), "title": title, "desc": desc,
                        "segments": [{"surah": ss, "a1": aa1, "a2": aa2}
                                     for ss, aa1, aa2 in segs]})
        st["cursors"][folder] = advance(segs)
        label = " + ".join(range_lines)
        print(f"OK {reciter_ar}: {label} -> {os.path.basename(out)} {dur:.1f}s")
    log = os.path.join(BASE, "used_log.json")
    used = json.load(open(log)) if os.path.exists(log) else []
    used.append({"day": day, "clips": [
        {"folder": r["folder"], "segments": r["segments"]}
        for r in results]})
    json.dump(used, open(log, "w"), ensure_ascii=False, indent=1)
    save_state(st)
    json.dump(results, open(os.path.join(OUT, f"{day}_manifest.json"), "w",
                            encoding="utf-8"), ensure_ascii=False, indent=1)
    print("next cursors:", json.dumps(load_state()["cursors"]))


if __name__ == "__main__":
    main()
