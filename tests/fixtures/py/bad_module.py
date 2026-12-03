import asyncio
from typing import Any

import google.generativeai as genai


def load(cfg: Any) -> None:
    try:
        genai.configure(api_key=cfg["key"])
    except:
        pass
    # old_value = compute_legacy(cfg)
    print("loaded")
    loop = asyncio.get_event_loop()
    x = cfg["n"]  # type: ignore
    return loop, x
