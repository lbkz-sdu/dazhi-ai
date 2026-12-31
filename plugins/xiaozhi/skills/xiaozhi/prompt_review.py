"""Render the draft snapshot used for image generation as searchable asset cards."""
from html import escape
from pathlib import Path
from string import Template

from card_delivery import card_script, card_css, card_delivery, list_text, open_card

HERE = Path(__file__).resolve().parent
CATEGORIES = {1: "角色", 2: "场景", 3: "道具"}


HEADERS = {
    1: ("角色", "头像生图提示词", "造型生图提示词", "造型图出现的集数"),
    2: ("场景名（一级场景/二级场景/氛围）", "场景生图提示词", "出现集数"),
    3: ("道具名称", "道具生图提示词", "出现集数"),
}


def prompt_content(row):
    text = row["prompt"] or "暂无提示词"
    parts = [list_text(text)]
    refs = "、".join(f'{ref["name"]}的头像' for ref in row["references"])
    parts.append(f'<p class="meta">参考图　{escape(refs or "无")}</p>')
    if not row["ready"]:
        parts.append(f'<p class="meta">{escape(row.get("reason") or "提示词缺失")}</p>')
    return "".join(parts)


def episodes(row):
    return escape("、".join(str(n) for n in row["episode_numbers"]) or "未标注")


def body_cell(content, *, heading=False, span=1):
    tag = "th" if heading else "td"
    scope = (' scope="rowgroup"' if span > 1 else ' scope="row"') if heading else ''
    rowspan = f' rowspan="{span}"' if span > 1 else ''
    return f'<{tag}{scope}{rowspan}>{content}</{tag}>'


def character_body(rows):
    face = next((row for row in rows if row.get("target") != "appearance"), None)
    outfits = [row for row in rows if row.get("target") == "appearance"]
    name = face["name"] if face else outfits[0]["references"][0]["name"]
    span = max(1, len(outfits))
    shared = (body_cell(escape(name), heading=True, span=span)
              + body_cell(prompt_content(face) if face else "本次未选头像", span=span))
    lines = []
    for outfit in outfits:
        prompt = f'<strong>{escape(outfit["name"])}</strong>{prompt_content(outfit)}'
        cells = body_cell(prompt) + body_cell(episodes(outfit))
        lines.append(f'<tr>{shared if not lines else ""}{cells}</tr>')
    if not lines:
        lines.append(f'<tr>{shared}{body_cell("本次无造型")}{body_cell("—")}</tr>')
    return '<tbody>' + ''.join(lines) + '</tbody>'


def category_section(kind, items, panel_id, active):
    title = CATEGORIES[kind]
    groups = {}
    for row in items:
        if row["library_type"] == kind:
            groups.setdefault(row["draft_id"], []).append(row)
    bodies = []
    for rows in groups.values():
        if kind == 1:
            bodies.append(character_body(rows))
        else:
            row = rows[0]
            name = " / ".join(part or "未标注" for part in row["scene_path"]) if kind == 2 else row["name"]
            cells = body_cell(escape(name), heading=True) + body_cell(prompt_content(row)) + body_cell(episodes(row))
            bodies.append(f'<tbody><tr>{cells}</tr></tbody>')
    headers = ''.join(f'<th scope="col">{label}</th>' for label in HEADERS[kind])
    hidden = '' if active else ' hidden'
    return (f'<section id="{panel_id}" data-category="{title}"{hidden}><header class="list-toolbar"><h3>{title} <small>{len(bodies)}</small></h3>'
            f'<label>搜索{title}<input type="search" placeholder="输入{title}名称"></label></header>'
            f'<div class="entries xz-scroll"><table aria-label="{title}生图清单"><thead><tr>{headers}</tr></thead>'
            f'{"".join(bodies)}</table></div><p role="status" class="feedback"></p></section>')


def write_prompt_review(directory, items, kinds, project_name="当前项目"):
    kinds = sorted(set(kinds))
    template = Template((HERE / 'prompt_review.html').read_text(encoding='utf-8'))
    with open_card(directory, 'image-prompt-review') as card:
        root = Path(card.name).stem
        buttons = []
        sections = []
        for index, kind in enumerate(kinds):
            panel_id = f'{root}-{kind}'
            active = index == 0
            sections.append(category_section(kind, items.values(), panel_id, active))
            if len(kinds) > 1:
                buttons.append(f'<button type="button" aria-controls="{panel_id}" '
                               + ('aria-current="page"' if active else '') + f'>{CATEGORIES[kind]}</button>')
        navigation = '<nav class="sidebar" aria-label="图片类别">' + ''.join(buttons) + '</nav>' if buttons else ''
        card.write(template.substitute(css=card_css(), studio=card_script(), root=root, project=escape(project_name), navigation=navigation, sections=''.join(sections),
                                       pager=(HERE / 'cli/list_pager.js').read_text(encoding='utf-8')))
    return card_delivery(card.name)
