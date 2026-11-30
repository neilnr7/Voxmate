"""Frozen-build smoke check; no agent requests or desktop actions."""
import importlib
import json
import logging
from services.app_paths import data_dir


def self_test():
    try:
        modules = ["gui.main_window", "agent", "sounddevice", "ctranslate2", "av",
                   "pyttsx3.drivers.sapi5", "pythoncom", "pywintypes", "win32gui",
                   "sentence_transformers", "transformers.models.bert.modeling_bert", "send2trash"]
        for name in modules:
            importlib.import_module(name)
        from silero_vad import load_silero_vad
        from pycaw.utils import AudioDevice
        assert hasattr(AudioDevice, "EndpointVolume"), "Incompatible pycaw API"
        from tools.files import find_file, write_file
        from tools.registry import ToolRegistry
        registry = ToolRegistry()
        registry.register("find_file", find_file)
        assert registry.get_tool_schema("find_file")["function"]["parameters"]["required"] == ["query"]
        assert not write_file("ambiguous-relative-filename.txt", "")['success']
        import torch
        vad = load_silero_vad()
        with torch.inference_mode():
            vad(torch.zeros(512), 16000)
        result = {"ok": True, "torch": torch.__version__, "cuda_required": False,
                  "file_path_policy": "explicit user locations", "recycle_bin_support": True}
        code = 0
    except Exception as error:
        logging.exception("Frozen self-test failed")
        result = {"ok": False, "error": str(error)}
        code = 1
    (data_dir() / "logs" / "self-test.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return code
