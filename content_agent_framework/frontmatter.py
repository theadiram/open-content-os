"""Minimal markdown frontmatter and section parsing helpers."""

from typing import Dict, Mapping, Tuple


def parse_markdown_document(text: str) -> Tuple[Dict[str, object], str]:
    """Parse a markdown document with optional --- frontmatter."""

    if not text.startswith("---\n"):
        return {}, text

    lines = text.splitlines()
    frontmatter_lines = []
    index = 1
    while index < len(lines):
        line = lines[index]
        if line.strip() == "---":
            body = "\n".join(lines[index + 1 :])
            return parse_frontmatter_lines(frontmatter_lines), body
        frontmatter_lines.append(line)
        index += 1

    return {}, text


def parse_frontmatter_lines(lines) -> Dict[str, object]:
    """Parse a very small key:value frontmatter subset."""

    metadata = {}
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, raw_value = line.split(":", 1)
        metadata[key.strip()] = parse_scalar(raw_value.strip())
    return metadata


def parse_scalar(value: str):
    """Parse a scalar or list-ish value from frontmatter."""

    if value == "":
        return ""

    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if value.isdigit():
        return int(value)

    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [parse_scalar(part.strip()) for part in inner.split(",")]

    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]

    return value


def parse_sections(body: str) -> Dict[str, str]:
    """Parse markdown headings into named sections."""

    sections = {}
    current_heading = "_root"
    buffer = []
    in_fenced_code = False

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fenced_code = not in_fenced_code
            buffer.append(line)
            continue
        if not in_fenced_code and stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            sections[current_heading] = "\n".join(buffer).strip()
            current_heading = heading
            buffer = []
            continue
        buffer.append(line)

    sections[current_heading] = "\n".join(buffer).strip()
    return {key: value for key, value in sections.items() if value or key != "_root"}


def render_markdown_document(metadata: Mapping[str, object], sections: Mapping[str, str]) -> str:
    """Render a markdown document from frontmatter metadata and ordered sections."""

    parts = [render_frontmatter(metadata).rstrip(), ""]
    for heading, content in sections.items():
        parts.append("# {0}".format(heading))
        parts.append("")
        parts.append(content.rstrip() if content else "")
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def render_frontmatter(metadata: Mapping[str, object]) -> str:
    """Render the minimal frontmatter subset understood by this framework."""

    lines = ["---"]
    for key, value in metadata.items():
        lines.append("{0}: {1}".format(key, render_scalar(value)))
    lines.append("---")
    return "\n".join(lines)


def render_scalar(value: object) -> str:
    """Render one frontmatter value."""

    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "[{0}]".format(", ".join(render_scalar(item) for item in value))
    text = str(value)
    if text == "":
        return '""'
    if any(char in text for char in [":", "[", "]", "#"]) or text.strip() != text or " " in text:
        return '"{0}"'.format(text.replace('"', '\\"'))
    return text
