#!/usr/bin/env python3
"""Daily black-screen Quran clips for the قرآن آيات YouTube channel.

One clip per reciter per day, same ayah range across reciters, pure black
1080x1920 (Shorts) video + reciter audio, ~30s, always ending on a complete
ayah. Reciters pace differently, so the range is chosen per day to keep the
fastest reciter >=25s and the slowest <=45s. A shared cursor walks the Quran
in order so no ayah repeats. State in state.json; renders logged in
used_log.json; per-day manifest in out/<day>_manifest.json.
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

AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
MIN_SLOWEST_OK = 45.0   # no clip may exceed this
MIN_FASTEST = 25.0      # fastest reciter should reach at least this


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
    return {"surah": 1, "ayah": 1}


def save_state(st):
    json.dump(st, open(os.path.join(BASE, "state.json"), "w"))


def pick_range():
    """Choose (surah, a1, a2) balancing all five reciters' durations."""
    st = load_state()
    s, a1 = st["surah"], st["ayah"]
    n_ayahs = IDX[str(s)]["ayahs"]
    # per-reciter cumulative durations as we extend a2
    totals = {f: 0.0 for f, _ in RECITERS}
    a2 = a1 - 1
    for a in range(a1, n_ayahs + 1):
        durs = {}
        for f, _ in RECITERS:
            durs[f] = ffprobe_dur(fetch_ayah(f, s, a))
        new_totals = {f: totals[f] + durs[f] for f in totals}
        if a2 >= a1 and max(new_totals.values()) > MIN_SLOWEST_OK:
            break  # adding this ayah would make the slowest clip too long
        totals = new_totals
        a2 = a
        if min(totals.values()) >= MIN_FASTEST:
            break  # fastest reciter reached the floor: stop here
    if a2 < a1:
        a2 = a1  # single long ayah (e.g. Ayat al-Kursi) is acceptable
    return s, a1, a2, totals


def advance(s, a2):
    n_ayahs = IDX[str(s)]["ayahs"]
    if a2 >= n_ayahs:
        return {"surah": s + 1 if s < 114 else 1, "ayah": 1}
    return {"surah": s, "ayah": a2 + 1}


def render_clip(folder, s, a1, a2, day, idx_no):
    work = os.path.join(BASE, "tmp_build", f"{folder}_{s}_{a1}_{a2}")
    os.makedirs(work, exist_ok=True)
    parts = [fetch_ayah(folder, s, a) for a in range(a1, a2 + 1)]
    lst = os.path.join(work, "concat.txt")
    with open(lst, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")
    audio = os.path.join(work, "audio.m4a")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-c:a", "aac", "-b:a", "192k", audio])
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
    s, a1, a2, totals = pick_range()
    name = IDX[str(s)]["name"]
    results = []
    for i, (folder, reciter_ar) in enumerate(RECITERS, 1):
        out, dur = render_clip(folder, s, a1, a2, day, i)
        title = f"سورة {name} ({ar_num(a1)}-{ar_num(a2)}) • {reciter_ar} | قرآن آيات"
        desc = (f"سورة {name}، الآيات {ar_num(a1)}-{ar_num(a2)}\n"
                f"القارئ: {reciter_ar}\n\n"
                f"قناة قرآن آيات: آيات من القرآن الكريم بتصميم هادئ وراقٍ.\n"
                f"#قرآن #قرآن_آيات #{name}")
        results.append({"reciter": reciter_ar, "folder": folder, "file": out,
                        "duration": round(dur, 1), "title": title, "desc": desc,
                        "surah": s, "a1": a1, "a2": a2})
        print(f"OK {reciter_ar}: {os.path.basename(out)} {dur:.1f}s")
    log = os.path.join(BASE, "used_log.json")
    used = json.load(open(log)) if os.path.exists(log) else []
    used.append({"day": day, "surah": s, "a1": a1, "a2": a2,
                 "reciters": [r["folder"] for r in results]})
    json.dump(used, open(log, "w"), ensure_ascii=False, indent=1)
    save_state(advance(s, a2))
    json.dump(results, open(os.path.join(OUT, f"{day}_manifest.json"), "w",
                            encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"range: surah {s} ({name}) {a1}-{a2}, reciter totals "
          + json.dumps({k.split('_')[0]: round(v, 1) for k, v in totals.items()}))
    print(f"next cursor: {load_state()}")


if __name__ == "__main__":
    main()
