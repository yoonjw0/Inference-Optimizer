"""Packaged study chapters and workspace-owned Markdown contributions."""

from hashlib import sha256
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field

Category = Literal["theory", "lab", "record"]
CHAPTERS = Path(__file__).with_name("whitepaper")
MAX_BYTES = 256 * 1024
renderer = MarkdownIt("commonmark", {"html": False, "maxNesting": 24}).enable("table").disable("image")


class Submission(BaseModel):
    category: Category
    markdown: str = Field(min_length=1, max_length=MAX_BYTES)


def chapter(markdown, category, key):
    markdown = markdown.lstrip("\ufeff").replace("\r\n", "\n").strip()
    heading, _, body = markdown.partition("\n")
    title = heading.removeprefix("# ").strip()
    if not heading.startswith("# ") or not title or len(title) > 160 or not body.strip():
        raise ValueError("첫 줄에 '# 제목'(160자 이내), 다음 줄부터 본문을 입력하세요.")
    body = body.strip()
    first = body.splitlines()[0]
    summary = first[:180] if first[0] not in "#|`>*-[" else ""
    return dict(id=key, title=title, category=category, summary=summary, body=body)


def routes(db):
    router = APIRouter(prefix="/api/wiki")
    originals = {
        path.stem: chapter(path.read_text(encoding="utf-8"), path.parent.name, path.stem)
        for path in sorted(CHAPTERS.glob("*/*.md"))
    }
    with db.connection() as conn:
        conn.execute("""create table if not exists wiki_articles (
            id text primary key, category text not null, markdown text not null
        )""")

    @router.get("")
    def catalog(q: str = "", category: Category | None = None):
        terms = q.casefold().split()
        with db.connection() as conn:
            custom = conn.execute("select id, category, markdown from wiki_articles order by rowid desc")
            chapters = [chapter(md, group, key) for key, group, md in custom]
        results = []
        for item in [*chapters, *originals.values()]:
            if category and item["category"] != category:
                continue
            content = (item["title"] + " " + item["body"]).casefold()
            if all(term in content for term in terms):
                results.append({k: v for k, v in item.items() if k != "body"})
        return results

    @router.get("/{key}")
    def read(key: str):
        item = originals.get(key)
        if item is None:
            with db.connection() as conn:
                row = conn.execute("select markdown, category from wiki_articles where id=?", (key,)).fetchone()
            if row is None:
                raise HTTPException(404, "문서를 찾을 수 없어요.")
            item = chapter(*row, key)
        tokens = renderer.parse(item["body"])
        outline = []
        for i, token in enumerate(tokens):
            if token.type == "heading_open" and token.tag == "h2":
                anchor = f"section-{len(outline) + 1}"
                token.attrSet("id", anchor)
                outline.append({"id": anchor, "text": tokens[i + 1].content})
        return dict(id=key, title=item["title"], category=item["category"], outline=outline,
                    html=renderer.renderer.render(tokens, renderer.options, {}))

    @router.post("")
    def publish(data: Submission):
        markdown = data.markdown.lstrip("\ufeff").replace("\r\n", "\n").strip()
        if len(markdown.encode()) > MAX_BYTES:
            raise ValueError("256 KiB 이하의 Markdown 문서를 선택하세요.")
        key = "note-" + sha256((data.category + "\n" + markdown).encode()).hexdigest()
        chapter(markdown, data.category, key)
        with db.connection() as conn:
            conn.execute("insert into wiki_articles values (?, ?, ?) on conflict(id) do nothing",
                         (key, data.category, markdown))
        return {"id": key}

    return router
