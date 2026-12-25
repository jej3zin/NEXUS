"""Strict offline structured formats; return records as inert text."""
import csv
from io import StringIO
from xml.etree import ElementTree as ET

MAX_XML_DEPTH = 32
MAX_XML_NODES = 100_000


def json_records(text, *, load_object, encode_object):
    value = load_object(text)
    objects = value if isinstance(value, list) else [value]
    for item in objects:
        yield encode_object(item)


def csv_records(text, *, encode_object):
    # Fixed comma delimiter and explicit headers. No dialect guessing or evaluation.
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    try:
        header = next(reader, None)
        if not header or any(not name.strip() for name in header) or len(set(header)) != len(header):
            raise ValueError("CSV requires unique nonempty headers")
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"Invalid CSV width at line {reader.line_num}")
            yield encode_object(dict(zip(header, row)))
    except csv.Error as error:
        raise ValueError(f"Invalid CSV at line {reader.line_num}") from error


def xml_records(text):
    # Reject declarations capable of introducing entities before feeding the parser.
    # Only UTF-8 input reaches here; no external fetch or entity resolver is used.
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("XML DTD and entity declarations are forbidden")
    parser = ET.XMLPullParser(events=("start", "end", "comment", "pi", "start-ns"))
    root = None
    depth = nodes = 0
    try:
        for start in range(0, len(text), 4096):
            parser.feed(text[start:start + 4096])
            for event, element in parser.read_events():
                if event in ("comment", "pi", "start-ns"):
                    raise ValueError("XML comments, processing instructions and namespaces are unsupported")
                if event == "start":
                    depth += 1
                    nodes += 1
                    if depth > MAX_XML_DEPTH or nodes > MAX_XML_NODES:
                        raise ValueError("XML complexity limit exceeded")
                    if depth == 1:
                        root = element
                        if element.tag != "records" or element.attrib:
                            raise ValueError("Expected XML <records> root without attributes")
                    elif depth == 2 and element.tag != "record":
                        raise ValueError("Expected XML <record> child")
                else:
                    depth -= 1
        parser.close()
    except ET.ParseError as error:
        raise ValueError("Invalid XML") from error
    if root is None or (root.text or "").strip():
        raise ValueError("XML root must contain records only")
    for element in root:
        if (element.tail or "").strip():
            raise ValueError("XML mixed content outside records")
        element.tail = None
        yield ET.tostring(element, encoding="unicode")
