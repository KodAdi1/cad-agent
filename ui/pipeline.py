"""The /model-part flow (.claude/skills/model-part/SKILL.md) as code for the web UI.

One Run per part: inputs are uploaded to outputs/<parca>/girdi/ (inputs/ stays read-only), then a background thread
runs analysis (image-analyst) -> approval gate (waits for the user) -> CAD build (Fusion or SolidWorks) + measurement check ->
visual check (verifier) -> correction round (value changes, at most MAX_ROUNDS failed rounds) -> done.
Every artifact is a new versioned file (spec_vN, analysis_vN, report, visual_review, f3d/STEP, views); the run state
itself lives in memory. The LLM runner and the build function are injected (ui/llm.ClaudeCli / FakeRunner,
scripts/build_part.run_build / a fake), so the flow is tested without Fusion or Claude.
"""
import copy
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import apply_spec_changes  # noqa: E402
import measure_views  # noqa: E402
import save_spec  # noqa: E402
from _common import rel, write_new  # noqa: E402
from specs import sketch_preview, validator  # noqa: E402
from ui import llm  # noqa: E402

MAX_ROUNDS = 3
MAX_SPEC_TRIES = 3
MAX_MEASURE_ROUNDS = 2   # image-analyst measurement requests (scripts/measure_views.py) before it must give a spec
MAX_MEASURE_REQUESTS = 6
KOSU_GUNLUGU = "kosu_gunlugu.md"   # 11-25: run log, appended
KULLANIM = "kullanim.jsonl"        # one line per agent call: time, model, tokens, cost, tools
UPLOAD_EXT = {".png", ".jpg", ".jpeg", ".pdf", ".md", ".txt", ".dxf", ".dat"}
DRAWING_EXT = {".png", ".jpg", ".jpeg", ".pdf"}   # 11-28: a PDF technical drawing counts as an image (the agent reads PDFs)
TEXT_EXT = {".md", ".txt"}   # measurements, or (11-30) the whole description of a part drawn from words only
UPLOAD_MAX_BYTES = 25_000_000
ANALYST_DOCS = {"docs/spec-hizli.md", "docs/part-spec.md", "specs/part_spec.schema.json", "tests/spec_cases/kutu_valid.json",
                "tests/spec_cases/govde_valid.json"}
# 11-30 (user): the agent can run in Turkish or English. The JSON keys and the spec source values stay the same in both
# (they are identifiers); the agent definitions (.claude/agents/*-en.md), the docs it reads, the skills and every text the
# pipeline writes to the agent have an English twin. The Turkish texts below are the original ones, unchanged.
LANGS = ("tr", "en")
AGENTS = {"tr": {"image-analyst": "image-analyst", "verifier": "verifier"},
          "en": {"image-analyst": "image-analyst-en", "verifier": "verifier-en"}}
ANALYST_DOCS_BY_LANG = {"tr": ANALYST_DOCS,
                        "en": {"docs/en/spec-quick.md", "docs/en/part-spec.md", "specs/part_spec.schema.json",
                               "tests/spec_cases/kutu_valid.json", "tests/spec_cases/govde_valid.json"}}
PROMPTS = {
    "tr": {
        "analysis": "Parça klasör adı: {parca}\nGirdi klasörü (proje köküne göre): {girdi}\nGirdi dosyaları:\n{files}\n",
        "analysis_end": "Tanımındaki çıktı biçimine uy; kısa özeti `ozet` alanına yaz.",
        "skills": ("Kullanıcının bu koşuya eklediği skill'ler (önce oku; bir adımı nasıl kuracağını bunlardaki "
                   "tariflere göre seç, tarifte olmayan yol uydurma):\n{lines}\n"),
        "no_text": ("Ölçü metni YOK: ölçüleri görsellerde yazan ölçülerden al (kaynak `gorselden`). Yazmayan ölçü için "
                    "bilinen bir ölçüyle görünüşten ölçüm iste (olcum_istekleri) ya da makul bir değer yaz ve VARSAYIM "
                    "işaretle (onay kapısında kullanıcıya sorulur).\n"),
        "no_image": ("Görsel YOK: parça yalnızca metinle tarif edildi. Biçimi ve ölçüleri metinden çıkar; metindeki ölçüler "
                     "`verildi`. `olcum_istekleri` verme (ölçülecek görsel yok). Metinde olmayan ölçüye makul bir değer yaz "
                     "ve VARSAYIM işaretle; metinde açık olmayan biçim kararlarını (yön, konum, hangi yüz, simetri) "
                     "`uncertainties`'e yaz (onay kapısında kullanıcıya sorulur). `gorsel_bulgular` yerine metinden "
                     "anladığın biçimi madde madde yaz.\n"),
        "measured": ("Ölçüm sonuçları (scripts/measure_views.py):\n{text}\nBindirme resimlerine Read ile bak: siluet "
                     "parçayı doğru sarıyorsa spec'i yaz (ölçülen değerler `gorselden`, not'ta sonuç dosyası ve mm/px); "
                     "yanlışsa düzeltilmiş olcum_istekleri ver."),
        "invalid": "Spec geçersiz. Hatalar:\n{errors}\nDüzeltilmiş tam JSON'u aynı biçimde ver.",
        "gate_given": "onay kapısında kullanıcı verdi",
        "gate_changed": "onay kapısında kullanıcı değiştirdi (eski: {old})",
        "gate_correction": "Kullanıcı onay kapısında düzeltme istedi.\n",
        "gate_answers": "Belirsizliklere cevaplar:\n",
        "gate_note": "Kullanıcının notu: {note}\n",
        "unclear_note": "Kullanıcının notu (görsel kontrol belirsizdi): {note}",
        "gate_end": ("Güncel spec:\n{spec}\nKullanıcının verdiği değerler `verildi` kalır. Düzeltilmiş tam JSON'u aynı "
                     "biçimde ver."),
        "build_error": "Build hatası {code} @ {feature}: {message} (son başarılı adım {last_ok})",
        "verify_errors": "Ölçüm doğrulaması hataları: {codes}",
        "structural": "{findings}\nGüncel spec:\n{spec}\nDüzeltilmiş tam JSON'u aynı biçimde ver.",
        "values": ("Düzeltme turu (yalnızca değer düzeltmesi; değişiklik listesi biçimini kullan).\n{findings}\n"
                   "Önceki turun görsel bulguları:\n{prior}\nGüncel spec: {path} içeriği:\n{spec}\n"
                   "Yalnızca bulgularla ilgili girdi görsellerini aç."),
        "changes_again": ("Cevabın istenen biçimde değil: yalnızca `degisiklikler` nesnesi olan değişiklik listesini ver "
                          "(tanımındaki 'Düzeltme turu' biçimi)."),
        "verifier": "Rapor: {report}\nGirdi klasörü: {girdi}\n",
        "verifier_no_image": ("Girdi görseli YOK; parça yalnızca metinle tarif edildi: {texts}. CAD görünüşlerini bu metne "
                              "göre değerlendir; metinde bilgisi olmayan madde `görünmüyor`.\n"),
        "verifier_round": "Bu {round}. tur. Önceki turun bulguları:\n{findings}\n",
        "verifier_round_images": "Girdi görsellerinden yalnızca bulgularla ilgili olanları aç; ",
        "verifier_round_views": "CAD görünüşlerinin hepsine bak.\n",
        "verifier_end": "Kısa özeti `ozet` alanına yaz.",
        "visual_different": "Görsel doğrulama 'farklı':\n",
        "item": "- madde {no}: {note}",
        "suggestion": "- öneri: {text}",
    },
    "en": {
        "analysis": "Part folder name: {parca}\nInput folder (relative to the project root): {girdi}\nInput files:\n{files}\n",
        "analysis_end": "Follow the output format of your definition; put a short summary into `ozet`.",
        "skills": ("Skills the user attached to this run (read them first; choose how to build each step from their "
                   "recipes, do not invent a route that is not in a recipe):\n{lines}\n"),
        "no_text": ("No dimension text: take the dimensions written on the images (source `gorselden`). For a dimension "
                    "that is not written, ask for a measurement from a view with a known dimension (olcum_istekleri) or "
                    "write a reasonable value and mark it VARSAYIM (the user is asked at the approval gate).\n"),
        "no_image": ("No image: the part is described only in words. Take the shape and the dimensions from the text; "
                     "the dimensions in the text are `verildi`. Give no `olcum_istekleri` (there is no image to measure). "
                     "Write a reasonable value for any dimension the text does not give and mark it VARSAYIM; put shape "
                     "decisions the text leaves open (orientation, position, which face, symmetry) into `uncertainties` "
                     "(the user is asked at the approval gate). Instead of `gorsel_bulgular`, list the shape you understood "
                     "from the text.\n"),
        "measured": ("Measurement results (scripts/measure_views.py):\n{text}\nLook at the overlay images with Read: if "
                     "the silhouette wraps the part correctly, write the spec (measured values `gorselden`, the result file "
                     "and mm/px in the note); if not, give corrected olcum_istekleri."),
        "invalid": "The spec is invalid. Errors:\n{errors}\nGive the corrected full JSON in the same format.",
        "gate_given": "given by the user at the approval gate",
        "gate_changed": "changed by the user at the approval gate (was: {old})",
        "gate_correction": "The user asked for a correction at the approval gate.\n",
        "gate_answers": "Answers to the uncertainties:\n",
        "gate_note": "The user's note: {note}\n",
        "unclear_note": "The user's note (the visual check was unclear): {note}",
        "gate_end": ("Current spec:\n{spec}\nValues the user gave stay `verildi`. Give the corrected full JSON in the same "
                     "format."),
        "build_error": "Build error {code} @ {feature}: {message} (last successful step {last_ok})",
        "verify_errors": "Measurement verification errors: {codes}",
        "structural": "{findings}\nCurrent spec:\n{spec}\nGive the corrected full JSON in the same format.",
        "values": ("Correction round (value corrections only; use the change-list format).\n{findings}\n"
                   "The previous round's visual findings:\n{prior}\nCurrent spec, the content of {path}:\n{spec}\n"
                   "Open only the input images related to the findings."),
        "changes_again": ("Your answer is not in the requested format: give only the change list with the `degisiklikler` "
                          "object (the 'Correction round' format of your definition)."),
        "verifier": "Report: {report}\nInput folder: {girdi}\n",
        "verifier_no_image": ("No input image; the part is described only in words: {texts}. Judge the CAD views against "
                              "this text; an item the text says nothing about is `görünmüyor`.\n"),
        "verifier_round": "This is round {round}. The previous round's findings:\n{findings}\n",
        "verifier_round_images": "Open only the input images related to the findings; ",
        "verifier_round_views": "look at all CAD views.\n",
        "verifier_end": "Put a short summary into `ozet`.",
        "visual_different": "Visual check 'farklı' (different):\n",
        "item": "- item {no}: {note}",
        "suggestion": "- suggestion: {text}",
    },
}
# build errors the image-analyst can fix in the spec (SKILL.md step 4); others stop the run
SPEC_BUILD_CODES = re.compile(r"E_EDGE_SELECT|E_EDGE_COUNT|E_FACE_NOT_FOUND|E_SKETCH_\w+|E_PROFILE_COUNT|E_CAD_PARAM_NAME|E_BODY_COUNT")
# verification errors caused by the builder rather than the spec (SKILL.md step 5): stop and explain
CAD_NAMES = {"fusion": "Fusion", "solidworks": "SolidWorks"}
CAD_HINTS = {"fusion": "Is Fusion open and CadAgentBridge running? (fusion_run.py --diagnose)",
             "solidworks": "Is SolidWorks open (and the license VPN connected)? Look at the SolidWorks window for a dialog."}
BUILDER_V_CODES = {"V_PARAM_VALUE", "V_UNBOUND_PARAM", "V_SKETCH_UNDERDEFINED", "V_TIMELINE", "V_BUILD"}


class RunError(Exception):
    pass


def build_process(spec_path, *, edit="", no_expected=False, export=False, model_dir=None, timeout=1800, out=print,
                  cad="fusion", export_failed=False, keep_last=False):
    """scripts/build_part.run_build in a NEW Python process (11-28): build, measurement and verification always run
    the code on disk, so a fix to verify/ or the builders applies without restarting the UI server (a stale server
    looped 3 rounds on an already-fixed false error). Output lines go to out(line); the last line carries the info
    dict (build_part --ui-info). Same return value as run_build: (exit code, info)."""
    import subprocess
    import build_part
    cmd = [sys.executable, str(ROOT / "scripts" / "build_part.py"), str(spec_path), "--cad", cad, "--timeout",
           str(timeout), "--ui-info"]
    cmd += ["--edit", edit] if edit else []
    cmd += ["--no-expected"] if no_expected else []
    cmd += ["--export"] if export else []
    cmd += ["--export-failed"] if export_failed else []
    cmd += ["--keep-last"] if keep_last else []
    cmd += ["--model-dir", str(model_dir)] if model_dir else []
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", env=env)
    info = None
    try:
        for line in proc.stdout:
            line = line.rstrip("\r\n")
            if line.startswith(build_part.UI_INFO):
                info = json.loads(line[len(build_part.UI_INFO):])
            elif line.strip():
                out(line)
        code = proc.wait(timeout=timeout + 120)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise RunError(f"build_part.py did not finish within {timeout + 120:.0f} s") from None
    if info is None:
        raise RunError(f"build_part.py ended without a result (exit {proc.returncode}); see the log")
    return code, info


def safe_name(name):
    """Upload file name -> ASCII, no path parts; None if the extension is not allowed."""
    base = Path(str(name).replace("\\", "/")).name
    stem, ext = Path(base).stem, Path(base).suffix.lower()
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", stem.translate(table)).strip("._") or "dosya"
    return f"{stem[:80]}{ext}" if ext in UPLOAD_EXT else None


def project_rel(f):
    """A path reported by an agent -> project-relative POSIX text (absolute paths are resolved against ROOT)."""
    p = Path(str(f).replace("\\", "/"))
    if p.is_absolute():
        try:
            return p.resolve().relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            return p.as_posix()
    return p.as_posix().removeprefix("./")


def write_free(path, text):
    """write_new on the first free name (path, path_ui, path_ui2, ...): artifacts are never overwritten."""
    path, n = Path(path), 1
    target = path
    while target.exists():
        target = path.with_name(f"{path.stem}_ui{'' if n == 1 else n}{path.suffix}")
        n += 1
    write_new(target, text)
    return target


def feature_line(f):
    skip = {"id", "type", "description", "entities"}
    extra = json.dumps({k: v for k, v in f.items() if k not in skip}, ensure_ascii=False)
    if f.get("entities"):
        extra = f"{[e.get('type') for e in f['entities']]} {extra}"
    return {"id": f["id"], "type": f["type"], "text": (f.get("description") or "")[:120], "fields": extra[:200]}


class Run:
    def __init__(self, parca, runner, build=None, out_root=None, max_rounds=MAX_ROUNDS):
        if not save_spec.PARCA_RE.fullmatch(parca or ""):
            raise RunError(f"part name must be lower-case ASCII with underscores (e.g. base_plate): {parca!r}")
        if build is None:
            build = build_process
        self.parca, self.runner, self.build, self.max_rounds = parca, runner, build, max_rounds
        self.out_root = Path(out_root or ROOT / "outputs")
        self.folder = self.out_root / parca
        self.girdi = self.folder / "girdi"
        self.removed = self.folder / "girdi_kaldirilan"   # removed inputs are moved here, never deleted
        self.lock = threading.RLock()
        self.thread = None
        self.status, self.step, self.message = "girdi", "girdi", ""
        self.log, self.round, self.usage = [], 0, {"calls": 0, "cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0}
        self.spec = self.spec_path = self.gate = self.analysis = self.visual = self.build_info = None
        self.analyst_session = None
        self.last_findings = None
        self.pending_changes = None
        self.model_dir = None   # user-chosen folder for f3d/STEP (CLAUDE.md exception); None = outputs/<parca>/
        self.cad = "fusion"     # build_part.CADS; set from the server settings, not during a run
        self.model = None       # agent model chosen at Start analysis (None: the server default)
        self.effort = None      # 11-28: claude --effort for every agent call of this run (None: CLI default)
        self.skills = []        # Faz E: skill ids (ui/skills.py) the user attached to this run at Start analysis
        self.lang = "tr"        # 11-30: agent language (LANGS); chosen at Start analysis

    def _t(self, key, **fields):
        """The text written to the agent, in the run's agent language."""
        text = PROMPTS[self.lang][key]
        return text.format(**fields) if fields else text

    # -- state -----------------------------------------------------------------------------------------
    def _log(self, text, step=None):
        with self.lock:
            entry = {"t": time.strftime("%H:%M:%S"), "step": step or self.step, "text": str(text)}
            self.log.append(entry)
            self._append(KOSU_GUNLUGU, f"- {entry['t']} [{entry['step']}] {entry['text']}\n")

    def _append(self, name, text):
        """11-25: the run log and agent usage are kept in outputs/<parca>/ (appended, never rewritten). The folder
        exists once an input is saved; before that only the in-memory log is kept."""
        if self.folder.is_dir():
            with open(self.folder / name, "a", encoding="utf-8") as fh:
                fh.write(text)

    def _set(self, status=None, step=None, message=None):
        with self.lock:
            if status:
                self.status = status
            if step:
                self.step = step
            if message is not None:
                self.message = message

    def state(self):
        with self.lock:
            files = sorted(p.name for p in self.girdi.glob("*")) if self.girdi.is_dir() else []
            removed = sorted(p.name for p in self.removed.glob("*")) if self.removed.is_dir() else []
            report = (self.build_info or {}).get("record", {}) or {}
            export = report.get("export") or {}
            return copy.deepcopy({
                "parca": self.parca, "status": self.status, "step": self.step, "message": self.message,
                "round": self.round, "max_rounds": self.max_rounds, "inputs": files, "removed": removed,
                "model_dir": self.model_dir, "cad": self.cad, "model": self.model, "effort": self.effort, "skills": self.skills,
                "lang": self.lang, "spec": rel(self.spec_path) if self.spec_path else None, "gate": self.gate,
                "analysis": self.analysis, "visual": self.visual, "usage": self.usage,
                "build": None if not self.build_info else {
                    "stage": self.build_info["stage"], "message": self.build_info.get("message"),
                    "codes": (report.get("verification") or {}).get("codes"),
                    "timing": (report.get("result") or {}).get("timing"),
                    "report": export.get("report"), "files": list((export.get("files") or {}))},
                "log": self.log[-300:]})

    # -- inputs ----------------------------------------------------------------------------------------
    def add_input(self, name, data):
        """Save one uploaded file under outputs/<parca>/girdi/ (new name if it exists; never overwrites)."""
        with self.lock:
            if self.status != "girdi":
                raise RunError("inputs can only be added before the analysis starts")
            fname = safe_name(name)
            if fname is None:
                raise RunError(f"file type not allowed: {name!r} ({', '.join(sorted(UPLOAD_EXT))})")
            if len(data) > UPLOAD_MAX_BYTES:
                raise RunError(f"{name!r} is too large ({len(data)} bytes; at most {UPLOAD_MAX_BYTES})")
            self.girdi.mkdir(parents=True, exist_ok=True)
            target, n = self.girdi / fname, 2
            while target.exists():
                target, n = self.girdi / f"{Path(fname).stem}_{n}{Path(fname).suffix}", n + 1
            with open(target, "xb") as fh:
                fh.write(data)
            self._log(f"input saved: {rel(target)} ({len(data)} bytes)", "girdi")
            return target.name

    def _move(self, name, src, dst, verb):
        """Move one input between girdi/ and girdi_kaldirilan/ (never deletes; a taken name gets a new one)."""
        with self.lock:
            if self.status != "girdi":
                raise RunError(f"inputs can only be {verb} before the analysis starts")
            path = src / Path(str(name)).name
            if Path(str(name)).name != str(name) or not path.is_file():
                raise RunError(f"no such file: {name!r}")
            dst.mkdir(parents=True, exist_ok=True)
            target, n = dst / path.name, 2
            while target.exists():
                target, n = dst / f"{path.stem}_{n}{path.suffix}", n + 1
            os.replace(path, target)
            self._log(f"input {verb}: {rel(path)} -> {rel(target)}", "girdi")
            return target.name

    def remove_input(self, name):
        return self._move(name, self.girdi, self.removed, "removed")

    def restore_input(self, name):
        return self._move(name, self.removed, self.girdi, "restored")

    def set_model_dir(self, path):
        """Folder for the f3d/STEP of this run: an existing absolute directory, or empty for outputs/<parca>/."""
        text = str(path or "").strip()
        if text:
            p = Path(text)
            if not p.is_absolute() or not p.is_dir():
                raise RunError(f"output folder must be an existing absolute folder: {text!r}")
            text = str(p.resolve())
        with self.lock:
            if self.status == "calisiyor" and self.step == "kurma":
                raise RunError("the output folder cannot change during a build")
            self.model_dir = text or None
        self._log(f"f3d/STEP folder: {self.model_dir or rel(self.folder)}")

    def start(self):
        with self.lock:
            files = list(self.girdi.glob("*")) if self.girdi.is_dir() else []
            if self.status != "girdi":
                raise RunError("the run has already started")
            # one image is enough (11-25): dimensions written on a drawing are read from it, missing ones are
            # measured from the views or asked at the approval gate; 11-30 (user): or a written description alone
            if not self._has_drawing() and not self._has_text():
                raise RunError("add an image or drawing (png/jpg/pdf) or a written description of the part")
            self._set("calisiyor", "analiz", "analysing the images" if self._has_drawing() else "analysing the description")
        if self.skills:
            self._log(f"skills: {', '.join(self.skills)}", "analiz")
        if self.effort:
            self._log(f"effort: {self.effort}", "analiz")
        if self.lang != "tr":
            self._log(f"agent language: {self.lang}", "analiz")
        self._spawn(self._analysis)

    def _spawn(self, fn, *args):
        def target():
            try:
                fn(*args)
            except Exception as e:  # noqa: BLE001  (shown to the user; the run stops)
                code = getattr(e, "code", type(e).__name__)
                self._log(f"ERROR [{code}] {e}")
                self._set("hata", message=f"[{code}] {e}")
        self.thread = threading.Thread(target=target, daemon=True, name=f"run-{self.parca}")
        self.thread.start()

    # -- LLM steps -------------------------------------------------------------------------------------
    def _agent(self, agent, prompt, schema, resume=None, max_turns=60):
        agent = AGENTS[self.lang][agent]   # 11-30: image-analyst / verifier, or their English twins
        self._log(f"{agent} running{' (continued session)' if resume else ''}…")
        def progress(text):   # 11-25: every tool use of the agent, as it happens (progress line + run log)
            self._set(message=f"{agent}: {text}")
            self._log(f"{agent}: {text}")
        r = self.runner.run_agent(agent, prompt, schema=schema, max_turns=max_turns, timeout=3600, resume=resume,
                                  progress=progress, effort=self.effort)
        u = r.get("usage") or {}
        with self.lock:
            self.usage["calls"] += 1
            self.usage["cost_usd"] = round(self.usage["cost_usd"] + (r.get("cost_usd") or 0.0), 4)
            for k in ("input_tokens", "output_tokens"):
                self.usage[k] += int(u.get(k) or 0) + (int(u.get("cache_read_input_tokens") or 0) if k == "input_tokens" else 0)
        self._log(f"{agent} done: {r.get('duration_s')} s, {r.get('turns')} turns, cost {r.get('cost_usd')} USD")
        self._append(KULLANIM, json.dumps({
            "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": agent, "model": self.model or getattr(self.runner, "model", None),
            "effort": self.effort, "skills": self.skills, "lang": self.lang, "resumed": bool(resume), "duration_s": r.get("duration_s"), "turns": r.get("turns"), "cost_usd": r.get("cost_usd"),
            "input_tokens": int(u.get("input_tokens") or 0), "cache_read_tokens": int(u.get("cache_read_input_tokens") or 0),
            "cache_write_tokens": int(u.get("cache_creation_input_tokens") or 0), "output_tokens": int(u.get("output_tokens") or 0),
            "tools": r.get("tools")}, ensure_ascii=False) + "\n")
        return r

    def _check_reads(self, out, prefix=None, docs=None):
        """image-analyst: only its input folder and the spec docs; verifier: only outputs/<parca>/ (report, views,
        spec, inputs). Anything else -> the answer is not used (SKILL.md step 1). Faz E: a skill attached to the run
        is readable too; a skill that was not attached is not."""
        docs = set(ANALYST_DOCS_BY_LANG[self.lang]) | set(self.skills) if docs is None else docs
        prefixes = [prefix] if prefix else [rel(self.girdi), rel(self.folder / "olcum")]   # + measurement results
        bad = [f for f in out.get("okunan_dosyalar", [])
               if not ((p := project_rel(f)) in prefixes or any(p.startswith(q + "/") for q in prefixes) or p in docs)]
        if bad:
            raise RunError(f"the agent read files it may not read; its answer was not used: {bad}")

    def _inputs_text(self):
        return "\n".join(f"- {rel(p)}" for p in sorted(self.girdi.glob("*")))

    def _analysis(self):
        prompt = (self._t("analysis", parca=self.parca, girdi=rel(self.girdi), files=self._inputs_text()) +
                  self._no_text_note() + self._no_image_note() + self._skills_note() + self._t("analysis_end"))
        r = self._agent("image-analyst", prompt, llm.ANALYST_SCHEMA)
        self.analyst_session = r.get("session_id")
        for measured in range(MAX_MEASURE_ROUNDS + 1):
            out = r["output"]
            self._check_reads(out)
            if not out.get("olcum_istekleri"):
                break
            if measured == MAX_MEASURE_ROUNDS:
                raise RunError(f"the agent still asks for measurements after {MAX_MEASURE_ROUNDS} rounds")
            text = self._measure(out["olcum_istekleri"])
            r = self._agent("image-analyst", self._t("measured", text=text), llm.ANALYST_SCHEMA,
                            resume=self.analyst_session)
        for attempt in range(1, MAX_SPEC_TRIES + 1):
            out = r["output"]
            self._check_reads(out)
            if not isinstance(out.get("spec"), dict):
                raise RunError("the agent returned no spec")
            path, sfx, report, problems = save_spec.save(out["spec"], self.parca, self.out_root)
            if path:
                self._accept_spec(path, sfx, out)
                return
            errors = [f"{e.code} {e.path}: {e.message}" for e in report.errors] + [f"E_PART_NAME {p}" for p in problems]
            self._log(f"spec invalid (try {attempt}/{MAX_SPEC_TRIES}): {errors[:5]}")
            if attempt == MAX_SPEC_TRIES:
                raise RunError(f"no valid spec after {MAX_SPEC_TRIES} tries: {errors[:5]}")
            r = self._agent("image-analyst", self._t("invalid", errors="\n".join(errors)), llm.ANALYST_SCHEMA,
                            resume=self.analyst_session)

    def _skills_note(self):
        """Faz E: the skills the user attached (CAD-specific recipes): read first, follow their recipes."""
        if not self.skills:
            return ""
        return self._t("skills", lines="\n".join(f"- {s}" for s in self.skills))

    def _has_drawing(self):
        return any(p.suffix.lower() in DRAWING_EXT for p in self.girdi.glob("*")) if self.girdi.is_dir() else False

    def _texts(self):
        """The non-empty description / measurements texts of the inputs."""
        if not self.girdi.is_dir():
            return []
        return [p for p in sorted(self.girdi.glob("*")) if p.suffix.lower() in TEXT_EXT and p.is_file()
                and p.read_text(encoding="utf-8", errors="replace").strip()]

    def _has_text(self):
        return bool(self._texts())

    def _no_image_note(self):
        """11-30 (user): a part described only in words: the shape comes from the text, nothing to measure."""
        return "" if self._has_drawing() else self._t("no_image")

    def _no_text_note(self):
        """When the inputs hold no measurements text: where the dimensions come from instead."""
        return "" if self._has_text() or not self._has_drawing() else self._t("no_text")

    def _measure(self, requests):
        """Run the image-analyst's measurement requests (images of this run's input folder only) and return the
        summary text for it. A bad request is reported back instead of stopping the run."""
        self._set(message="measuring the views")
        lines = []
        for k, q in enumerate(requests[:MAX_MEASURE_REQUESTS]):
            try:
                image = (ROOT / project_rel(q.get("image", ""))).resolve()
                if image.parent != self.girdi.resolve() or not image.is_file():
                    raise RunError(f"resim girdi klasöründe değil: {q.get('image')!r}")
                known = q.get("known") or {}
                if not (set(known) in ({"width"}, {"height"}, {"points", "mm"})):
                    raise RunError(f"known: {{width}} | {{height}} | {{points, mm}} olmalı: {known}")
                crop = q.get("crop")
                if crop is not None and (len(crop) != 4 or not all(isinstance(c, (int, float)) for c in crop)):
                    raise RunError(f"crop [x0, y0, x1, y1] olmalı: {crop}")
                axis = q.get("axis", "x")
                result, js = measure_views.measure_to_files(
                    image, known, self.folder / "olcum", [int(c) for c in crop] if crop else None, q.get("threshold"),
                    max(3, min(40, int(q.get("stations", 10)))), axis if axis in ("x", "y") else "x")
                lines += [f"## İstek {k + 1}: {q.get('why', '')}"] + measure_views.summary_lines(result, js)
                self._log(f"measured {rel(image)}: {result['size_mm']} mm -> {rel(js)}")
            except Exception as e:  # noqa: BLE001  (the agent gets the error and may correct the request)
                lines.append(f"## İstek {k + 1}: HATA {type(e).__name__}: {e}")
                self._log(f"measurement request {k + 1} failed: {e}")
        if len(requests) > MAX_MEASURE_REQUESTS:
            lines.append(f"(yalnızca ilk {MAX_MEASURE_REQUESTS} istek ölçüldü)")
        return "\n".join(lines)

    def _accept_spec(self, path, sfx, out):
        with self.lock:
            self.spec_path = Path(path)
            self.spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
            self.analysis = {k: out.get(k) for k in ("ozet", "modelleme_plani", "gorsel_bulgular", "notlar", "edit_test")}
        lines = [f"# {self.spec['part']['name']} — görsel analiz (image-analyst, arayüz)", "",
                 f"Spec: `{rel(self.spec_path)}`", "", "## Özet", out.get("ozet") or "—", "", "## Modelleme planı"]
        lines += [f"{i}. {x}" for i, x in enumerate(out.get("modelleme_plani") or [], 1)] + ["", "## Görsel bulgular"]
        lines += [f"- {x}" for x in out.get("gorsel_bulgular") or []] + ["", "## Notlar"]
        lines += [f"- {x}" for x in out.get("notlar") or []]
        write_free(self.folder / f"analysis{sfx}.md", "\n".join(lines) + "\n")
        self._log(f"spec saved: {rel(self.spec_path)}")
        self._open_gate()

    def _open_gate(self, changes=None):
        report = validator.validate(self.spec)
        edit = (self.analysis or {}).get("edit_test") or {}
        gate = {
            "variables": [{k: v.get(k) for k in ("name", "value", "expr", "unit", "source", "note")}
                          for v in self.spec["variables"]],
            "questions": [{"name": v["name"], "value": v.get("value"), "unit": v["unit"], "note": v.get("note")}
                          for v in self.spec["variables"] if v["source"] == "VARSAYIM" and "value" in v],
            "uncertainties": list(self.spec.get("uncertainties") or []),
            "warnings": [f"{w.code} {w.path}: {w.message}" for w in report.warnings],
            "features": [feature_line(f) for f in self.spec["features"]],
            "plan": list((self.analysis or {}).get("modelleme_plani") or []),   # 11-26: the agent's modelling steps
            "material": self.spec.get("material"),
            "edit_test": edit, "changes": changes,
        }
        with self.lock:
            self.gate = gate
        self._set("bekliyor", "onay", "review the spec: assumed values, open questions, approval")

    # -- approval gate (called from the server thread) -------------------------------------------------
    def answer_gate(self, action, values=None, answers=None, note=""):
        """User decision. At the gate: onayla | duzelt | iptal (+ VARSAYIM values, uncertainty answers, note).
        After an undecided visual check ('belirsiz'): bitir | duzelt (+ note)."""
        with self.lock:
            waiting_gate = self.status == "bekliyor" and self.step == "onay"
            waiting_visual = self.status == "bekliyor" and self.step == "gorsel"
            if not (waiting_gate or waiting_visual):
                raise RunError("no decision is expected now")
            if action == "iptal":
                self._set("iptal", message="cancelled by the user")
                self._log("cancelled")
                return
            if waiting_visual:
                if action == "bitir":
                    self._set("bitti", "bitti", "the user accepted the visual check")
                elif action == "duzelt" and str(note).strip():
                    self._set("calisiyor")
                    self._spawn(self._correction, self._t("unclear_note", note=note), False)
                else:
                    raise RunError("after the visual check: 'bitir' (accept) or 'duzelt' (fix) with a note")
                return
            if action not in ("onayla", "duzelt"):
                raise RunError(f"unknown action: {action!r}")
            changes = self._user_values(values or {})          # bad numbers fail here, before any thread
            answered = [a for a in (answers or []) if str(a.get("cevap", "")).strip()]
            self._set("calisiyor")
        if action == "duzelt" or answered or str(note).strip():
            self._set(step="analiz", message="sending the correction to the agent")
            self._spawn(self._gate_correction, changes, answered, note)
        else:
            self._spawn(self._approve, changes)

    def preview(self, values=None):
        """11-29 sketch preview (specs/sketch_preview, branch onizleme): the gate's spec drawn with the values typed in
        the table; nothing is saved (saving stays with the gate answer). values: {fixed-value variable: number}."""
        with self.lock:
            if not (self.status == "bekliyor" and self.step == "onay") or self.spec is None:
                raise RunError("the sketch preview is available at the approval gate")
            spec = self.spec
        fixed = {v["name"] for v in spec["variables"] if "value" in v}
        overrides = {}
        for name, value in (values or {}).items():
            if name not in fixed:
                raise RunError(f"{name}: not a fixed-value variable of the spec")
            try:
                overrides[name] = float(str(value).replace(",", "."))
            except ValueError:
                raise RunError(f"{name}: not a number: {value!r}") from None
            if overrides[name] != overrides[name] or abs(overrides[name]) == float("inf"):
                raise RunError(f"{name}: not a finite number: {value!r}")
        try:
            return sketch_preview.to_json(sketch_preview.build(spec, overrides))
        except (ArithmeticError, ValueError) as e:   # e.g. a typed value that makes the geometry impossible
            raise RunError(f"the preview cannot be drawn with these values: {e}") from None

    def _user_values(self, values):
        """Gate answers -> change list (SKILL.md step 3). values: {variable: number} for any fixed-value variable
        (edited in the table). An assumed (VARSAYIM) value becomes 'verildi' even if unchanged (the user confirmed
        it); another variable is listed only if its value changed, also as 'verildi'. Derived variables: refused."""
        variables = {v["name"]: v for v in self.spec["variables"]}
        items = []
        for name, value in values.items():
            v = variables.get(name)
            if v is None or "value" not in v:
                raise RunError(f"{name}: not a fixed-value variable of the spec (derived values cannot be edited)")
            try:
                number = float(str(value).replace(",", "."))
            except ValueError:
                raise RunError(f"{name}: not a number: {value!r}") from None
            number = int(number) if number.is_integer() else number
            note = (v.get("note") or "").rstrip(". ")
            if v["source"] == "VARSAYIM":
                tag = self._t("gate_given")
            elif abs(float(number) - float(v["value"])) > 1e-12:
                tag = self._t("gate_changed", old=v["value"])
            else:
                continue
            items.append({"name": name, "value": number, "source": "verildi",
                          "note": f"{note}; {tag}" if note else tag})
        return {"variables": items} if items else None

    def _save_changes(self, changes, label, by_user=False):
        new, log, stale = apply_spec_changes.apply(self.spec, changes, allow_given=by_user)
        if not log:   # 11-28: nothing changed -> no new spec version
            self._log(f"{label}: no change")
            return log, stale
        path, sfx, report, problems = save_spec.save(new, self.parca, self.out_root)
        if not path:
            raise RunError(f"{label}: the new spec is invalid: {[e.code for e in report.errors] + problems}")
        with self.lock:
            self.spec_path, self.spec = Path(path), json.loads(Path(path).read_text(encoding="utf-8"))
        self._log(f"{label}: {', '.join(log) or 'no change'} → {rel(path)}")
        return log, stale

    def _approve(self, changes):
        if changes:
            self._save_changes(changes, "gate values", by_user=True)
        self._log("approved; building")
        self._build()

    def _gate_correction(self, changes, answered, note):
        if changes:
            self._save_changes(changes, "gate values", by_user=True)
        text = self._t("gate_correction")
        if answered:
            text += self._t("gate_answers") + "\n".join(f"- {a.get('soru')}: {a['cevap']}" for a in answered) + "\n"
        if str(note).strip():
            text += self._t("gate_note", note=note)
        text += self._t("gate_end", spec=json.dumps(self.spec, ensure_ascii=False))
        r = self._agent("image-analyst", text, llm.ANALYST_SCHEMA, resume=self.analyst_session)
        self._check_reads(r["output"])
        path, sfx, report, problems = save_spec.save(r["output"]["spec"], self.parca, self.out_root)
        if not path:
            raise RunError(f"the corrected spec is invalid: {[e.code for e in report.errors] + problems}")
        self._accept_spec(path, sfx, r["output"])

    # -- build and checks ------------------------------------------------------------------------------
    def _edit_arg(self):
        e = (self.analysis or {}).get("edit_test") or {}
        names = {v["name"] for v in self.spec["variables"] if "value" in v}
        return f"{e['variable']}={e['value']}" if e.get("variable") in names and e.get("value") is not None else ""

    def _build(self):
        with self.lock:
            self.round += 1
        cad_name = CAD_NAMES[self.cad]
        self._set("calisiyor", "kurma", f"building in {cad_name} (round {self.round}/{self.max_rounds})")
        last = self.round >= self.max_rounds   # 11-28: the last round exports the model even with errors
        code, info = self.build(self.spec_path, edit=self._edit_arg(), no_expected=True, export=True, model_dir=self.model_dir,
                                timeout=1800, out=lambda line: self._log(line, "kurma"), cad=self.cad, export_failed=last,
                                keep_last=True)   # 11-29 (user): the last model stays open in the CAD
        with self.lock:
            self.build_info = info
        stage = info["stage"]
        record = info.get("record") or {}
        error = ((record.get("result") or {}).get("build") or {}).get("error")
        codes = set((record.get("verification") or {}).get("codes") or [])
        if stage == "exported":
            self._visual()
            return
        if stage == "exported_unverified":
            self._stop_with_model(f"{self.max_rounds} rounds used and errors remain", info)
            return
        if stage in ("bridge", "job_error", "export_failed", "spec_invalid", "partial"):
            raise RunError(f"build stopped ({stage}): {info.get('message') or 'see the log'}. {CAD_HINTS[self.cad]}")
        if error and not SPEC_BUILD_CODES.fullmatch(error["code"]):
            hint = (" SolidWorks cannot build this yet; choose Fusion in the settings for this part."
                    if self.cad == "solidworks" and error["code"] == "E_NOT_IMPLEMENTED" else "")
            self._export_anyway(f"build error {error['code']} @ {error['feature']}: {error['message']} "
                                f"(not caused by the spec: builder or {cad_name} API).{hint}")
            return
        builder_side = {c.replace("_EDIT", "") for c in codes} & BUILDER_V_CODES
        if not error and builder_side:
            self._export_anyway(f"verification errors look builder-side: {sorted(builder_side)}")
            return
        findings = self._t("build_error", code=error["code"], feature=error["feature"], message=error["message"],
                           last_ok=error.get("last_ok")) if error else \
            self._t("verify_errors", codes=sorted(c for c in codes if c.startswith("V_")))
        self._correction(findings, structural=bool(error))

    def _export_anyway(self, reason):
        """11-28 (user): a run that stops with errors still hands over the model built so far (file names tagged
        _dogrulanmadi, the report lists the errors), so the user can finish it in the CAD. Rebuilds once with
        export_failed (seconds in Fusion, about a minute in SolidWorks)."""
        self._log(f"stopping: {reason}; exporting the model anyway (not verified)")
        self._set("calisiyor", "kurma", "exporting the model with its errors (not verified)")
        code, info = self.build(self.spec_path, edit=self._edit_arg(), no_expected=True, export=True,
                                model_dir=self.model_dir, timeout=1800, out=lambda line: self._log(line, "kurma"),
                                cad=self.cad, export_failed=True, keep_last=True)
        self._stop_with_model(reason, info)

    def _stop_with_model(self, reason, info):
        with self.lock:
            self.build_info = info
        export = ((info or {}).get("record") or {}).get("export") or {}
        if export.get("report"):
            files = ", ".join(Path(p).name for p in export.get("files", {}) if not Path(p).suffix.lower() == ".png")
            self._log(f"exported with errors (NOT verified): {files}; report {export['report']}")
            self._set("durdu", self.step, f"Stopped: {reason}. The model was exported anyway and is NOT verified "
                                          f"({files}); the errors are in the report.")
        else:
            self._set("durdu", self.step, f"Stopped: {reason}. The model could not be exported (see the log).")

    def _visual(self):
        export = self.build_info["record"]["export"]
        report = Path(export["report"])
        self._set("calisiyor", "gorsel", "visual check (verifier)")
        prompt = self._t("verifier", report=rel(report), girdi=rel(self.girdi))
        if not self._has_drawing():   # 11-30: a part described in words only
            prompt += self._t("verifier_no_image", texts=", ".join(rel(p) for p in self._texts()))
        if self.last_findings:
            prompt += (self._t("verifier_round", round=self.round, findings=self.last_findings)
                       + (self._t("verifier_round_images") if self._has_drawing() else "")
                       + self._t("verifier_round_views"))
        r = self._agent("verifier", prompt + self._t("verifier_end"), llm.VERIFIER_SCHEMA, max_turns=60)
        out = r["output"]
        self._check_reads(out, prefix=rel(self.folder), docs=())
        with self.lock:
            self.visual = out
        sfx = export.get("suffix", "")
        lines = [f"# {self.spec['part']['name']} — görsel doğrulama (verifier), tur {self.round}", "",
                 f"Rapor `{rel(report)}` · Spec `{rel(self.spec_path)}`", "", f"**Karar: {out['verdict']}**", "",
                 out.get("ozet") or "", "", "| No | Sonuç | Not |", "|---|---|---|"]
        lines += [f"| {i.get('no')} | {i.get('sonuc')} | {i.get('not')} |" for i in out.get("items", [])]
        lines += ["", "## Ek bulgular"] + [f"- ({b.get('onem')}) {b.get('not')}" for b in out.get("ek_bulgular") or []]
        lines += ["", "## Önerilen spec değişiklikleri"] + [f"- {x}" for x in out.get("onerilen_spec_degisiklikleri") or []]
        write_free(self.folder / f"visual_review{sfx}.md", "\n".join(lines) + "\n")
        if out["verdict"] == "uyumlu":
            self._set("bitti", "bitti", "the model matches the inputs")
            self._log(f"done: {rel(self.spec_path)}, {export['report']}")
            return
        if out["verdict"] == "belirsiz":
            self._set("bekliyor", "gorsel", "the verifier could not decide: the input images are not enough (see the log)")
            return
        findings = "\n".join([self._t("item", no=i.get("no"), note=i.get("not")) for i in out.get("items", [])
                              if i.get("sonuc") == "farklı"] +
                             [f"- ({b.get('onem')}) {b.get('not')}" for b in out.get("ek_bulgular") or []
                              if b.get("onem") != "küçük"] +
                             [self._t("suggestion", text=x) for x in out.get("onerilen_spec_degisiklikleri") or []])
        self._correction(self._t("visual_different") + findings, structural=False)

    def _correction(self, findings, structural):
        with self.lock:
            self.last_findings = findings
            if self.round >= self.max_rounds:
                self._set("durdu", self.step, f"{self.max_rounds} rounds used; the remaining issues are in the log. "
                                              "Decide how to go on (round limit).")
                self._log(f"round limit: {findings}")
                return
        self._set("calisiyor", "analiz", "correction round: the agent is fixing the spec")
        prior = "\n".join((self.analysis or {}).get("gorsel_bulgular") or [])
        if structural:
            r = self._agent("image-analyst", self._t("structural", findings=findings,
                                                     spec=json.dumps(self.spec, ensure_ascii=False)),
                            llm.ANALYST_SCHEMA, resume=self.analyst_session)
            self._check_reads(r["output"])
            if not isinstance(r["output"].get("spec"), dict):
                raise RunError("the agent returned no corrected spec; see the log")
            path, sfx, report, problems = save_spec.save(r["output"]["spec"], self.parca, self.out_root)
            if not path:
                raise RunError(f"the corrected spec is invalid: {[e.code for e in report.errors] + problems}")
            self._accept_spec(path, sfx, r["output"])
            return
        prompt = self._t("values", findings=findings, prior=prior, path=rel(self.spec_path),
                         spec=json.dumps(self.spec, ensure_ascii=False))
        r = self._agent("image-analyst", prompt, llm.CHANGES_SCHEMA, resume=self.analyst_session)
        self._check_reads(r["output"])
        if not isinstance(r["output"].get("degisiklikler"), dict):
            # 11-25 (Sonnet): another answer shape than asked; a full spec is taken as one, else ask once more
            if isinstance(r["output"].get("spec"), dict):
                self._log("the agent returned a full spec instead of a change list; validating it as a spec")
                path, sfx, report, problems = save_spec.save(r["output"]["spec"], self.parca, self.out_root)
                if not path:
                    raise RunError(f"the corrected spec is invalid: {[e.code for e in report.errors] + problems}")
                self._accept_spec(path, sfx, r["output"])
                return
            r = self._agent("image-analyst", self._t("changes_again"), llm.CHANGES_SCHEMA, resume=self.analyst_session)
            self._check_reads(r["output"])
            if not isinstance(r["output"].get("degisiklikler"), dict):
                raise RunError("the agent did not return a change list twice; see the log (try the run with Opus)")
        log, stale = self._save_changes(r["output"]["degisiklikler"], "correction round")
        if not log:   # 11-28: the agent finds nothing to change -> rebuilding the same spec would repeat the error
            self._log(f"stopped: the correction round changed nothing ({findings.splitlines()[0][:200]})")
            self._export_anyway("the agent found nothing to change in the spec for these findings (they look "
                                "builder- or verification-side)")
            return
        if stale:
            self._log(f"warning: these descriptions may still quote an old value: {stale}")
        with self.lock:
            self.analysis = dict(self.analysis or {}, **{k: r["output"].get(k) for k in ("ozet", "notlar")
                                                       if r["output"].get(k)})
            if r["output"].get("edit_test"):
                self.analysis["edit_test"] = r["output"]["edit_test"]
        self._open_gate(changes=log)
