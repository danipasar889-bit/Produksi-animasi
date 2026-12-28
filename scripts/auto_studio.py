#!/usr/bin/env python3
"""Pipeline paralel 20 server Studio Stickman 3D via Gemini API + ElevenLabs API."""

from __future__ import annotations

import argparse
import base64
import difflib
import functools
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACTIVE_MODELS: dict[str, str] = {}


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def run_cmd(cmd: list[str], cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    print(f"$ {' '.join(cmd)}", flush=True)
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="", flush=True)
        lines.append(line)
    rc = proc.wait()
    out = "".join(lines)
    if check and rc != 0:
        raise RuntimeError(f"Perintah gagal (exit {rc}): {' '.join(cmd)}")
    return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr="")


def set_github_output(key: str, value: str) -> None:
    out_file = os.environ.get("GITHUB_OUTPUT")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            if "\n" in value:
                f.write(f"{key}<<EOF_OUT\n{value}\nEOF_OUT\n")
            else:
                f.write(f"{key}={value}\n")


def write_summary(lines: list[str]) -> None:
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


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
    return " ".join(re.sub(r"\[[^\]]+\]", " ", text).split())


def slugify(text: str, max_len: int = 32) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:max_len].rstrip("-") if len(s) > max_len else s


def auto_story_slug(raw_name: str, ai_slug: str = "", fallback_text: str = "") -> str:
    for candidate in (raw_name, ai_slug):
        s = slugify(candidate)
        if s:
            return s
    words = re.findall(r"[a-zA-Z0-9]+", strip_tts_tags(fallback_text))[:4]
    s = slugify("-".join(words))
    return s or f"cerita-{datetime.now().strftime('%Y%m%d-%H%M')}"


def prep_text_for_elevenlabs(naskah_tts: str, model_id: str) -> str:
    if "v3" in model_id.lower():
        return naskah_tts.strip()
    txt = re.sub(r"\[(?:short\s+)?pause\]", "...", naskah_tts, flags=re.I)
    return " ".join(re.sub(r"\[[^\]]+\]", " ", txt).split())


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


def list_api_models(client) -> list[str]:
    names = []
    try:
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            if name:
                names.append(name)
    except Exception as exc:
        print(f"Peringatan: gagal membaca daftar model API ({exc})", flush=True)
    return names


def generate_with_fallback(client, preferred_model: str, contents, config, kind: str = "text"):
    first_model = ACTIVE_MODELS.get(kind) or preferred_model
    candidates = [first_model]
    if preferred_model not in candidates:
        candidates.append(preferred_model)

    fetched_fallbacks = False
    last_err = None
    idx = 0

    while idx < len(candidates):
        model_name = candidates[idx]
        idx += 1
        for attempt in range(1, 3):
            try:
                if idx > 1 or attempt > 1:
                    print(f"Memanggil model {kind}: {model_name} (percobaan {attempt}/2)...", flush=True)
                resp = client.models.generate_content(model=model_name, contents=contents, config=config)
                ACTIVE_MODELS[kind] = model_name
                return resp
            except Exception as exc:
                last_err = exc
                msg = str(exc)
                if "404" in msg or "NOT_FOUND" in msg:
                    print(f"Model {model_name} tidak ditemukan (404), cari pengganti...", flush=True)
                    break
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    print(f"Model {model_name} kena limit kuota (429), pindah model...", flush=True)
                    break
                if any(k in msg for k in ("503", "UNAVAILABLE", "500", "INTERNAL", "high demand")):
                    if attempt < 2:
                        print(f"Model {model_name} sibuk (503). Tunggu 8 detik...", flush=True)
                        time.sleep(8)
                        continue
                    print(f"Model {model_name} masih sibuk, pindah model cadangan...", flush=True)
                    break
                raise

        if not fetched_fallbacks:
            fetched_fallbacks = True
            avail = list_api_models(client)
            if kind == "tts":
                found = sorted(
                    [m for m in avail if "tts" in m.lower()],
                    key=lambda x: ("flash" not in x.lower(), x),
                )
            else:
                skip = (
                    "tts", "embed", "imagen", "veo", "aqa", "robotics",
                    "computer-use", "live", "native-audio", "image", "banana", "omni",
                )
                found = [m for m in avail if m.startswith("gemini-") and not any(k in m.lower() for k in skip)]
                prio = ["gemini-helium", "gemini-4-neon", "gemini-4-hydrogen", "gemini-3.8-flash"]
                found.sort(key=lambda x: (prio.index(x) if x in prio else 99, x))
            for f in found:
                if f not in candidates:
                    candidates.append(f)
            print(f"Daftar antrean model {kind}: {', '.join(candidates[:10])}", flush=True)

    raise last_err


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


def words_json_to_srt(words_data: dict, max_words_per_line: int = 7) -> str:
    words = words_data["words"]
    if not words:
        return ""
    blocks, buf = [], []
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


def estimate_words_json(clean_script: str, total_dur: float | None = None) -> dict:
    tokens = clean_script.split()
    if not tokens:
        return {"script": "", "words": [], "end": 0.0}
    dur = total_dur if total_dur and total_dur > 0 else max(2.0, len(tokens) / 2.5)
    weights = [max(2, len(re.sub(r"[^\w]", "", w))) + (2 if w[-1:] in ".,!?" else 0) for w in tokens]
    tot = sum(weights)
    cur = 0.05
    span = max(0.5, dur - 0.1)
    words_out = []
    for w, wt in zip(tokens, weights):
        nxt = min(dur, cur + span * (wt / tot))
        words_out.append({"w": w, "s": round(cur, 3), "e": round(max(nxt, cur + 0.05), 3)})
        cur = nxt
    for k in range(1, len(words_out)):
        if words_out[k - 1]["e"] > words_out[k]["s"]:
            words_out[k - 1]["e"] = words_out[k]["s"]
    return {"script": clean_script, "words": words_out, "end": round(max(dur, words_out[-1]["e"]), 3), "dari": "estimasi"}


def audio_duration(wav_path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(wav_path)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def map_tokens_to_script(spoken_tokens: list[dict], clean_script: str, dur: float, source_tag: str) -> dict:
    target_words = clean_script.split()
    bare = lambda x: re.sub(r"[^\w]", "", x.lower())
    sm = difflib.SequenceMatcher(None, [bare(w) for w in target_words], [bare(w["w"]) for w in spoken_tokens], autojunk=False)
    mapped: list[tuple[float, float] | None] = [None] * len(target_words)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and (i2 - i1) == (j2 - j1)):
            for k in range(i2 - i1):
                mapped[i1 + k] = (spoken_tokens[j1 + k]["s"], spoken_tokens[j1 + k]["e"])

    n, i = len(target_words), 0
    while i < n:
        if mapped[i] is not None:
            i += 1
            continue
        start_idx = i
        while i < n and mapped[i] is None:
            i += 1
        end_idx = i
        t_start = mapped[start_idx - 1][1] if start_idx > 0 else max(0.0, spoken_tokens[0]["s"])
        t_end = mapped[end_idx][0] if end_idx < n else min(dur, spoken_tokens[-1]["e"])
        if t_end <= t_start:
            t_end = min(dur, t_start + 0.25 * (end_idx - start_idx))
        chunk = target_words[start_idx:end_idx]
        weights = [max(2, len(bare(w))) for w in chunk]
        tot = sum(weights)
        cur = t_start
        for k, wt in enumerate(weights):
            nxt = cur + (t_end - t_start) * (wt / tot)
            mapped[start_idx + k] = (cur, max(nxt, cur + 0.05))
            cur = nxt

    words_out = []
    for w, (s, e) in zip(target_words, mapped):
        words_out.append({"w": w, "s": round(max(0.0, s), 3), "e": round(min(dur, max(e, s + 0.05)), 3)})
    for k in range(1, len(words_out)):
        if words_out[k - 1]["e"] > words_out[k]["s"]:
            words_out[k - 1]["e"] = words_out[k]["s"]

    return {
        "script": clean_script,
        "words": words_out,
        "end": round(max(dur, words_out[-1]["e"] if words_out else 0.0), 3),
        "dari": source_tag,
    }


def resolve_elevenlabs_voice_id(api_key: str, voice_input: str) -> str:
    v = (voice_input or "").strip()
    if len(v) >= 16 and re.fullmatch(r"[A-Za-z0-9]+", v):
        return v
    req = urllib.request.Request(
        "[https://api.elevenlabs.io/v1/voices](https://api.elevenlabs.io/v1/voices)",
        headers={"xi-api-key": api_key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            voices = json.loads(resp.read().decode("utf-8")).get("voices") or []
    except Exception as exc:
        print(f"Peringatan: gagal ambil daftar suara ElevenLabs ({exc}), pakai default.", flush=True)
        return v or "JBFqnCBsd6RMkjVDRZzb"

    if not voices:
        return v or "JBFqnCBsd6RMkjVDRZzb"
    if v and v.lower() != "otomatis":
        vl = v.lower()
        for item in voices:
            if (item.get("voice_id") or "").lower() == vl or (item.get("name") or "").lower() == vl:
                print(f"Suara ElevenLabs: {item.get('name')} ({item.get('voice_id')})", flush=True)
                return item["voice_id"]
        for item in voices:
            if vl in (item.get("name") or "").lower():
                print(f"Suara ElevenLabs cocok parsial: {item.get('name')} ({item.get('voice_id')})", flush=True)
                return item["voice_id"]
    chosen = voices[0]
    print(f"Memakai suara ElevenLabs default akun: {chosen.get('name')} ({chosen.get('voice_id')})", flush=True)
    return chosen["voice_id"]


def generate_tts_elevenlabs(
    api_key: str, voice_input: str, model_id: str, naskah_tts: str, naskah_bersih: str, out_wav: Path
) -> dict | None:
    voice_id = resolve_elevenlabs_voice_id(api_key, voice_input)
    payload = json.dumps({
        "text": prep_text_for_elevenlabs(naskah_tts, model_id),
        "model_id": model_id,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.15, "use_speaker_boost": True},
    }).encode("utf-8")

    url_ts = f"[https://api.elevenlabs.io/v1/text-to-speech/](https://api.elevenlabs.io/v1/text-to-speech/){urllib.parse.quote(voice_id)}/with-timestamps?output_format=mp3_44100_128"
    print(f"Memanggil ElevenLabs API (model={model_id}, voice_id={voice_id})...", flush=True)
    req = urllib.request.Request(
        url_ts, data=payload, method="POST",
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
    )
    alignment = None
    raw_mp3 = out_wav.parent / "_el_raw.mp3"

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        b64_audio = body.get("audio_base64")
        if not b64_audio:
            raise RuntimeError("Respons ElevenLabs tidak berisi audio_base64.")
        raw_mp3.write_bytes(base64.b64decode(b64_audio))
        alignment = body.get("alignment") or body.get("normalized_alignment")
    except urllib.error.HTTPError as he:
        err_body = he.read().decode("utf-8", errors="ignore")[:500]
        if he.code in (404, 422):
            print(f"Endpoint /with-timestamps gagal ({he.code}), mencoba endpoint standar...", flush=True)
            url_std = f"[https://api.elevenlabs.io/v1/text-to-speech/](https://api.elevenlabs.io/v1/text-to-speech/){urllib.parse.quote(voice_id)}?output_format=mp3_44100_128"
            req2 = urllib.request.Request(
                url_std, data=payload, method="POST",
                headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
            )
            try:
                with urllib.request.urlopen(req2, timeout=120) as resp2:
                    raw_mp3.write_bytes(resp2.read())
            except urllib.error.HTTPError as he2:
                raise RuntimeError(f"ElevenLabs error {he2.code}: {he2.read().decode('utf-8', errors='ignore')[:500]}") from he2
        else:
            raise RuntimeError(f"ElevenLabs error {he.code}: {err_body}") from he

    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(raw_mp3),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
    ])
    raw_mp3.unlink(missing_ok=True)
    dur = audio_duration(out_wav)
    print(f"Dubbing ElevenLabs selesai: {out_wav} ({dur:.2f}s)", flush=True)

    if alignment and alignment.get("characters"):
        chars = alignment["characters"]
        starts = alignment.get("character_start_times_seconds") or []
        ends = alignment.get("character_end_times_seconds") or []
        if len(chars) == len(starts) == len(ends):
            tokens = [
                {"w": m.group(), "s": float(starts[m.start()]), "e": float(ends[m.end() - 1])}
                for m in re.finditer(r"\S+", "".join(chars))
                if not (m.group().startswith("[") and m.group().endswith("]"))
            ]
            if tokens:
                print(f"Alignment bawaan ElevenLabs berhasil: {len(tokens)} kata sinkron!", flush=True)
                return map_tokens_to_script(tokens, naskah_bersih, dur, source_tag="elevenlabs-api")
    return None


def generate_script_and_timestamp(client, types, text_model: str, idea: str, visual_note: str) -> dict:
    ref_p = ROOT / "references" / "script.md"
    ref_script = ref_p.read_text(encoding="utf-8")[:6000] if ref_p.exists() else ""
    prompt = f"""Kamu adalah penulis naskah video animasi pendek vertikal (9:16) Bahasa Indonesia untuk engine stickman-3d.

PANDUAN NASKAH ENGINE:
{ref_script}

TUGAS:
Berdasarkan ide cerita di bawah, buatlah:
1. `slug_cerita`: Nama folder singkat 2-4 kata huruf kecil tanpa spasi pakai tanda hubung (misal: `jam-warung-kopi`).
2. `naskah_tts`: Naskah lengkap Bahasa Indonesia natural (target 20-45 detik, ~50-110 kata) dilengkapi tag ekspresi/jeda dalam kurung siku bahasa Inggris, misal: [warmly], [softly], [curious], [nervous], [excited], [sigh], [chuckle], [short pause], [pause], [whispering].
3. `naskah_bersih`: Teks yang SAMA PERSIS kata per kata dengan `naskah_tts`, tetapi SEMUA tag [...] dihapus.
4. `timestamp_srt`: Timestamp SRT standar (HH:MM:SS,mmm --> HH:MM:SS,mmm) untuk seluruh kalimat `naskah_bersih` (~2.5 kata/detik + jeda).
5. `arahan_gaya_tts`: Instruksi singkat 1 kalimat bahasa Inggris untuk gaya baca TTS.

IDE CERITA:
{idea}

CATATAN VISUAL TAMBAHAN:
{visual_note or "(tidak ada)"}

Kembalikan HANYA JSON valid:
{{
  "slug_cerita": "judul-singkat",
  "naskah_tts": "...",
  "naskah_bersih": "...",
  "timestamp_srt": "1\\n00:00:00,000 --> 00:00:02,500\\n...\\n",
  "arahan_gaya_tts": "Warm, clear, expressive Indonesian storytelling"
}}
"""
    resp = generate_with_fallback(
        client, text_model, prompt,
        types.GenerateContentConfig(response_mime_type="application/json", temperature=0.8),
        kind="text",
    )
    data = extract_json(resp.text)
    if not data.get("naskah_tts"):
        raise RuntimeError("Gemini tidak mengembalikan naskah_tts.")
    data["naskah_bersih"] = strip_tts_tags(data.get("naskah_bersih") or data["naskah_tts"])
    if not data.get("timestamp_srt"):
        data["timestamp_srt"] = words_json_to_srt(estimate_words_json(data["naskah_bersih"]))
    return data


def generate_auto_timestamp_for_script(client, types, text_model: str, naskah_bersih: str) -> dict:
    """Membuat slug cerita + timestamp SRT otomatis oleh AI ketika pengguna mengisi naskah sendiri."""
    prompt = f"""Buat nama folder singkat dan timestamp SRT otomatis untuk naskah Bahasa Indonesia berikut.
Tempo bicara natural ~2.5 kata/detik ditambah jeda singkat di koma/titik. Jangan mengubah kata-kata naskah.

NASKAH:
{naskah_bersih}

Kembalikan HANYA JSON valid:
{{
  "slug_cerita": "judul-singkat-2-3-kata",
  "timestamp_srt": "1\\n00:00:00,000 --> 00:00:02,500\\n...\\n"
}}
"""
    try:
        resp = generate_with_fallback(
            client, text_model, prompt,
            types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
            kind="text",
        )
        data = extract_json(resp.text)
        if data.get("timestamp_srt"):
            return data
    except Exception as exc:
        print(f"Peringatan: pembuatan timestamp AI gagal ({exc}), pakai estimasi otomatis.", flush=True)
    return {
        "slug_cerita": "",
        "timestamp_srt": words_json_to_srt(estimate_words_json(naskah_bersih)),
    }


def generate_tts_gemini(
    api_key: str, genai, types, tts_model: str, naskah_tts: str, voice_name: str, style_hint: str, out_wav: Path
) -> None:
    tts_prompt = f"TTS the following Indonesian transcript verbatim as audio only ({style_hint}):\n\n{naskah_tts}"
    resp, last_err = None, None
    for api_ver, use_cfg in (("v1beta", True), ("v1alpha", True), ("v1beta", False)):
        try:
            print(f"Memanggil Gemini TTS API ({tts_model}, endpoint={api_ver}, speech_config={use_cfg}, suara={voice_name})...", flush=True)
            tts_client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
            cfg = (
                types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                        )
                    ),
                )
                if use_cfg
                else types.GenerateContentConfig(response_modalities=["AUDIO"])
            )
            resp = generate_with_fallback(tts_client, tts_model, tts_prompt, cfg, kind="tts")
            break
        except Exception as exc:
            last_err = exc
            print(f"Endpoint {api_ver} (speech_config={use_cfg}) gagal: {str(exc)[:220]}", flush=True)
    if resp is None:
        raise last_err

    audio_bytes, mime_type = None, ""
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
    if isinstance(audio_bytes, str):
        audio_bytes = base64.b64decode(audio_bytes)

    raw_tmp = out_wav.parent / "_tts_raw.wav"
    if audio_bytes[:4] == b"RIFF" or "wav" in mime_type.lower():
        raw_tmp.write_bytes(audio_bytes)
    elif "mp3" in mime_type.lower() or "mpeg" in mime_type.lower():
        raw_tmp = out_wav.parent / "_tts_raw.mp3"
        raw_tmp.write_bytes(audio_bytes)
    else:
        rate_m = re.search(r"rate=(\d+)", mime_type)
        sr = int(rate_m.group(1)) if rate_m else 24000
        with wave.open(str(raw_tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(audio_bytes)

    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(raw_tmp),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
    ])
    raw_tmp.unlink(missing_ok=True)
    print(f"Dubbing Gemini TTS selesai: {out_wav} ({audio_duration(out_wav):.2f}s)", flush=True)


def align_words_with_audio(wav_path: Path, clean_script: str = "") -> dict:
    dur = audio_duration(wav_path)
    try:
        from faster_whisper import WhisperModel

        print("Menyelaraskan timestamp per kata otomatis dengan faster-whisper...", flush=True)
        model = WhisperModel("small", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(str(wav_path), language="id", word_timestamps=True, vad_filter=True)
        asr_words = [
            {"w": w.word.strip(), "s": float(w.start), "e": float(w.end)}
            for seg in segs
            for w in (seg.words or [])
            if w.word.strip()
        ]
        if not asr_words:
            raise RuntimeError("Whisper tidak mendeteksi kata.")
        if clean_script.strip():
            return map_tokens_to_script(asr_words, clean_script.strip(), dur, source_tag="whisper")
        auto_script = " ".join(x["w"] for x in asr_words)
        return {
            "script": auto_script,
            "words": [
                {"w": x["w"], "s": round(max(0.0, x["s"]), 3), "e": round(min(dur, max(x["e"], x["s"] + 0.05)), 3)}
                for x in asr_words
            ],
            "end": round(max(dur, asr_words[-1]["e"]), 3),
            "dari": "whisper-auto",
        }
    except Exception as exc:
        print(f"Peringatan Whisper gagal ({exc}), pakai estimasi proporsional otomatis.", flush=True)
        if not clean_script.strip():
            raise RuntimeError("Gagal menyalin audio dengan Whisper dan naskah kosong.") from exc
        return estimate_words_json(clean_script.strip(), total_dur=dur)


def build_skill_context() -> str:
    chunks = []
    if (ROOT / "SKILL.md").exists():
        chunks.append(f"=== SKILL.md ===\n{(ROOT / 'SKILL.md').read_text(encoding='utf-8')}")
    for ref_name in ("script.md", "storyboard.md", "real-dan-framing.md", "kit.md", "resep-dunia.md"):
        p = ROOT / "references" / ref_name
        if p.exists():
            chunks.append(f"=== references/{ref_name} ===\n{p.read_text(encoding='utf-8')}")
    for ex_name in ("story.ts", "dunia.ts", "suara.py"):
        p = ROOT / "stories" / "mulai-dunia" / ex_name
        if p.exists():
            chunks.append(f"=== CONTOH stories/mulai-dunia/{ex_name} ===\n{p.read_text(encoding='utf-8')}")
    tekstur = sorted(p.name for p in (ROOT / "tekstur").glob("*.jpg")) if (ROOT / "tekstur").exists() else []
    bunyi = sorted(p.name for p in (ROOT / "bunyi").glob("*.mp3")) if (ROOT / "bunyi").exists() else []
    chunks.append(f"=== ASET TEKSTUR TERSEDIA ===\n{', '.join(tekstur)}")
    chunks.append(f"=== ASET BUNYI AMBIENCE TERSEDIA ===\n{', '.join(bunyi)}")
    return "\n\n".join(chunks)


def generate_story_code(
    client, types, text_model: str, story_name: str, words_data: dict, visual_note: str, skill_context: str
) -> dict[str, str]:
    prompt = f"""Kamu adalah sutradara dan developer TypeScript ahli untuk engine animasi 3D `stickman-3d`.
Ikuti SEMUA aturan di `SKILL.md` dan `references/` dengan disiplin agar lulus build dan render WebGL tanpa error.

{skill_context}

=== TUGAS PROYEK BARU: stories/{story_name} ===
Buat kode lengkap untuk cerita ini berdasarkan `words.json` final berikut:
{json.dumps(words_data, ensure_ascii=False, indent=1)}

CATATAN VISUAL PENGGUNA:
{visual_note or "(bebas, buat sinematik, padat detail, dan sesuai cerita)"}

ATURAN WAJIB ANTI-CRASH & QUALITY GATE:
1. Wajib menghasilkan minimal file `"story.ts"` (boleh tambah `"dunia.ts"` dan `"suara.py"`).
2. Semua import engine memakai `@engine/...` persis seperti contoh di `stories/mulai-dunia/`.
3. PENTING (cegah crash Three.js `Cannot read properties of undefined (reading 'elements')` di `_Matrix3.copy`):
   - JANGAN pernah memasukkan `MeshStandardMaterial`, string, atau `undefined` ke properti `map`/`normalMap`/`roughnessMap`/`bumpMap`/`aoMap` milik material Three.js.
   - Selalu pakai helper engine (`@engine/foto`, `@engine/materials`, `@engine/kit`) sesuai contoh di `stories/mulai-dunia/dunia.ts`.
4. Penuhi komposisi sinematik:
   - Wide shot <= 15% total durasi, jangan 2 wide shot berturut-turut.
   - Close/medium/two/ots/insert >= 65% total durasi.
   - Shot statis <= 3.4 detik; shot travelling (`flow`) <= 6.0 detik.
   - Sertakan `thing` (objek kunci) di >= 40% shot dan minimal 1 shot `insert` khusus objek tersebut.
   - Hanya pakai nama `sfx` yang valid di `scripts/sfx.py`.
5. Jika membuat `"suara.py"`, hanya gunakan nama file dari daftar ASET BUNYI (ganti `.mp3` jadi `.wav`).

Kembalikan HANYA JSON valid:
{{
  "files": {{
    "story.ts": "...kode lengkap...",
    "dunia.ts": "...kode lengkap (opsional)...",
    "suara.py": "...kode lengkap (opsional)..."
  }}
}}
"""
    print(f"Membuat kode adegan 3D dengan {ACTIVE_MODELS.get('text') or text_model}...", flush=True)
    resp = generate_with_fallback(
        client, text_model, prompt,
        types.GenerateContentConfig(response_mime_type="application/json", temperature=0.4),
        kind="text",
    )
    parsed = extract_json(resp.text)
    files = parsed.get("files") if isinstance(parsed.get("files"), dict) else parsed
    if "story.ts" not in files:
        raise RuntimeError("Respons Gemini tidak menyertakan story.ts.")
    return files


def fix_story_code(client, types, text_model: str, story_dir: Path, error_log: str, words_data: dict) -> dict[str, str]:
    current_files = {p.name: p.read_text(encoding="utf-8") for p in sorted(story_dir.glob("*.ts"))}
    prompt = f"""Kode cerita 3D di bawah gagal saat build atau render Three.js.
Perbaiki SEMUA error berikut tanpa merusak struktur cerita dan `words.json`.

Catatan khusus jika ada error `Cannot read properties of undefined (reading 'elements')` di `_Matrix3.copy`:
Ada material yang `map`/`normalMap`/`roughnessMap`/`bumpMap`-nya bukan `THREE.Texture` valid. Perbaiki penggunaan teksturnya.

ERROR / LAPORAN:
{error_log[-8000:]}

WORDS.JSON:
{json.dumps(words_data, ensure_ascii=False)}

FILE SAAT INI:
{json.dumps(current_files, ensure_ascii=False)}

Kembalikan HANYA JSON valid berisi seluruh file `.ts` lengkap yang sudah diperbaiki:
{{
  "files": {{
    "story.ts": "...kode lengkap..."
  }}
}}
"""
    print(f"Mengirim laporan error ke {ACTIVE_MODELS.get('text') or text_model} untuk perbaikan otomatis...", flush=True)
    resp = generate_with_fallback(
        client, text_model, prompt,
        types.GenerateContentConfig(response_mime_type="application/json", temperature=0.25),
        kind="text",
    )
    parsed = extract_json(resp.text)
    return parsed.get("files") if isinstance(parsed.get("files"), dict) else parsed


def export_render_plan(story_dir: Path, scale: float, max_servers: int, check_status: str) -> dict:
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "hp"))
    import hp
    import render
    from playwright.sync_api import sync_playwright

    outdir = story_dir / "out"
    outdir.mkdir(parents=True, exist_ok=True)
    W = int(round(1080 * scale / 2)) * 2
    H = int(round(1920 * scale / 2)) * 2
    html = render.bundle(story_dir, outdir)

    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        functools.partial(render._Quiet, directory=str(html.parent)),
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    words_path = story_dir / "words.json"
    spoken = json.loads(words_path.read_text(encoding="utf-8")) if words_path.exists() else None
    flags = ["--ignore-gpu-blocklist", "--enable-gpu-rasterization", "--disable-gpu-vsync"] + hp.opsi_chrome()

    try:
        with sync_playwright() as pw:
            chrome_exec = os.environ.get("CHROME") or hp.chrome()
            browser = pw.chromium.launch(headless=True, args=flags, executable_path=chrome_exec)
            try:
                page = browser.new_page(viewport={"width": 400, "height": 700})
                page.goto(f"[http://127.0.0.1](http://127.0.0.1):{srv.server_address[1]}/{html.name}")
                opts = {"width": W, "height": H, "ringan": hp.LINUX}
                if spoken:
                    opts.update(words=spoken["words"], voiceEnd=spoken["end"])
                info = page.evaluate(
                    "async o => { await C.ready; return C.init(o); }",
                    opts,
                )
            finally:
                browser.close()
    finally:
        srv.shutdown()

    total_frames = int(info["frames"])
    fps = float(info["fps"])
    duration = total_frames / fps

    has_sfx = False
    if info.get("sounds") or (story_dir / "fx.wav").exists():
        import sfx

        sfx.build(info.get("sounds") or [], duration, outdir / "sfx.wav", story_dir / "fx.wav")
        has_sfx = (outdir / "sfx.wav").exists()

    num_servers = max(1, min(max_servers, 20, total_frames))
    chunks = []
    for idx in range(num_servers):
        start = (idx * total_frames) // num_servers
        end = ((idx + 1) * total_frames) // num_servers - 1
        if start <= end:
            chunks.append({"id": f"{idx:02d}", "start": start, "end": end})

    plan = {
        "story": story_dir.name,
        "total_frames": total_frames,
        "fps": fps,
        "duration": round(duration, 4),
        "scale": scale,
        "has_sfx": has_sfx,
        "check_status": check_status,
        "chunks": chunks,
    }
    (outdir / "render_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(f"Rencana paralel siap: {total_frames} frame ({duration:.2f}s @ {fps} fps) -> {len(chunks)} server.", flush=True)
    return plan


def run_prepare() -> None:
    from google import genai
    from google.genai import types

    api_key = env("GEMINI_API_KEY")
    if not api_key:
        sys.exit("GAGAL: Secret GEMINI_API_KEY belum dipasang di Secrets.")

    el_api_key = env("ELEVENLABS_API_KEY")
    mesin_tts = env("MESIN_TTS", "elevenlabs_fallback_gemini").lower()
    el_voice = env("ELEVENLABS_VOICE", "JBFqnCBsd6RMkjVDRZzb")
    el_model = env("ELEVENLABS_MODEL", "eleven_multilingual_v2")
    mode_validasi = env("MODE_VALIDASI", "cepat").lower()

    mode = env("MODE_KERJA", "full_otomatis")
    raw_nama = env("NAMA_CERITA")
    ide_cerita = env("IDE_CERITA")
    naskah_input = read_text_or_file(env("NASKAH"))
    suara_tts = env("SUARA_TTS", "Charon")
    path_file_dub = env("PATH_FILE_DUB")
    catatan_visual = env("CATATAN_VISUAL")
    text_model = env("MODEL_TEKS", "gemini-helium")
    tts_model = env("MODEL_TTS", "gemini-2.5-flash-preview-tts")
    scale = float(env("SKALA_RENDER", "0.67"))
    max_revisi = int(env("MAX_REVISI", "2"))
    jumlah_server = int(env("JUMLAH_SERVER", "20"))

    client = genai.Client(api_key=api_key)
    style_hint = "Warm, clear, expressive Indonesian storytelling"
    naskah_tts, naskah_bersih, timestamp_srt, ai_slug = "", "", "", ""

    if mode == "tahap2_render_dub":
        dub_src = ROOT / path_file_dub
        if not path_file_dub or not dub_src.exists():
            sys.exit(f"GAGAL: File dub tidak ditemukan di repo: {path_file_dub}")
        story_name = auto_story_slug(raw_nama, "", naskah_input or dub_src.stem)
        story_dir = ROOT / "stories" / story_name
        story_dir.mkdir(parents=True, exist_ok=True)
        set_github_output("story_slug", story_name)

        run_cmd([
            "ffmpeg", "-y", "-v", "error", "-i", str(dub_src),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(story_dir / "voice.wav"),
        ])
        naskah_bersih = strip_tts_tags(naskah_input) if naskah_input else ""
        words_data = align_words_with_audio(story_dir / "voice.wav", naskah_bersih)
        naskah_bersih = words_data["script"]
        naskah_tts = naskah_input or naskah_bersih
    else:
        if naskah_input:
            naskah_tts = naskah_input
            naskah_bersih = strip_tts_tags(naskah_input)
            if mode == "tahap1_buat_naskah" or not raw_nama:
                auto_ts = generate_auto_timestamp_for_script(client, types, text_model, naskah_bersih)
                ai_slug = auto_ts.get("slug_cerita", "")
                timestamp_srt = auto_ts.get("timestamp_srt", "")
            else:
                timestamp_srt = words_json_to_srt(estimate_words_json(naskah_bersih))
        elif ide_cerita:
            gen = generate_script_and_timestamp(client, types, text_model, ide_cerita, catatan_visual)
            ai_slug = gen.get("slug_cerita", "")
            naskah_tts = gen["naskah_tts"]
            naskah_bersih = gen["naskah_bersih"]
            timestamp_srt = gen["timestamp_srt"]
            style_hint = gen.get("arahan_gaya_tts") or style_hint
        else:
            sys.exit("GAGAL: Isi minimal ide_cerita atau naskah.")

        story_name = auto_story_slug(raw_nama, ai_slug, ide_cerita or naskah_bersih)
        story_dir = ROOT / "stories" / story_name
        story_dir.mkdir(parents=True, exist_ok=True)
        set_github_output("story_slug", story_name)
        print(f"Nama proyek aktif: {story_name}", flush=True)

        (story_dir / "naskah_tts.txt").write_text(naskah_tts + "\n", encoding="utf-8")
        (story_dir / "script.txt").write_text(naskah_bersih + "\n", encoding="utf-8")
        (story_dir / "timestamp_estimasi.srt").write_text(timestamp_srt.strip() + "\n", encoding="utf-8")

        if mode == "tahap1_buat_naskah":
            set_github_output("should_render", "false")
            set_github_output("matrix", json.dumps({"include": []}))
            write_summary([
                f"## Tahap 1 Selesai: `{story_name}`",
                "### Naskah Bertag (Google AI Studio TTS / ElevenLabs v3)",
                "```text", naskah_tts, "```",
                "### Timestamp Otomatis AI (SRT)",
                "```srt", timestamp_srt.strip(), "```",
                "### Naskah Bersih (Subtitle)",
                "```text", naskah_bersih, "```",
            ])
            return

        words_data = None
        use_el = mesin_tts in ("elevenlabs", "elevenlabs_fallback_gemini")
        if use_el and not el_api_key:
            if mesin_tts == "elevenlabs":
                sys.exit("GAGAL: Secret ELEVENLABS_API_KEY belum dipasang di Secrets.")
            print("ELEVENLABS_API_KEY kosong, beralih otomatis ke Gemini TTS...", flush=True)
            use_el = False

        if use_el:
            try:
                words_data = generate_tts_elevenlabs(
                    el_api_key, el_voice, el_model, naskah_tts, naskah_bersih, story_dir / "voice.wav"
                )
            except Exception as exc:
                if mesin_tts == "elevenlabs_fallback_gemini":
                    print(f"ElevenLabs gagal ({exc}). Beralih otomatis ke Gemini TTS...", flush=True)
                    generate_tts_gemini(api_key, genai, types, tts_model, naskah_tts, suara_tts, style_hint, story_dir / "voice.wav")
                else:
                    raise
        else:
            generate_tts_gemini(api_key, genai, types, tts_model, naskah_tts, suara_tts, style_hint, story_dir / "voice.wav")

        if words_data is None:
            words_data = align_words_with_audio(story_dir / "voice.wav", naskah_bersih)

    (story_dir / "naskah_tts.txt").write_text(naskah_tts + "\n", encoding="utf-8")
    (story_dir / "script.txt").write_text(words_data["script"] + "\n", encoding="utf-8")
    (story_dir / "words.json").write_text(json.dumps(words_data, ensure_ascii=False, indent=1), encoding="utf-8")
    (story_dir / "timestamp_final.srt").write_text(words_json_to_srt(words_data), encoding="utf-8")

    skill_ctx = build_skill_context()
    gen_files = generate_story_code(client, types, text_model, story_name, words_data, catatan_visual, skill_ctx)
    for fname, content in gen_files.items():
        (story_dir / Path(fname).name).write_text(content, encoding="utf-8")

    check_status, last_check_log = "BELUM DICEK", ""
    val_cmd = (
        [sys.executable, "-u", "scripts/render.py", story_name, "--check"]
        if mode_validasi == "lengkap"
        else [sys.executable, "-u", "scripts/render.py", story_name, "--stills", "--quick", "--scale", "0.25"]
    )
    for attempt in range(max_revisi + 1):
        print(f"=== Validasi [{mode_validasi}] (Percobaan {attempt + 1}/{max_revisi + 1}) ===", flush=True)
        chk = run_cmd(val_cmd, check=False)
        last_check_log = chk.stdout or ""
        if chk.returncode == 0:
            check_status = f"PASS ({mode_validasi})"
            break
        check_status = f"WARN (code {chk.returncode})"
        if attempt < max_revisi:
            patched = fix_story_code(client, types, text_model, story_dir, last_check_log, words_data)
            for fname, content in patched.items():
                (story_dir / Path(fname).name).write_text(content, encoding="utf-8")
        elif chk.returncode != 2:
            raise RuntimeError("Build/render cerita gagal setelah perbaikan otomatis:\n" + last_check_log[-4000:])

    if (story_dir / "suara.py").exists() and (ROOT / "scripts" / "bangku.py").exists():
        run_cmd([sys.executable, "-u", "scripts/bangku.py", str(story_dir)], check=False)

    music_wav = story_dir / "music.wav"
    if not music_wav.exists():
        if (ROOT / "scripts" / "music.py").exists():
            run_cmd([sys.executable, "-u", "scripts/music.py", str(story_dir)], check=False)
        if not music_wav.exists() and (ROOT / "music" / "house.flac").exists():
            run_cmd([
                "ffmpeg", "-y", "-v", "error", "-i", str(ROOT / "music" / "house.flac"),
                "-af", "volume=-14dB", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(music_wav),
            ], check=False)

    plan = export_render_plan(story_dir, scale, jumlah_server, check_status)
    set_github_output("should_render", "true")
    set_github_output("matrix", json.dumps({"include": plan["chunks"]}))


def run_merge() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "hp"))
    import render

    story_name = slugify(env("STORY_SLUG", env("NAMA_CERITA")))
    story_dir = ROOT / "stories" / story_name
    outdir = story_dir / "out"
    parts_dir = Path(env("PARTS_DIR", str(outdir / "parts")))

    plan_path = outdir / "render_plan.json"
    if not plan_path.exists():
        sys.exit(f"GAGAL: {plan_path} tidak ditemukan.")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))

    part_files: list[Path] = []
    for chunk in plan["chunks"]:
        cid = chunk["id"]
        found = next(parts_dir.rglob(f"part_{cid}.mp4"), None)
        if not found:
            sys.exit(f"GAGAL: Potongan video part_{cid}.mp4 tidak ditemukan di {parts_dir}")
        part_files.append(found.resolve())

    concat_list = outdir / "concat_list.txt"
    concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in part_files) + "\n", encoding="utf-8")

    voice = str(story_dir / "voice.wav") if (story_dir / "voice.wav").exists() else None
    music = str(story_dir / "music.wav") if (story_dir / "music.wav").exists() else None
    effects = str(outdir / "sfx.wav") if (outdir / "sfx.wav").exists() else None
    duration = float(plan["duration"])

    out_mp4 = outdir / "out.mp4"
    sa = render.sound_args(voice, music, 0.0, duration, duration, effects)

    cmd_copy = [
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
        *sa, "-c:v", "copy", "-movflags", "+faststart", str(out_mp4),
    ]
    res = run_cmd(cmd_copy, check=False)
    if res.returncode != 0:
        print("Concat -c:v copy gagal, beralih ke re-encode mulus...", flush=True)
        cmd_re = [
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            *sa, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "medium",
            "-movflags", "+faststart", str(out_mp4),
        ]
        run_cmd(cmd_re, check=True)

    per = 2
    tiles = int(duration * per) + 1
    sheet = outdir / "video_sheet.jpg"
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
        "-vf", f"fps={per},scale=216:384,tile=10x{(tiles + 9) // 10}:padding=4:color=white",
        "-frames:v", "1", "-q:v", "3", str(sheet),
    ], check=False)

    naskah_tts = (story_dir / "naskah_tts.txt").read_text(encoding="utf-8").strip() if (story_dir / "naskah_tts.txt").exists() else ""
    final_srt = (story_dir / "timestamp_final.srt").read_text(encoding="utf-8").strip() if (story_dir / "timestamp_final.srt").exists() else ""
    words_src = ""
    if (story_dir / "words.json").exists():
        words_src = json.loads((story_dir / "words.json").read_text(encoding="utf-8")).get("dari", "-")

    write_summary([
        f"## Render Paralel Selesai: `{story_name}`",
        f"- **Server Paralel:** {len(part_files)} runner",
        f"- **Total Frame:** {plan['total_frames']} frame ({duration:.2f} detik @ {plan['fps']} fps)",
        f"- **Sinkronisasi Suara:** `{words_src}`",
        f"- **Validasi:** {plan.get('check_status', '-')}",
        f"- **Video Final:** `out.mp4` siap diunduh di bagian **Artifacts** di bawah",
        "",
        "### Naskah Bertag (TTS)",
        "```text", naskah_tts, "```",
        "### Timestamp Final (Sinkron dengan Dubbing)",
        "```srt", final_srt, "```",
    ])
    print(f"MERGE SELESAI: {out_mp4}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["prepare", "merge"], required=True)
    args = ap.parse_args()
    if args.stage == "prepare":
        run_prepare()
    else:
        run_merge()


if __name__ == "__main__":
    main()
