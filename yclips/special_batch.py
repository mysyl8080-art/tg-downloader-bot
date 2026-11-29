#!/usr/bin/env python3
"""One-off: one clip per available reciter (MO's 2:50 AM 'try it').

Renders one ~30s black clip for every distinct reciter on everyayah.com,
each from a different passage (daily-5 reciters continue their cursors; the
rest start staggered across the Quran). Writes out/<tag>_manifest.json
covering ALL clips and appends to used_log.json. Prints one line per clip:
TAG|idx|reciter_ar|file|duration|title
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline as P  # noqa: E402

# (folder, arabic name) — distinct voices only (bitrate dupes excluded)
SPECIAL = [
    ("Alafasy_128kbps", "مشاري العفاسي"),
    ("Husary_128kbps", "محمود خليل الحصري"),
    ("Minshawy_Murattal_128kbps", "محمد صديق المنشاوي"),
    ("Saood_ash-Shuraym_128kbps", "سعود الشريم"),
    ("Abdurrahmaan_As-Sudais_192kbps", "عبد الرحمن السديس"),
    ("Abdul_Basit_Murattal_192kbps", "عبد الباسط عبد الصمد"),
    ("Abdullaah_3awwaad_Al-Juhaynee_128kbps", "عبد الله عواد الجهني"),
    ("Abdullah_Basfar_192kbps", "عبد الله بصفر"),
    ("Abdullah_Matroud_128kbps", "عبد الله مطرود"),
    ("Abu_Bakr_Ash-Shaatree_128kbps", "أبو بكر الشاطري"),
    ("Ahmed_Neana_128kbps", "أحمد نعينع"),
    ("Ahmed_ibn_Ali_al-Ajamy_128kbps_ketaballah.net", "أحمد بن علي العجمي"),
    ("Akram_AlAlaqimy_128kbps", "أكرم العلاقمي"),
    ("Ali_Hajjaj_AlSuesy_128kbps", "علي حجاج السويسي"),
    ("Ali_Jaber_64kbps", "علي جابر"),
    ("Ayman_Sowaid_64kbps", "أيمن سويد"),
    ("Fares_Abbad_64kbps", "فارس عباد"),
    ("Ghamadi_40kbps", "سعد الغامدي"),
    ("Hani_Rifai_192kbps", "هاني الرفاعي"),
    ("Hudhaify_128kbps", "علي الحذيفي"),
    ("Ibrahim_Akhdar_32kbps", "إبراهيم الأخضر"),
    ("Karim_Mansoori_40kbps", "كريم منصوري"),
    ("Khaalid_Abdullaah_al-Qahtaanee_192kbps", "خالد عبد الله القحطاني"),
    ("MaherAlMuaiqly128kbps", "ماهر المعيقلي"),
    ("Mohammad_al_Tablaway_128kbps", "محمد الطبلاوي"),
    ("Muhammad_AbdulKareem_128kbps", "محمد عبد الكريم"),
    ("Muhammad_Ayyoub_128kbps", "محمد أيوب"),
    ("Muhammad_Jibreel_128kbps", "محمد جبريل"),
    ("Muhsin_Al_Qasim_192kbps", "محسن القاسم"),
    ("Mustafa_Ismail_48kbps", "مصطفى إسماعيل"),
    ("Nabil_Rifa3i_48kbps", "نبيل الرفاعي"),
    ("Nasser_Alqatami_128kbps", "ناصر القطامي"),
    ("Parhizgar_48kbps", "شهريار برهيزغار"),
    ("Sahl_Yassin_128kbps", "سهل ياسين"),
    ("Salaah_AbdulRahman_Bukhatir_128kbps", "صلاح عبد الرحمن بوخاطر"),
    ("Salah_Al_Budair_128kbps", "صلاح البدير"),
    ("Yaser_Salamah_128kbps", "ياسر سلامة"),
    ("Yasser_Ad-Dussary_128kbps", "ياسر الدوسري"),
    ("aziz_alili_128kbps", "عزيز عليلي"),
    ("khalefa_al_tunaiji_64kbps", "خليفة الطنيجي"),
    ("mahmoud_ali_al_banna_32kbps", "محمود علي البنا"),
]

DAILY5 = {f for f, _ in P.RECITERS}


def start_cursor(idx, folder):
    if folder in DAILY5:
        return None  # use live cursor from state
    # stagger the rest evenly across the Quran
    surah = 3 + round(idx * 111 / len(SPECIAL))
    return {"surah": min(surah, 114), "ayah": 1}


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else "special"
    st = P.load_state()
    manifest_path = os.path.join(P.OUT, f"{tag}_manifest.json")
    results = json.load(open(manifest_path, encoding="utf-8")) \
        if os.path.exists(manifest_path) else []
    done_folders = {r["folder"] for r in results}
    log = os.path.join(P.BASE, "used_log.json")
    used = json.load(open(log)) if os.path.exists(log) else []

    for idx, (folder, reciter_ar) in enumerate(SPECIAL, 1):
        if folder in done_folders:
            continue
        cur = P.cursor_for(st, folder) if folder in DAILY5 else start_cursor(idx, folder)
        try:
            segs, _ = P.pick_segments(folder, cur)
            out, dur = P.render_clip(folder, segs, tag, idx)
        except Exception as e:
            print(f"FAIL|{idx}|{reciter_ar}|{e}", flush=True)
            continue
        range_lines = []
        for ss, aa1, aa2 in segs:
            nm = P.IDX[str(ss)]["name"]
            range_lines.append(f"سورة {nm}، الآية {P.ar_num(aa1)}" if aa1 == aa2
                               else f"سورة {nm}، الآيات {P.ar_num(aa1)}-{P.ar_num(aa2)}")
        first_name = P.IDX[str(segs[0][0])]["name"]
        title = f"مقطع قرآن بصوت القارئ {reciter_ar}"
        desc = ("\n".join(range_lines) + "\n"
                f"القارئ: {reciter_ar}\n\n"
                f"قناة قرآن آيات: آيات من القرآن الكريم بتصميم هادئ وراقٍ.\n"
                f"#قرآن #قرآن_آيات #{first_name}")
        rec = {"reciter": reciter_ar, "folder": folder, "file": out,
               "duration": round(dur, 1), "title": title, "desc": desc,
               "segments": [{"surah": ss, "a1": aa1, "a2": aa2} for ss, aa1, aa2 in segs]}
        results.append(rec)
        used.append({"day": tag, "clips": [{"folder": folder, "segments": rec["segments"]}]})
        if folder in DAILY5:
            st["cursors"][folder] = P.advance(segs)
        json.dump(results, open(manifest_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        json.dump(used, open(log, "w"), ensure_ascii=False, indent=1)
        P.save_state(st)
        print(f"DONE|{idx}|{reciter_ar}|{os.path.basename(out)}|{dur:.1f}", flush=True)


if __name__ == "__main__":
    main()
