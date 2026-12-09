"""
XML Compare (07-Dec-2026 | asked by: Sawan Gupta, UST | Changed by: Vinay Gupta)
    XML vs XML  : every MO / parameter of both files
    XML vs dump : only what the XML has, checked against the node dump (DCGK zip, dcg_k.log or dcg_k.log.gz)
Output: Excel (Summary, Differences, All).
Plain python (no Django): reader -> common format {mo: {parameter: value}} -> compare -> Excel,
so the same core can be reused by other tools. Uploads stay in memory; only the selected dcg_k.log is written to a
temp file for the existing parser (common_func.dcgkparse) and deleted right after.
TO REVERT: delete this file, templates/compare_tmobile.html, the compare views/urls in tmobile and the sidebar link.
"""
import io
import os
import re
import gzip
import shutil
import zipfile
import tempfile
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from common_func.dcgkparse import parse_dcg_file
from .csv_xml_convert import ConvertError, xml_to_rows, decode, id_tag, LIST_SEPARATOR

MAX_LOG_BYTES = 1024 * 1024 * 1024  # unzipped dcg_k.log limit (zip bomb guard)
MAX_ZIP_DEPTH = 3
ME_PREFIX = re.compile(r'(^|;)ManagedElement=[^,;]+,')
ENUM = re.compile(r'^-?\d+ \((.*)\)$')
STRUCT_ITEM = re.compile(r'^(\w+)\[\d+\]\.(.+)$')

SAME, ORDER = 'Same', 'Same (order differs)'
DIFF = 'Different'
STATUS_FILL = {DIFF: 'F8D7DA', ORDER: 'FFF3CD'}
OTHER_FILL = 'FFE8CC'


# ------------------------------------------------------------------ readers -> {mo: {parameter: value}}
def mo_key(mo_name: str) -> str:
    """'ManagedElement=X,A=1,B=2' -> 'A=1,B=2' (node name removed, so two nodes can be compared)."""
    parts = mo_name.split(',', 1)
    return parts[1] if len(parts) > 1 else 'ManagedElement'


def norm(val) -> str:
    if val is None: return ''
    if isinstance(val, (list, tuple)): return LIST_SEPARATOR.join(norm(_) for _ in val)
    val = str(val).strip()
    m = ENUM.match(val)  # DCGK enum '2 (MODE2)' -> 'MODE2'
    if m: val = m.group(1).strip()
    return ME_PREFIX.sub(r'\1', val)


def merge_struct_list(attrs: dict) -> dict:
    """'sNSSAIList[0].sd'=1000, 'sNSSAIList[1].sd'=1001 -> 'sNSSAIList.sd'='1000;1001' (same key for 1 or n elements)."""
    out = {}
    for k, v in attrs.items():
        m = STRUCT_ITEM.match(k)
        key = F'{m.group(1)}.{m.group(2)}' if m else k
        out[key] = F'{out[key]}{LIST_SEPARATOR}{v}' if m and key in out else v
    return out


def read_xml(text: str):
    """NETCONF XML -> (node, {mo: {para: value}}, deleted mos). Later rpc wins for the same MO / parameter."""
    mos, deleted, node = {}, set(), ''
    for r_node, _, mo_name, op, para, val in xml_to_rows(text):
        node = node or r_node
        key = mo_key(mo_name)
        if op == 'del':
            deleted.add(key)
            mos.pop(key, None)
            continue
        deleted.discard(key)
        attrs = mos.setdefault(key, {})
        if para == id_tag(mo_name.rsplit(',', 1)[-1].split('=')[0]): continue
        attrs[para] = norm(val.split(LIST_SEPARATOR)) if LIST_SEPARATOR in val else norm(val)
    return node, {k: merge_struct_list(v) for k, v in mos.items()}, deleted


def flat_dump(name, val):
    if isinstance(val, dict): return [(F'{name}.{k}', norm(v)) for k, v in val.items()]
    if isinstance(val, list) and val and all(isinstance(_, dict) for _ in val):
        if len(val) == 1: return flat_dump(name, val[0])
        return [p for i, v in enumerate(val) for p in flat_dump(F'{name}[{i}]', v)]
    return [(name, norm(val))]


def dump_logs(data: bytes, name: str, depth=0):
    """[(file_name, get_bytes, is_gz)] for every dcg_k log in the upload (zip in zip supported)."""
    low = name.lower()
    if low.endswith('dcg_k.log.gz') or low.endswith('.gz'): return [(name, lambda: data, True)]
    if low.endswith('.log') or low.endswith('.txt'): return [(name, lambda: data, False)]
    if not zipfile.is_zipfile(io.BytesIO(data)): raise ConvertError('Dump must be a DCGK zip, dcg_k.log or dcg_k.log.gz')
    out, zf = [], zipfile.ZipFile(io.BytesIO(data))
    for info in zf.infolist():
        base = os.path.basename(info.filename)
        if base.endswith('dcg_k.log.gz') or base.endswith('dcg_k.log'):
            out.append((base, (lambda i=info: zf.read(i)), base.endswith('.gz')))
        elif base.lower().endswith('.zip') and depth < MAX_ZIP_DEPTH:
            out += dump_logs(zf.read(info), base, depth + 1)
    return out


def read_dump(data: bytes, name: str, node: str):
    """Node dump -> (site, {mo: {para: value}}). The dcg_k log of the XML node is used."""
    logs = dump_logs(data, name)
    if not logs: raise ConvertError('No dcg_k.log found in the dump')
    pick = [_ for _ in logs if _[0].startswith(F'{node}_')] if node else []
    if not pick and len(logs) == 1: pick = logs
    if not pick:
        nodes = ', '.join(sorted(_[0].split('_dcg_k')[0] for _ in logs))
        raise ConvertError(F'Node {node} not found in the dump. Nodes in dump: {nodes}')
    _, get_bytes, is_gz = pick[0]
    fd, path = tempfile.mkstemp(suffix='_dcg_k.log')
    try:
        with os.fdopen(fd, 'wb') as out:
            src = gzip.GzipFile(fileobj=io.BytesIO(get_bytes())) if is_gz else io.BytesIO(get_bytes())
            size = 0
            while True:
                block = src.read(1024 * 1024)
                if not block: break
                size += len(block)
                if size > MAX_LOG_BYTES: raise ConvertError('Dump log is too large')
                out.write(block)
        parsed = parse_dcg_file(path)
    except (OSError, EOFError, zipfile.BadZipFile) as e:
        raise ConvertError(F'Dump could not be read: {e}')
    finally:
        if os.path.exists(path): os.remove(path)
    if not parsed: raise ConvertError('Dump could not be read (no MeContext / MO found in dcg_k.log)')
    site = next(iter(parsed))
    mos = {}
    for fdn, attrs in parsed[site].items():
        key = mo_key(re.sub(r'^.*?(?=ManagedElement=)', '', fdn))
        moc = key.rsplit(',', 1)[-1].split('=')[0]
        mos[key] = merge_struct_list({p: v for k, val in attrs.items() if k not in ('Proxy ID', id_tag(moc)) for p, v in flat_dump(k, val)})
    return site, mos


# ------------------------------------------------------------------ compare
def same_value(a: str, b: str):
    if a == b: return SAME
    if LIST_SEPARATOR in a and sorted(a.split(LIST_SEPARATOR)) == sorted(b.split(LIST_SEPARATOR)): return ORDER
    return DIFF


def compare(a: dict, a_del: set, b: dict, b_del: set, b_is_dump: bool) -> list:
    """Rows [mo, moc, parameter, value_a, value_b, status]."""
    rows = []
    b_name = 'node' if b_is_dump else 'File B'
    for mo in sorted(set(a) | set(a_del) | (set() if b_is_dump else set(b) | set(b_del))):
        moc = mo.rsplit(',', 1)[-1].split('=')[0]
        if mo in a_del:
            if b_is_dump: rows.append([mo, moc, '', 'delete', 'exists' if mo in b else 'not found', 'Delete: MO in node' if mo in b else 'Delete: MO not in node'])
            elif mo in b_del: rows.append([mo, moc, '', 'delete', 'delete', SAME])
            else: rows.append([mo, moc, '', 'delete', 'exists' if mo in b else 'not found', 'Delete only in File A'])
            continue
        if mo in b_del:
            rows.append([mo, moc, '', 'exists', 'delete', 'Delete only in File B'])
            continue
        if mo not in b:
            rows.append([mo, moc, '', 'exists', 'not found', F'MO not in {b_name}'])
            continue
        if mo not in a:
            rows.append([mo, moc, '', 'not found', 'exists', 'MO not in File A'])
            continue
        paras = list(a[mo]) if b_is_dump else list(dict.fromkeys(list(a[mo]) + list(b[mo])))
        for p in paras:
            if p not in b[mo]: rows.append([mo, moc, p, a[mo][p], '', F'Parameter not in {b_name}'])
            elif p not in a[mo]: rows.append([mo, moc, p, '', b[mo][p], 'Parameter not in File A'])
            else: rows.append([mo, moc, p, a[mo][p], b[mo][p], same_value(a[mo][p], b[mo][p])])
    return rows


# ------------------------------------------------------------------ Excel
def write_sheet(ws, header, rows, status_col=None):
    bold, font = Font(name='Arial', bold=True, color='FFFFFF'), Font(name='Arial', size=10)
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill = bold, PatternFill('solid', fgColor='143B64')
    for r in rows: ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row: c.font = font
        if status_col is not None:
            status = row[status_col].value
            if status != SAME:
                row[status_col].fill = PatternFill('solid', fgColor=STATUS_FILL.get(status, OTHER_FILL))
    ws.freeze_panes = 'A2'
    if rows: ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(header):
        width = max([len(str(h))] + [len(str(r[i])) for r in rows[:2000]])
        ws.column_dimensions[get_column_letter(i + 1)].width = min(max(width + 2, 10), 80)


def to_excel(rows, info: list, a_label: str, b_label: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Summary'
    counts = {}
    for r in rows: counts[r[5]] = counts.get(r[5], 0) + 1
    summary = info + [['', ''], ['Status', 'Rows']] + sorted(([k, v] for k, v in counts.items()), key=lambda _: (_[0] == SAME, _[0]))
    write_sheet(ws, ['Item', 'Value'], summary)
    header = ['MO', 'MO Class', 'Parameter', a_label, b_label, 'Status']
    write_sheet(wb.create_sheet('Differences'), header, [r for r in rows if r[5] != SAME], status_col=5)
    write_sheet(wb.create_sheet('All'), header, rows, status_col=5)
    for c in ws['A']: c.alignment = Alignment(vertical='top')
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def run(a_bytes: bytes, a_name: str, b_bytes: bytes, b_name: str):
    """Returns (xlsx bytes, differences count)."""
    if not a_name.lower().endswith('.xml'): raise ConvertError('File A must be an XML file')
    node, a, a_del = read_xml(decode(a_bytes))
    b_is_dump = not b_name.lower().endswith('.xml')
    if b_is_dump:
        b_node, b = read_dump(b_bytes, b_name, node)
        b_del = set()
    else:
        b_node, b, b_del = read_xml(decode(b_bytes))
    rows = compare(a, a_del, b, b_del, b_is_dump)
    info = [['File A', a_name], ['File B', b_name], ['Compare', 'XML vs node dump' if b_is_dump else 'XML vs XML'],
            ['Node (File A)', node], ['Node (File B)', b_node], ['MOs in File A', len(a) + len(a_del)]]
    if node and b_node and node != b_node: info.append(['Note', 'Node names are different, MOs are matched without ManagedElement'])
    b_label = 'Node value' if b_is_dump else 'File B value'
    differences = sum(1 for r in rows if r[5] != SAME)
    return to_excel(rows, info, 'File A value', b_label), differences
