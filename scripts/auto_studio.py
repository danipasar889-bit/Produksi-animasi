#!/usr/bin/env python3
"""Pipeline paralel 20 server Universal + Audio Sendiri + Audit Visual & Konstruksi 3D Lengkap."""

from __future__ import annotations

import argparse
import base64
import difflib
import functools
import http.server
import json
import os
import re
import shutil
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
EL_BASE = "https" + "://api.elevenlabs.io/v1"
GD_DL_BASE = "https" + "://drive.google.com/uc?export=download&id="
LOCAL_HOST = "http" + "://127.0.0.1"
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".ogg", ".opus", ".aac", ".flac", ".webm", ".mp4")

EL_PRESET_VOICES = {
    "george": "JBFqnCBsd6RMkjVDRZzb",
    "rachel": "21m00Tcm4TlvDq8ikWAM",
    "adam": "pNInz6obpgDQGcFmaJgB",
    "brian": "nPczCjzI2devNBz1zQrb",
    "bill": "pqHfZKP75CvOlQylNhV4",
    "daniel": "onwK4e9ZLuTAKqWW03F9",
    "sarah": "EXAVITQu4vr4xnSDxMaL",
    "charlie": "IKne3meq5aSn9XLyUdCD",
    "callum": "N2lVS1w4EtoT3dr4eOWO",
    "liam": "TX3LPaxmHKxFdv7VOQHJ",
    "river": "SAz9YHcvj6GT2YYXdXww",
}


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def run_cmd(cmd: list[str] | str, cwd: Path = ROOT, check: bool = True, shell: bool = False) -> subprocess.CompletedProcess:
    label = cmd if isinstance(cmd, str) else " ".join(cmd)
    print(f"$ {label}", flush=True)
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, shell=shell
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="", flush=True)
        lines.append(line)
    rc = proc.wait()
    out = "".join(lines)
    if check and rc != 0:
        raise RuntimeError(f"Perintah gagal (exit {rc}): {label}")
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


def sanitize_script_input(text: str) -> str:
    """Membuang kutip pembungkus luar & penanda waktu [00:00 - 00:12], sambil mempertahankan tag ekspresi."""
    s = (text or "").strip()
    if not s:
        return ""

    quote_pairs = [("“", "”"), ('"', '"'), ("'", "'"), ("‘", "’"), ("«", "»")]
    changed = True
    while changed and len(s) >= 2:
        changed = False
        for q_open, q_close in quote_pairs:
            if s.startswith(q_open) and s.endswith(q_close):
                s = s[len(q_open) : -len(q_close)].strip()
                changed = True
                break

    ts_bracket = (
        r"[\[\(]\s*\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
        r"(?:\s*(?:-|–|—|-->|to|s\.d\.|sd)\s*\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)?\s*[\]\)]"
    )
    s = re.sub(ts_bracket, "", s, flags=re.I)

    ts_line = r"(?m)^\s*\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:-|–|—|-->)\s*\d{1,2}:\d{2}(?::\d{2})?)?\s*$"
    s = re.sub(ts_line, "", s)

    cleaned_lines = []
    for line in s.splitlines():
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def strip_tts_tags(text: str) -> str:
    return " ".join(re.sub(r"\[[^\]]+\]", " ", text).split())


def parse_duration_seconds(raw: str) -> int | None:
    s = (raw or "").strip().lower()
    if not s:
        return None
    m_colon = re.fullmatch(r"(\d+)\s*:\s*(\d{1,2})", s)
    if m_colon:
        return max(10, min(600, int(m_colon.group(1)) * 60 + int(m_colon.group(2))))
    total, matched = 0.0, False
    m_min = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:menit|mnt|min|m)\b", s)
    if m_min:
        total += float(m_min.group(1).replace(",", ".")) * 60.0
        matched = True
    m_sec = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:detik|dtk|sec|s|d)\b", s)
    if m_sec:
        total += float(m_sec.group(1).replace(",", "."))
        matched = True
    if matched and total > 0:
        return max(10, min(600, int(round(total))))
    m_num = re.search(r"(\d+(?:[.,]\d+)?)", s)
    return max(10, min(600, int(round(float(m_num.group(1).replace(",", ".")))))) if m_num else None


def slugify(text: str, max_len: int = 32) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:max_len].rstrip("-") if len(s) > max_len else s


def auto_story_slug(raw_name: str, ai_slug: str = "", fallback_text: str = "") -> str:
    for cand in (raw_name, ai_slug):
        s = slugify(cand)
        if s:
            return s
    words = re.findall(r"[a-zA-Z0-9]+", strip_tts_tags(fallback_text))[:4]
    return slugify("-".join(words)) or f"cerita-{datetime.now().strftime('%Y%m%d-%H%M')}"


def _git_commit_ts(path: Path) -> float:
    try:
        rel = path.relative_to(ROOT).as_posix()
        r = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", rel],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        if r.returncode == 0 and r.stdout.strip().isdigit():
            return float(r.stdout.strip())
    except Exception:
        pass
    return path.stat().st_mtime


def resolve_user_audio_file(raw_ref: str) -> tuple[Path, str, str]:
    """Menemukan atau mengunduh file audio milik user. Mengembalikan (path_lokal, hint_nama, label_sumber)."""
    ref = (raw_ref or "").strip()

    if ref.lower().startswith(("http://", "https://")):
        dl_url = ref
        m_gd = re.search(r"drive\.google\.com/file/d/([A-Za-z0-9_-]+)", ref) or re.search(r"drive\.google\.com/open\?id=([A-Za-z0-9_-]+)", ref)
        if m_gd:
            dl_url = GD_DL_BASE + m_gd.group(1)
        tmp_dir = ROOT / "_tmp_audio_in"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        url_name = Path(urllib.parse.urlparse(ref).path).name
        ext = Path(url_name).suffix.lower() if Path(url_name).suffix.lower() in AUDIO_EXTS else ".audio"
        out_path = tmp_dir / f"user_audio{ext}"
        print("Mengunduh file audio sendiri dari URL...", flush=True)
        req = urllib.request.Request(dl_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = resp.read()
        if not data or data[:64].lstrip().lower().startswith((b"<!doctype html", b"<html")):
            sys.exit(
                "GAGAL: Link audio mengembalikan halaman HTML, bukan file audio. "
                "Pastikan link Google Drive disetel 'Siapa saja yang memiliki link' atau unggah langsung file audio ke folder input/ di repo."
            )
        out_path.write_bytes(data)
        hint = Path(url_name).stem if (url_name and url_name not in ("view", "uc", "download")) else ""
        return out_path, hint, "URL audio sendiri"

    if not ref or ref.lower() == "auto":
        cands: list[Path] = []
        for folder_name in ("input", "audio"):
            d = ROOT / folder_name
            if d.exists() and d.is_dir():
                for p in d.rglob("*"):
                    if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in AUDIO_EXTS:
                        cands.append(p)
        if not cands:
            sys.exit(
                "GAGAL: Mode audio sendiri aktif, tapi tidak ditemukan file audio di folder input/ (format didukung: "
                + ", ".join(AUDIO_EXTS)
                + "). Unggah file audio ke folder input/ di repo terlebih dahulu."
            )
        cands.sort(key=lambda p: (_git_commit_ts(p), p.name), reverse=True)
        chosen = cands[0]
        rel = chosen.relative_to(ROOT).as_posix()
        print(f"Auto-deteksi file audio terbaru di repo: {rel}", flush=True)
        return chosen, chosen.stem, f"Audio sendiri ({rel})"

    if ref.startswith("file:"):
        ref = ref[5:].strip()
    candidates = [ROOT / ref, ROOT / "input" / ref, ROOT / "audio" / ref]
    for cand in candidates:
        if cand.exists() and cand.is_file():
            rel = cand.relative_to(ROOT).as_posix()
            print(f"Memakai file audio sendiri: {rel}", flush=True)
            return cand, cand.stem, f"Audio sendiri ({rel})"

    avail: list[str] = []
    if (ROOT / "input").exists():
        avail = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "input").rglob("*")) if p.is_file() and p.suffix.lower() in AUDIO_EXTS]
    hint_avail = f" File audio yang ada di input/: {', '.join(avail)}" if avail else " Folder input/ belum berisi file audio."
    sys.exit(f"GAGAL: File audio '{ref}' tidak ditemukan di repo.{hint_avail}")


def prep_text_for_elevenlabs(naskah_tts: str, model_id: str) -> str:
    cleaned = sanitize_script_input(naskah_tts)
    if "v3" in model_id.lower():
        return cleaned
    txt = re.sub(r"\[(?:short\s+)?pause\]", "...", cleaned, flags=re.I)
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


def _read_skill_docs_lower() -> str:
    parts: list[str] = []
    if (ROOT / "SKILL.md").exists():
        parts.append((ROOT / "SKILL.md").read_text(encoding="utf-8", errors="ignore")[:25000])
    ref_dir = ROOT / "references"
    if ref_dir.exists():
        for md in sorted(ref_dir.rglob("*.md"))[:6]:
            parts.append(md.read_text(encoding="utf-8", errors="ignore")[:6000])
    return "\n".join(parts).lower()


def detect_adapter() -> dict:
    """Auto-deteksi adapter render: stickman3d, remotion (+threejs), blender, threejs, python."""
    cfg_path = ROOT / "studio.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg.setdefault("engine", "custom")
        cfg.setdefault("projects_dir", "proyek" if (ROOT / "proyek").exists() else "stories")
        return cfg

    pkg_txt = (ROOT / "package.json").read_text(encoding="utf-8", errors="ignore").lower() if (ROOT / "package.json").exists() else ""
    req_txt = (ROOT / "requirements.txt").read_text(encoding="utf-8", errors="ignore").lower() if (ROOT / "requirements.txt").exists() else ""
    docs = _read_skill_docs_lower()
    pdir = "proyek" if (ROOT / "proyek").exists() else "stories"

    if (ROOT / "scripts" / "render.py").exists() and ((ROOT / "hp" / "hp.py").exists() or (ROOT / "engine").exists()):
        return {
            "engine": "stickman3d", "projects_dir": "stories",
            "needs_node": True, "needs_playwright": True, "needs_blender": False, "needs_manim": False,
        }

    if '"remotion"' in pkg_txt or '"@remotion/cli"' in pkg_txt or ("remotion" in docs and "composition" in docs):
        return {
            "engine": "remotion", "projects_dir": pdir,
            "needs_node": True, "needs_playwright": False, "needs_blender": False, "needs_manim": False,
        }

    has_blend = any(ROOT.glob("*.blend")) or (any((ROOT / "assets").glob("*.blend")) if (ROOT / "assets").exists() else False)
    has_bpy_script = any(
        "import bpy" in p.read_text(encoding="utf-8", errors="ignore")
        for p in (ROOT / "scripts").glob("*.py")
        if p.name != "auto_studio.py"
    ) if (ROOT / "scripts").exists() else False
    if has_blend or has_bpy_script or "import bpy" in docs or "bpy." in docs or "blender -b" in docs or "blender --background" in docs:
        return {
            "engine": "blender", "projects_dir": pdir,
            "needs_node": bool(pkg_txt), "needs_playwright": False, "needs_blender": True, "needs_manim": False,
        }

    has_three_pkg = '"three"' in pkg_txt
    has_html = (ROOT / "index.html").exists()
    three_in_docs = any(k in docs for k in ("three.js", "threejs", "webglrenderer", "three.scene", "index.html", "canvas 2d"))
    if has_three_pkg or has_html or three_in_docs:
        return {
            "engine": "threejs", "projects_dir": pdir,
            "needs_node": bool(pkg_txt), "needs_playwright": True, "needs_blender": False, "needs_manim": False,
        }

    needs_manim = "manim" in req_txt or "manim" in docs
    return {
        "engine": "python", "projects_dir": pdir,
        "needs_node": bool(pkg_txt), "needs_playwright": False, "needs_blender": False, "needs_manim": needs_manim,
    }


def run_detect() -> None:
    ad = detect_adapter()
    print(f"Adapter terdeteksi: {ad['engine']} (projects_dir={ad['projects_dir']})", flush=True)
    set_github_output("engine_type", ad["engine"])
    set_github_output("needs_node", "true" if ad.get("needs_node") else "false")
    set_github_output("needs_playwright", "true" if ad.get("needs_playwright") else "false")
    set_github_output("needs_blender", "true" if ad.get("needs_blender") else "false")
    set_github_output("needs_manim", "true" if ad.get("needs_manim") else "false")


def detect_remotion_meta(adapter: dict) -> tuple[str, str]:
    entry = adapter.get("entry") or ""
    if not entry:
        for cand in ("src/index.ts", "src/index.tsx", "src/Root.tsx", "src/Root.ts", "index.ts", "index.tsx"):
            if (ROOT / cand).exists():
                entry = cand
                break
    comp = adapter.get("composition") or ""
    if not comp:
        found: list[str] = []
        for root_dir in (ROOT / "src", ROOT):
            if not root_dir.exists():
                continue
            for p in sorted(root_dir.glob("*.tsx")) + sorted(root_dir.glob("*.ts")):
                found.extend(re.findall(r'<Composition[^>]*\bid=["\']([^"\']+)["\']', p.read_text(encoding="utf-8", errors="ignore")))
            if found:
                break
        comp = "Cerita" if "Cerita" in found else (found[0] if found else "Cerita")
    return entry or "src/index.ts", comp


def resolve_dimensions(orientasi: str, scale: float) -> tuple[int, int]:
    is_land = "lanskap" in orientasi.lower() or "16:9" in orientasi
    bw, bh = (1920, 1080) if is_land else (1080, 1920)
    return int(round(bw * scale / 2)) * 2, int(round(bh * scale / 2)) * 2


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

    fetched_fallbacks, last_err, idx = False, None, 0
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
                found = sorted([m for m in avail if "tts" in m.lower()], key=lambda x: ("flash" not in x.lower(), x))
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
    return "\n".join(
        f"{idx}\n{format_srt_time(b[0]['s'])} --> {format_srt_time(b[-1]['e'])}\n{' '.join(x['w'] for x in b)}\n"
        for idx, b in enumerate(blocks, 1)
    ).strip() + "\n"


def estimate_words_json(clean_script: str, total_dur: float | None = None) -> dict:
    tokens = clean_script.split()
    if not tokens:
        return {"script": "", "words": [], "end": 0.0}
    dur = total_dur if total_dur and total_dur > 0 else max(2.0, len(tokens) / 2.5)
    weights = [max(2, len(re.sub(r"[^\w]", "", w))) + (2 if w[-1:] in ".,!?" else 0) for w in tokens]
    tot, cur, span = sum(weights), 0.05, max(0.5, dur - 0.1)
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
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(wav_path)],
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
        tot, cur = sum(weights), t_start
        for k, wt in enumerate(weights):
            nxt = cur + (t_end - t_start) * (wt / tot)
            mapped[start_idx + k] = (cur, max(nxt, cur + 0.05))
            cur = nxt

    words_out = [
        {"w": w, "s": round(max(0.0, s), 3), "e": round(min(dur, max(e, s + 0.05)), 3)}
        for w, (s, e) in zip(target_words, mapped)
    ]
    for k in range(1, len(words_out)):
        if words_out[k - 1]["e"] > words_out[k]["s"]:
            words_out[k - 1]["e"] = words_out[k]["s"]
    return {
        "script": clean_script, "words": words_out,
        "end": round(max(dur, words_out[-1]["e"] if words_out else 0.0), 3), "dari": source_tag,
    }


def resolve_elevenlabs_voice_id(api_key: str, voice_input: str) -> str:
    v = (voice_input or "").strip()
    if len(v) >= 16 and re.fullmatch(r"[A-Za-z0-9]+", v):
        return v
    vl = v.lower()
    if vl in EL_PRESET_VOICES:
        return EL_PRESET_VOICES[vl]

    req = urllib.request.Request(f"{EL_BASE}/voices", headers={"xi-api-key": api_key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            voices = json.loads(resp.read().decode("utf-8")).get("voices") or []
    except Exception as exc:
        print(f"Peringatan: gagal ambil daftar suara ElevenLabs ({exc}), pakai Voice ID default George.", flush=True)
        return EL_PRESET_VOICES["george"]

    if not voices:
        return EL_PRESET_VOICES["george"]
    if v and vl != "otomatis":
        for item in voices:
            if (item.get("voice_id") or "").lower() == vl or (item.get("name") or "").lower() == vl:
                return item["voice_id"]
        for item in voices:
            if vl in (item.get("name") or "").lower():
                return item["voice_id"]
    return voices[0]["voice_id"]


def generate_tts_elevenlabs(
    api_key: str, voice_input: str, model_id: str, naskah_tts: str, naskah_bersih: str, out_wav: Path
) -> dict | None:
    voice_id = resolve_elevenlabs_voice_id(api_key, voice_input)
    payload = json.dumps({
        "text": prep_text_for_elevenlabs(naskah_tts, model_id),
        "model_id": model_id,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.15, "use_speaker_boost": True},
    }).encode("utf-8")

    url_ts = f"{EL_BASE}/text-to-speech/{urllib.parse.quote(voice_id)}/with-timestamps?output_format=mp3_44100_128"
    print(f"Memanggil ElevenLabs API (model={model_id}, voice_id={voice_id})...", flush=True)
    req = urllib.request.Request(
        url_ts, data=payload, method="POST",
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
    )
    alignment, raw_mp3 = None, out_wav.parent / "_el_raw.mp3"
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
            url_std = f"{EL_BASE}/text-to-speech/{urllib.parse.quote(voice_id)}?output_format=mp3_44100_128"
            req2 = urllib.request.Request(
                url_std, data=payload, method="POST",
                headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
            )
            with urllib.request.urlopen(req2, timeout=120) as resp2:
                raw_mp3.write_bytes(resp2.read())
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


def generate_tts_gemini(
    api_key: str, genai, types, tts_model: str, naskah_tts: str, voice_name: str, style_hint: str, out_wav: Path
) -> None:
    tts_prompt = f"TTS the following Indonesian transcript verbatim as audio only ({style_hint}):\n\n{sanitize_script_input(naskah_tts)}"
    resp, last_err = None, None
    for api_ver, use_cfg in (("v1beta", True), ("v1alpha", True), ("v1beta", False)):
        try:
            print(f"Memanggil Gemini TTS API ({tts_model}, endpoint={api_ver}, speech_config={use_cfg}, suara={voice_name})...", flush=True)
            tts_client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
            cfg = (
                types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name))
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
                audio_bytes, mime_type = part.inline_data.data, part.inline_data.mime_type or ""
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
        with wave.open(str(raw_tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(rate_m.group(1)) if rate_m else 24000)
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

        print("Menyalin & menyelaraskan timestamp per kata dari audio dengan faster-whisper...", flush=True)
        model = WhisperModel("small", device="cpu", compute_type="int8")
        asr_words: list[dict] = []
        for use_vad in (True, False):
            segs, _ = model.transcribe(str(wav_path), language="id", word_timestamps=True, vad_filter=use_vad)
            asr_words = [
                {"w": w.word.strip(), "s": float(w.start), "e": float(w.end)}
                for seg in segs for w in (seg.words or []) if w.word.strip()
            ]
            if asr_words:
                break
        if not asr_words:
            raise RuntimeError("Whisper tidak mendeteksi ucapan kata di file audio.")
        if clean_script.strip():
            return map_tokens_to_script(asr_words, clean_script.strip(), dur, source_tag="whisper-align")
        return {
            "script": " ".join(x["w"] for x in asr_words),
            "words": [
                {"w": x["w"], "s": round(max(0.0, x["s"]), 3), "e": round(min(dur, max(x["e"], x["s"] + 0.05)), 3)}
                for x in asr_words
            ],
            "end": round(max(dur, asr_words[-1]["e"]), 3),
            "dari": "whisper-audio-sendiri",
        }
    except Exception as exc:
        print(f"Peringatan Whisper gagal ({exc}), pakai estimasi proporsional otomatis.", flush=True)
        if not clean_script.strip():
            raise RuntimeError("Gagal menyalin teks dari file audio (pastikan audio berisi suara jelas atau isi kolom naskah opsional).") from exc
        return estimate_words_json(clean_script.strip(), total_dur=dur)


def extract_engine_exports() -> str:
    """Membaca daftar export asli dari engine/*.ts dan src/*.ts agar AI tidak menebak nama import."""
    lines: list[str] = []
    rain_files: list[str] = []
    for folder, alias in (("engine", "@engine"), ("src", "src")):
        d = ROOT / folder
        if not d.exists() or not d.is_dir():
            continue
        for p in sorted(d.rglob("*.ts")) + sorted(d.rglob("*.tsx")):
            rel_no_ext = p.relative_to(d).with_suffix("").as_posix()
            mod_name = f"{alias}/{rel_no_ext}"
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if folder == "engine" and re.search(r"\b(hujan|rain|cuaca|weather)\b", txt, re.I):
                rain_files.append(p.relative_to(ROOT).as_posix())
            sigs = [
                ln.strip()[:150]
                for ln in txt.splitlines()
                if ln.strip().startswith("export ")
            ]
            if sigs:
                lines.append(f"[{mod_name}]\n  " + "\n  ".join(sigs[:25]))
    if rain_files:
        print(f"Info: Kode hujan/cuaca bawaan terdeteksi di engine: {', '.join(rain_files)}", flush=True)
    return "\n".join(lines)[:20000]


def build_skill_context(adapter: dict, current_story_dir: Path | None = None) -> tuple[str, str]:
    chunks: list[str] = []
    budget = 140000

    def add_chunk(title: str, content: str, cap: int = 24000) -> None:
        nonlocal budget
        if not content.strip() or budget <= 0:
            return
        piece = content[: min(cap, budget)]
        chunks.append(f"=== {title} ===\n{piece}")
        budget -= len(piece)

    if (ROOT / "SKILL.md").exists():
        add_chunk("SKILL.md", (ROOT / "SKILL.md").read_text(encoding="utf-8", errors="ignore"), 25000)

    sample_files: list[Path] = []
    cur_res = current_story_dir.resolve() if current_story_dir else None
    code_exts = ("*.ts", "*.tsx", "*.js", "*.html", "*.py")
    for base_name in (adapter.get("projects_dir", "stories"), "stories", "proyek"):
        base_p = ROOT / base_name
        if not base_p.exists():
            continue
        subs = [
            d for d in sorted(base_p.iterdir())
            if d.is_dir() and not d.name.startswith(".") and (cur_res is None or d.resolve() != cur_res)
        ]
        subs.sort(key=lambda d: (0 if d.name == "mulai-dunia" else 1, d.name))
        for cand_dir in subs:
            found = [f for ext in code_exts for f in sorted(cand_dir.glob(ext))]
            if found:
                sample_files = found
                print(f"Memuat contoh referensi dari: {cand_dir.relative_to(ROOT).as_posix()} ({len(found)} file)", flush=True)
                break
        if sample_files:
            break
    if not sample_files and (ROOT / "src").exists():
        sample_files = [f for ext in ("*.tsx", "*.ts", "*.js") for f in sorted((ROOT / "src").glob(ext))[:4]]
    if not sample_files and (ROOT / "index.html").exists():
        sample_files.append(ROOT / "index.html")
    for sp in sample_files[:6]:
        if sp.name != "auto_studio.py":
            add_chunk(f"CONTOH KERJA ASLI {sp.relative_to(ROOT).as_posix()}", sp.read_text(encoding="utf-8", errors="ignore"), 12000)

    exports_summary = extract_engine_exports()
    if exports_summary:
        add_chunk("EXPORT ASLI MODUL ENGINE (WAJIB IKUTI PERSIS, DILARANG MENEBAK)", exports_summary, 20000)

    ref_dir = ROOT / "references"
    if ref_dir.exists():
        for md in sorted(ref_dir.rglob("*.md")):
            add_chunk(md.relative_to(ROOT).as_posix(), md.read_text(encoding="utf-8", errors="ignore"), 12000)

    for meta in ("package.json", "requirements.txt"):
        if (ROOT / meta).exists():
            add_chunk(meta, (ROOT / meta).read_text(encoding="utf-8", errors="ignore"), 2500)

    asset_lines = []
    for dname in ("tekstur", "textures", "bunyi", "sfx", "music", "audio", "assets", "public", "scripts"):
        dp = ROOT / dname
        if dp.exists() and dp.is_dir():
            files = sorted(p.name for p in dp.iterdir() if p.is_file() and not p.name.startswith("."))[:60]
            if files:
                asset_lines.append(f"- {dname}/: {', '.join(files)}")
    if asset_lines:
        add_chunk("ASET & SKRIP TERSEDIA DI REPO", "\n".join(asset_lines), 4000)

    return "\n\n".join(chunks), exports_summary


def generate_script_and_timestamp(
    client, types, text_model: str, idea: str, visual_note: str, target_dur: int, orientasi: str, gaya_visual: str
) -> dict:
    ref_txt = ""
    for cand in (ROOT / "references" / "script.md", ROOT / "references" / "naskah.md", ROOT / "SKILL.md"):
        if cand.exists():
            ref_txt = cand.read_text(encoding="utf-8", errors="ignore")[:5000]
            break
    min_w = max(18, int(round(target_dur * 2.1)))
    max_w = max(min_w + 8, int(round(target_dur * 2.6)))
    prompt = f"""Kamu adalah penulis naskah video animasi Bahasa Indonesia yang mengikuti panduan skill di repo ini.

PANDUAN SKILL:
{ref_txt}

TUGAS:
1. `slug_cerita`: Nama folder singkat 2-4 kata huruf kecil tanpa spasi pakai tanda hubung.
2. `naskah_tts`: Naskah lengkap Bahasa Indonesia natural (target WAJIB sekitar {target_dur} detik, sekitar {min_w}-{max_w} kata termasuk jeda) dilengkapi tag ekspresi/jeda dalam kurung siku bahasa Inggris, misal: [warmly], [softly], [curious], [nervous], [excited], [sigh], [chuckle], [short pause], [pause], [whispering]. Jangan taruh angka timestamp di dalam naskah_tts.
3. `naskah_bersih`: Teks SAMA PERSIS kata per kata dengan `naskah_tts`, semua tag [...] dihapus.
4. `timestamp_srt`: Timestamp SRT standar untuk seluruh kalimat `naskah_bersih` dengan total durasi mendekati {target_dur} detik.
5. `arahan_gaya_tts`: Instruksi singkat 1 kalimat bahasa Inggris untuk gaya baca TTS.

IDE CERITA: {idea}
ORIENTASI: {orientasi}
GAYA VISUAL: {gaya_visual or "(ikuti panduan skill)"}
CATATAN VISUAL: {visual_note or "(tidak ada)"}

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
    data["naskah_tts"] = sanitize_script_input(data["naskah_tts"])
    data["naskah_bersih"] = strip_tts_tags(data.get("naskah_bersih") or data["naskah_tts"])
    if not data.get("timestamp_srt"):
        data["timestamp_srt"] = words_json_to_srt(estimate_words_json(data["naskah_bersih"], total_dur=target_dur))
    return data


def generate_auto_timestamp_for_script(client, types, text_model: str, naskah_bersih: str) -> dict:
    prompt = f"""Buat nama folder singkat dan timestamp SRT otomatis mengikuti panjang alami naskah Bahasa Indonesia berikut. Jangan mengubah kata-kata naskah.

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
    return {"slug_cerita": "", "timestamp_srt": words_json_to_srt(estimate_words_json(naskah_bersih))}


def build_anti_bug_visual_rules(voice_end: float) -> str:
    return (
        "ATURAN WAJIB KUALITAS VISUAL & KONSTRUKSI 3D (PATUHI 100% — AKAN DIAUDIT OTOMATIS):\n"
        f"1. CAKUPAN DURASI PENUH: Adegan/shot WAJIB terisi terus-menerus dari detik 0 sampai t={voice_end:.2f} detik (awal, tengah, hingga penutup). DILARANG berhenti sebelum audio selesai.\n"
        "2. ANTI KEDIPAN / LAYAR PUTIH & OVEREXPOSED:\n"
        "   - DILARANG membuat efek transisi kilat putih (white flash), fade-to-white, bloom/emissive memenuhi layar, atau menaruh mesh awan/kabut putih melintas dekat lensa kamera saat perpindahan dunia/shot. Gunakan hard cut bersih atau gerakan kamera mulus.\n"
        "   - JANGAN menumpuk lampu terang berlebih. Jauhkan setiap PointLight minimal 0.8 unit dari permukaan dinding agar tidak memunculkan bulatan silau tajam di tembok. Dilarang memakai fog putih rapat (near >= 18, far >= 60).\n"
        "   - PASTIKAN koordinat kamera & target lookAt berada DI DALAM area dunia yang dibangun dengan jarak aman dari dinding/langit-langit.\n"
        "3. ANTI ATAP HILANG & ANTI VOID BAWAH LANTAI (WAJIB UNTUK SEMUA RUMAH/RUANGAN):\n"
        "   - SEMUA bangunan & ruangan interior (kamar, rumah, warung, kantor, ruang rapat) WAJIB memiliki plafon/atap tertutup rapat memakai `BoxGeometry` tebal (atau `PlaneGeometry` dengan `side: THREE.DoubleSide`) yang menjorok melewati dinding sehingga langit TIDAK PERNAH bocor terlihat di atas tembok pada rasio potret 9:16.\n"
        "   - Lantai/tanah WAJIB sangat lebar (minimal 24x24 unit atau dilengkapi pondasi/dinding pembatas di sekelilingnya) dan kamera DILARANG mundur melewati tepi lantai. Ruang kosong/void biru di bawah ujung lantai TIDAK BOLEH PERNAH terlihat di frame mana pun!\n"
        "4. ANTI TEKSTUR BERGARIS / BARCODE (UV WRAPPING WAJIB):\n"
        "   - Setiap tekstur pada tanah, jalan, lantai kayu, tembok, atau atap yang memakai `.repeat.set(...)` WAJIB menyetel `tex.wrapS = THREE.RepeatWrapping` dan `tex.wrapT = THREE.RepeatWrapping`!\n"
        "   - Atur angka `repeat.set(lebar / 2, panjang / 2)` secara proporsional terhadap dimensi mesh agar tekstur tidak tertarik memanjang menjadi garis-garis barcode.\n"
        "5. HUJAN WAJIB MENYENTUH TANAH (`y = 0.0`) + WAJIB ADA PERCIKAN AIR:\n"
        "   - Jika adegan hujan, seluruh tetes/garis hujan WAJIB jatuh penuh dari `y = 10` sampai `y = 0.0` (menyentuh tanah/jalanan dan atap bangunan) sebelum di-reset ke atas — DILARANG keras mereset/menghilangkan tetes hujan di tengah udara (`y > 0.5`).\n"
        "   - WAJIB tambahkan efek percikan hujan (splash): cincin riak membesar-memudar (`RingGeometry`) dan/atau partikel percik putih kecil yang muncul berkala tepat di permukaan tanah (`y = 0.03`) dan di atas atap. Jika efek hujan bawaan engine berhenti di tengah udara atau tanpa percikan, buat sistem hujan penuh + percikan langsung di `dunia.ts`.\n"
        "6. ANTI Z-FIGHTING (AIR PANTAI / LANTAI / GENANGAN TIDAK BOLEH BERKEDIP):\n"
        "   - Bidang datar bertumpuk (pasir vs laut, lantai vs genangan/karpet) WAJIB berselisih tinggi `y` minimal 0.12–0.20 unit atau terpisah pada sumbu Z/X. Di pantai, karakter wajib berdiri di daratan pasir (`y = 0.0`) dengan air laut terpisah (`y = -0.22`, amplitudo ombak max ±0.04). Kurangi pantulan lantai (`roughness >= 0.45`) agar tidak menabrak subtitle.\n"
        "7. KONSISTENSI KARAKTER, ANTI CLIPPING & PROPS RAPI:\n"
        "   - Jika naskah/audio menyebut karakter sedang tidur/terbaring (misal 'ibu tertidur'), karakter tersebut WAJIB benar-benar dimunculkan di adegan itu, terbaring jelas di ATAS permukaan kasur (kepala di atas bantal terlihat jelas, selimut hanya menutup tubuh bagian bawah — DILARANG menampilkan kasur kosong atau tubuh tenggelam di dalam balok kasur).\n"
        "   - DILARANG karakter menembus (clipping) meja warung, bangku, atau dinding: karakter di balik meja harus berdiri di belakang meja (bukan menembus papan meja) dan karakter duduk harus pas di atas bangku.\n"
        "   - DILARANG menaruh bata/papan/properti melayang miring secara acak; semua properti harus menapak wajar di tanah/meja.\n"
        "8. ANTI HALANG TEKS, ANTI PAPAN TERPOTONG & ANTI TEKS TERBALIK:\n"
        "   - Papan nama/harga/monitor penting WAJIB diposisikan LEBIH TINGGI dari kepala karakter (+0.4 unit di atas kepala) atau terpisah ke samping tanpa lampu/properti di depannya, dan WAJIB muat UTUH di dalam frame 9:16 (tidak terpotong tepi kiri/kanan seperti 'WARU').\n"
        "   - Karakter utama tetap UTUH di dalam frame (tidak terpotong separuh badan).\n"
        "   - Semua mesh teks (`CanvasTexture`) WAJIB pakai `side: THREE.FrontSide` + panel belakang padat, menghadap `+Z` ke kamera; DILARANG `.flipY = false`, skala negatif, atau `ctx.scale(-1, 1)`."
    )


def generate_story_code(
    client, types, text_model: str, adapter: dict, story_dir: Path,
    words_data: dict, visual_note: str, orientasi: str, gaya_visual: str,
    fps: int, width: int, height: int, total_frames: int, skill_context: str
) -> dict[str, str]:
    engine = adapter["engine"]
    rel_dir = story_dir.relative_to(ROOT).as_posix()
    voice_end = float(words_data.get("end") or 30.0)
    anti_bug_rules = build_anti_bug_visual_rules(voice_end)

    if engine == "stickman3d":
        engine_rules = (
            "- Wajib menghasilkan minimal `story.ts` (boleh tambah `dunia.ts` dan `suara.py`) di dalam folder proyek.\n"
            "- HANYA import nama yang benar-benar ada di bagian EXPORT ASLI MODUL ENGINE dan CONTOH KERJA ASLI.\n"
            "- JANGAN pernah mengisi `map`/`normalMap`/`roughnessMap`/`bumpMap`/`aoMap` Three.js dengan Material, string, atau undefined.\n"
            "- Jika memakai `effects` pada shot, pastikan memakai nama valid (`boom`, `smoke`, `fire`, `splash`, `debris`, `impact`, `dust`, `lines`).\n"
            "- Jaga agar `dunia.ts` tetap rapi & ringkas memakai helper berulang sehingga `story.ts` punya cukup ruang untuk menuliskan SEMUA shot dari awal hingga akhir cerita tanpa terpotong.\n"
            "- Patuhi Quality Gate di `SKILL.md` (wide shot <= 15%, close/medium/insert >= 65%, objek kunci `thing`, nama `sfx` valid)."
        )
    elif engine == "remotion":
        entry, comp = detect_remotion_meta(adapter)
        engine_rules = (
            f"- Proyek memakai Remotion / Three.js+Remotion (entry: `{entry}`, composition target: `{comp}`, "
            f"resolusi: {width}x{height}, FPS: {fps}, total_frames: {total_frames}).\n"
            f"- Tulis file animasi sesuai struktur `SKILL.md` / contoh repo.\n"
            f"- Pastikan komposisi `{comp}` memiliki `durationInFrames={total_frames}`, `fps={fps}`, `width={width}`, `height={height}`.\n"
            "- Pastikan tidak ada error TypeScript, semua tekstur/material Three.js valid, dan adegan/subtitle selaras dengan `words.json`."
        )
    elif engine == "threejs":
        engine_rules = (
            f"- Wajib menghasilkan `index.html` (boleh pisah `style.css` dan `app.js`) di dalam `{rel_dir}` untuk viewport {width}x{height}.\n"
            "- Sediakan fungsi deterministik global: `window.__STUDIO_RENDER = async (frame, fps, totalFrames) => { ... };` dan opsional `window.__STUDIO_READY`.\n"
            "- Perbarui seluruh objek, kamera, dan subtitle berdasarkan `const t = frame / fps` secara penuh sampai akhir audio."
        )
    elif engine == "blender":
        engine_rules = (
            f"- Wajib menghasilkan `scene.py` (`bpy`) di dalam `{rel_dir}`.\n"
            "- Baca argumen CLI setelah `--`: `--start`, `--end`, `--fps`, `--width`, `--height`, `--total-frames`, `--words`, `--out-dir`.\n"
            "- Pakai `CYCLES` CPU (`samples = 16`, `use_denoising = True`), simpan PNG ke `os.path.join(args.out_dir, 'frame_####.png')`, lalu `bpy.ops.render.render(animation=True)`.\n"
            "- Untuk objek teks 3D (`FONT` curve), pastikan menghadap kamera di sisi depan (+Z/rotasi benar) agar tidak terbaca cermin."
        )
    elif engine == "python":
        engine_rules = (
            f"- Wajib menghasilkan `animate.py` di dalam `{rel_dir}`.\n"
            "- Terima argumen CLI: `--start`, `--end`, `--fps`, `--width`, `--height`, `--total-frames`, `--words`, `--out`.\n"
            "- Tulis MP4 H.264 (`yuv420p`) tanpa audio ke `--out`; pakai font Ubuntu (DejaVuSans) atau fallback `ImageFont.load_default()`."
        )
    else:
        engine_rules = f"- Ikuti persis struktur file dan konvensi pada `SKILL.md` (folder proyek aktif: `{rel_dir}`)."

    prompt = f"""Kamu adalah sutradara dan developer ahli yang mematuhi 100% panduan `SKILL.md`, `CONTOH KERJA ASLI`, dan `EXPORT ASLI MODUL ENGINE` milik skill ini.

{skill_context}

=== PROYEK BARU: {rel_dir} (Adapter: {engine}) ===
SPESIFIKASI RENDER:
- Resolusi: {width}x{height} | FPS: {fps} | Total Frame: {total_frames} | Durasi Audio: {voice_end:.2f} detik
- Orientasi: {orientasi}
- Gaya Visual: {gaya_visual or "(ikuti panduan SKILL.md)"}
- Catatan Visual: {visual_note or "(bebas, buat sinematik, padat detail, dan sesuai cerita)"}

WORDS.JSON FINAL (sinkron dengan audio dubbing):
{json.dumps(words_data, ensure_ascii=False, indent=1)}

{anti_bug_rules}

ATURAN ADAPTER ({engine}):
{engine_rules}

Kembalikan HANYA JSON valid berisi peta nama file -> kode lengkap:
{{
  "files": {{
    "nama_file_utama": "...kode lengkap..."
  }}
}}
"""
    print(f"Membuat kode animasi [{engine}] dengan {ACTIVE_MODELS.get('text') or text_model}...", flush=True)
    resp = generate_with_fallback(
        client, text_model, prompt,
        types.GenerateContentConfig(response_mime_type="application/json", temperature=0.35),
        kind="text",
    )
    parsed = extract_json(resp.text)
    files = parsed.get("files") if isinstance(parsed.get("files"), dict) else parsed
    if not isinstance(files, dict) or not files:
        raise RuntimeError("Respons Gemini tidak menyertakan file kode animasi.")
    return files


def write_generated_files(files: dict[str, str], story_dir: Path, adapter: dict) -> list[str]:
    sync_rel_paths: list[str] = []
    engine = adapter["engine"]
    blocked = (".git/", ".github/", "scripts/auto_studio.py")

    for raw_name, content in files.items():
        if not isinstance(content, str):
            continue
        clean_name = raw_name.strip().lstrip("/").replace("\\", "/")
        if ".." in Path(clean_name).parts or any(clean_name.startswith(b) for b in blocked):
            continue
        if engine == "stickman3d":
            (story_dir / Path(clean_name).name).write_text(content, encoding="utf-8")
        elif engine == "remotion" and "/" in clean_name and clean_name.split("/")[0] in ("src", "public", "proyek", "stories"):
            dest = (ROOT / clean_name).resolve()
            if ROOT not in dest.parents:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
            rel = dest.relative_to(ROOT).as_posix()
            if not rel.startswith(story_dir.relative_to(ROOT).as_posix() + "/"):
                sync_rel_paths.append(rel)
        else:
            dest = story_dir / Path(clean_name).name if "/" not in clean_name else story_dir / clean_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
    return sorted(set(sync_rel_paths))


def snapshot_sync_files(story_dir: Path, sync_rel_paths: list[str]) -> None:
    if not sync_rel_paths:
        return
    sync_root = story_dir / "_sync_files"
    for rel in sync_rel_paths:
        src = ROOT / rel
        if src.exists():
            dst = sync_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def restore_sync_files(story_dir: Path, sync_rel_paths: list[str]) -> None:
    sync_root = story_dir / "_sync_files"
    for rel in sync_rel_paths:
        src = sync_root / rel
        if src.exists():
            dst = ROOT / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def fix_story_code(
    client, types, text_model: str, story_dir: Path, sync_paths: list[str],
    error_log: str, words_data: dict, exports_summary: str = ""
) -> dict[str, str]:
    current_files: dict[str, str] = {}
    for ext in ("*.ts", "*.tsx", "*.js", "*.html", "*.css", "*.py"):
        for p in sorted(story_dir.glob(ext)):
            current_files[p.name] = p.read_text(encoding="utf-8", errors="ignore")
    for rel in sync_paths:
        p = ROOT / rel
        if p.exists():
            current_files[rel] = p.read_text(encoding="utf-8", errors="ignore")

    prompt = f"""Kode animasi di bawah gagal saat validasi/build atau terdeteksi MASALAH VISUAL / KONSTRUKSI 3D.
Perbaiki SEMUA error dan masalah berikut secara tuntas:
- Jika ada error import/properti: ikuti persis EXPORT ASLI MODUL ENGINE.
- Jika terdeteksi KEDIPAN/LAYAR PUTIH pada detik/frame tertentu: hapus segala efek flash putih, fade-to-white, kabut putih rapat, atau awan putih yang menghalangi kamera; pastikan koordinat kamera dan `lookAt` berada DI DALAM panggung serta intensitas lampu wajar.
- Jika terdeteksi `.repeat.set(...)` tanpa `THREE.RepeatWrapping`: WAJIB tambahkan `tex.wrapS = tex.wrapT = THREE.RepeatWrapping` pada semua tekstur yang diulang agar tanah/lantai tidak bergaris-garis seperti barcode.
- Jika durasi adegan lebih pendek dari `words.json` (`end={words_data.get('end')}s`): lengkapi shot sampai menutup seluruh durasi audio.
- Sekaligus pastikan: semua ruangan interior punya plafon/atap tertutup rapat (langit tidak bocor), lantai luas tanpa void biru di bawahnya, hujan jatuh sampai tanah `y = 0.0` + percikan air di `y = 0.03`, karakter tidur terlihat jelas di atas kasur, tidak ada clipping meja/kursi, papan teks utuh di dalam frame & di atas kepala karakter, serta tidak ada `.flipY = false` atau `ctx.scale(-1, ...)` pada teks.

EXPORT ASLI MODUL ENGINE:
{exports_summary[:18000]}

ERROR / LAPORAN INSPEKSI VISUAL:
{error_log[-8000:]}

WORDS.JSON:
{json.dumps(words_data, ensure_ascii=False)}

FILE SAAT INI:
{json.dumps(current_files, ensure_ascii=False)}

Kembalikan HANYA JSON valid berisi seluruh file lengkap yang diperbaiki:
{{
  "files": {{
    "nama_file": "...kode lengkap..."
  }}
}}
"""
    print(f"Mengirim laporan error/inspeksi ke {ACTIVE_MODELS.get('text') or text_model} untuk perbaikan otomatis...", flush=True)
    resp = generate_with_fallback(
        client, text_model, prompt,
        types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
        kind="text",
    )
    parsed = extract_json(resp.text)
    return parsed.get("files") if isinstance(parsed.get("files"), dict) else parsed


# --- Detektor Anti-Kedipan-Putih, Anti-Barcode-UV & Anti-Teks-Terbalik (FFmpeg + NumPy) ---

def _eval_rgb_frame_blank(raw_bytes: bytes, w: int, h: int, tag: str = "") -> tuple[bool, str]:
    import numpy as np

    arr = np.frombuffer(raw_bytes, dtype=np.uint8).reshape((h, w, 3)).astype(np.float32)
    y0, y1 = int(h * 0.10), int(h * 0.62)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    crop = arr[y0:y1, x0:x1, :]
    white_ratio = float(np.mean((crop[:, :, 0] > 228) & (crop[:, :, 1] > 228) & (crop[:, :, 2] > 228)))
    black_ratio = float(np.mean((crop[:, :, 0] < 12) & (crop[:, :, 1] < 12) & (crop[:, :, 2] < 12)))
    std_val = float(np.std(crop))
    mr, mg, mb = float(crop[:, :, 0].mean()), float(crop[:, :, 1].mean()), float(crop[:, :, 2].mean())
    pfx = f"{tag}, " if tag else ""

    if white_ratio >= 0.72 or (white_ratio >= 0.58 and std_val < 16.0):
        return True, f"KEDIPAN/LAYAR PUTIH ({pfx}putih={white_ratio * 100:.1f}%, std={std_val:.1f}, RGB={mr:.0f},{mg:.0f},{mb:.0f})"
    if black_ratio >= 0.95 and std_val < 4.0:
        return True, f"LAYAR HITAM POLOS ({pfx}hitam={black_ratio * 100:.1f}%, std={std_val:.1f})"
    if std_val < 4.5:
        return True, f"LAYAR DATAR SATU WARNA / MENTOK DINDING ({pfx}std={std_val:.1f}, RGB={mr:.0f},{mg:.0f},{mb:.0f})"
    return False, f"OK (putih={white_ratio * 100:.1f}%, std={std_val:.1f})"


def inspect_media_frames_blank(media_path: Path, max_frames: int = 4) -> tuple[bool, str]:
    w, h = 160, 160
    r = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(media_path),
            "-vframes", str(max_frames), "-vf", f"scale={w}:{h}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        capture_output=True, check=False,
    )
    frame_bytes = w * h * 3
    if r.returncode != 0 or len(r.stdout) < frame_bytes:
        return True, "Gagal membaca frame pemeriksaan dari hasil render"

    n_frames = min(max_frames, len(r.stdout) // frame_bytes)
    last_ok = "OK"
    for idx in range(n_frames):
        buf = r.stdout[idx * frame_bytes : (idx + 1) * frame_bytes]
        is_bad, detail = _eval_rgb_frame_blank(buf, w, h, tag=f"f+{idx}")
        if is_bad:
            return True, detail
        last_ok = detail
    return False, f"{last_ok} [{n_frames}f]"


def inspect_image_bytes_blank(img_bytes: bytes) -> tuple[bool, str]:
    w, h = 160, 160
    r = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-f", "image2pipe", "-i", "-",
            "-vframes", "1", "-vf", f"scale={w}:{h}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        input=img_bytes, capture_output=True, check=False,
    )
    frame_bytes = w * h * 3
    if r.returncode != 0 or len(r.stdout) < frame_bytes:
        return True, "Gagal memproses screenshot pemeriksaan"
    return _eval_rgb_frame_blank(r.stdout[:frame_bytes], w, h)


def check_visual_code_lint(story_dir: Path, sync_paths: list[str]) -> list[str]:
    issues: list[str] = []
    targets = [p for ext in ("*.ts", "*.tsx", "*.js") for p in sorted(story_dir.glob(ext))]
    targets += [ROOT / rel for rel in sync_paths if (ROOT / rel).exists() and rel.endswith((".ts", ".tsx", ".js"))]
    for p in targets:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if "CanvasTexture" in txt or "fillText" in txt:
            if re.search(r"\.flipY\s*=\s*false", txt):
                issues.append(f"{p.name}: ditemukan `.flipY = false` bersama CanvasTexture/fillText (membuat teks terbalik vertikal).")
            if re.search(r"\.scale\(\s*-\s*1\s*,", txt):
                issues.append(f"{p.name}: ditemukan `ctx.scale(-1, ...)` bersama teks canvas (membuat teks terbalik cermin).")
        if re.search(r"\.repeat\.(?:set|x|y)\b", txt) and "RepeatWrapping" not in txt:
            issues.append(
                f"{p.name}: ditemukan `.repeat.set(...)` / `.repeat.x|y` TANPA `THREE.RepeatWrapping` "
                "(menyebabkan tekstur tanah/lantai bergaris-garis seperti barcode). Wajib set `wrapS = wrapT = THREE.RepeatWrapping`!"
            )
        if re.search(r"new\s+THREE\.FogExp2\s*\(\s*(?:0xffffff|['\"]#fff(?:fff)?['\"])\s*,\s*0?\.[1-9]", txt, re.I):
            issues.append(f"{p.name}: ditemukan `FogExp2` putih pekat yang menyebabkan layar berkedip/tertutup putih.")
        m_fog = re.search(r"new\s+THREE\.Fog\s*\(\s*(?:0xffffff|['\"]#fff(?:fff)?['\"])\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*\)", txt, re.I)
        if m_fog and float(m_fog.group(2)) < 25.0:
            issues.append(f"{p.name}: ditemukan `THREE.Fog` putih terlalu dekat (far={m_fog.group(2)}), rawan layar putih.")
    return issues


def collect_stickman_sample_frames(info: dict, tf: int, r_fps: float) -> list[tuple[int, str]]:
    points: list[tuple[int, str]] = []
    seen_buckets: set[int] = set()

    def add_pt(f_idx: int, label: str) -> None:
        clamped = max(0, min(max(0, tf - 3), f_idx))
        bucket = clamped // max(1, int(r_fps * 1.5))
        if bucket not in seen_buckets:
            seen_buckets.add(bucket)
            points.append((clamped, label))

    shots = info.get("shots") if isinstance(info, dict) else None
    if isinstance(shots, list) and len(shots) > 1:
        acc_t = 0.0
        cut_times: list[float] = []
        for idx, sh in enumerate(shots):
            if not isinstance(sh, dict):
                continue
            if any(k in sh for k in ("start", "at", "from", "t")):
                t_val = float(sh.get("start") or sh.get("at") or sh.get("from") or sh.get("t") or 0.0)
                if idx > 0 and t_val > 0:
                    cut_times.append(t_val)
            elif any(k in sh for k in ("dur", "duration")):
                acc_t += float(sh.get("dur") or sh.get("duration") or 0.0)
                if idx < len(shots) - 1:
                    cut_times.append(acc_t)
        if cut_times:
            step = max(1, len(cut_times) // 5)
            for ct in cut_times[::step][:5]:
                add_pt(int(ct * r_fps), f"transisi {ct:.1f}s")

    for pct in (0.02, 0.10, 0.18, 0.27, 0.36, 0.45, 0.52, 0.61, 0.70, 0.79, 0.88, 0.96):
        add_pt(int(tf * pct), f"titik {int(pct * 100)}%")

    points.sort(key=lambda x: x[0])
    return points[:16]


def scan_generated_stills(outdir: Path) -> list[str]:
    issues: list[str] = []
    candidates: list[Path] = []
    for sub in (outdir, outdir / "stills"):
        if not sub.exists():
            continue
        for ext in ("*.png", "*.jpg", "*.jpeg"):
            for p in sorted(sub.glob(ext)):
                low = p.name.lower()
                if "sheet" in low or low.startswith("_chk_") or low.startswith("_val_"):
                    continue
                candidates.append(p)
    for p in candidates[:40]:
        is_bad, detail = inspect_media_frames_blank(p, max_frames=1)
        if is_bad:
            print(f"  Still bermasalah ({p.name}): {detail}", flush=True)
            issues.append(f"Still {p.name}: {detail}")
    if candidates and not issues:
        print(f"  Semua {len(candidates[:40])} file still pratinjau lolos cek anti-putih.", flush=True)
    return issues


def probe_stickman_info(story_dir: Path, words_data: dict, scale: float) -> dict:
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "hp"))
    import hp
    import render
    from playwright.sync_api import sync_playwright

    outdir = story_dir / "out"
    outdir.mkdir(parents=True, exist_ok=True)
    w, h = int(round(1080 * scale / 2)) * 2, int(round(1920 * scale / 2)) * 2
    html = render.bundle(story_dir, outdir)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(render._Quiet, directory=str(html.parent)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    flags = ["--ignore-gpu-blocklist", "--enable-gpu-rasterization", "--disable-gpu-vsync"] + hp.opsi_chrome()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=flags, executable_path=os.environ.get("CHROME") or hp.chrome())
            try:
                page = browser.new_page(viewport={"width": 400, "height": 700})
                page.goto(f"{LOCAL_HOST}:{srv.server_address[1]}/{html.name}")
                opts = {"width": w, "height": h, "ringan": hp.LINUX, "words": words_data["words"], "voiceEnd": words_data["end"]}
                return page.evaluate("async o => { await C.ready; return C.init(o); }", opts)
            finally:
                browser.close()
    finally:
        srv.shutdown()


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def validate_threejs_samples(
    story_dir: Path, fps: float, total_frames: int, width: int, height: int
) -> tuple[int, str]:
    from playwright.sync_api import sync_playwright

    html_file = story_dir / "index.html"
    if not html_file.exists():
        return 1, f"index.html tidak ditemukan di {story_dir}"

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_QuietHandler, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rel_url = html_file.relative_to(ROOT).as_posix()
    page_errors: list[str] = []
    issues: list[str] = []

    flags = [
        "--ignore-gpu-blocklist", "--use-gl=angle", "--use-angle=swiftshader",
        "--enable-webgl", "--disable-gpu-vsync", "--no-sandbox",
    ]
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=flags, executable_path=os.environ.get("CHROME") or None)
            try:
                page = browser.new_page(viewport={"width": max(240, width // 2), "height": max(240, height // 2)})
                page.on("pageerror", lambda e: page_errors.append(f"PageError: {e}"))
                page.on("console", lambda m: page_errors.append(f"ConsoleError: {m.text}") if m.type == "error" else None)
                page.goto(f"{LOCAL_HOST}:{srv.server_address[1]}/{rel_url}", wait_until="networkidle", timeout=60000)
                page.wait_for_function("() => typeof window.__STUDIO_RENDER === 'function'", timeout=30000)
                page.evaluate("async () => { if (window.__STUDIO_READY) await window.__STUDIO_READY; }")

                for pct in (0.02, 0.12, 0.24, 0.36, 0.48, 0.60, 0.72, 0.84, 0.95):
                    f_idx = max(0, min(total_frames - 1, int(total_frames * pct)))
                    page.evaluate("async ([f, r, t]) => { await window.__STUDIO_RENDER(f, r, t); }", [f_idx, fps, total_frames])
                    shot = page.screenshot(type="jpeg", quality=85)
                    is_bad, detail = inspect_image_bytes_blank(shot)
                    print(f"  Cek Three.js {int(pct * 100)}% (t={f_idx / fps:.1f}s / f={f_idx}): {detail}", flush=True)
                    if is_bad:
                        issues.append(f"Titik {int(pct * 100)}% (detik ke-{f_idx / fps:.1f}s / frame {f_idx}): {detail}")
            finally:
                browser.close()
        if page_errors:
            return 1, "\n".join(page_errors[:20])
        if issues:
            return 1, "INSPEKSI VISUAL GAGAL:\n" + "\n".join(issues)
        return 0, "OK"
    except Exception as exc:
        return 1, f"{exc}\n" + "\n".join(page_errors[:10])
    finally:
        srv.shutdown()


def render_threejs_range(
    story_dir: Path, start: int, end: int, fps: float, total_frames: int, width: int, height: int, out_mp4: Path
) -> tuple[int, str]:
    from playwright.sync_api import sync_playwright

    html_file = story_dir / "index.html"
    if not html_file.exists():
        return 1, f"index.html tidak ditemukan di {story_dir}"

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_QuietHandler, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rel_url = html_file.relative_to(ROOT).as_posix()
    page_errors: list[str] = []

    flags = [
        "--ignore-gpu-blocklist", "--use-gl=angle", "--use-angle=swiftshader",
        "--enable-webgl", "--disable-gpu-vsync", "--no-sandbox",
    ]
    ff = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-vcodec", "mjpeg",
            "-framerate", str(fps), "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "fast", str(out_mp4),
        ],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=flags, executable_path=os.environ.get("CHROME") or None)
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: page_errors.append(f"PageError: {e}"))
                page.on("console", lambda m: page_errors.append(f"ConsoleError: {m.text}") if m.type == "error" else None)
                page.goto(f"{LOCAL_HOST}:{srv.server_address[1]}/{rel_url}", wait_until="networkidle", timeout=60000)
                page.wait_for_function("() => typeof window.__STUDIO_RENDER === 'function'", timeout=30000)
                page.evaluate("async () => { if (window.__STUDIO_READY) await window.__STUDIO_READY; }")

                assert ff.stdin is not None
                for frame in range(start, end + 1):
                    page.evaluate("async ([f, r, t]) => { await window.__STUDIO_RENDER(f, r, t); }", [frame, fps, total_frames])
                    ff.stdin.write(page.screenshot(type="jpeg", quality=92))
            finally:
                browser.close()
        if ff.stdin:
            ff.stdin.close()
        _, err_bytes = ff.communicate(timeout=120)
        if page_errors:
            return 1, "\n".join(page_errors[:20])
        if ff.returncode != 0:
            return ff.returncode, err_bytes.decode("utf-8", errors="ignore")
        return 0, "OK"
    except Exception as exc:
        try:
            ff.kill()
        except Exception:
            pass
        return 1, f"{exc}\n" + "\n".join(page_errors[:10])
    finally:
        srv.shutdown()


def render_blender_range(
    story_dir: Path, start: int, end: int, fps: int, total_frames: int, width: int, height: int, out_mp4: Path
) -> tuple[int, str]:
    scene_py = story_dir / "scene.py"
    if not scene_py.exists():
        cands = [p for p in sorted(story_dir.glob("*.py")) if p.name != "suara.py"]
        if not cands:
            return 1, f"scene.py tidak ditemukan di {story_dir}"
        scene_py = cands[0]

    frames_dir = story_dir / "out" / f"_bframes_{start}_{end}"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "xvfb-run", "-a", "blender", "-b", "--python-exit-code", "1", "-P", str(scene_py), "--",
        "--start", str(start), "--end", str(end), "--fps", str(fps),
        "--width", str(width), "--height", str(height), "--total-frames", str(total_frames),
        "--words", str(story_dir / "words.json"), "--out-dir", str(frames_dir),
    ]
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        return res.returncode, res.stdout or "Blender gagal."

    pngs = sorted(frames_dir.glob("*.png"))
    if not pngs:
        return 1, f"Blender selesai tapi tidak menghasilkan file PNG di {frames_dir}.\n{res.stdout}"

    ff = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-vcodec", "png",
            "-framerate", str(fps), "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "fast", str(out_mp4),
        ],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert ff.stdin is not None
    for p in pngs:
        ff.stdin.write(p.read_bytes())
    ff.stdin.close()
    _, err_bytes = ff.communicate(timeout=180)
    shutil.rmtree(frames_dir, ignore_errors=True)
    if ff.returncode != 0:
        return ff.returncode, err_bytes.decode("utf-8", errors="ignore")
    return 0, "OK"


def render_python_range(
    story_dir: Path, start: int, end: int, fps: int, total_frames: int, width: int, height: int, out_mp4: Path
) -> tuple[int, str]:
    anim_py = story_dir / "animate.py"
    if not anim_py.exists():
        cands = [p for p in sorted(story_dir.glob("*.py")) if p.name != "suara.py"]
        if not cands:
            return 1, f"animate.py tidak ditemukan di {story_dir}"
        anim_py = cands[0]

    cmd = [
        sys.executable, "-u", str(anim_py),
        "--start", str(start), "--end", str(end), "--fps", str(fps),
        "--width", str(width), "--height", str(height), "--total-frames", str(total_frames),
        "--words", str(story_dir / "words.json"), "--out", str(out_mp4),
    ]
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        return res.returncode, res.stdout or "animate.py gagal."
    if not out_mp4.exists() or out_mp4.stat().st_size == 0:
        return 1, f"animate.py tidak menghasilkan file output: {out_mp4}\n{res.stdout}"
    return 0, "OK"


def run_validation(
    adapter: dict, story_name: str, story_dir: Path, sync_paths: list[str], mode_validasi: str,
    props_path: Path | None, fps: int, width: int, height: int, total_frames: int, words_data: dict
) -> tuple[int, str]:
    engine = adapter["engine"]
    outdir = story_dir / "out"
    outdir.mkdir(parents=True, exist_ok=True)
    voice_end = float(words_data.get("end") or 10.0)

    lint_issues = check_visual_code_lint(story_dir, sync_paths)
    if lint_issues:
        return 1, "TERDETEKSI MASALAH KODE VISUAL:\n" + "\n".join(lint_issues)

    if engine == "stickman3d":
        cmd = (
            [sys.executable, "-u", "scripts/render.py", story_name, "--check"]
            if mode_validasi == "lengkap"
            else [sys.executable, "-u", "scripts/render.py", story_name, "--stills", "--quick", "--scale", "0.25"]
        )
        res = run_cmd(cmd, check=False)
        if res.returncode != 0:
            return res.returncode, res.stdout or ""

        issues: list[str] = scan_generated_stills(outdir)
        info = probe_stickman_info(story_dir, words_data, scale=0.25)
        tf, r_fps = int(info["frames"]), float(info["fps"])
        dur_scene = tf / r_fps
        if dur_scene < voice_end - 2.0:
            issues.append(f"DURASI KURANG: Adegan hanya {dur_scene:.1f}s padahal audio {voice_end:.1f}s.")

        sample_points = collect_stickman_sample_frames(info, tf, r_fps)
        print(f"Menjalankan inspeksi visual rapat anti-kedipan-putih ({len(sample_points)} titik x 3 frame)...", flush=True)
        for idx_pt, (f_idx, lbl) in enumerate(sample_points):
            f_end = min(tf - 1, f_idx + 2)
            chk_name = f"_chk_{idx_pt:02d}.mp4"
            r_chk = run_cmd([
                sys.executable, "-u", "scripts/render.py", story_name,
                "--video", chk_name, "--frames", f"{f_idx}-{f_end}",
                "--scale", "0.25", "--no-music", "--no-sfx",
            ], check=False)
            chk_path = outdir / chk_name
            if r_chk.returncode != 0 or not chk_path.exists():
                issues.append(f"Gagal render {lbl} (t={f_idx / r_fps:.1f}s): {(r_chk.stdout or '')[-400:]}")
            else:
                is_bad, detail = inspect_media_frames_blank(chk_path, max_frames=3)
                print(f"  Cek {lbl} (t={f_idx / r_fps:.1f}s / f={f_idx}-{f_end}): {detail}", flush=True)
                if is_bad:
                    issues.append(f"{lbl} (detik ke-{f_idx / r_fps:.1f}s / frame {f_idx}-{f_end}): {detail}")
            chk_path.unlink(missing_ok=True)
        if issues:
            return 1, "INSPEKSI VISUAL GAGAL:\n" + "\n".join(issues)
        return 0, res.stdout or "OK"

    if engine == "remotion":
        logs: list[str] = []
        if (ROOT / "tsconfig.json").exists():
            r_ts = run_cmd(["npx", "tsc", "--noEmit"], check=False)
            logs.append(r_ts.stdout or "")
            if r_ts.returncode != 0:
                return r_ts.returncode, "\n".join(logs)
        if (ROOT / "scripts" / "cek.py").exists():
            r_cek = run_cmd([sys.executable, "-u", "scripts/cek.py", str(story_dir)], check=False)
            logs.append(r_cek.stdout or "")
            if r_cek.returncode != 0:
                return r_cek.returncode, "\n".join(logs)
        entry, comp = detect_remotion_meta(adapter)
        issues = []
        for pct in (0.03, 0.20, 0.40, 0.60, 0.80, 0.95):
            f_idx = max(0, min(total_frames - 1, int(total_frames * pct)))
            png = outdir / f"_chk_{int(pct * 100)}.png"
            cmd = ["npx", "remotion", "still", entry, comp, str(png), f"--frame={f_idx}", "--gl=swangle"]
            if props_path and props_path.exists():
                cmd.append(f"--props={props_path}")
            r_still = run_cmd(cmd, check=False)
            logs.append(r_still.stdout or "")
            if r_still.returncode != 0 or not png.exists():
                return r_still.returncode or 1, "\n".join(logs)
            is_bad, detail = inspect_media_frames_blank(png, max_frames=1)
            print(f"  Cek {int(pct * 100)}% (frame {f_idx}): {detail}", flush=True)
            if is_bad:
                issues.append(f"Titik {int(pct * 100)}% (frame {f_idx}): {detail}")
            png.unlink(missing_ok=True)
        if issues:
            return 1, "INSPEKSI VISUAL GAGAL:\n" + "\n".join(issues)
        return 0, "\n".join(logs)

    if engine == "threejs":
        return validate_threejs_samples(story_dir, fps, total_frames, width, height)

    if engine in ("blender", "python"):
        issues = []
        for pct in (0.03, 0.28, 0.55, 0.78, 0.95):
            f_idx = max(0, min(total_frames - 1, int(total_frames * pct)))
            test_mp4 = outdir / f"_val_{int(pct * 100)}.mp4"
            if engine == "blender":
                rc, log = render_blender_range(story_dir, f_idx, f_idx, fps, total_frames, max(240, width // 2), max(240, height // 2), test_mp4)
            else:
                rc, log = render_python_range(story_dir, f_idx, f_idx, fps, total_frames, width, height, test_mp4)
            if rc != 0:
                test_mp4.unlink(missing_ok=True)
                return rc, log
            is_bad, detail = inspect_media_frames_blank(test_mp4, max_frames=1)
            print(f"  Cek {int(pct * 100)}% (frame {f_idx}): {detail}", flush=True)
            if is_bad:
                issues.append(f"Titik {int(pct * 100)}% (frame {f_idx}): {detail}")
            test_mp4.unlink(missing_ok=True)
        if issues:
            return 1, "INSPEKSI VISUAL GAGAL:\n" + "\n".join(issues)
        return 0, "OK"

    val_tpl = adapter.get("validate_cmd")
    if val_tpl:
        res = run_cmd(val_tpl.format(story=story_name, project_dir=story_dir.relative_to(ROOT).as_posix()), check=False, shell=True)
        return res.returncode, res.stdout or ""
    return 0, "OK"


def export_render_plan(
    adapter: dict, story_dir: Path, scale: float, max_servers: int, check_status: str,
    width: int, height: int, fps_input: int, total_frames_est: int, duration_est: float,
    words_data: dict, sync_paths: list[str], props_path: Path | None, audio_source_label: str = "-"
) -> dict:
    engine = adapter["engine"]
    outdir = story_dir / "out"
    outdir.mkdir(parents=True, exist_ok=True)
    has_sfx = False
    extra: dict = {}

    if engine == "stickman3d":
        width, height = int(round(1080 * scale / 2)) * 2, int(round(1920 * scale / 2)) * 2
        info = probe_stickman_info(story_dir, words_data, scale=scale)
        total_frames, fps = int(info["frames"]), float(info["fps"])
        duration = total_frames / fps
        if info.get("sounds") or (story_dir / "fx.wav").exists():
            import sfx

            sfx.build(info.get("sounds") or [], duration, outdir / "sfx.wav", story_dir / "fx.wav")
            has_sfx = (outdir / "sfx.wav").exists()
    else:
        fps, total_frames, duration = float(fps_input), total_frames_est, duration_est
        has_sfx = (outdir / "sfx.wav").exists() or (story_dir / "fx.wav").exists()
        if engine == "remotion":
            entry, comp = detect_remotion_meta(adapter)
            extra = {"entry": entry, "composition": comp, "props_file": props_path.name if props_path else ""}

    num_servers = max(1, min(max_servers, 20, total_frames))
    chunks = [
        {"id": f"{idx:02d}", "start": (idx * total_frames) // num_servers, "end": ((idx + 1) * total_frames) // num_servers - 1}
        for idx in range(num_servers)
        if (idx * total_frames) // num_servers <= ((idx + 1) * total_frames) // num_servers - 1
    ]
    plan = {
        "engine": engine,
        "story": story_dir.name,
        "project_dir": story_dir.relative_to(ROOT).as_posix(),
        "total_frames": total_frames,
        "fps": fps,
        "duration": round(duration, 4),
        "width": width,
        "height": height,
        "scale": scale,
        "has_sfx": has_sfx,
        "check_status": check_status,
        "audio_source": audio_source_label,
        "sync_files": sync_paths,
        "custom_render_cmd": adapter.get("render_chunk_cmd", ""),
        "chunks": chunks,
        **extra,
    }
    (outdir / "render_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(f"Rencana paralel [{engine}]: {total_frames} frame ({duration:.2f}s @ {fps} fps) -> {len(chunks)} server.", flush=True)
    return plan


def build_universal_audio_args(voice: str | None, music: str | None, effects: str | None, duration: float) -> list[str]:
    inputs, filters, labels, idx = [], [], [], 1
    if voice:
        inputs += ["-i", voice]
        filters.append(f"[{idx}:a]apad,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS[av]")
        labels.append("[av]")
        idx += 1
    if music:
        inputs += ["-stream_loop", "-1", "-i", music]
        filters.append(f"[{idx}:a]volume=-14dB,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS[am]")
        labels.append("[am]")
        idx += 1
    if effects:
        inputs += ["-i", effects]
        filters.append(f"[{idx}:a]apad,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS[ax]")
        labels.append("[ax]")
        idx += 1
    if not labels:
        return ["-map", "0:v:0", "-an"]
    if len(labels) == 1:
        return [
            *inputs, "-filter_complex", ";".join(filters),
            "-map", "0:v:0", "-map", labels[0],
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", f"{duration:.3f}",
        ]
    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[aout]")
    return [
        *inputs, "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", "[aout]",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", f"{duration:.3f}",
    ]


def run_prepare() -> None:
    from google import genai
    from google.genai import types

    api_key = env("GEMINI_API_KEY")
    if not api_key:
        sys.exit("GAGAL: Secret GEMINI_API_KEY belum dipasang di Secrets.")

    adapter = detect_adapter()
    engine = adapter["engine"]
    projects_base = adapter.get("projects_dir", "stories")

    el_api_key = env("ELEVENLABS_API_KEY")
    mesin_tts = env("MESIN_TTS", "elevenlabs_fallback_gemini").lower()
    el_voice = env("ELEVENLABS_VOICE", "JBFqnCBsd6RMkjVDRZzb")
    el_model = env("ELEVENLABS_MODEL", "eleven_multilingual_v2")
    mode_validasi = env("MODE_VALIDASI", "cepat").lower()
    mode = env("MODE_KERJA", "full_otomatis").lower()
    file_audio_in = env("FILE_AUDIO") or env("PATH_FILE_DUB")
    raw_nama = env("NAMA_CERITA")
    ide_cerita = env("IDE_CERITA")
    raw_naskah_in = read_text_or_file(env("NASKAH"))
    naskah_input = sanitize_script_input(raw_naskah_in)
    if raw_naskah_in and naskah_input != raw_naskah_in:
        print("Info: Penanda waktu (seperti [00:00 - 00:12]) dan kutip luar dibersihkan otomatis; tag ekspresi dipertahankan.", flush=True)
    raw_durasi = env("DURASI_DETIK")
    orientasi = env("ORIENTASI", "otomatis_skill")
    gaya_visual = env("GAYA_VISUAL")
    fps_input = int(adapter.get("fps") or env("FPS", "30") or "30")
    suara_tts = env("SUARA_TTS", "Charon")
    catatan_visual = env("CATATAN_VISUAL")
    text_model = env("MODEL_TEKS", "gemini-helium")
    tts_model = env("MODEL_TTS", "gemini-2.5-flash-preview-tts")
    scale = float(env("SKALA_RENDER", "0.67"))
    max_revisi = max(4, int(env("MAX_REVISI", "4")))
    jumlah_server = int(env("JUMLAH_SERVER", "20"))

    client = genai.Client(api_key=api_key)
    style_hint = "Warm, clear, expressive Indonesian storytelling"
    naskah_tts, naskah_bersih, timestamp_srt, ai_slug = "", "", "", ""
    target_dur: int | None = None
    audio_source_label = "-"

    use_custom_audio = (mode in ("pakai_audio_sendiri", "tahap2_render_dub")) or (mode != "tahap1_buat_naskah" and bool(file_audio_in))

    if use_custom_audio:
        print("Mode Audio Sendiri aktif: AI penulis naskah & mesin TTS dilewati otomatis.", flush=True)
        audio_src, name_hint, audio_source_label = resolve_user_audio_file(file_audio_in)
        tmp_wav = ROOT / "_tmp_user_voice.wav"
        run_cmd([
            "ffmpeg", "-y", "-v", "error", "-i", str(audio_src), "-vn",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(tmp_wav),
        ])
        print(f"Audio sendiri siap dipakai ({audio_duration(tmp_wav):.2f}s).", flush=True)

        optional_clean_ref = strip_tts_tags(naskah_input) if naskah_input else ""
        words_data = align_words_with_audio(tmp_wav, optional_clean_ref)
        naskah_bersih = words_data["script"]
        naskah_tts = naskah_bersih

        story_name = auto_story_slug(raw_nama, name_hint, naskah_bersih)
        story_dir = ROOT / projects_base / story_name
        story_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(tmp_wav), str(story_dir / "voice.wav"))
        shutil.rmtree(ROOT / "_tmp_audio_in", ignore_errors=True)
        set_github_output("story_slug", story_name)
        set_github_output("project_dir", story_dir.relative_to(ROOT).as_posix())
        print(f"Nama proyek aktif: {story_name} ({story_dir.relative_to(ROOT).as_posix()})", flush=True)
    else:
        if naskah_input:
            if raw_durasi:
                print("Info: Kamu mengisi naskah sendiri, kolom durasi diabaikan agar mengikuti panjang naskah.", flush=True)
            naskah_tts = naskah_input
            naskah_bersih = strip_tts_tags(naskah_input)
            if mode == "tahap1_buat_naskah" or not raw_nama:
                auto_ts = generate_auto_timestamp_for_script(client, types, text_model, naskah_bersih)
                ai_slug, timestamp_srt = auto_ts.get("slug_cerita", ""), auto_ts.get("timestamp_srt", "")
            else:
                timestamp_srt = words_json_to_srt(estimate_words_json(naskah_bersih))
        elif ide_cerita:
            target_dur = parse_duration_seconds(raw_durasi)
            if not target_dur:
                sys.exit("GAGAL: Karena memakai ide_cerita tanpa naskah/audio sendiri, kolom durasi WAJIB diisi (cth: 30, 60, atau 120).")
            print(f"Target durasi ide cerita: {target_dur} detik", flush=True)
            gen = generate_script_and_timestamp(client, types, text_model, ide_cerita, catatan_visual, target_dur, orientasi, gaya_visual)
            ai_slug, naskah_tts, naskah_bersih, timestamp_srt = gen.get("slug_cerita", ""), gen["naskah_tts"], gen["naskah_bersih"], gen["timestamp_srt"]
            style_hint = gen.get("arahan_gaya_tts") or style_hint
        else:
            sys.exit("GAGAL: Isi file_audio (atau pilih mode pakai_audio_sendiri), atau isi naskah, atau isi ide_cerita (+ durasi).")

        story_name = auto_story_slug(raw_nama, ai_slug, ide_cerita or naskah_bersih)
        story_dir = ROOT / projects_base / story_name
        story_dir.mkdir(parents=True, exist_ok=True)
        set_github_output("story_slug", story_name)
        set_github_output("project_dir", story_dir.relative_to(ROOT).as_posix())
        print(f"Nama proyek aktif: {story_name} ({story_dir.relative_to(ROOT).as_posix()})", flush=True)

        (story_dir / "naskah_tts.txt").write_text(naskah_tts + "\n", encoding="utf-8")
        (story_dir / "script.txt").write_text(naskah_bersih + "\n", encoding="utf-8")
        (story_dir / "timestamp_estimasi.srt").write_text(timestamp_srt.strip() + "\n", encoding="utf-8")

        if mode == "tahap1_buat_naskah":
            set_github_output("should_render", "false")
            set_github_output("matrix", json.dumps({"include": []}))
            dur_info = f" (Target: {target_dur} detik)" if target_dur else " (Mengikuti panjang naskah)"
            write_summary([
                f"## Tahap 1 Selesai: `{story_name}`{dur_info}",
                "### Naskah Bertag (TTS)", "```text", naskah_tts, "```",
                "### Timestamp Otomatis AI (SRT)", "```srt", timestamp_srt.strip(), "```",
                "### Naskah Bersih", "```text", naskah_bersih, "```",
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
                words_data = generate_tts_elevenlabs(el_api_key, el_voice, el_model, naskah_tts, naskah_bersih, story_dir / "voice.wav")
                audio_source_label = f"ElevenLabs ({el_model} / {el_voice})"
            except Exception as exc:
                if mesin_tts == "elevenlabs_fallback_gemini":
                    print(f"ElevenLabs gagal ({exc}). Beralih otomatis ke Gemini TTS...", flush=True)
                    generate_tts_gemini(api_key, genai, types, tts_model, naskah_tts, suara_tts, style_hint, story_dir / "voice.wav")
                    audio_source_label = f"Gemini TTS ({suara_tts})"
                else:
                    raise
        else:
            generate_tts_gemini(api_key, genai, types, tts_model, naskah_tts, suara_tts, style_hint, story_dir / "voice.wav")
            audio_source_label = f"Gemini TTS ({suara_tts})"

        if words_data is None:
            words_data = align_words_with_audio(story_dir / "voice.wav", naskah_bersih)

    (story_dir / "naskah_tts.txt").write_text(naskah_tts + "\n", encoding="utf-8")
    (story_dir / "script.txt").write_text(words_data["script"] + "\n", encoding="utf-8")
    (story_dir / "words.json").write_text(json.dumps(words_data, ensure_ascii=False, indent=1), encoding="utf-8")
    (story_dir / "timestamp_final.srt").write_text(words_json_to_srt(words_data), encoding="utf-8")

    width, height = resolve_dimensions(orientasi, scale)
    voice_wav = story_dir / "voice.wav"
    dur_est = max(audio_duration(voice_wav) if voice_wav.exists() else 0.0, float(words_data.get("end") or 0.0)) + 0.5
    total_frames_est = max(1, int(round(dur_est * fps_input)))

    props_path: Path | None = None
    if engine in ("remotion", "custom"):
        props_path = story_dir / "render_props.json"
        props_path.write_text(json.dumps({
            "story": story_name, "fps": fps_input, "width": width, "height": height,
            "totalFrames": total_frames_est, "orientasi": orientasi, "gaya": gaya_visual,
            "words": words_data["words"], "voiceEnd": words_data["end"], "script": words_data["script"],
        }, ensure_ascii=False, indent=1), encoding="utf-8")

    skill_ctx, exports_summary = build_skill_context(adapter, current_story_dir=story_dir)
    gen_files = generate_story_code(
        client, types, text_model, adapter, story_dir, words_data, catatan_visual,
        orientasi, gaya_visual, fps_input, width, height, total_frames_est, skill_ctx
    )
    sync_paths = write_generated_files(gen_files, story_dir, adapter)

    check_status, last_check_log = "BELUM DICEK", ""
    for attempt in range(max_revisi + 1):
        print(f"=== Validasi + Audit Visual & UV [{engine}/{mode_validasi}] (Percobaan {attempt + 1}/{max_revisi + 1}) ===", flush=True)
        rc, last_check_log = run_validation(
            adapter, story_name, story_dir, sync_paths, mode_validasi, props_path, fps_input, width, height, total_frames_est, words_data
        )
        if rc == 0:
            check_status = f"PASS + Audit Visual & UV OK ({mode_validasi})"
            break
        check_status = f"WARN (code {rc})"
        if attempt < max_revisi:
            patched = fix_story_code(client, types, text_model, story_dir, sync_paths, last_check_log, words_data, exports_summary)
            sync_paths = sorted(set(sync_paths + write_generated_files(patched, story_dir, adapter)))
        elif rc != 2:
            raise RuntimeError("Validasi/inspeksi visual gagal setelah perbaikan otomatis:\n" + last_check_log[-4000:])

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

    snapshot_sync_files(story_dir, sync_paths)
    plan = export_render_plan(
        adapter, story_dir, scale, jumlah_server, check_status,
        width, height, fps_input, total_frames_est, dur_est, words_data, sync_paths, props_path, audio_source_label
    )
    set_github_output("should_render", "true")
    set_github_output("matrix", json.dumps({"include": plan["chunks"]}))


def run_render_chunk(chunk_id: str, start: int, end: int) -> None:
    pdir_env = env("PROJECT_DIR")
    story_name = slugify(env("STORY_SLUG", env("NAMA_CERITA")))
    story_dir = (ROOT / pdir_env) if pdir_env else (ROOT / "stories" / story_name)
    outdir = story_dir / "out"
    outdir.mkdir(parents=True, exist_ok=True)
    plan = json.loads((outdir / "render_plan.json").read_text(encoding="utf-8"))
    engine = env("ENGINE_TYPE") or plan.get("engine", "stickman3d")
    scale = float(env("SKALA_RENDER") or plan.get("scale", 0.67))
    fps = int(round(float(plan.get("fps", 30))))
    total_frames = int(plan.get("total_frames", end + 1))
    width, height = int(plan.get("width", 1080)), int(plan.get("height", 1920))
    out_part = outdir / f"part_{chunk_id}.mp4"

    restore_sync_files(story_dir, plan.get("sync_files") or [])

    if engine == "stickman3d":
        (story_dir / "voice.wav").unlink(missing_ok=True)
        run_cmd([
            sys.executable, "-u", "scripts/render.py", story_dir.name,
            "--video", out_part.name, "--frames", f"{start}-{end}",
            "--scale", str(scale), "--no-music", "--no-sfx",
        ])
    elif engine == "remotion":
        entry = plan.get("entry") or "src/index.ts"
        comp = plan.get("composition") or "Cerita"
        cmd = [
            "npx", "remotion", "render", entry, comp, str(out_part),
            f"--frames={start}-{end}", "--gl=swangle", "--muted", "--codec=h264",
        ]
        props_file = plan.get("props_file")
        if props_file and (story_dir / props_file).exists():
            cmd.append(f"--props={story_dir / props_file}")
        run_cmd(cmd)
    elif engine == "threejs":
        rc, log = render_threejs_range(story_dir, start, end, fps, total_frames, width, height, out_part)
        if rc != 0:
            raise RuntimeError(f"Render Three.js chunk {chunk_id} gagal:\n{log}")
    elif engine == "blender":
        rc, log = render_blender_range(story_dir, start, end, fps, total_frames, width, height, out_part)
        if rc != 0:
            raise RuntimeError(f"Render Blender chunk {chunk_id} gagal:\n{log}")
    elif engine == "python":
        rc, log = render_python_range(story_dir, start, end, fps, total_frames, width, height, out_part)
        if rc != 0:
            raise RuntimeError(f"Render Python chunk {chunk_id} gagal:\n{log}")
    else:
        tpl = plan.get("custom_render_cmd")
        if not tpl:
            sys.exit("GAGAL: Adapter custom membutuhkan `render_chunk_cmd` di studio.json.")
        cmd_str = tpl.format(
            story=story_dir.name, project_dir=story_dir.relative_to(ROOT).as_posix(),
            out_mp4=str(out_part), start=start, end=end, scale=scale, fps=fps, width=width, height=height,
        )
        run_cmd(cmd_str, shell=True)

    if not out_part.exists():
        sys.exit(f"GAGAL: Output chunk tidak ditemukan: {out_part}")
    print(f"Chunk {chunk_id} selesai: {out_part}", flush=True)


def run_merge() -> None:
    pdir_env = env("PROJECT_DIR")
    story_name = slugify(env("STORY_SLUG", env("NAMA_CERITA")))
    story_dir = (ROOT / pdir_env) if pdir_env else (ROOT / "stories" / story_name)
    outdir = story_dir / "out"
    parts_dir = Path(env("PARTS_DIR", str(outdir / "parts")))

    plan_path = outdir / "render_plan.json"
    if not plan_path.exists():
        sys.exit(f"GAGAL: {plan_path} tidak ditemukan.")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    engine = env("ENGINE_TYPE") or plan.get("engine", "stickman3d")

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
    effects = str(outdir / "sfx.wav") if (outdir / "sfx.wav").exists() else (str(story_dir / "fx.wav") if (story_dir / "fx.wav").exists() else None)
    duration = float(plan["duration"])
    out_mp4 = outdir / "out.mp4"

    if engine == "stickman3d":
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            sys.path.insert(0, str(ROOT / "hp"))
            import render

            sa = render.sound_args(voice, music, 0.0, duration, duration, effects)
        except Exception:
            sa = build_universal_audio_args(voice, music, effects, duration)
    else:
        sa = build_universal_audio_args(voice, music, effects, duration)

    cmd_copy = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list), *sa, "-c:v", "copy", "-movflags", "+faststart", str(out_mp4)]
    if run_cmd(cmd_copy, check=False).returncode != 0:
        print("Concat -c:v copy gagal, beralih ke re-encode mulus...", flush=True)
        cmd_re = [
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            *sa, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "medium", "-movflags", "+faststart", str(out_mp4),
        ]
        run_cmd(cmd_re, check=True)

    per = 2
    tiles = int(duration * per) + 1
    tw, th = (384, 216) if plan.get("width", 1080) > plan.get("height", 1920) else (216, 384)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
        "-vf", f"fps={per},scale={tw}:{th},tile=10x{(tiles + 9) // 10}:padding=4:color=white",
        "-frames:v", "1", "-q:v", "3", str(outdir / "video_sheet.jpg"),
    ], check=False)

    naskah_tts = (story_dir / "naskah_tts.txt").read_text(encoding="utf-8").strip() if (story_dir / "naskah_tts.txt").exists() else ""
    final_srt = (story_dir / "timestamp_final.srt").read_text(encoding="utf-8").strip() if (story_dir / "timestamp_final.srt").exists() else ""
    words_src = json.loads((story_dir / "words.json").read_text(encoding="utf-8")).get("dari", "-") if (story_dir / "words.json").exists() else "-"

    write_summary([
        f"## Render Paralel Selesai: `{story_name}`",
        f"- **Mesin Terdeteksi:** `{engine}`",
        f"- **Sumber Audio:** `{plan.get('audio_source', '-')}`",
        f"- **Server Paralel:** {len(part_files)} runner",
        f"- **Total Frame:** {plan['total_frames']} frame ({duration:.2f} detik @ {plan['fps']} fps)",
        f"- **Sinkronisasi Suara:** `{words_src}`",
        f"- **Validasi & Audit Visual:** {plan.get('check_status', '-')}",
        f"- **Video Final:** `{story_name}.mp4` langsung tersedia di **GitHub Releases** (tanpa ZIP)",
        "",
        "### Transkrip / Naskah", "```text", naskah_tts, "```",
        "### Timestamp Final (Sinkron dengan Audio)", "```srt", final_srt, "```",
    ])
    print(f"MERGE SELESAI: {out_mp4}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["detect", "prepare", "render-chunk", "merge"], required=True)
    ap.add_argument("--chunk-id", default="00")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=0)
    args = ap.parse_args()
    if args.stage == "detect":
        run_detect()
    elif args.stage == "prepare":
        run_prepare()
    elif args.stage == "render-chunk":
        run_render_chunk(args.chunk_id, args.start, args.end)
    else:
        run_merge()


if __name__ == "__main__":
    main()
