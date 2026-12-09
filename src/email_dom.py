"""Extract one explicitly marked email fragment using the standard library."""

from dataclasses import dataclass, field
from html.parser import HTMLParser

MARKERS = {
    "subject": "data-email-subject",
    "body": "data-email-body",
    "sender": "data-email-sender",
    "display_name": "data-email-display-name",
    "reply_to": "data-email-reply-to",
}
TEXT_FIELDS = ("subject", "body")
METADATA_FIELDS = ("sender", "display_name", "reply_to")
FIELDS = (*MARKERS, "urls", "links")

VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())
IGNORED_TAGS = frozenset("head script style template noscript iframe object svg".split())
BLOCK_TAGS = frozenset(
    "address blockquote br div h1 h2 h3 h4 h5 h6 hr li ol p pre section table td tr ul".split()
)


@dataclass
class Node:
    tag: str
    attributes: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    hidden: bool = False


class FragmentParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = [Node("")]
        self.marked = {name: [] for name in MARKERS}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        parent = self.stack[-1]
        hidden = (
            parent.hidden or tag in IGNORED_TAGS or "hidden" in attributes
            or (attributes.get("aria-hidden") or "").strip().lower() == "true"
            or any(
                declaration.partition(":")[0].strip() == property_name
                and declaration.partition(":")[2].split("!")[0].strip() == value
                for declaration in (attributes.get("style") or "").lower().split(";")
                for property_name, value in (("display", "none"), ("visibility", "hidden"))
            )
        )
        node = Node(tag, attributes, hidden=hidden)
        if not hidden:
            parent.children.append(node)
            for name, marker in MARKERS.items():
                if marker in attributes:
                    self.marked[name].append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.stack.pop()

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if not self.stack[-1].hidden:
            self.stack[-1].children.append(data)


def contents(root):
    """Walk visible text without recursing into deeply nested email markup."""
    pieces = []
    anchors = []
    stack = [root]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            pieces.append(item)
            continue
        if item.tag in BLOCK_TAGS:
            pieces.append("\n")
            stack.append("\n")
        if item.tag == "a" and (item.attributes.get("href") or "").strip():
            anchors.append(item)
        stack.extend(reversed(item.children))
    return "".join(pieces).strip(), anchors


def empty_data(status="missing"):
    return {
        "subject": "",
        "body": "",
        "sender": None,
        "display_name": None,
        "reply_to": None,
        "urls": [],
        "links": [],
        "field_status": dict.fromkeys(FIELDS, status),
    }


def extract_email_data(dom_html: str) -> dict:
    """Return email data and field availability from a marked HTML fragment."""
    if not isinstance(dom_html, str) or not dom_html.strip():
        return empty_data("could_not_extract")
    parser = FragmentParser()
    try:
        parser.feed(dom_html)
        parser.close()
    except (AssertionError, ValueError):
        return empty_data("could_not_extract")
    if not any(parser.marked.values()):
        return empty_data("could_not_extract")
    if any(len(parser.marked[name]) > 1 for name in TEXT_FIELDS):
        return empty_data("could_not_extract")

    data = empty_data()
    statuses = data["field_status"]
    for name, nodes in parser.marked.items():
        if len(nodes) > 1:
            statuses[name] = "could_not_extract"
        elif nodes:
            value, anchors = contents(nodes[0])
            if value:
                data[name] = value
                statuses[name] = "available"
            if name == "body" and anchors:
                data["links"] = [
                    {"href": anchor.attributes["href"], "text": contents(anchor)[0]}
                    for anchor in anchors
                ]
                data["urls"] = list(dict.fromkeys(link["href"] for link in data["links"]))
                statuses["links"] = statuses["urls"] = "available"
    return data
