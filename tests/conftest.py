from __future__ import annotations

import importlib
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]


def load_service_module(service_dir_name: str, module_path: str):
    service_dir = ROOT_DIR / service_dir_name
    sys.path.insert(0, str(service_dir))
    try:
        stale_modules = [name for name in list(sys.modules) if name == "app" or name.startswith("app.")]
        for name in stale_modules:
            sys.modules.pop(name, None)
        return importlib.import_module(module_path)
    finally:
        sys.path.pop(0)

