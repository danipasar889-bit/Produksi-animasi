#!/usr/bin/env python3
"""Pipeline otomatis Studio Stickman 3D via Gemini API (Teks + Google AI Studio TTS)."""

import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def run_cmd(cmd: list[str], cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    print(f"$ {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    if res.stdout:
        print(res.stdout, flush=True)
    if res.stderr:
        print(res.stderr, file=sys.stderr, flush=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Perintah gagal (exit {res.returncode}): {' '.join(cmd)}")
    return res


def read_text_or_file(val: str) -> str:
    if not val:
        return ""
    if val.startswith("file:"):
        p = ROOT / val[5:].strip()
        if not p.exists():
            sys.exit(f"GAGAL: File tidak ditemukan: {p}")
        return p.read_text(encoding="utf-8").strip()
    return val.replace(" | ", "\n").replace("|", "\n").strip()


def strip_tts_tags(text: str) -> str:
    cleaned = re.sub(r"\[[^\]]+\]", " ", text)
    return " ".join(cleaned.split())


def extract_json(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise ValueError("Respons Gemini bukan JSON valid:\n" + raw[:800])
        return json.loads(m.group(0))


def parse_timecode(tc: str) -> float:
    tc = tc.strip().replace(",", ".")
    parts = tc.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def format_srt_time(sec: float) -> str:
    sec = max(0.0, sec)
    ms = int(round((sec - int(sec)) * 1000))
    total = int(sec)
    if ms == 1000:
        total += 1
        ms = 0
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_timestamp_segments(raw_ts: str) -> list[dict]:
    """Mendukung format SRT standar maupun ringkas (00:00.0-00:02.5: Teks)."""
    text = raw_ts.strip()
    segments: list[dict] = []

    # 1. Coba format SRT standar (HH:MM:SS,mmm --> HH:MM:SS,mmm)
    srt_pat = re.compile(
        r"(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3}|\d{1,2}:\d{2}[.,]\d{1,3})\s*-->\s*"
        r"(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3}|\d{1,2}:\d{2}[.,]\d{1,3})\s*\n(.*?)(?=\n\s*\n|\Z)",
        re.S,
    )
    for m in srt_pat.finditer(text):
        s, e = parse_timecode(m.group(1)), parse_timecode(m.group(2))
        body = " ".join(m.group(3).split())
        if body:
            segments.append({"s": s, "e": max(e, s + 0.2), "text": body})
    if segments:
        return segments

    # 2. Coba format ringkas per baris: 00:00.0-00:02.5: Teks
    line_pat = re.compile(
        r"^\s*(?:\d+[\.\)]\s*)?(\d+(?::\d+)*(?:[.,]\d+)?)\s*(?:-|–|->|-->)\s*"
        r"(\d+(?::\d+)*(?:[.,]\d+)?)\s*[:|]\s*(.+)$"
    )
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = line_pat.match(line)
        if m:
            s, e = parse_timecode(m.group(1)), parse_timecode(m.group(2))
            segments.append({"s": s, "e": max(e, s + 0.2), "text": m.group(3).strip()})

    if not segments:
        sys.exit(
            "GAGAL: Format kolom timestamp tidak dikenali.\n"
            "Gunakan format SRT standar atau ringkas: 00:00.0-00:02.5: Kalimat pertama | 00:02.7-00:05.0: Kalimat kedua"
        )
    return segments


def segments_to_words_json(segments: list[dict], clean_script: str | None = None) -> dict:
    words_out = []
    for seg in segments:
        seg_clean = strip_tts_tags(seg["text"])
        tokens = seg_clean.split()
        if not tokens:
            continue
        s0, e0 = float(seg["s"]), float(seg["e"])
        dur = max(0.15, e0 - s0)
        weights = [max(2, len(re.sub(r"[^\w]", "", w))) + (2 if w[-1:] in ".,!?" else 0) for w in tokens]
        total_w = sum(weights)
        cur = s0
        for w, wt in zip(tokens, weights):
            step = dur * (wt / total_w)
            nxt = min(e0, cur + step)
            words_out.append({"w": w, "s": round(cur, 3), "e": round(max(nxt, cur + 0.05), 3)})
            cur = nxt

    for i in range(1, len(words_out)):
        if words_out[i - 1]["e"] > words_out[i]["s"]:
            words_out[i - 1]["e"] = words_out[i]["s"]

    final_script = clean_script if clean_script else " ".join(x["w"] for x in words_out)
    end_t = round(words_out[-1]["e"], 3) if words_out else 0.0
    return {"script": final_script, "words": words_out, "end": end_t}


def words_json_to_srt(words_data: dict, max_words_per_line: int = 7) -> str:
    words = words_data["words"]
    if not words:
        return ""
    blocks = []
    buf = []
    for w in words:
        buf.append(w)
        if w["w"][-1:] in ".!?" or len(buf) >= max_words_per_line:
            blocks.append(buf)
            buf = []
    if buf:
        blocks.append(buf)

    lines = []
    for idx, b in enumerate(blocks, 1):
        txt = " ".join(x["w"] for x in b)
        lines.append(f"{idx}\n{format_srt_time(b[0]['s'])} --> {format_srt_time(b[-1]['e'])}\n{txt}\n")
    return "\n".join(lines).strip() + "\n"


def audio_duration(wav_path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(wav_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(r.stdout.strip())


def generate_script_and_timestamp(client: genai.Client, text_model: str, idea: str, visual_note: str) -> dict:
    ref_script = (ROOT / "references" / "script.md").read_text(encoding="utf-8") if (ROOT / "references" / "script.md").exists() else ""
    prompt = f"""Kamu adalah penulis naskah video animasi pendek vertikal (9:16) Bahasa Indonesia untuk engine stickman-3d.

PANDUAN NASKAH ENGINE:
{ref_script[:6000]}

TUGAS:
Berdasarkan ide cerita di bawah, buatlah:
1. `naskah_tts`: Naskah lengkap Bahasa Indonesia natural (durasi target 20-45 detik, sekitar 50-110 kata) yang WAJIB dilengkapi tag ekspresi/jeda Google AI Studio TTS dalam kurung siku bahasa Inggris, misalnya: [warmly], [softly], [curious], [nervous], [excited], [sigh], [chuckle], [short pause], [pause], [whispering].
2. `naskah_bersih`: Teks yang SAMA PERSIS kata per kata dengan `naskah_tts`, tetapi SEMUA tag [...] dihapus.
3. `timestamp_srt`: Timestamp format SRT standar (HH:MM:SS,mmm --> HH:MM:SS,mmm) yang mencakup seluruh kalimat di `naskah_bersih` dengan tempo bicara natural (~2.5 kata/detik + jeda).
4. `arahan_gaya_tts`: Instruksi singkat 1 kalimat untuk gaya baca suara TTS (misal: "Bacakan dengan nada bercerita yang hangat, santai, dan sedikit misterius.").

IDE CERITA:
{idea}

CATATAN VISUAL TAMBAHAN:
{visual_note or "(tidak ada)"}

Kembalikan HANYA JSON valid dengan struktur persis:
{{
  "naskah_tts": "...",
  "naskah_bersih": "...",
  "timestamp_srt": "1\\n00:00:00,000 --> 00:00:02,500\\n...\\n",
  "arahan_gaya_tts": "..."
}}
"""
    resp = client.models.generate_content(
        model=text_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.8,
        ),
    )
    data = extract_json(resp.text)
    if not data.get("naskah_tts") or not data.get("timestamp_srt"):
        raise RuntimeError("Gemini tidak mengembalikan naskah_tts atau timestamp_srt.")
    data["naskah_bersih"] = strip_tts_tags(data.get("naskah_bersih") or data["naskah_tts"])
    return data


def generate_tts_gemini(
    client: genai.Client,
    tts_model: str,
    naskah_tts: str,
    voice_name: str,
    style_hint: str,
    out_wav: Path,
) -> None:
    tts_prompt = (
        f"{style_hint}\n"
        "Ikuti semua petunjuk ekspresi dan jeda di dalam tanda kurung siku [...] tanpa melafalkan isi kurung sikunya.\n\n"
        f"{naskah_tts}"
    )
    print(f"Memanggil Gemini TTS API ({tts_model}, suara: {voice_name})...", flush=True)
    resp = client.models.generate_content(
        model=tts_model,
        contents=tts_prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=voice_name,
                    )
                )
            ),
        ),
    )

    audio_bytes = None
    mime_type = ""
    for cand in resp.candidates or []:
        for part in cand.content.parts or []:
            if getattr(part, "inline_data", None) and part.inline_data.data:
                audio_bytes = part.inline_data.data
                mime_type = part.inline_data.mime_type or ""
                break
        if audio_bytes:
            break

    if not audio_bytes:
        raise RuntimeError("Gemini TTS API tidak mengembalikan data audio.")

    raw_tmp = out_wav.parent / "_tts_raw.wav"
    if audio_bytes[:4] == b"RIFF" or "wav" in mime_type.lower():
        raw_tmp.write_bytes(audio_bytes)
    elif "mp3" in mime_type.lower() or "mpeg" in mime_type.lower():
        raw_tmp = out_wav.parent / "_tts_raw.mp3"
        raw_tmp.write_bytes(audio_bytes)
    else:
        # Standar Gemini TTS API: PCM 16-bit signed LE, 24000 Hz, mono
        rate_match = re.search(r"rate=(\d+)", mime_type)
        sample_rate = int(rate_match.group(1)) if rate_match else 24000
        with wave.open(str(raw_tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(audio_bytes)

    # Normalisasi loudness dan konversi ke 48kHz stereo WAV standar render.py
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(raw_tmp),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
    ])
    raw_tmp.unlink(missing_ok=True)
    print(f"Dubbing selesai: {out_wav} ({audio_duration(out_wav):.2f}s)", flush=True)


def align_words_with_audio(wav_path: Path, clean_script: str, fallback_ts: str | None = None) -> dict:
    """Menyelaraskan kata persis di script.txt dengan audio voice.wav via faster-whisper."""
    target_words = clean_script.split()
    dur = audio_duration(wav_path)

    try:
        from faster_whisper import WhisperModel

        print("Menyelaraskan timestamp per kata dengan faster-whisper...", flush=True)
        model = WhisperModel("small", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(str(wav_path), language="id", word_timestamps=True, vad_filter=True)

        asr_words = []
        for seg in segs:
            for w in (seg.words or []):
                tok = w.word.strip()
                if tok:
                    asr_words.append({"w": tok, "s": float(w.start), "e": float(w.end)})

        if not asr_words:
            raise RuntimeError("Whisper tidak mendeteksi kata.")

        bare = lambda x: re.sub(r"[^\w]", "", x.lower())
        t_norm = [bare(w) for w in target_words]
        a_norm = [bare(w["w"]) for w in asr_words]

        sm = difflib.SequenceMatcher(None, t_norm, a_norm, autojunk=False)
        mapped: list[tuple[float, float] | None] = [None] * len(target_words)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    mapped[i1 + k] = (asr_words[j1 + k]["s"], asr_words[j1 + k]["e"])
            elif tag == "replace" and (i2 - i1) == (j2 - j1):
                for k in range(i2 - i1):
                    mapped[i1 + k] = (asr_words[j1 + k]["s"], asr_words[j1 + k]["e"])

        # Interpolasi kata yang tidak ter-match secara linear di antara tetangga terdekat
        n = len(target_words)
        i = 0
        while i < n:
            if mapped[i] is not None:
                i += 1
                continue
            start_idx = i
            while i < n and mapped[i] is None:
                i += 1
            end_idx = i
            t_start = mapped[start_idx - 1][1] if start_idx > 0 else max(0.0, asr_words[0]["s"])
            t_end = mapped[end_idx][0] if end_idx < n else min(dur, asr_words[-1]["e"])
            if t_end <= t_start:
                t_end = min(dur, t_start + 0.25 * (end_idx - start_idx))
            span = t_end - t_start
            chunk = target_words[start_idx:end_idx]
            weights = [max(2, len(bare(w))) for w in chunk]
            tot = sum(weights)
            cur = t_start
            for k, wt in enumerate(weights):
                nxt = cur + span * (wt / tot)
                mapped[start_idx + k] = (cur, max(nxt, cur + 0.05))
                cur = nxt

        words_out = []
        for w, se in zip(target_words, mapped):
            s, e = se
            words_out.append({"w": w, "s": round(max(0.0, s), 3), "e": round(min(dur, max(e, s + 0.05)), 3)})

        for k in range(1, len(words_out)):
            if words_out[k - 1]["e"] > words_out[k]["s"]:
                words_out[k - 1]["e"] = words_out[k]["s"]

        return {
            "script": clean_script,
            "words": words_out,
            "end": round(max(dur, words_out[-1]["e"] if words_out else 0.0), 3),
            "dari": "gemini-tts+whisper",
        }

    except Exception as exc:
        print(f"Peringatan alignment Whisper gagal ({exc}), fallback skala proporsional ke durasi audio.", flush=True)
        if fallback_ts:
            segs = parse_timestamp_segments(fallback_ts)
            wd = segments_to_words_json(segs, clean_script)
            old_end = wd["end"] or 1.0
            ratio = dur / old_end
            for w in wd["words"]:
                w["s"] = round(w["s"] * ratio, 3)
                w["e"] = round(w["e"] * ratio, 3)
            wd["end"] = round(dur, 3)
            return wd
        return segments_to_words_json([{"s": 0.05, "e": max(0.5, dur - 0.1), "text": clean_script}], clean_script)


def build_skill_context() -> str:
    chunks = []
    skill_md = ROOT / "SKILL.md"
    if skill_md.exists():
        chunks.append(f"=== SKILL.md ===\n{skill_md.read_text(encoding='utf-8')}")

    for ref_name in ["script.md", "storyboard.md", "real-dan-framing.md", "kit.md", "resep-dunia.md"]:
        p = ROOT / "references" / ref_name
        if p.exists():
            chunks.append(f"=== references/{ref_name} ===\n{p.read_text(encoding='utf-8')}")

    for ex_name in ["story.ts", "dunia.ts", "suara.py"]:
        p = ROOT / "stories" / "mulai-dunia" / ex_name
        if p.exists():
            chunks.append(f"=== CONTOH stories/mulai-dunia/{ex_name} ===\n{p.read_text(encoding='utf-8')}")

    tekstur = sorted(p.name for p in (ROOT / "tekstur").glob("*.jpg")) if (ROOT / "tekstur").exists() else []
    bunyi = sorted(p.name for p in (ROOT / "bunyi").glob("*.mp3")) if (ROOT / "bunyi").exists() else []
    chunks.append(f"=== ASET TEKSTUR TERSEDIA ===\n{', '.join(tekstur)}")
    chunks.append(f"=== ASET BUNYI AMBIENCE TERSEDIA ===\n{', '.join(bunyi)}")
    return "\n\n".join(chunks)


def generate_story_code(
    client: genai.Client,
    text_model: str,
    story_name: str,
    words_data: dict,
    visual_note: str,
    skill_context: str,
) -> dict[str, str]:
    prompt = f"""Kamu adalah sutradara dan developer TypeScript ahli untuk engine animasi 3D `stickman-3d`.
Ikuti SEMUA aturan di `SKILL.md` dan `references/` dengan disiplin agar lulus `scripts/render.py --check` (Quality Gate).

{skill_context}

=== TUGAS PROYEK BARU: stories/{story_name} ===
Buat kode lengkap untuk cerita ini berdasarkan `words.json` final berikut:
{json.dumps(words_data, ensure_ascii=False, indent=1)}

CATATAN VISUAL PENGGUNA:
{visual_note or "(bebas, buat sinematik, padat detail, dan sesuai cerita)"}

ATURAN WAJIB AGAR LULUS BUILD & QUALITY GATE:
1. Wajib menghasilkan minimal file `"story.ts"` (dan boleh tambah file dunia seperti `"dunia.ts"` serta `"suara.py"`).
2. Pastikan semua import engine menggunakan `@engine/...` persis seperti contoh di `stories/mulai-dunia/`.
3. Pastikan variasi kamera memenuhi Quality Gate `render.py --check`:
   - Wide shot <= 15% total durasi, jangan 2 wide shot berturut-turut.
   - Close/medium/two/ots/insert >= 65% total durasi.
   - Durasi shot statis <= 3.4 detik; shot travelling (`flow`) <= 6.0 detik.
   - Sertakan `thing` (objek kunci cerita) yang muncul di >= 40% shot dan minimal 1 shot `insert` khusus objek tersebut.
   - Sertakan travelling shot (`flow`), minimal 2 big device (`fx` / `front` / sudut tinggi/lantai), dan shot grup bila karakter >= 2.
   - Jangan gunakan nama `sfx` yang tidak ada di `scripts/sfx.py`.
4. Jika membuat `"suara.py"`, hanya gunakan nama file yang ada di daftar ASET BUNYI (ganti ekstensi `.mp3` jadi `.wav` mengikuti pola contoh `stories/mulai-dunia/suara.py`).

Kembalikan HANYA JSON valid:
{{
  "files": {{
    "story.ts": "...kode lengkap...",
    "dunia.ts": "...kode lengkap (opsional)...",
    "suara.py": "...kode lengkap (opsional)..."
  }}
}}
"""
    print(f"Membuat kode adegan 3D dengan {text_model}...", flush=True)
    resp = client.models.generate_content(
        model=text_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.4,
        ),
    )
    parsed = extract_json(resp.text)
    files = parsed.get("files") if isinstance(parsed.get("files"), dict) else parsed
    if "story.ts" not in files:
        raise RuntimeError("Respons Gemini tidak menyertakan story.ts.")
    return files


def fix_story_code(
    client: genai.Client,
    text_model: str,
    story_dir: Path,
    error_log: str,
    words_data: dict,
) -> dict[str, str]:
    current_files = {}
    for p in sorted(story_dir.glob("*.ts")):
        current_files[p.name] = p.read_text(encoding="utf-8")

    prompt = f"""Kode cerita 3D di bawah gagal saat build atau gagal Quality Gate `scripts/render.py --check`.
Perbaiki SEMUA error dan masalah Quality Gate berikut tanpa merusak struktur cerita dan sinkronisasi kata (`words.json`).

ERROR / LAPORAN CHECK:
{error_log[-8000:]}

WORDS.JSON:
{json.dumps(words_data, ensure_ascii=False)}

FILE SAAT INI:
{json.dumps(current_files, ensure_ascii=False)}

Kembalikan HANYA JSON valid berisi seluruh file `.ts` yang sudah diperbaiki (lengkap, bukan diff):
{{
  "files": {{
    "story.ts": "...kode lengkap..."
  }}
}}
"""
    print(f"Mengirim laporan error ke {text_model} untuk perbaikan otomatis...", flush=True)
    resp = client.models.generate_content(
        model=text_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.25,
        ),
    )
    parsed = extract_json(resp.text)
    return parsed.get("files") if isinstance(parsed.get("files"), dict) else parsed


def write_summary(lines: list[str]) -> None:
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def main() -> None:
    api_key = env("GEMINI_API_KEY")
    if not api_key:
        sys.exit("GAGAL: Secret GEMINI_API_KEY belum dipasang di GitHub Secrets.")

    mode = env("MODE_KERJA", "full_otomatis")
    story_name = re.sub(r"[^a-z0-9_-]", "-", env("NAMA_CERITA").lower()).strip("-")
    if not story_name:
        sys.exit("GAGAL: nama_cerita wajib diisi.")

    ide_cerita = env("IDE_CERITA")
    naskah_input = read_text_or_file(env("NASKAH"))
    timestamp_input = read_text_or_file(env("TIMESTAMP"))
    suara_tts = env("SUARA_TTS", "Charon")
    path_file_dub = env("PATH_FILE_DUB")
    catatan_visual = env("CATATAN_VISUAL")
    text_model = env("MODEL_TEKS", "gemini-2.5-pro")
    tts_model = env("MODEL_TTS", "gemini-2.5-flash-preview-tts")
    scale = env("SKALA_RENDER", "0.67")
    max_revisi = int(env("MAX_REVISI", "2"))

    client = genai.Client(api_key=api_key)
    story_dir = ROOT / "stories" / story_name
    story_dir.mkdir(parents=True, exist_ok=True)

    # --- VALIDASI WAJIB TIMESTAMP & PEMBUATAN NASKAH ---
    style_hint = "Bacakan dengan intonasi bercerita Bahasa Indonesia yang natural, jernih, dan ekspresif."
    naskah_tts = ""
    naskah_bersih = ""
    timestamp_srt = ""

    if mode == "tahap2_render_dub":
        if not timestamp_input:
            sys.exit("GAGAL: Mode tahap2_render_dub WAJIB mengisi kolom timestamp (atau file:input/sub.srt).")
        dub_src = ROOT / path_file_dub
        if not path_file_dub or not dub_src.exists():
            sys.exit(f"GAGAL: File dub tidak ditemukan di repo: {path_file_dub}")
        segs = parse_timestamp_segments(timestamp_input)
        naskah_bersih = strip_tts_tags(naskah_input) if naskah_input else " ".join(strip_tts_tags(s["text"]) for s in segs)
        naskah_tts = naskah_input or naskah_bersih
        timestamp_srt = timestamp_input

        # Konversi audio dubbing ke voice.wav standar
        run_cmd([
            "ffmpeg", "-y", "-v", "error", "-i", str(dub_src),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(story_dir / "voice.wav"),
        ])
        words_data = segments_to_words_json(segs, naskah_bersih)
        dur = audio_duration(story_dir / "voice.wav")
        words_data["end"] = round(max(dur, words_data["end"]), 3)

    else:
        if naskah_input:
            if not timestamp_input:
                sys.exit(
                    "GAGAL: Jika mengisi kolom naskah sendiri, kolom timestamp WAJIB diisi "
                    "(atau kosongkan kolom naskah dan isi ide_cerita saja agar AI membuatkan naskah bertag + timestamp)."
                )
            naskah_tts = naskah_input
            naskah_bersih = strip_tts_tags(naskah_input)
            timestamp_srt = timestamp_input
        elif ide_cerita:
            gen = generate_script_and_timestamp(client, text_model, ide_cerita, catatan_visual)
            naskah_tts = gen["naskah_tts"]
            naskah_bersih = gen["naskah_bersih"]
            timestamp_srt = gen["timestamp_srt"]
            style_hint = gen.get("arahan_gaya_tts") or style_hint
        else:
            sys.exit("GAGAL: Isi minimal ide_cerita (atau naskah + timestamp).")

        # Simpan file teks awal
        (story_dir / "naskah_tts.txt").write_text(naskah_tts + "\n", encoding="utf-8")
        (story_dir / "script.txt").write_text(naskah_bersih + "\n", encoding="utf-8")
        (story_dir / "timestamp_estimasi.srt").write_text(timestamp_srt.strip() + "\n", encoding="utf-8")

        if mode == "tahap1_buat_naskah":
            write_summary([
                f"## Tahap 1 Selesai: `{story_name}`",
                "### Naskah Bertag (Siap Tempel ke Google AI Studio TTS)",
                "```text",
                naskah_tts,
                "```",
                "### Timestamp Estimasi (SRT)",
                "```srt",
                timestamp_srt.strip(),
                "```",
                "### Naskah Bersih (Subtitle)",
                "```text",
                naskah_bersih,
                "```",
            ])
            print("Tahap 1 selesai. File naskah & timestamp siap di Artifacts dan Job Summary.", flush=True)
            return

        # Mode full_otomatis -> Panggil Gemini TTS API
        generate_tts_gemini(
            client=client,
            tts_model=tts_model,
            naskah_tts=naskah_tts,
            voice_name=suara_tts,
            style_hint=style_hint,
            out_wav=story_dir / "voice.wav",
        )
        words_data = align_words_with_audio(story_dir / "voice.wav", naskah_bersih, fallback_ts=timestamp_srt)

    # Tulis script.txt, words.json, dan timestamp_final.srt yang 100% sinkron
    (story_dir / "naskah_tts.txt").write_text(naskah_tts + "\n", encoding="utf-8")
    (story_dir / "script.txt").write_text(words_data["script"] + "\n", encoding="utf-8")
    (story_dir / "words.json").write_text(json.dumps(words_data, ensure_ascii=False, indent=1), encoding="utf-8")
    final_srt = words_json_to_srt(words_data)
    (story_dir / "timestamp_final.srt").write_text(final_srt, encoding="utf-8")

    # --- GENERATE KODE 3D + AUTO-FIX LOOP ---
    skill_ctx = build_skill_context()
    gen_files = generate_story_code(client, text_model, story_name, words_data, catatan_visual, skill_ctx)
    for fname, content in gen_files.items():
        safe_name = Path(fname).name
        (story_dir / safe_name).write_text(content, encoding="utf-8")

    check_status = "BELUM DICEK"
    last_check_log = ""
    for attempt in range(max_revisi + 1):
        print(f"=== Validasi Build & Quality Gate (Percobaan {attempt + 1}/{max_revisi + 1}) ===", flush=True)
        chk = run_cmd([sys.executable, "scripts/render.py", story_name, "--check"], check=False)
        last_check_log = (chk.stdout or "") + "\n" + (chk.stderr or "")
        if chk.returncode == 0:
            check_status = "PASS"
            break
        check_status = f"FAIL (code {chk.returncode})"
        if attempt < max_revisi:
            patched = fix_story_code(client, text_model, story_dir, last_check_log, words_data)
            for fname, content in patched.items():
                safe_name = Path(fname).name
                (story_dir / safe_name).write_text(content, encoding="utf-8")
        elif chk.returncode != 2:
            # Return code 2 = Quality Gate warning (masih bisa dirender); code 1 = build/runtime crash
            raise RuntimeError("Build cerita gagal setelah percobaan perbaikan otomatis:\n" + last_check_log)

    # --- AMBIENCE (suara.py) & MUSIK LATAR ---
    if (story_dir / "suara.py").exists() and (ROOT / "scripts" / "bangku.py").exists():
        res_fx = run_cmd([sys.executable, "scripts/bangku.py", str(story_dir)], check=False)
        if res_fx.returncode != 0:
            print("Peringatan: suara.py gagal dibangun, lanjut render dengan SFX shot bawaan.", flush=True)

    music_wav = story_dir / "music.wav"
    if not music_wav.exists():
        if (ROOT / "scripts" / "music.py").exists():
            run_cmd([sys.executable, "scripts/music.py", str(story_dir)], check=False)
        if not music_wav.exists() and (ROOT / "music" / "house.flac").exists():
            run_cmd([
                "ffmpeg", "-y", "-v", "error", "-i", str(ROOT / "music" / "house.flac"),
                "-af", "volume=-14dB", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(music_wav),
            ], check=False)

    # --- RENDER VIDEO FINAL ---
    print(f"=== Merender Video Final (scale={scale}) ===", flush=True)
    run_cmd([
        sys.executable, "scripts/render.py", story_name,
        "--video", "out.mp4",
        "--scale", scale,
    ])

    write_summary([
        f"## Render Selesai: `{story_name}`",
        f"- **Durasi Audio:** {words_data['end']:.2f} detik",
        f"- **Status Quality Gate:** {check_status}",
        f"- **File Video:** `stories/{story_name}/out/out.mp4` (unduh di bagian **Artifacts** di bawah)",
        "",
        "### Naskah Bertag Google AI Studio TTS",
        "```text",
        naskah_tts,
        "```",
        "### Timestamp Final (Sinkron dengan Dubbing)",
        "```srt",
        final_srt.strip(),
        "```",
    ])
    print("SEMUA SELESAI!", flush=True)


if __name__ == "__main__":
    main()
