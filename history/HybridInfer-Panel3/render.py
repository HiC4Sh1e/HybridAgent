"""Render the AscendServeBench question library and report as a standalone HTML file."""

from collections import Counter
from html import escape
import re


_INLINE = re.compile(r"`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*")
_HEADING = re.compile(r"^(#{1,3})\s+(.+)$")
_DIVIDER = re.compile(r":?-+:?")


def _inline(source):
    """Escape HTML, allowing a small set of inline Markdown constructs."""
    parts = []
    pos = 0
    for match in _INLINE.finditer(source):
        parts.append(escape(source[pos:match.start()]))
        code, label, url, bold = match.groups()
        if code:
            parts.append(f"<code>{escape(code)}</code>")
        elif bold:
            parts.append(f"<strong>{escape(bold)}</strong>")
        elif (re.match(r"^https?://", url, re.I) or
              not re.match(r"^(?:[a-z][\w+.-]*:|[/\\]{2})", url, re.I)):
            parts.append(f'<a href="{escape(url)}" target="_blank" '
                         f'rel="noopener noreferrer">{escape(label)}</a>')
        else:
            parts.append(escape(label))
        pos = match.end()
    parts.append(escape(source[pos:]))
    return "".join(parts)


def _cells(line):
    # A pipe inside inline code or preceded by a backslash belongs to the cell.
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith(r"\|"):
        line = line[:-1]
    cells = [""]
    for item in re.findall(r"`[^`]*`|\\\||[^|`\\]+|.", line):
        if item == "|":
            cells.append("")
        else:
            cells[-1] += "|" if item == r"\|" else item
    return [cell.strip() for cell in cells]


def _report(markdown):
    lines = [line.strip() for line in markdown.splitlines()]
    out, toc, paragraph = [], [], []

    def flush():
        if paragraph:
            out.append("<p>" + _inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def table_row(line, tag):
        content = "".join(f"<{tag}>{_inline(cell)}</{tag}>" for cell in _cells(line))
        return f"<tr>{content}</tr>"

    i = 0
    while i < len(lines):
        line = lines[i]
        heading = _HEADING.match(line)
        if not line:
            flush()
        elif heading:
            flush()
            depth = len(heading[1])
            title = _inline(heading[2])
            anchor = f"section-{i}"
            if depth == 2:
                toc.append(f'<a href="#{anchor}">{escape(heading[2].replace("`", ""))}</a>')
            out.append(f'<h{depth} id="{anchor}">{title}</h{depth}>')
        elif line.startswith("- "):
            flush()
            out.append("<ul>")
            while i < len(lines) and lines[i].startswith("- "):
                out.append(f"<li>{_inline(lines[i][2:])}</li>")
                i += 1
            out.append("</ul>")
            continue
        elif ("|" in line and i + 1 < len(lines) and "|" in lines[i + 1] and
              all(_DIVIDER.fullmatch(cell) for cell in _cells(lines[i + 1]))):
            flush()
            out.append('<div class="table-wrap"><table><thead>' + table_row(line, "th")
                       + "</thead><tbody>")
            i += 2
            while i < len(lines) and "|" in lines[i]:
                out.append(table_row(lines[i], "td"))
                i += 1
            out.append("</tbody></table></div>")
            continue
        else:
            paragraph.append(line)
        i += 1
    flush()
    if not any(line.startswith("# ") for line in lines):
        out.insert(0, "<h1>评测报告</h1>")
    return "\n".join(out), "\n".join(toc)


