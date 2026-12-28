"""Self-contained result card. No session or upload credentials go to the renderer."""

import json
from pathlib import Path

from card_delivery import card_css, card_delivery, card_script, open_card


def render(data, directory):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    studio = Path(__file__).with_name("final_studio")
    template = template.replace("__STUDIO__", studio.with_suffix(".js").read_text(encoding="utf-8"))
    template = template.replace("__STUDIO_CSS__", studio.with_suffix(".css").read_text(encoding="utf-8"))
    payload = (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    with open_card(directory, "final") as f:
        f.write(
            template.replace("__CSS__", card_css())
            .replace("__CORE__", card_script())
            .replace("__DATA__", payload)
        )
    return card_delivery(Path(f.name))
