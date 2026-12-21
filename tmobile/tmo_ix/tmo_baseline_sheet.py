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


def check_rows(software, market='') -> list:
    """ for DB Update log: list of 'skipped' messages """
    ctx = {'market': market, 'cells': []}
    rows, not_defined = load_rows(software)
    msg = [F'not in condition_defination: {_.condition} | {_.moc} | {_.parameter}' for _ in not_defined]
    for _ in rows:
        reason = ('on hold (HOLD list)' if on_hold(_.condition, _.moc, _.parameter, _.remark)
                  else 'condition not clear / not supported in code' if get_condition(_.condition, ctx) is None
                  else F'moc {_.moc} not supported' if _.moc.strip().lower() not in MO_PATH
                  else bad_value(_.parameter.strip(), _.value.strip(), _.remark or '')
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
    for row in rows:
        moc, param, value, remark = row.moc.strip(), row.parameter.strip(), row.value.strip(), (row.remark or '').strip()
        cond, path = get_condition(row.condition, ctx), MO_PATH.get(moc.lower())
        if on_hold(row.condition, moc, param, remark): continue
        if cond is None or path is None or bad_value(param, value, remark) or not cond.node: continue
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
