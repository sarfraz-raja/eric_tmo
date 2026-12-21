"""
16-Dec-2026 | Changed by: Vinay Gupta | for lte_09_BaseLine_xml (MOS -> XML)
Node MOM (MSRBS_NODE_MODEL_*.xml.gz from the DCGK / modump zip) -> data types used to write XML values:
  classes : {moc: {'mim': mim, 'sys': systemCreated, 'attrs': {attr: dtype}, 'default': {attr: default}}}
  enums   : {(mim, enum): {'1': 'ACTIVATED', ...}}
  structs : {(mim, struct): {member: dtype}}
  children: {parent moc: [child moc, ...]}
  dtype   : ('enum', (mim, name)) | ('struct', (mim, name)) | ('moref',) | ('bool',) | ('scalar',) ; sequence -> ('seq', dtype)
No MOM in the job (new site, no DCGK) -> stored MOM of the latest software (tmobile/tmo_ix/mom/*.json.gz).
"""
import gzip
import json
import os
import re
from xml.etree import ElementTree

MOM_DIR = os.path.join(os.path.dirname(__file__), 'mom')
DEFAULT_MOM = 'msrbs_node_model_26q3.json.gz'


def _dtype(dt):
    if dt is None: return ('scalar',)
    seq = dt.find('sequence')
    if seq is not None: return ('seq', _dtype(seq))
    for tag, kind in [('enumRef', 'enum'), ('structRef', 'struct')]:
        e = dt.find(tag)
        if e is not None: return (kind, ((e.findtext('mimName') or '').strip(), e.get('name')))
    if dt.find('moRef') is not None: return ('moref',)
    if dt.find('boolean') is not None: return ('bool',)
    return ('scalar',)


def _default(dt):
    if dt is None: return None
    val = dt.find('.//defaultValue')
    return None if val is None else (val.text or '').strip()


def parse_mom(data: bytes) -> dict:
    """ MSRBS node model (gz or plain xml, several <?xml> documents) -> dict """
    try: text = gzip.decompress(data).decode('utf-8', 'ignore')
    except OSError: text = data.decode('utf-8', 'ignore')
    mom = {'classes': {}, 'enums': {}, 'structs': {}, 'children': {}}
    for doc in text.split('<?xml')[1:]:
        doc = re.sub(r'<!DOCTYPE[^>]*>', '', doc[doc.find('?>') + 2:], count=1)
        doc = doc[:doc.rfind('>') + 1]
        try: root = ElementTree.fromstring(doc)
        except ElementTree.ParseError: continue
        for mim in root.iter('mim'):
            mname = mim.get('name')
            for en in mim.iter('enum'):
                mom['enums'][(mname, en.get('name'))] = {(m.findtext('value') or '').strip(): m.get('name') for m in en.findall('enumMember')}
            for st in mim.iter('struct'):
                mom['structs'][(mname, st.get('name'))] = {m.get('name'): _dtype(m) for m in st.findall('structMember')}
            for cls in mim.iter('class'):
                name = cls.get('name')
                if name in mom['classes'] and mom['classes'][name]['mim'] != mname and mname != 'Lrat': continue
                attrs = {a.get('name'): _dtype(a.find('dataType')) for a in cls.findall('attribute')}
                defaults = {a.get('name'): _default(a.find('dataType')) for a in cls.findall('attribute')}
                mom['classes'][name] = {'mim': mname, 'sys': cls.find('systemCreated') is not None, 'attrs': attrs,
                                        'default': {k: v for k, v in defaults.items() if v is not None}}
            for rel in mim.iter('relationship'):
                parent, child = rel.find('containment/parent/hasClass'), rel.find('containment/child/hasClass')
                if parent is not None and child is not None:
                    mom['children'].setdefault(parent.get('name'), []).append(child.get('name'))
    return mom


def to_json(mom: dict) -> dict:
    return {'classes': mom['classes'], 'children': mom['children'],
            'enums': [[k[0], k[1], v] for k, v in mom['enums'].items()],
            'structs': [[k[0], k[1], v] for k, v in mom['structs'].items()]}


def from_json(data: dict) -> dict:
    def dt(v):
        if v[0] in ('enum', 'struct'): return (v[0], tuple(v[1]))
        if v[0] == 'seq': return ('seq', dt(v[1]))
        return (v[0],)
    classes = {k: {**v, 'attrs': {a: dt(t) for a, t in v['attrs'].items()}} for k, v in data['classes'].items()}
    return {'classes': classes, 'children': data['children'],
            'enums': {(m, n): v for m, n, v in data['enums']},
            'structs': {(m, n): {a: dt(t) for a, t in v.items()} for m, n, v in data['structs']}}


def load_mom(usid, node: str) -> dict:
    """ node MOM from the job dump, else stored MOM. Cached on usid. """
    cache = usid.__dict__.setdefault('mom_parsed', {})
    if node in cache: return cache[node]
    mom, data = None, getattr(usid, 'mom_files', {}).get(node)
    if data:
        try: mom = parse_mom(data)
        except Exception as e: usid.log.info(F'{node}: node MOM not read ({e}), stored MOM used')
    if not mom or len(mom['classes']) == 0:
        key = '_stored_'
        if key not in cache:
            with gzip.open(os.path.join(MOM_DIR, DEFAULT_MOM), 'rt', encoding='utf-8') as f: cache[key] = from_json(json.load(f))
        mom = cache[key]
    cache[node] = mom
    return mom
