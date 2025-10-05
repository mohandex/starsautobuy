import json
import os
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_CONFIG = {
    "poll_interval_seconds": 8,
    "filters": [
        {
            "name": "پیش‌فرض",
            "criteria": {
                "model": [],
                "color": [],
                "min_price_stars": 0,
                "max_price_stars": 100,
                "limited_only": False,
                "exclude_sold_out": True,
            },
        }
    ],
    "buy_options": {
        "recipient": "self",
        "hide_name": False,
        "message": "",
    },
}


def load_config(path: str = "config.json") -> Dict[str, Any]:
    if not os.path.exists(path):
        save_config(DEFAULT_CONFIG, path)
        return json.loads(json.dumps(DEFAULT_CONFIG))
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(cfg: Dict[str, Any], path: str = "config.json") -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def _extract_strings_from_document(document) -> List[str]:
    out: List[str] = []
    try:
        attrs = getattr(document, "attributes", []) or []
        for a in attrs:
            for field in ("alt", "title", "file_name", "stickerset", "emoji"):
                v = getattr(a, field, None)
                if isinstance(v, str):
                    out.append(v)
                elif hasattr(v, "title") and isinstance(v.title, str):
                    out.append(v.title)
    except Exception:
        pass
    try:
        if getattr(document, "mime_type", None):
            out.append(document.mime_type)
    except Exception:
        pass
    return out


def infer_model_color_from_document(document) -> Tuple[Optional[str], Optional[str]]:
    texts = _extract_strings_from_document(document)
    text_blob = " ".join(t.lower() for t in texts)
    model: Optional[str] = None
    color: Optional[str] = None

    # simple heuristics
    # model markers
    for marker in ["model", "mdl", "series", "gift", "tg"]:
        if marker in text_blob:
            # take following token as potential model
            idx = text_blob.find(marker)
            chunk = text_blob[idx : idx + 50]
            parts = chunk.split()
            if len(parts) > 1:
                candidate = parts[1].strip("-_:;,.#")
                if candidate and candidate.isascii():
                    model = candidate
                    break

    # color markers
    colors = [
        "red",
        "blue",
        "green",
        "yellow",
        "purple",
        "pink",
        "black",
        "white",
        "orange",
        "silver",
        "gold",
        "cyan",
        "magenta",
        "brown",
        "gray",
    ]
    for c in colors:
        if c in text_blob:
            color = c
            break

    return model, color


def gift_matches_filter(gift, criteria: Dict[str, Any]) -> bool:
    try:
        price = getattr(gift, "stars", None)
        if price is None:
            return False
        min_price = criteria.get("min_price_stars")
        if isinstance(min_price, (int, float)) and price < min_price:
            return False
        max_price = criteria.get("max_price_stars")
        if isinstance(max_price, (int, float)) and price > max_price:
            return False

        if criteria.get("limited_only") and not getattr(gift, "limited", False):
            return False
        if criteria.get("exclude_sold_out") and getattr(gift, "sold_out", False):
            return False

        models = criteria.get("model") or []
        colors = criteria.get("color") or []
        if models or colors:
            m, c = infer_model_color_from_document(getattr(gift, "sticker", None))
            if models and m and m not in models:
                return False
            if colors and c and c not in [col.lower() for col in colors]:
                return False

        return True
    except Exception:
        return False