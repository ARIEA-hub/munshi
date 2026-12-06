"""Small helpers: UTF-8 everywhere and files always closed, so runs are identical on Windows, macOS and Linux."""
import json


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(obj, path, **kw):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, default=str, **{k: v for k, v in kw.items() if k not in ("indent", "default")})
