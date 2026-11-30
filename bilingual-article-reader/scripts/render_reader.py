#!/usr/bin/env python3
"""把经过独立复核的双语稿导出为自包含 HTML。仅依赖 Python 标准库。"""

import argparse
import base64
import binascii
import hashlib
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "reader.html"
ID = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]*\Z")
TAGS = set("strong b em i u s mark span sup sub code a button br".split())
COLOR = re.compile(r"(?:#[0-9a-fA-F]{3,4}|#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?|[a-zA-Z]+|rgba?\([\d.,%\s]+\))\Z")


def require(test, message):
    if not test:
        raise ValueError(message)


def string(obj, key):
    value = obj.get(key)
    require(isinstance(value, str) and value.strip(), f"字段 {key} 需要非空文本")
    return value


def url(value):
    target = urlsplit(value)
    require(target.scheme in ("http", "https") and target.hostname, f"链接需要 HTTP(S) 绝对地址：{value}")
    return value


class Inline(HTMLParser):
    def __init__(self, notes):
        super().__init__(convert_charrefs=True)
        self.notes = notes
        self.used = set()
        self.parts = []
        self.stack = []
        self.visible = []

    def handle_starttag(self, tag, attrs):
        require(tag in TAGS, f"不支持的行内元素 {tag}，请先转换原稿")
        attrs = dict(attrs)
        out = ""
        if tag == "button":
            key = attrs.pop("data-note", None)
            require(key in self.notes and attrs.pop("class", None) == "note", "点注按钮缺少有效的注释 ID")
            require("button" not in self.stack and "a" not in self.stack, "点注不能嵌在链接或按钮中")
            self.used.add(key)
            out = f' class="note" data-note="{key}"'
        elif tag == "a":
            require("button" not in self.stack and "a" not in self.stack, "链接不能嵌在交互元素中")
            out = ' href="' + escape(url(attrs.pop("href", "")), quote=True) + '"'
        if "style" in attrs:
            styles = []
            for item in attrs.pop("style").split(";"):
                if not item.strip():
                    continue
                k, _, v = item.partition(":")
                k, v = k.strip().lower(), v.strip()
                require(k in ("color", "background-color") and COLOR.fullmatch(v), "行内样式仅支持文字颜色与高亮颜色")
                styles.append(f"{k}:{v}")
            out += ' style="' + ";".join(styles) + '"'
        require(not attrs, f"行内元素 {tag} 含未支持的属性")
        self.parts.append(f"<{tag}{out}>")
        if tag != "br":
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "br":
            return
        require(self.stack and self.stack.pop() == tag, f"行内标签未正确配对：{tag}")
        self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        self.visible.append(data)
        self.parts.append(escape(data, quote=False))

    def clean(self, fragment):
        self.feed(fragment)
        self.close()
        require(not self.stack and "".join(self.visible).strip(), "句子为空或行内标记没有闭合")
        return "".join(self.parts)


def embed_image(value, folder):
    if value.startswith("data:"):
        header, _, raw = value.partition(",")
        data = base64.b64decode(raw, validate=True)
    else:
        require(not urlsplit(value).scheme, "图片须先下载到本地")
        data = (folder / value).read_bytes()
        header = ""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "jpeg"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        mime = "gif"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mime = "webp"
    else:
        raise ValueError("图片需要 PNG、JPEG、GIF 或 WebP 格式")
    expected = f"data:image/{mime};base64"
    require(not header or header == expected, "图片数据类型与文件内容不同")
    return expected + "," + base64.b64encode(data).decode("ascii")


def digest(data):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def prepare(doc, folder):
    string(doc, "title")
    for key in ("subtitle", "credit"):
        if key in doc:
            string(doc, key)
    for key in ("source_url", "license_url"):
        if doc.get(key):
            url(doc[key])
    notes = doc.setdefault("notes", {})
    require(isinstance(notes, dict), "notes 需要是以注释 ID 为键的对象")
    for key, note in notes.items():
        require(ID.fullmatch(key), "注释 ID 无效")
        string(note, "title")
        string(note, "body")
    sections = doc.get("sections")
    require(isinstance(sections, list) and sections, "需要至少一个章节")
    ids, units, pending = set(), {}, []
    def identify(item):
        key = string(item, "id")
        require(ID.fullmatch(key) and key not in ids, f"ID 无效或重复：{key}")
        ids.add(key)
        return key

    def bilingual(item):
        used = set()
        for key in ("en", "zh"):
            inline = Inline(notes)
            item[key] = inline.clean(string(item, key))
            used.update(inline.used)
        return used

    def with_notes(keys):
        return {key: notes[key] for key in keys}

    section_children = []
    for sec in sections:
        sid = identify(sec)
        level = sec.get("level", 1)
        require(type(level) is int and 1 <= level <= 6, "章节层级需要是 1 至 6 的整数")
        used_sec = bilingual(sec)
        blocks = sec.get("blocks")
        require(isinstance(blocks, list), f"{sid} 缺少 blocks 列表")
        block_hashes = []
        for block in blocks:
            bid = identify(block)
            used = set()
            kind = block.get("type")
            if kind == "paragraph":
                lines = block.get("sentences")
            elif kind == "figure":
                block["en_src"] = embed_image(string(block, "en_src"), folder)
                string(block, "en_alt")
                string(block, "zh_alt")
                if block.get("status") == "pending":
                    pending.append(bid)
                    block["zh_src"] = ""
                else:
                    require(block.get("status", "ready") == "ready", f"{bid} 图片状态无效")
                    block["zh_src"] = embed_image(string(block, "zh_src"), folder)
                for label in block.get("labels", []):
                    string(label, "en")
                    string(label, "zh")
                lines = block.get("captions", [])
            else:
                raise ValueError(f"{bid} 未知块类型 {kind}")
            require(isinstance(lines, list) and (kind == "figure" or lines), f"{bid} 需要有效的句子列表")
            for sentence in lines:
                identify(sentence)
                used.update(bilingual(sentence))
            units[bid] = digest([block, with_notes(used)])
            block_hashes.append(units[bid])
        section_children.append((sid, level, [level, sec["en"], sec["zh"], with_notes(used_sec), block_hashes]))
    # 从叶到根把直接子章节的最终内容计入父章节复核。
    stack = []
    for sid, level, payload in reversed(section_children):
        children = []
        while stack and stack[-1][0] > level:
            children.append(stack.pop()[1])
        require(payload[-1] or children, f"{sid} 章节没有正文或子章节")
        units[sid] = digest([payload, children])
        stack.append((level, units[sid]))
    return units, pending


class EmbeddedDocument(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.payloads = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        self.active = tag == "script" and fields.get("id") == "reader-data" and fields.get("type") == "application/json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False

    def handle_data(self, data):
        if self.active:
            self.payloads.append(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示用法")
    parser.add_argument("manuscript", type=Path, metavar="输入文件")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--plan", action="store_true", help="打印各段、图、节的复核指纹")
    actions.add_argument("--output", type=Path, metavar="精读.html", help="写入可离线阅读的 HTML")
    actions.add_argument("--extract", type=Path, metavar="可编辑稿.json", help="从已有精读页恢复双语稿和内嵌图片")
    review = parser.add_mutually_exclusive_group()
    review.add_argument("--reviews", type=Path, metavar="复核.json", help="读取独立子代理的真实结论")
    review.add_argument("--draft", action="store_true", help="生成标明待复核的预览")
    args = parser.parse_args()
    source = args.manuscript.read_text(encoding="utf-8")
    if args.extract:
        require(args.extract.resolve() not in (args.manuscript.resolve(), TEMPLATE.resolve()), "提取目标不能覆盖原稿或模板")
        reader = EmbeddedDocument()
        reader.feed(source)
        reader.close()
        require(len(reader.payloads) == 1, "需要由本 Skill 生成的精读 HTML")
        doc = json.loads(reader.payloads[0])
        if doc.pop("_draft", False):
            doc["subtitle"] = doc.get("subtitle", "").removeprefix("待复核草稿").removeprefix(" · ")
            if not doc["subtitle"]:
                doc.pop("subtitle")
        args.extract.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    doc = json.loads(source)
    doc.pop("_draft", None)
    units, pending = prepare(doc, args.manuscript.parent)
    if args.plan:
        print(json.dumps(units, ensure_ascii=False, indent=2))
        return
    if args.draft:
        doc["_draft"] = True
        doc["subtitle"] = "待复核草稿" + (" · " + doc["subtitle"] if doc.get("subtitle") else "")
    else:
        require(args.reviews, "正式导出需要 --reviews；生成预览可用 --draft")
        require(not pending, "以下图片待译：" + "、".join(pending))
        ledger = json.loads(args.reviews.read_text(encoding="utf-8"))
        for key, stamp in units.items():
            record = ledger.get(key, {})
            require(record.get("digest") == stamp and record.get("verdict") == "通过"
                    and isinstance(record.get("reviewer"), str) and record["reviewer"].strip(),
                    f"{key} 尚无此版本的独立复核通过记录")
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count("__READER_DATA__") == 1, "模板缺少唯一的数据插槽")
    payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    protected = {args.manuscript.resolve(), TEMPLATE.resolve()}
    if args.reviews:
        protected.add(args.reviews.resolve())
    require(args.output.resolve() not in protected, "输出不能覆盖输入或模板")
    args.output.write_text(template.replace("__READER_DATA__", payload), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, binascii.Error) as exc:
        sys.exit(f"生成失败：{exc}")
