"""CSV, Excel and PDF from the same report: {"title", "meta": [(label, value)], "sections": [(name, rows)]}.
Written with the standard library. Text that a spreadsheet would run as a formula is escaped in CSV and stored
as plain text in Excel."""
import csv
import io
import textwrap
import zipfile
from xml.sax.saxutils import escape


def _safe(v):
    return f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" else ("" if v is None else v)


def _table(rows: list) -> list:
    if not rows:
        return [["No data for this selection."]]
    head = list(dict.fromkeys(k for r in rows for k in r))
    return [head] + [[r.get(k) for k in head] for r in rows]


def _lines(report: dict) -> list:
    """Every line of the report as a list of cells."""
    out = [[report["title"]]] + [[k, v] for k, v in report["meta"]]
    for name, rows in report["sections"]:
        out += [[], [name]] + _table(rows)
    return out


def to_csv(report: dict) -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer).writerows([[_safe(c) for c in line] for line in _lines(report)])
    return buffer.getvalue().encode("utf-8-sig")


def _column(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _cell(ref: str, v) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<c r="{ref}"><v>{v}</v></c>'
    text = "".join(ch for ch in str(v) if ch >= " " or ch in "\t\n")
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'


def to_xlsx(report: dict) -> bytes:
    """One sheet for the notes and one per section."""
    sheets = [("About", [[report["title"]]] + [[k, v] for k, v in report["meta"]])]
    for n, (name, rows) in enumerate(report["sections"], 1):
        sheets.append((f"{n} {''.join(c for c in name if c.isalnum() or c == ' ')}"[:31], _table(rows)))
    ns = "http://schemas.openxmlformats.org"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        kind = "application/vnd.openxmlformats-officedocument.spreadsheetml"
        z.writestr("[Content_Types].xml", f'<Types xmlns="{ns}/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}.worksheet+xml"/>'
                             for i in range(1, len(sheets) + 1)) + "</Types>")
        rel = f"{ns}/officeDocument/2006/relationships"
        z.writestr("_rels/.rels", f'<Relationships xmlns="{ns}/package/2006/relationships"><Relationship Id="r1" '
                   f'Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}/spreadsheetml/2006/main" xmlns:r="{rel}"><sheets>'
                   + "".join(f'<sheet name="{escape(name)}" sheetId="{i}" r:id="r{i}"/>'
                             for i, (name, _) in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{ns}/package/2006/relationships">'
                   + "".join(f'<Relationship Id="r{i}" Type="{rel}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in range(1, len(sheets) + 1)) + "</Relationships>")
        for i, (_, table) in enumerate(sheets, 1):
            body = "".join(f'<row r="{r}">' + "".join(_cell(f"{_column(c)}{r}", v) for c, v in enumerate(line, 1))
                           + "</row>" for r, line in enumerate(table, 1))
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       f'<worksheet xmlns="{ns}/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')
    return out.getvalue()


def to_pdf(report: dict) -> bytes:
    """A4 landscape in a fixed-width font, so columns line up. Characters outside Latin-1 become '?'."""
    width = 140
    text = []
    for line in _lines(report):
        if len(line) <= 1:
            text += textwrap.wrap(str(line[0]), width) if line else [""]
            continue
        cells = ["-" if c is None else str(c) for c in line]
        each = max(8, (width - len(cells)) // len(cells))
        if len(cells) == 2:
            text += textwrap.wrap(f"{cells[0]}: {cells[1]}", width, subsequent_indent="    ")
            continue
        wrapped = [textwrap.wrap(c, each) or [""] for c in cells]
        for i in range(max(map(len, wrapped))):
            text.append(" ".join((w[i] if i < len(w) else "").ljust(each) for w in wrapped).rstrip())
    pages = [text[i:i + 55] for i in range(0, len(text), 55)] or [[""]]
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(len(pages)))}] >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"]
    for i, page in enumerate(pages):
        body = "BT /F1 9 Tf 40 560 Td 9.6 TL " + " ".join(
            "({}) Tj T*".format(l.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")) for l in page) + " ET"
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 3 0 R >> >> "
                    f"/Contents {5 + 2 * i} 0 R >>",
                    f"<< /Length {len(body.encode('cp1252', 'replace'))} >>\nstream\n{body}\nendstream"]
    out, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{obj}\nendobj\n".encode("cp1252", "replace")
    table = "".join(f"{o:010d} 00000 n \n" for o in offsets)
    return out + (f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}trailer\n<< /Size {len(objects) + 1} "
                  f"/Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF").encode()
