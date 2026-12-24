"""User settings, loaded from ~/.yapper/config.json (env vars / CLI flags win for a run)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_PATH = Path.home() / ".yapper" / "config.json"
VERSION = 2

MODELS = ("base", "tiny", "cohere-nano", "whisper-gguf", "local-whisper-gguf", "local-whisper-ct2")
PRECISIONS = ("int8", "fp32")
DEVICES = ("auto", "gpu", "cuda", "cpu")


def validate_local_model(model: str, path: str | None) -> str | None:
    if model not in MODELS:
        raise ValueError("unsupported speech model")
    if not model.startswith("local-"):
        return None
    if not isinstance(path, str) or not path.strip():
        raise ValueError("choose a local model file or folder")
    selected = Path(path).expanduser().resolve()
    if model == "local-whisper-ct2":
        if not selected.is_dir() or not all((selected / name).is_file() for name in ("model.bin", "config.json")):
            raise ValueError("choose a CTranslate2 Whisper folder containing model.bin and config.json")
    elif not selected.is_file() or selected.suffix.lower() != ".gguf":
        raise ValueError("choose a GGUF model file")
    else:
        with selected.open("rb") as source:
            if source.read(4) != b"GGUF":
                raise ValueError("the selected file is not a GGUF model")
    return str(selected)


@dataclass
class Config:
    version: int = VERSION
    model: str = "cohere-nano"  # default English speech model
    local_model_path: str | None = None
    precision: str = "int8"    # int8 (small + fast) | fp32 (full precision, larger download)
    device: str = "auto"       # auto/gpu (GPU if available) | cuda | cpu
    beam_size: int = 1
    corrections: dict[str, str] = field(default_factory=dict)
    spelling: dict[str, str] = field(default_factory=dict)
    vocabulary: list[str] = field(default_factory=list)
    developer_mode: bool = False
    voice_send_enabled: bool = False
    api_enabled: bool = False
    api_token: str = ""
    developer_workspace: str | None = None
    developer_terms: dict | None = None  # None uses the bundled terminology pack
    cleanup_enabled: bool = True
    cleanup_device: str = "cpu"
    benchmark_pending: bool = False
    cleanup_tone: str = "semi-formal"
    cleanup_structure: str = "lists"
    cleanup_context: str = "general"
    cpu_threads: int = 0       # 0 = auto
    sample_rate: int = 16000
    input_device: dict | None = None  # {name, hostapi}; None follows the system default

    hotkey: str = "ctrl_l"     # push-to-talk key (pynput name)
    handsfree_hotkey: str = "double_ctrl_l"  # optional click-to-toggle shortcut
    shortcuts: dict | None = None  # independent lists of hold, toggle and Enter bindings
    min_seconds: float = 0.35  # ignore taps shorter than this
    postroll_s: float = 0.4    # keep capturing this long after key release (early-release tail)
    silence_peak: float = 0.004 # reject near-silence while allowing soft speech

    auto_paste: bool = True
    trailing_space: bool = True
    restore_clipboard: bool = False  # legacy setting; transcripts now stay available on clipboard

    mascot: bool = True
    size: str = "small"        # small | medium | large
    pos: list | None = None    # saved mascot corner after dragging
    done_hold_ms: int = 1000

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        data = {}
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text("utf-8"))
                if data.get("version", 1) < VERSION:      # v1 file: its model/device no longer apply
                    for k in ("model", "device", "version"):
                        data.pop(k, None)
                for k, v in data.items():
                    if hasattr(cfg, k):
                        setattr(cfg, k, v)
            except Exception as e:
                print(f"[config] ignoring bad {CONFIG_PATH}: {e}")
        cfg.model = os.environ.get("YAPPER_MODEL", cfg.model)
        if cfg.model in ("moonshine", "local-moonshine"):
            cfg.model = "cohere-nano"
            cfg.local_model_path = None
        cfg.precision = os.environ.get("YAPPER_PRECISION", cfg.precision)
        cfg.device = os.environ.get("YAPPER_DEVICE", cfg.device)
        if os.environ.get("YAPPER_CLEANUP") in ("0", "1"):
            cfg.cleanup_enabled = os.environ["YAPPER_CLEANUP"] == "1"
        for name, allowed, default in (("model", MODELS, "cohere-nano"), ("precision", PRECISIONS, "int8"),
                                       ("device", DEVICES, "auto")):
            if getattr(cfg, name) not in allowed:
                print(f"[config] unknown {name} {getattr(cfg, name)!r}; using {default!r}")
                setattr(cfg, name, default)
        if "cleanup_structure" not in data:
            cfg.cleanup_tone = {"auto": "semi-formal", "very casual": "casual", "casual": "semi-casual"}.get(cfg.cleanup_tone, cfg.cleanup_tone)
        if cfg.cleanup_tone not in ("casual", "semi-casual", "semi-formal", "formal"):
            cfg.cleanup_tone = "semi-formal"
        if cfg.cleanup_structure not in ("prose", "lists"):
            cfg.cleanup_structure = "lists"
        cfg.cleanup_context = "general"
        from .developer import normalize_pack
        if cfg.developer_terms is not None:
            try:
                cfg.developer_terms = normalize_pack(cfg.developer_terms)
            except ValueError:
                cfg.developer_terms = None
        cfg.developer_mode = cfg.developer_mode is True
        cfg.voice_send_enabled = cfg.voice_send_enabled is True
        cfg.api_enabled = cfg.api_enabled is True
        if not isinstance(cfg.api_token, str) or len(cfg.api_token) < 32:
            cfg.api_token = ""
        if not isinstance(cfg.developer_workspace, str):
            cfg.developer_workspace = None
        if cfg.cleanup_device not in ("cpu", "gpu"):
            cfg.cleanup_device = "cpu"
        if cfg.model.startswith("local-"):
            try:
                cfg.local_model_path = validate_local_model(cfg.model, cfg.local_model_path)
            except ValueError as exc:
                print(f"[config] {exc}; using Cohere Nano")
                cfg.model = "cohere-nano"
                cfg.local_model_path = None
        return cfg

    @property
    def cleanup_available(self) -> bool:
        return self.model not in ("tiny", "base", "local-whisper-ct2")

    @property
    def use_cleanup(self) -> bool:
        return self.cleanup_available and self.cleanup_enabled

    def save(self, *keys: str) -> None:
        """Persist only the given settings (so one-off CLI flags never get saved)."""
        data = {}
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text("utf-8"))
            except Exception:
                data = {}
        if data.get("version", 1) < VERSION:
            data = {k: v for k, v in data.items() if k not in ("model", "device")}
        data.update({k: getattr(self, k) for k in keys}, version=VERSION)
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(data, indent=2), "utf-8")
