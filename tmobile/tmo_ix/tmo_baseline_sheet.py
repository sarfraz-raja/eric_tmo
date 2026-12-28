"""
LTE baseline parameters from the DB Update workbook sheets 'condition_defination' + 'condition_parameters'.

16-Dec-2026 | Asked by: Sarfraz A. Raja / Sawan Gupta (UST) | Changed by: Vinay Gupta
Flow (Sir's logic):
  1. Take a (condition, moc) row from condition_parameters.
  2. Use it only if the same (condition, moc) is present in condition_defination.
  3. If the condition is true for this node / cell, the (MO, parameter_name, parameter_value) item is used.
     Items are written as MOS lines ('set <MO> <parameter> <value>') and run by lte_09_BaseLine_xml on the node model
     after the lte_09 MOS, so the sheet value replaces the hardcoded baseline value in the lte_09 XML only.
Conditions are used as written in Sawan's sheet. Each condition name needs a check here (COND_* below);
a condition that is not known / not clear is skipped and listed in the DB Update log (see check_rows).
No sheet uploaded for the software -> no items -> lte_09 XML = lte_09 MOS. lte_09_BaseLine (MOS) is not changed.
ON / OFF: key 'baseline_sheet' in test_features.py ('test' = only sidebar Test Script tab, 'main' = all jobs, 'off').
"""
import json
import re
from tmobile.models import BaselineCondition, BaselineParameter
from .test_features import is_on

# Markets (same lists as lte_09_BaseLine RlfProfile / lbActivationThreshold blocks)
WEST = ['ElPaso', 'Albuquerque', 'Boise', 'Draper', 'Bothell', 'ElMonte', 'Escondido', 'Fresno', 'Irvine', 'LasVegas', 'Riverside',
        'SanFrancisco', 'SantaClara', 'SimiValley', 'Stockton', 'Torrance', 'Vegas', 'WestOakland', 'WestSacramento', 'Hawaii']
NE = ['Syosset', 'Wayne', 'Bloomfield', 'Syosset_LI', 'Norton', 'EastProvidence', 'Philadelphia', 'Beltsville', 'Norfolk', 'Salina',
      'Charlotte', 'Norcross']
EXCALIBUR = ['Atlanta', 'Jacksonville', 'Miami', 'Orlando', 'Tampa', 'Excalibur']
LA_LA_NORTH = ['ElMonte', 'Torrance', 'SimiValley']

# ------------------------------------------------------------------------------------------------------------------------
# MO path per moc. 'node' = one MO per node, 'cell' = one MO per EUtranCellFDD/TDD ({ct} = FDD/TDD, {cell} = cell name),
# {id} = MO id taken from the condition (PmFlexCounterFilter, QciProfile*) or from Remark (FeatureState CXC).
# ------------------------------------------------------------------------------------------------------------------------
CELL = 'ENodeBFunction=1,EUtranCell{ct}={cell}'
MO_PATH = {
    'enodebfunction': ('node', 'ENodeBFunction=1$'),
    'timerprofile': ('node', 'ENodeBFunction=1,TimerProfile=A$'),
    'carrieraggregationfunction': ('node', 'ENodeBFunction=1,CarrierAggregationFunction=1$'),
    'rlfprofile': ('node', 'ENodeBFunction=1,RlfProfile=1$'),
    'anrfunctioneutran': ('node', 'ENodeBFunction=1,AnrFunction=1,AnrFunctionEUtran=1$'),
    'loadbalancingfunction': ('node', 'ENodeBFunction=1,LoadBalancingFunction=1$'),
    'admissioncontrol': ('node', 'ENodeBFunction=1,AdmissionControl=1$'),
    'macconfiguration': ('node', 'ENodeBFunction=1,RadioBearerTable=default,MACConfiguration=1$'),
    'plmninfo': ('node', 'ENodeBFunction=1,PlmnInfo=1$'),
    'termpointtomme': ('node', 'ENodeBFunction=1,TermPointToMme='),
    'externalenodebfunction': ('node', 'ENodeBFunction=1,EUtraNetwork=1,ExternalENodeBFunction='),
    'eutranfrequency': ('node', 'ENodeBFunction=1,EUtraNetwork=1,EUtranFrequency='),
    'pmflexcounterfilter': ('node', 'ENodeBFunction=1,PmFlexCounterFilter={id}$'),
    'qciprofilepredefined': ('node', 'ENodeBFunction=1,QciTable=default,QciProfilePredefined={id}$'),
    'qciprofileoperatordefined': ('node', 'ENodeBFunction=1,QciTable=default,QciProfileOperatorDefined={id}$'),
    'featurestate': ('node', 'SystemFunctions=1,Lm=1,FeatureState={id}$'),
    'eutrancellfdd': ('cell', CELL + '$'),
    'eutrancelltdd': ('cell', CELL + '$'),
    'uemeascontrol': ('cell', CELL + ',UeMeasControl=1$'),
    'reportconfigsearch': ('cell', CELL + ',UeMeasControl=1,ReportConfigSearch=1$'),
    'reportconfigb1gutra': ('cell', CELL + ',UeMeasControl=1,ReportConfigB1GUtra=1$'),
    'reportconfigeutrainterfreqlb': ('cell', CELL + ',UeMeasControl=1,ReportConfigEUtraInterFreqLb=1$'),
    'eutranfreqrelation': ('cell', CELL + ',EUtranFreqRelation='),
    'eutrancellrelation': ('cell', CELL + ',EUtranFreqRelation=.*,EUtranCellRelation='),
    'utrancellrelation': ('cell', CELL + ',UtranFreqRelation=.*,UtranCellRelation='),
    'gutranfreqrelation': ('cell', CELL + ',GUtranFreqRelation='),
    # 24-Dec-2026 | Sawan Gupta (UST): ENodeBFunction rows moved to the right MO (same MO paths as old C21_BaseLine) | Changed by: Vinay Gupta
    # TO REVERT: remove the 5 lines below
    'fm': ('node', 'SystemFunctions=1,Fm=1$'),
    'swm': ('node', 'SystemFunctions=1,SwM=1$'),
    'timesetting': ('node', 'NodeSupport=1,TimeSettings=1$'),
    'timesettings': ('node', 'NodeSupport=1,TimeSettings=1$'),
    'paging': ('node', 'ENodeBFunction=1,Paging=1$'),
}


# ------------------------------------------------------------------------------------------------------------------------
# Conditions. Each returns Cond(node=<bool>, cell=<func(cell)->bool>, mos_if=<MOS if-expression>, mos_filter=<ma filter>, moid=<id>)
# ------------------------------------------------------------------------------------------------------------------------
class Cond:
    def __init__(self, node=True, cell=None, mos_if='', mos_filter='', moid=''):
        self.node, self.cell, self.mos_if, self.mos_filter, self.moid = node, cell or (lambda c: True), mos_if, mos_filter, moid


def _num(val):
    try: return int(float(str(val)))
    except (TypeError, ValueError): return None


def _bw(cell):
    bw = _num(cell.get('dlchannelbandwidth'))
    return bw * 1000 if bw is not None and bw < 100 else bw


def _markets(text): return [_.strip() for _ in text.split(',') if _.strip()]


def get_condition(name: str, ctx: dict):
    """ condition text (as in sheet) -> Cond, or None if not clear / not supported. """
    n = name.strip()
    market, cells = ctx['market'], ctx['cells']
    m = re.match(r'^(.*)_cellid ~ (\S+)$', n)            # <condition>_cellid ~ ^B  -> condition + cell name regex
    if m:
        base = get_condition(m.group(1), ctx)
        if base is None: return None
        rx = m.group(2)
        return Cond(node=base.node, cell=lambda c: base.cell(c) and re.search(rx, str(c.get('postcell'))) is not None)
    if n.lower() == 'baseline': return Cond()
    if n == 'Feature & System Constant': return Cond()
    if n in ['Quad Antenna', 'Optimized Release Control Activation']: return Cond()
    m = re.match(r'^LTE[_ ](FDD|TDD)(?:_(\d+)MHz)?$', n)                  # LTE_FDD, LTE_TDD, LTE_FDD_10MHz
    if m:
        ct, bw = m.group(1), m.group(2)
        return Cond(cell=lambda c: c.get('celltype') == ct and (bw is None or _bw(c) == int(bw) * 1000))
    if n == 'LTE FDD Features': return Cond(cell=lambda c: c.get('celltype') == 'FDD')
    m = re.match(r'^LTE (B\d+(?: or B\d+)*)$', n)                          # LTE B4, LTE B2 or B4  (& / and = not clear)
    if m:
        bands = [_.strip()[1:] for _ in m.group(1).split(' or ')]
        return Cond(cell=lambda c: str(c.get('freqband')) in bands)
    m = re.match(r'^.*Market - (.+)$', n)                                  # Hawaii Market - Hawaii, Market - Charlotte
    if m: return Cond(node=market in _markets(m.group(1)))
    if n == 'West_region': return Cond(node=market in WEST)
    if n == 'NE_region': return Cond(node=market in NE)
    m = re.match(r'^west and excalibur markets_\w+$', n)
    if m: return Cond(node=market in WEST + EXCALIBUR)
    m = re.match(r'^NE markets_\w+$', n)
    if m: return Cond(node=market in NE)
    if n == 'la_la_north_parameter_market': return Cond(node=market in LA_LA_NORTH)
    m = re.match(r'^lbactivationthreshold_for_l600_l700_freq(?:_(qci\d+))?$', n)   # lte_09: run for west & excalibur markets
    if m: return Cond(node=market in WEST + EXCALIBUR, moid=m.group(1) or '')
    m = re.match(r'^(\w+)\$ (\S+)$', n)                                    # freqBand$ ^4$  -> MOS filter on the MO
    if m: return Cond(mos_filter=F'^{m.group(1)}$ {m.group(2)}')
    m = re.search(r'\b(BB\d{4})$', n)                                     # CPRI Compression for BB6648 ($BBType from lte_09 start)
    if m: return Cond(mos_if=F'$BBType ~ {m.group(1)}')
    m = re.match(r'^(\d+)(?:-(\d+))? Cell Support$|^Support for (\d+)-(\d+) cells in single eNodeB$', n)
    if m:
        low = int(m.group(1) or m.group(3))
        low = 4 if m.group(2) is None and m.group(3) is None else low     # '6 Cell Support' -> more than 3 cells
        n_cell = len([_ for _ in cells if _.get('celltype') in ['FDD', 'TDD']])
        return Cond(node=n_cell >= low)
    if n == 'SUPPLEMENTARY DL ONLY CELL Activation':
        return Cond(node=any(str(_.get('isdlonly')).lower() == 'true' for _ in cells))
    if n == 'FeatureState for NbIotCell': return Cond(node=any(_.get('celltype') == 'IOT' for _ in cells))
    if n == 'FeatureState for Category M Access & Category M Connected Mode':
        return Cond(mos_if='$catm1_flag = 1')
    m = re.match(r'^(plmnFilter[\w\[\]$]*)$', n)                          # PmFlexCounterFilter MO id = condition
    if m: return Cond(moid=m.group(1).rstrip('$').replace('plmnFilter01', 'plmnFilter[01]'))
    return None


# ------------------------------------------------------------------------------------------------------------------------
# 24-Dec-2026 | Asked by: Sarfraz A. Raja / Sawan Gupta (UST) - condition logic from column D 'internal' | Changed by: Vinay Gupta
# Column D of condition_defination, e.g.  market in (Irvine, Vegas) && celltype = FDD && (freqBand = 2 || freqBand = 4)
#   operators: = != > >= < <= ~ (regex)  in (a, b)  not in (a, b)   joined by && / || and ( )    'always' = true
#   node     : market, nrOfCells (LTE cells), nrOfNbIotCell
#   cell     : celltype, freqBand, channelBandwidth (5MHz ...), cellId (cell name), isDlOnly  (node MO: true if any LTE cell matches)
#   MOS if   : BBType ($BBType from lte_09), catm1SupportEnabled ($catm1_flag)
#   MO id    : relationId (EUtranFreqRelation id), PmFlexCounterFilter, QciProfilePredefined, QciProfileOperatorDefined
#   MO attr  : <moc>.<attribute> = <value>  (only on the same moc, e.g. EUtranFrequency.freqBand = 4 -> MOS ma filter)
# Anything else -> not supported -> row skipped and listed in the DB Update log. Empty column D -> get_condition() on column B.
# TO REVERT: remove this block and use get_condition(row.condition, ctx) again in check_rows / build_items.
# ------------------------------------------------------------------------------------------------------------------------
_TOK = re.compile(r'\s*(?:(?P<lp>\()|(?P<rp>\))|(?P<and>&&)|(?P<or>\|\|)'
                  r'|(?P<atom>[A-Za-z_][\w.]*\s*(?:not\s+in|in|!=|>=|<=|=|>|<|~)\s*(?:\([^()]*\)|[^()&|]+))'
                  r'|(?P<word>always))', re.I)
_ATOM = re.compile(r'^([A-Za-z_][\w.]*)\s*(not\s+in|in|!=|>=|<=|=|>|<|~)\s*(.*?)\s*$', re.I | re.S)
V_NODE, V_CELL = {'market', 'nrofcells', 'nrofnbiotcell'}, {'celltype', 'freqband', 'channelbandwidth', 'cellid', 'isdlonly'}
V_MOSIF, V_MOID = {'bbtype', 'catm1supportenabled'}, {'relationid', 'pmflexcounterfilter', 'qciprofilepredefined', 'qciprofileoperatordefined'}


def _parse_internal(text: str):
    """ column D text -> tree: ('and'|'or', [..]) / ('atom', var, op, value) / ('true',). Error -> ValueError """
    toks, pos = [], 0
    while pos < len(text):
        if text[pos:].strip() == '': break
        m = _TOK.match(text, pos)
        if m is None or m.end() == pos: raise ValueError(F'can not read "{text[pos:].strip()[:40]}"')
        toks.append((m.lastgroup, m.group(m.lastgroup).strip())); pos = m.end()

    def expr(i, kind='or'):                 # 'or' = list of 'and', 'and' = list of terms
        parts = []
        node, i = (expr(i, 'and') if kind == 'or' else term(i))
        parts.append(node)
        while i < len(toks) and toks[i][0] == kind:
            node, i = (expr(i + 1, 'and') if kind == 'or' else term(i + 1))
            parts.append(node)
        return ((kind, parts) if len(parts) > 1 else parts[0]), i

    def term(i):
        if i >= len(toks): raise ValueError('condition ends too early')
        k, v = toks[i]
        if k == 'lp':
            node, i = expr(i + 1)
            if i >= len(toks) or toks[i][0] != 'rp': raise ValueError('missing )')
            return node, i + 1
        if k == 'word': return ('true',), i + 1
        if k == 'atom':
            a = _ATOM.match(v)
            return ('atom', a.group(1), re.sub(r'\s+', ' ', a.group(2).lower()), a.group(3).strip()), i + 1
        raise ValueError(F'unexpected "{v}"')

    if not toks: return ('true',)
    tree, i = expr(0)
    if i != len(toks): raise ValueError(F'unexpected "{toks[i][1]}"')
    return tree


def _var_kind(var: str, moc: str) -> str:
    v = var.lower()
    if '.' in v: return 'attr' if v.split('.')[0] == moc.lower() else ''
    return 'node' if v in V_NODE else 'cell' if v in V_CELL else 'mosif' if v in V_MOSIF else 'moid' if v in V_MOID else ''


def _kinds(tree, moc) -> set:
    if tree[0] == 'true': return {'node'}
    if tree[0] == 'atom': return {_var_kind(tree[1], moc)}
    return set().union(*[_kinds(_, moc) for _ in tree[1]])


def _list(val: str) -> list: return [_.strip() for _ in val.strip().lstrip('(').rstrip(')').split(',') if _.strip()]


def _mhz(val):
    m = re.match(r'^(\d+(?:\.\d+)?)\s*mhz$', str(val).strip(), re.I)
    return int(float(m.group(1)) * 1000) if m else _num(val)


def _cmp(lhs, op: str, rhs: str) -> bool:
    if op in ['in', 'not in']:
        hit = str(lhs).lower() in [_.lower() for _ in _list(rhs)]
        return hit if op == 'in' else not hit
    if op == '~': return lhs is not None and re.search(rhs, str(lhs)) is not None
    a, b = _num(lhs), _num(rhs)
    if a is None or b is None or not re.match(r'^-?\d+(\.\d+)?$', str(rhs).strip()):
        a, b = str(lhs).strip().lower(), str(rhs).strip().lower()
        if op in ['>', '>=', '<', '<=']: return False
    return {'=': a == b, '!=': a != b, '>': a > b, '>=': a >= b, '<': a < b, '<=': a <= b}[op]


def _eval(tree, value_of) -> bool:
    if tree[0] == 'true': return True
    if tree[0] == 'and': return all(_eval(_, value_of) for _ in tree[1])
    if tree[0] == 'or': return any(_eval(_, value_of) for _ in tree[1])
    _, var, op, val = tree
    lhs, rhs = value_of(var.lower(), val)
    return _cmp(lhs, op, rhs)


def _node_value(ctx):
    lte = [_ for _ in ctx['cells'] if _.get('celltype') in ['FDD', 'TDD']]
    vals = {'market': ctx['market'], 'nrofcells': len(lte), 'nrofnbiotcell': len([_ for _ in ctx['cells'] if _.get('celltype') == 'IOT'])}
    return lambda var, val: (vals.get(var), val)


def _cell_value(cell, var, val):
    if var == 'celltype': return cell.get('celltype'), val
    if var == 'freqband': return _num(cell.get('freqband')), val
    if var == 'channelbandwidth': return _bw(cell), str(_mhz(val)) if val.strip()[:1] != '(' else val
    if var == 'cellid': return cell.get('postcell'), val
    if var == 'isdlonly': return str(cell.get('isdlonly')).lower(), val
    return None, val


def _mosif(tree) -> str:
    if tree[0] in ['and', 'or']:
        return (' && ' if tree[0] == 'and' else ' || ').join(_mosif(_) for _ in tree[1])
    _, var, op, val = tree
    if var.lower() == 'bbtype' and op in ['=', '~']: return F'$BBType ~ {val}'
    if var.lower() == 'catm1supportenabled' and op == '=': return '$catm1_flag = 1' if val.lower() == 'true' else '$catm1_flag = 0'
    raise ValueError(F'{var} {op} not supported')


def _moid_rx(tree) -> str:
    if tree[0] != 'atom': raise ValueError('MO id with && / || not supported')
    _, var, op, val = tree
    if op == '=': return re.escape(val)
    if op == 'in': return '(' + '|'.join(re.escape(_) for _ in _list(val)) + ')'
    if op == '!=': return F'(?!{re.escape(val)}$)[^,]+'
    if op == 'not in': return '(?!(' + '|'.join(re.escape(_) for _ in _list(val)) + ')$)[^,]+'
    if op == '~': return val.lstrip('^').rstrip('$')
    raise ValueError(F'{var} {op} not supported')


def get_condition_internal(text: str, ctx: dict, moc: str):
    """ column D text -> (Cond, '') or (None, reason) """
    try:
        tree = _parse_internal(text)
        factors = tree[1] if tree[0] == 'and' else [tree]
        node_f, cell_f, mosif_f, moid_f, attr_f = [], [], [], [], []
        for f in factors:
            kinds = _kinds(f, moc)
            if '' in kinds or len(kinds) != 1:
                bad = sorted({_[1] for _ in _atoms(f) if _var_kind(_[1], moc) == ''})
                return None, (F'not supported in column D: {", ".join(bad)}' if bad else 'column D mixes node / cell / MO id in one ( || )')
            {'node': node_f, 'cell': cell_f, 'mosif': mosif_f, 'moid': moid_f, 'attr': attr_f}[kinds.pop()].append(f)
        if len(moid_f) > 1 or len(attr_f) > 1: return None, 'column D has more than one MO id / attribute check'
        node_ok = all(_eval(f, _node_value(ctx)) for f in node_f)
        cell = (lambda c: all(_eval(f, lambda var, val: _cell_value(c, var, val)) for f in cell_f)) if cell_f else None
        mos_if = ' && '.join(_mosif(f) for f in mosif_f)
        if len(mosif_f) > 1 and '||' in mos_if: return None, 'column D: || in BBType / catm1 check with other checks'
        mos_filter = ''
        if attr_f:
            a = attr_f[0]
            if a[0] != 'atom' or a[2] not in ['=', '~']: return None, F'column D attribute check not supported'
            mos_filter = F'^{a[1].split(".", 1)[1]}$ ^{a[3].lstrip("^").rstrip("$")}$' if a[2] == '=' else F'^{a[1].split(".", 1)[1]}$ {a[3]}'
        moid = _moid_rx(moid_f[0]) if moid_f else ''
        return Cond(node=node_ok, cell=cell, mos_if=mos_if, mos_filter=mos_filter, moid=moid), ''
    except (ValueError, re.error) as e:
        return None, F'column D not clear: {e}'


def _atoms(tree) -> list:
    if tree[0] == 'atom': return [tree]
    if tree[0] == 'true': return []
    return [a for _ in tree[1] for a in _atoms(_)]


def internal_map(software) -> dict:
    """ (condition, moc) -> set of column D texts (non empty) """
    key = lambda c, m: (c.strip().lower(), m.strip().lower())
    out = {}
    for _ in BaselineCondition.objects.filter(software=software):
        txt = (_.internal or '').strip()
        out.setdefault(key(_.condition, _.moc), set())
        if txt and txt.lower() not in ['none', 'nan']: out[key(_.condition, _.moc)].add(txt)
    return out


def row_condition(row, ctx: dict, imap: dict):
    """ condition of a condition_parameters row: column D if filled, else column B name (get_condition). -> (Cond, '') / (None, reason) """
    texts = imap.get((row.condition.strip().lower(), row.moc.strip().lower()), set())
    if len(texts) > 1: return None, 'same condition + moc has different column D in condition_defination'
    if len(texts) == 1: return get_condition_internal(next(iter(texts)), ctx, row.moc.strip())
    cond = get_condition(row.condition, ctx)
    return cond, ('' if cond is not None else 'condition not clear / not supported in code')


# ------------------------------------------------------------------------------------------------------------------------
# 16-Dec-2026 | Sarfraz A. Raja: "go ahead with conditions we have 100% clarity, add others later".
# Rows on hold (sheet value differs from current lte_09 / wrong MO / not confirmed). (condition, moc, parameter or CXC, '*' = all)
# TO RELEASE a row after clarity: remove its line here.
# ------------------------------------------------------------------------------------------------------------------------
HOLD = [
    ('Market - Charlotte', 'FeatureState', '*'),                      # sheet 1, lte_09 0
    ('Washington DC Market - Beltsville', 'FeatureState', '*'),       # sheet 1, lte_09 0
    ('Feature & System Constant', 'featureState', 'CXC4011443'),      # Syosset market feature in common list
    ('Feature & System Constant', 'featureState', 'CXC4011714'),      # Philadelphia market feature in common list
    ('Feature & System Constant', 'featureState', 'CXC4011980'),      # NCAL market feature in common list
    ('Feature & System Constant', 'featureState', 'CXC4012371'),      # Long Island market feature in common list
    ('LTE FDD Features', 'FeatureState', 'CXC4011253'),               # excalibur sets 0
    ('LTE FDD Features', 'FeatureState', 'CXC4011914'),               # excalibur sets 0
    ('LTE FDD Features', 'FeatureState', 'CXC4012034'),               # Long Island market feature
    ('Baseline', 'EUtranCellFDD', 'administrativeState'),             # would unlock all cells
    ('Baseline', 'TermPointToMme', 'administrativeState'),            # would unlock all MME
    ('Baseline', 'EUtranCellFDD', 'additionalPlmnList'),              # default values, not confirmed
    ('Baseline', 'EUtranCellFDD', 'additionalPlmnReservedList'),      # default values, not confirmed
    ('Baseline', 'ENodeBFunction', 'heartbeatInterval'),              # wrong MO (Fm)
    ('Baseline', 'ENodeBFunction', 'fallbackTimer'),                  # wrong MO (SwM)
    ('Baseline', 'ENodeBFunction', 'gpsToUtcLeapSeconds'),            # wrong MO (TimeSettings)
    ('Baseline', 'ENodeBFunction', 'defaultpagingcycle'),             # wrong MO (Paging)
    ('Baseline', 'AdmissionControl', 'preemptInactTimerMin'),         # 4 rows, different values
    ('LTE_FDD', 'UeMeasControl', '*'),                                # lte_09: only Tri-LA B/L/F cells
]


def on_hold(condition: str, moc: str, param: str, remark: str) -> bool:
    cxc = re.search(r'CXC\d+', remark or '')
    for h_cond, h_moc, h_key in HOLD:
        if condition.strip().lower() == h_cond.lower() and moc.strip().lower() == h_moc.lower():
            if h_key == '*' or h_key.lower() == param.strip().lower() or (cxc and cxc.group(0) == h_key): return True
    return False


def bad_value(param: str, value: str, remark: str) -> str:
    """ reason to skip a row, '' if row is OK """
    if param in ['', 'None', 'nan']: return 'parameter_name empty'
    if value in ['', 'None', 'nan']: return 'parameter_value empty'
    if 'confirm' in remark.lower(): return 'remark says value need to confirm'
    if re.search(r'\bto\b', value): return 'value is a range'
    if value.lower() in ['fasle', 'flase', 'ture', 'treu']: return F'typo in value ({value})'
    if '.[' in param: return 'parameter_name format not clear'
    return ''


def _mos(data) -> str:
    """ same format as tmo_xml_base.mos_norm_value: struct -> k=v,k=v ; list of struct -> ';' ; list -> ' ' ; '2 (AUTO)' -> 2 """
    if type(data) is dict: return ','.join(F'{k}={_mos(v)}' for k, v in data.items())
    if type(data) is list:
        if len(data) == 0: return ''
        return (';' if type(data[0]) is dict else ' ').join(_mos(_) for _ in data)
    val = str(data).strip()
    m = re.match(r'^(.*)\s\((.*)\)$', val)
    return m.group(1) if m else val


def mos_value(value: str) -> str:
    """ sheet value -> MOS value: '"1 (UNLOCKED)"' -> 1, '[{"mcc": "310", ...}]' -> mcc=310,mnc=260,mncLength=3 """
    val = value.strip().strip('"')
    if re.match(r'^-?\d+\.0$', val): val = val[:-2]
    if val[:1] in ['[', '{']:
        try: return _mos(json.loads(val))
        except ValueError: return val
    return _mos(val)


def load_rows(software):
    """ condition_parameters rows whose (condition, moc) is present in condition_defination """
    key = lambda c, m: (c.strip().lower(), m.strip().lower())
    defined = set(key(_.condition, _.moc) for _ in BaselineCondition.objects.filter(software=software))
    rows, not_defined = [], []
    for _ in BaselineParameter.objects.filter(software=software).order_by('id'):
        (rows if key(_.condition, _.moc) in defined else not_defined).append(_)
    return rows, not_defined


def target_reason(cond, moc: str) -> str:
    """ 24-Dec-2026 Vinay Gupta: column D checks that can not be put on this MO -> reason, '' if OK. TO REVERT: remove with its calls """
    ldn = (MO_PATH.get(moc.lower()) or ('', ''))[1]
    if cond.mos_filter and cond.mos_if: return 'column D: attribute check together with BBType / catm1 check not supported'
    if cond.moid and '{id}' not in ldn and not ldn.endswith('EUtranFreqRelation='): return F'column D: MO id check not supported on {moc}'
    return ''


def check_rows(software, market='') -> list:
    """ for DB Update log: list of 'skipped' messages """
    ctx = {'market': market, 'cells': []}
    rows, not_defined = load_rows(software)
    msg = [F'not in condition_defination: {_.condition} | {_.moc} | {_.parameter}' for _ in not_defined]
    imap = internal_map(software)  # 24-Dec-2026 Vinay Gupta: column D (internal) first, else column B name. TO REVERT: use get_condition again
    for _ in rows:
        cond, why = row_condition(_, ctx, imap)
        reason = ('on hold (HOLD list)' if on_hold(_.condition, _.moc, _.parameter, _.remark)
                  else why if cond is None
                  else F'moc {_.moc} not supported' if _.moc.strip().lower() not in MO_PATH
                  else target_reason(cond, _.moc.strip())
                  or bad_value(_.parameter.strip(), _.value.strip(), _.remark or '')
                  or ('no CXC in Remark' if _.moc.strip().lower() == 'featurestate' and not re.search(r'CXC\d+', _.remark or '') else '')
                  or ('value empty after conversion' if mos_value(_.value) == '' else ''))
        if reason: msg.append(F'{reason}: {_.condition} | {_.moc} | {_.parameter} = {_.value}')
    return msg


def build_items(obj) -> list:
    """
    obj = script instance (tmo_xml_base) of an eNodeB node.
    One item per (target MO, parameter): dict(condition, moc, mo, param, value (sheet text), mos_val, mos_filter, mos_if)
    'mo' is the MOS MO filter (concrete 'xxx$' or regex). Used by lte_09_BaseLine_xml.
    """
    if not is_on(obj.usid, 'baseline_sheet'): return []
    rows, _ = load_rows(obj.usid.client.software)
    if len(rows) == 0: return []
    cells = [_.to_dict() for _i, _ in obj.df_enb_cell.iterrows()]
    lte_cells = [_ for _ in cells if _.get('celltype') in ['FDD', 'TDD']]
    ctx = {'market': obj.usid.client.mname, 'cells': cells}
    items, done = [], set()
    imap = internal_map(obj.usid.client.software)  # 24-Dec-2026 Vinay Gupta: column D (internal) first, else column B name (get_condition)
    for row in rows:
        moc, param, value, remark = row.moc.strip(), row.parameter.strip(), row.value.strip(), (row.remark or '').strip()
        cond, path = row_condition(row, ctx, imap)[0], MO_PATH.get(moc.lower())
        if on_hold(row.condition, moc, param, remark): continue
        if cond is None or path is None or bad_value(param, value, remark) or not cond.node: continue
        if target_reason(cond, moc): continue
        level, ldn = path
        if moc.lower() == 'featurestate':
            cxc = re.search(r'CXC\d+', remark)
            if cxc is None: continue
            moid, param = cxc.group(0), 'featureState'
        else:
            moid = cond.moid or ('uePowerClassFilter2' if moc.lower() == 'pmflexcounterfilter' else '')
        if '{id}' in ldn and moid == '': continue
        targets = []
        if level == 'node':
            if cond.mos_filter or any(cond.cell(_) for _ in lte_cells) or not lte_cells: targets.append(ldn.format(id=moid))
        else:
            # 24-Dec-2026 Vinay Gupta: column D relationId -> EUtranFreqRelation id regex. TO REVERT: remove this line
            if cond.moid and '{id}' not in ldn and ldn.endswith('EUtranFreqRelation='): ldn = ldn + cond.moid + '$'
            ct_only = moc[-3:].upper() if moc.lower() in ['eutrancellfdd', 'eutrancelltdd'] else None
            if cond.mos_filter: targets.append(ldn.format(ct=ct_only or '[FT]DD', cell='.*'))
            else:
                targets += [ldn.format(ct=_['celltype'], cell=_['postcell']) for _ in lte_cells
                            if cond.cell(_) and (ct_only is None or _['celltype'] == ct_only)]
        val = mos_value(value)
        if val == '': continue
        for mo in targets:
            if (mo, param, val, cond.mos_filter, cond.mos_if) in done: continue
            done.add((mo, param, val, cond.mos_filter, cond.mos_if))
            items.append({'condition': row.condition.strip(), 'moc': moc, 'mo': mo, 'param': param, 'value': value, 'mos_val': val,
                          'mos_filter': cond.mos_filter, 'mos_if': cond.mos_if})
    return items


def mos_lines(obj, items: list = None) -> list:
    """ MOS lines of the baseline sheet items (empty if no sheet data / feature off) """
    items = build_items(obj) if items is None else items
    lines = []
    for it in items:
        mo, param, val = it['mo'], it['param'], it['mos_val']
        if it['mos_filter']:
            lines += ['mr blsheet', F'ma blsheet {mo.rstrip("$")} {it["mos_filter"]}', F'set blsheet {param} {val}', 'mr blsheet']
        elif it['mos_if']: lines += [F'if {it["mos_if"]}', F'   set {mo} {param} {val}', 'fi']
        else: lines.append(F'set {mo} {param} {val}')
    if len(lines) == 0: return []
    head = ['', '####:----------------> Baseline Sheet Parameters (condition_defination / condition_parameters) <----------------:####']
    pre = []
    if any('$catm1_flag' in _ for _ in lines):
        pre = ['$catm1_flag = 0', 'get ENodeBFunction=1,EUtranCellFDD= catm1SupportEnabled true', 'if $nr_of_mos > 0', '    $catm1_flag = 1', 'fi']
    return head + pre + lines + ['', '']
