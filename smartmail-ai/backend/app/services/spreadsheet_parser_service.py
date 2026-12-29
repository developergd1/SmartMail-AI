"""Hardened Excel (.xlsx, .xls) and CSV spreadsheet parser with column auto-detection."""

import csv
import io
import re
import struct
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from fastapi import status

from app.core.config import get_settings
from app.schemas.campaign import CampaignError, DetectedColumnMapping

ALLOWED_SPREADSHEET_EXTENSIONS = {"csv", "xlsx", "xls"}
ALLOWED_SPREADSHEET_MIMES = {
    "text/csv",
    "application/csv",
    "text/plain",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
}

_MAX_ZIP_DECOMPRESSED_BYTES = 50 * 1024 * 1024
_COL_REF_RE = re.compile(r"^([A-Z]+)")

_EMAIL_HEADER_ALIASES = {
    "email",
    "email address",
    "e-mail",
    "e mail",
    "recipient email",
    "contact email",
    "work email",
    "email id",
    "email_id",
    "mail",
    "primary email",
}
_NAME_HEADER_ALIASES = {
    "name",
    "full name",
    "fullname",
    "recipient name",
    "contact name",
    "first name",
    "person",
}
_COMPANY_HEADER_ALIASES = {
    "company",
    "company name",
    "organization",
    "organisation",
    "org",
    "business",
    "firm",
    "account",
}
_DESIGNATION_HEADER_ALIASES = {
    "designation",
    "title",
    "job title",
    "role",
    "position",
    "department",
}


def sanitize_placeholder_key(raw_header: str) -> str:
    """Convert any spreadsheet header into a safe {{placeholder}} identifier."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", raw_header.strip().lower()).strip("_")
    return cleaned or "field"


def sanitize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection when exporting spreadsheet reports."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _col_letters_to_index(letters: str) -> int:
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _normalize_header_token(header: str) -> str:
    return re.sub(r"[\s_\-]+", " ", header.strip().lower())


def detect_column_mapping(headers: list[str]) -> tuple[DetectedColumnMapping, bool]:
    """Infer standard recipient columns from header names across common variations."""
    email_col: str | None = None
    name_col: str | None = None
    company_col: str | None = None
    designation_col: str | None = None

    for header in headers:
        norm = _normalize_header_token(header)
        if email_col is None and (norm in _EMAIL_HEADER_ALIASES or "email" in norm):
            email_col = header
            continue
        if name_col is None and norm in _NAME_HEADER_ALIASES:
            name_col = header
            continue
        if company_col is None and norm in _COMPANY_HEADER_ALIASES:
            company_col = header
            continue
        if designation_col is None and norm in _DESIGNATION_HEADER_ALIASES:
            designation_col = header

    mapping = DetectedColumnMapping(
        email=email_col,
        name=name_col,
        company=company_col,
        designation=designation_col,
    )
    uncertain = email_col is None
    return mapping, uncertain


def _validate_file_header(filename: str, content_type: str | None, content: bytes) -> str:
    if not filename or "." not in filename:
        raise CampaignError(
            "Unsupported file. Please upload a .xlsx, .xls, or .csv file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="UNSUPPORTED_SPREADSHEET_FORMAT",
        )
    ext = filename.rsplit(".", 1)[-1].lower().strip()
    if ext not in ALLOWED_SPREADSHEET_EXTENSIONS:
        raise CampaignError(
            f"Unsupported spreadsheet format '.{ext}'. Allowed formats: .xlsx, .xls, .csv.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="UNSUPPORTED_SPREADSHEET_FORMAT",
        )
    if not content:
        raise CampaignError(
            "Uploaded spreadsheet file is empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="EMPTY_SPREADSHEET",
        )
    max_bytes = get_settings().campaign_max_import_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise CampaignError(
            f"Spreadsheet exceeds the {get_settings().campaign_max_import_mb} MB limit.",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            error_code="SPREADSHEET_TOO_LARGE",
        )
    if content_type and content_type.split(";")[0].strip().lower() not in ALLOWED_SPREADSHEET_MIMES:
        # Allow minor browser MIME variations if content magic matches format below.
        if ext == "csv" and "spreadsheet" in content_type.lower():
            raise CampaignError(
                "MIME type does not match CSV format.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_MIME_TYPE",
            )
    if ext == "xlsx":
        if not content.startswith(b"PK\x03\x04"):
            raise CampaignError(
                "Invalid .xlsx file structure. File signature mismatch.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_XLSX_CONTENT",
            )
    elif ext == "xls":
        is_ole2 = content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
        stripped = content.lstrip()
        is_xml_xls = stripped.startswith(b"<?xml") or stripped.startswith(b"<Workbook")
        if not (is_ole2 or is_xml_xls):
            raise CampaignError(
                "Invalid .xls file structure. File signature mismatch.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_XLS_CONTENT",
            )
    elif ext == "csv":
        if content.startswith((b"PK\x03\x04", b"%PDF", b"MZ")) or b"\x00" in content[:4096]:
            raise CampaignError(
                "Invalid CSV content detected.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_CSV_CONTENT",
            )
    return ext


def _read_csv_workbook(content: bytes) -> dict[str, list[list[str]]]:
    text: str | None = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise CampaignError(
            "Unable to decode CSV text encoding.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_CSV_ENCODING",
        )
    sample = "\n".join(text.splitlines()[:10])
    dialect: csv.Dialect | type[csv.Dialect] = csv.excel
    if sample.strip():
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect=dialect)
    rows: list[list[str]] = []
    for row in reader:
        if any(cell.strip() for cell in row):
            rows.append([cell.strip() for cell in row])
    return {"Sheet1": rows}


def _safe_zip_read(zf: zipfile.ZipFile, member: str) -> bytes:
    info = zf.getinfo(member)
    if info.file_size > _MAX_ZIP_DECOMPRESSED_BYTES:
        raise CampaignError(
            "Spreadsheet XML entry exceeds safe decompression size limits.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="UNSAFE_SPREADSHEET_SIZE",
        )
    return zf.read(member)


def _read_xlsx_workbook_stdlib(content: bytes) -> dict[str, list[list[str]]]:
    """Pure-Python OOXML .xlsx reader (XXE-safe ElementTree, multi-sheet, shared strings)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise CampaignError(
            "Corrupted .xlsx archive.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_XLSX_CONTENT",
        ) from exc

    with zf:
        total_uncompressed = sum(info.file_size for info in zf.infolist())
        if total_uncompressed > _MAX_ZIP_DECOMPRESSED_BYTES:
            raise CampaignError(
                "Spreadsheet archive exceeds safe expansion limits.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="UNSAFE_SPREADSHEET_SIZE",
            )
        names = set(zf.namelist())
        if "xl/workbook.xml" not in names:
            raise CampaignError(
                "Invalid .xlsx file: missing workbook definition.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_XLSX_CONTENT",
            )

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            sst_root = ET.fromstring(_safe_zip_read(zf, "xl/sharedStrings.xml"))
            for si in sst_root:
                text_parts = [elem.text or "" for elem in si.iter() if elem.tag.endswith("}t") or elem.tag == "t"]
                shared_strings.append("".join(text_parts))

        rels_map: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rels_root = ET.fromstring(_safe_zip_read(zf, "xl/_rels/workbook.xml.rels"))
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if rid and target:
                    clean_target = target.lstrip("/")
                    if not clean_target.startswith("xl/"):
                        clean_target = f"xl/{clean_target}"
                    rels_map[rid] = clean_target

        wb_root = ET.fromstring(_safe_zip_read(zf, "xl/workbook.xml"))
        sheets_dict: dict[str, list[list[str]]] = {}
        sheet_counter = 0
        for elem in wb_root.iter():
            if elem.tag.endswith("}sheet") or elem.tag == "sheet":
                sheet_counter += 1
                sheet_name = elem.attrib.get("name") or f"Sheet{sheet_counter}"
                rid = None
                for k, v in elem.attrib.items():
                    if k.endswith("}id") or k == "r:id":
                        rid = v
                        break
                target_path = rels_map.get(rid or "") or f"xl/worksheets/sheet{sheet_counter}.xml"
                if target_path not in names:
                    continue
                ws_root = ET.fromstring(_safe_zip_read(zf, target_path))
                rows: list[list[str]] = []
                for row_el in ws_root.iter():
                    if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                        continue
                    row_cells: dict[int, str] = {}
                    max_col = -1
                    next_col = 0
                    for c_el in row_el:
                        if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                            continue
                        ref = c_el.attrib.get("r", "")
                        col_match = _COL_REF_RE.match(ref)
                        col_idx = _col_letters_to_index(col_match.group(1)) if col_match else next_col
                        next_col = col_idx + 1
                        max_col = max(max_col, col_idx)
                        c_type = c_el.attrib.get("t", "")
                        val_text = ""
                        if c_type == "inlineStr":
                            parts = [t.text or "" for t in c_el.iter() if t.tag.endswith("}t") or t.tag == "t"]
                            val_text = "".join(parts)
                        else:
                            v_el = next((ch for ch in c_el if ch.tag.endswith("}v") or ch.tag == "v"), None)
                            if v_el is not None and v_el.text is not None:
                                if c_type == "s":
                                    try:
                                        val_text = shared_strings[int(v_el.text)]
                                    except (ValueError, IndexError):
                                        val_text = ""
                                else:
                                    val_text = v_el.text
                        row_cells[col_idx] = val_text.strip()
                    if max_col >= 0:
                        row_list = [row_cells.get(i, "") for i in range(max_col + 1)]
                        if any(row_list):
                            rows.append(row_list)
                sheets_dict[sheet_name] = rows
    if not sheets_dict:
        raise CampaignError(
            "No readable worksheets were found in the .xlsx file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="EMPTY_SPREADSHEET",
        )
    return sheets_dict


def _read_xlsx_workbook(content: bytes) -> dict[str, list[list[str]]]:
    try:
        import openpyxl  # type: ignore

        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            result: dict[str, list[list[str]]] = {}
            for name in wb.sheetnames:
                ws = wb[name]
                rows: list[list[str]] = []
                for row in ws.iter_rows(values_only=True):
                    cleaned = ["" if cell is None else str(cell).strip() for cell in row]
                    if any(cleaned):
                        rows.append(cleaned)
                result[name] = rows
            return result
        finally:
            wb.close()
    except ImportError:
        return _read_xlsx_workbook_stdlib(content)


def _read_xml_xls_workbook(content: bytes) -> dict[str, list[list[str]]]:
    root = ET.fromstring(content)
    sheets: dict[str, list[list[str]]] = {}
    for ws in root.iter():
        if ws.tag.endswith("}Worksheet") or ws.tag == "Worksheet":
            name = next((v for k, v in ws.attrib.items() if k.endswith("Name")), "Sheet1")
            rows: list[list[str]] = []
            for row_el in ws.iter():
                if row_el.tag.endswith("}Row") or row_el.tag == "Row":
                    row_vals: list[str] = []
                    for cell_el in row_el:
                        if cell_el.tag.endswith("}Cell") or cell_el.tag == "Cell":
                            data_el = next((d for d in cell_el if d.tag.endswith("}Data") or d.tag == "Data"), None)
                            row_vals.append((data_el.text or "").strip() if data_el is not None else "")
                    if any(row_vals):
                        rows.append(row_vals)
            sheets[name] = rows
    if not sheets:
        raise CampaignError(
            "Unable to extract worksheets from XML .xls file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_XLS_CONTENT",
        )
    return sheets


def _ole2_extract_stream(content: bytes, target_names: set[str]) -> bytes | None:
    """Minimal pure-Python OLE2/CFBF reader extracting the BIFF Workbook stream."""
    if len(content) < 512 or not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return None
    sector_shift = struct.unpack_from("<H", content, 30)[0]
    sector_size = 1 << sector_shift
    dir_start_sector = struct.unpack_from("<i", content, 48)[0]
    num_fat_sectors = struct.unpack_from("<I", content, 44)[0]
    difat = list(struct.unpack_from("<109i", content, 76))[:num_fat_sectors]
    fat: list[int] = []
    for sec in difat:
        if sec < 0:
            continue
        off = (sec + 1) * sector_size
        if off + sector_size <= len(content):
            fat.extend(struct.unpack_from(f"<{sector_size // 4}i", content, off))

    def read_chain(start: int, expected_size: int | None = None) -> bytes:
        buf = bytearray()
        cur = start
        visited: set[int] = set()
        while cur >= 0 and cur < len(fat) and cur not in visited:
            visited.add(cur)
            off = (cur + 1) * sector_size
            buf.extend(content[off : off + sector_size])
            cur = fat[cur]
        return bytes(buf[:expected_size] if expected_size is not None else buf)

    dir_bytes = read_chain(dir_start_sector)
    for pos in range(0, len(dir_bytes), 128):
        entry = dir_bytes[pos : pos + 128]
        if len(entry) < 128:
            break
        name_len = struct.unpack_from("<H", entry, 64)[0]
        if name_len >= 2:
            raw_name = entry[: min(64, name_len - 2)]
            name = raw_name.decode("utf-16-le", errors="ignore")
            if name in target_names:
                start_sec = struct.unpack_from("<i", entry, 116)[0]
                size = struct.unpack_from("<I", entry, 120)[0]
                return read_chain(start_sec, size)
    return None


def _biff8_unpack_unicode(data: bytes, offset: int) -> tuple[str, int]:
    """Decode a BIFF8 Unicode string (2-byte char count + 1-byte flags)."""
    if offset + 3 > len(data):
        return "", len(data)
    cch = struct.unpack_from("<H", data, offset)[0]
    flags = data[offset + 2]
    pos = offset + 3
    is_utf16 = bool(flags & 0x01)
    has_ext = bool(flags & 0x04)
    has_rich = bool(flags & 0x08)
    rt_runs = struct.unpack_from("<H", data, pos)[0] if has_rich else 0
    if has_rich:
        pos += 2
    ext_len = struct.unpack_from("<I", data, pos)[0] if has_ext else 0
    if has_ext:
        pos += 4
    byte_len = cch * (2 if is_utf16 else 1)
    raw = data[pos : pos + byte_len]
    text = raw.decode("utf-16-le" if is_utf16 else "latin-1", errors="replace")
    pos += byte_len + rt_runs * 4 + ext_len
    return text, pos


def _read_biff8_xls_workbook(content: bytes) -> dict[str, list[list[str]]]:
    stream = _ole2_extract_stream(content, {"Workbook", "Book"})
    if stream is None:
        raise CampaignError(
            "Unable to locate Excel Workbook stream inside .xls file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_XLS_CONTENT",
        )

    pos = 0
    records: list[tuple[int, bytes]] = []
    while pos + 4 <= len(stream):
        rec_id, rec_len = struct.unpack_from("<HH", stream, pos)
        payload = stream[pos + 4 : pos + 4 + rec_len]
        records.append((rec_id, payload))
        pos += 4 + rec_len

    sheets_meta: list[tuple[int, str]] = []
    sst: list[str] = []
    for idx, (rec_id, payload) in enumerate(records):
        if rec_id == 0x0085 and len(payload) >= 8:  # BOUNDSHEET
            bof_off = struct.unpack_from("<I", payload, 0)[0]
            cch = payload[6]
            flags = payload[7]
            is_u16 = bool(flags & 0x01)
            name = payload[8 : 8 + cch * (2 if is_u16 else 1)].decode(
                "utf-16-le" if is_u16 else "latin-1", errors="replace"
            )
            sheets_meta.append((bof_off, name))
        elif rec_id == 0x00FC and len(payload) >= 8:  # SST (possibly followed by CONTINUE 0x003C)
            unique_count = struct.unpack_from("<I", payload, 4)[0]
            sst_buf = bytearray(payload[8:])
            j = idx + 1
            while j < len(records) and records[j][0] == 0x003C:
                sst_buf.extend(records[j][1])
                j += 1
            s_off = 0
            raw_sst = bytes(sst_buf)
            for _ in range(unique_count):
                if s_off >= len(raw_sst):
                    break
                text, s_off = _biff8_unpack_unicode(raw_sst, s_off)
                sst.append(text.strip())

    # Parse worksheet substreams starting at BOF offsets
    result: dict[str, list[list[str]]] = {}
    if not sheets_meta:
        sheets_meta = [(0, "Sheet1")]

    for sheet_idx, (start_off, sheet_name) in enumerate(sheets_meta):
        next_off = sheets_meta[sheet_idx + 1][0] if sheet_idx + 1 < len(sheets_meta) else len(stream)
        cur = start_off
        cells: dict[int, dict[int, str]] = {}
        while cur + 4 <= min(next_off, len(stream)):
            rec_id, rec_len = struct.unpack_from("<HH", stream, cur)
            payload = stream[cur + 4 : cur + 4 + rec_len]
            cur += 4 + rec_len
            if rec_id == 0x00FD and len(payload) >= 10:  # LABELSST
                r, c = struct.unpack_from("<HH", payload, 0)
                sst_idx = struct.unpack_from("<I", payload, 6)[0]
                val = sst[sst_idx] if sst_idx < len(sst) else ""
                cells.setdefault(r, {})[c] = val
            elif rec_id == 0x0204 and len(payload) >= 8:  # LABEL
                r, c = struct.unpack_from("<HH", payload, 0)
                cch = struct.unpack_from("<H", payload, 6)[0]
                val = payload[8 : 8 + cch].decode("latin-1", errors="replace").strip()
                cells.setdefault(r, {})[c] = val
            elif rec_id == 0x0203 and len(payload) >= 14:  # NUMBER
                r, c = struct.unpack_from("<HH", payload, 0)
                num = struct.unpack_from("<d", payload, 6)[0]
                val = str(int(num)) if num.is_integer() else str(num)
                cells.setdefault(r, {})[c] = val
            elif rec_id == 0x000A:  # EOF
                if cells:
                    break
        rows: list[list[str]] = []
        for r_idx in sorted(cells.keys()):
            row_map = cells[r_idx]
            max_c = max(row_map.keys())
            row_vals = [row_map.get(ci, "") for ci in range(max_c + 1)]
            if any(row_vals):
                rows.append(row_vals)
        result[sheet_name] = rows

    if not any(result.values()):
        raise CampaignError(
            "No readable cells were found in the .xls file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="EMPTY_SPREADSHEET",
        )
    return result


def _read_xls_workbook(content: bytes) -> dict[str, list[list[str]]]:
    stripped = content.lstrip()
    if stripped.startswith(b"<?xml") or stripped.startswith(b"<Workbook"):
        return _read_xml_xls_workbook(content)
    try:
        import xlrd  # type: ignore

        wb = xlrd.open_workbook(file_contents=content)
        result: dict[str, list[list[str]]] = {}
        for name in wb.sheet_names():
            sheet = wb.sheet_by_name(name)
            rows: list[list[str]] = []
            for r in range(sheet.nrows):
                row_vals = [str(sheet.cell_value(r, c)).strip() for c in range(sheet.ncols)]
                if any(row_vals):
                    rows.append(row_vals)
            result[name] = rows
        return result
    except ImportError:
        return _read_biff8_xls_workbook(content)


def _extract_headers_and_rows(
    sheets: dict[str, list[list[str]]],
    selected_sheets: list[str] | None,
) -> tuple[list[str], list[str], list[dict[str, str]], dict[str, str]]:
    available = list(sheets.keys())
    if not available:
        raise CampaignError(
            "Uploaded workbook contains no sheets.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="EMPTY_SPREADSHEET",
        )

    chosen = [s for s in (selected_sheets or [available[0]]) if s in sheets]
    if not chosen:
        raise CampaignError(
            "Selected worksheet does not exist in uploaded workbook.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_WORKSHEET",
        )

    headers: list[str] = []
    rows_out: list[dict[str, str]] = []
    max_rows = get_settings().campaign_max_recipients

    for sheet_name in chosen:
        raw_rows = sheets.get(sheet_name) or []
        if not raw_rows:
            continue
        raw_headers = [h.strip() or f"Column_{idx + 1}" for idx, h in enumerate(raw_rows[0])]
        # Deduplicate duplicate column names on the sheet header row
        unique_headers: list[str] = []
        seen_h: dict[str, int] = {}
        for h in raw_headers:
            cnt = seen_h.get(h, 0) + 1
            seen_h[h] = cnt
            unique_headers.append(h if cnt == 1 else f"{h}_{cnt}")

        for h in unique_headers:
            if h not in headers:
                headers.append(h)

        for data_row in raw_rows[1:]:
            record: dict[str, str] = {}
            has_value = False
            for idx, col_name in enumerate(unique_headers):
                val = data_row[idx].strip() if idx < len(data_row) else ""
                if val:
                    has_value = True
                record[col_name] = val
            if has_value:
                rows_out.append(record)
                if len(rows_out) > max_rows:
                    raise CampaignError(
                        f"Recipient import exceeds configured maximum of {max_rows} rows.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                        error_code="TOO_MANY_RECIPIENTS",
                    )

    if not headers or not rows_out:
        raise CampaignError(
            "Selected worksheet contains no recipient rows.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="EMPTY_SPREADSHEET",
        )

    placeholder_map: dict[str, str] = {}
    used_keys: set[str] = set()
    for h in headers:
        base_key = sanitize_placeholder_key(h)
        key = base_key
        suffix = 2
        while key in used_keys:
            key = f"{base_key}_{suffix}"
            suffix += 1
        used_keys.add(key)
        placeholder_map[h] = key

    return chosen, headers, rows_out, placeholder_map


class SpreadsheetParserService:
    """Validates and parses .xlsx, .xls, and .csv recipient spreadsheets."""

    def read_workbook_sheets(
        self,
        *,
        filename: str,
        content_type: str | None,
        content: bytes,
    ) -> tuple[str, dict[str, list[list[str]]]]:
        """Validate spreadsheet container and return `(file_format, sheets_dict)` without row-count caps."""
        ext = _validate_file_header(filename, content_type, content)
        if ext == "csv":
            sheets = _read_csv_workbook(content)
        elif ext == "xlsx":
            sheets = _read_xlsx_workbook(content)
        else:
            sheets = _read_xls_workbook(content)
        return ext, sheets

    def parse_upload(
        self,
        *,
        filename: str,
        content_type: str | None,
        content: bytes,
        selected_sheets: list[str] | None = None,
    ) -> dict[str, Any]:
        ext, sheets = self.read_workbook_sheets(
            filename=filename,
            content_type=content_type,
            content=content,
        )

        return self.build_preview_from_sheets(
            filename=filename,
            file_format=ext,
            sheets=sheets,
            selected_sheets=selected_sheets,
        )

    def build_preview_from_sheets(
        self,
        *,
        filename: str,
        file_format: str,
        sheets: dict[str, list[list[str]]],
        selected_sheets: list[str] | None = None,
    ) -> dict[str, Any]:
        chosen, headers, parsed_rows, placeholder_map = _extract_headers_and_rows(
            sheets,
            selected_sheets,
        )
        mapping, uncertain = detect_column_mapping(headers)
        available_placeholders = list(dict.fromkeys(["name", "email", "company", "designation", *placeholder_map.values()]))
        return {
            "filename": filename,
            "file_format": file_format,
            "sheet_names": list(sheets.keys()),
            "selected_sheets": chosen,
            "sheets": sheets,
            "headers": headers,
            "detected_mapping": mapping,
            "mapping_uncertain": uncertain,
            "placeholder_map": placeholder_map,
            "available_placeholders": available_placeholders,
            "rows": parsed_rows,
            "total_rows": len(parsed_rows),
            "sample_rows": parsed_rows[:10],
        }
