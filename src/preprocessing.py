"""Text and HTML preprocessing shared with the PhishBust v2 model."""

import re
from html.parser import HTMLParser

HTML_TAG = re.compile(
    r"<\s*/?\s*(?:html|body|head|p|div|br|a|span|table|tr|td|li|ul|ol|h[1-6]|b|i|strong|em|font|img|script|style)(?=\s|/?>)",
    re.I,
)
BLOCK_TAGS = set("html body p div br table tr td li ul ol h1 h2 h3 h4 h5 h6".split())
HIDDEN_TAGS = {"script", "style", "head"}
LINK_TARGET = re.compile(r"(?:https?://|mailto:|//|www\.)\S+", re.I)
ANGLE_VALUE = re.compile(r"<(?:https?://[^\s<>]+|[^\s<>@]+@[^\s<>@]+)>", re.I)
MISSING_SUBJECTS = {"n/a", "null", "none", "nan", "unknown", "-"}


class EmailHTML(HTMLParser):
    """Collect visible message text and web/mail link targets without rendering HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = None
        self.href = None
        self.anchor_start = 0

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            return
        if tag in HIDDEN_TAGS:
            self.hidden = tag
            return
        if tag in BLOCK_TAGS:
            self.parts.append(" ")
        original = self.get_starttag_text()
        if ANGLE_VALUE.fullmatch(original):
            self.parts.append(original)
        if tag == "a":
            self.finish_anchor()
            self.href = (dict(attrs).get("href") or "").strip()
            self.anchor_start = len(self.parts)

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden:
                self.hidden = None
            return
        if tag == "a":
            self.finish_anchor()
        if tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def finish_anchor(self):
        if self.href and LINK_TARGET.fullmatch(self.href):
            visible = "".join(self.parts[self.anchor_start:]).strip()
            if visible != self.href:
                self.parts.append(f" {self.href} ")
        self.href = None


def clean_text(text):
    text = text or ""
    if HTML_TAG.search(text):
        parser = EmailHTML()
        parser.feed(text)
        parser.close()
        parser.finish_anchor()
        text = "".join(parser.parts)
    return " ".join(text.split())
