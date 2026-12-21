"""
16-Dec-2026 | Asked by: Sarfraz A. Raja | Changed by: Vinay Gupta
MOS (AMOS script) -> XML, used by lte_09_BaseLine_xml.
The MOS lines are run in the tool on the node model (tmo_xml_mos_model), like AMOS runs them on the node:
  pr / get / st / ma / mr / for / if / func / $variables  -> checked on the node model (DCGK + XMLs of this job)
  set / lset / set1x / cr / crn / del                      -> XML operations (merged into edit-config rpcs)
Values are written with the node MOM (tmo_mom): enum number -> name, struct, sequence, MO reference.
Not in XML (logged, kept in the MOS file): scw, bl / deb / acc, wait, cvms ...; and lines under a check that cannot be
decided in the tool (value not known on the model) -> 'not resolved'.
"""
import re
from . import tmo_mom


class _Unknown:
    def __repr__(self): return 'UNKNOWN'

    def __str__(self): return 'UNKNOWN'


UNK = _Unknown()


class _Return(Exception): pass


SET_CMDS = {'set', 'lset', 'set1', 'set1x', 'setm', 'lsetm', 'rset'}
GET_CMDS = {'get', 'lget', 'hget'}
MOS_ONLY = {'scw', 'bl', 'bls', 'deb', 'acc', 'lbl', 'ldeb', 'lbls', 'lacc', 'cvms', 'cvmk', 'wait', 'commit', 'lt', 'l+', 'l-',
            'confbdl+', 'confbdl-', 'confbdl', 'gs', 'gs+', 'gs-', 'alt', 'scg', 'hget', 'lst', 'print', 'pv', 'l', 'unset', 'gsg+',
            'lpr', 'cvls', 'ue', 'lh', 'polu', 'pol', 'cabx', 'cab', 'invxr', 'inv', 'lgf', 'lga', 'lgc', 'pmr'}
INFO_ONLY = {'lt', 'l+', 'l-', 'confbdl+', 'confbdl-', 'confbdl', 'gs', 'gs+', 'gs-', 'alt', 'scg', 'hget', 'lst', 'print', 'pv', 'l',
             'unset', 'gsg+', 'lpr', 'cvls', 'ue', 'lh', 'polu', 'pol', 'cabx', 'cab', 'invxr', 'inv', 'lgf', 'lga', 'lgc', 'pmr'}


class tmo_mos2xml:
    """ mixin for a tmo_xml_mos_model + tmo_xml_base script """
    # 3GPP 36.101 DL EARFCN range per band (EUtranFrequency freqBand is read only, not in XML)
    EARFCN_DL = {2: (600, 1199), 4: (1950, 2399), 5: (2400, 2649), 12: (5010, 5179), 13: (5180, 5279), 14: (5280, 5379),
                 17: (5730, 5849), 25: (8040, 8689), 26: (8690, 9039), 29: (9660, 9769), 30: (9770, 9869), 41: (39650, 41589),
                 46: (46790, 54539), 48: (55240, 56739), 66: (66436, 67335), 71: (68586, 68935)}
    model_initial_dcgk = set()

    # ---------------------------------------------------------------- parse
    @staticmethod
    def mos_clean_lines(script_list: list) -> list:
        out = []
        for n, line in enumerate('\n'.join(str(_) for _ in script_list).split('\n'), 1):
            s = line.strip()
            if s == '' or s.startswith('#') or s.startswith('//'): continue
            s = re.sub(r"^F'func\b", 'func', s)          # lte_09 text: "F'func tri_la_cafreqpriority_market_settings"
            out.append((n, s))
        return out

    def mos_parse(self, lines: list, i: int = 0, stop: tuple = ()) -> tuple:
        body = []
        while i < len(lines):
            n, s = lines[i]
            word = s.split()[0]
            if word in stop or (s.startswith('else') and 'else' in stop): return body, i
            if word == 'if':
                branches, cond, i = [], s[2:].strip(), i + 1
                while True:
                    blk, i = self.mos_parse(lines, i, ('fi', 'else'))
                    branches.append((cond, blk))
                    if i >= len(lines): break
                    s2 = lines[i][1]
                    if s2.split()[0] == 'fi': i += 1; break
                    m = re.match(r'^else\s*if\s+(.*)$|^elseif\s+(.*)$', s2)
                    if m: cond, i = (m.group(1) or m.group(2)).strip(), i + 1; continue
                    cond, i = None, i + 1                 # else
                body.append(('if', n, branches))
            elif word == 'for':
                m = re.match(r'^for\s+\$(\w+)\s+in\s+(.+)$', s)
                blk, i = self.mos_parse(lines, i + 1, ('done',))
                body.append(('for', n, m.group(1) if m else '', m.group(2).strip() if m else '', blk))
                i += 1
            elif word == 'func':
                blk, i = self.mos_parse(lines, i + 1, ('endfunc',))
                body.append(('func', n, s.split()[1] if len(s.split()) > 1 else '', blk))
                i += 1
            elif word == 'crn':
                attrs, i = [], i + 1
                while i < len(lines) and lines[i][1] != 'end':
                    p = lines[i][1].split(None, 1)
                    attrs.append((p[0], p[1] if len(p) > 1 else ''))
                    i += 1
                body.append(('crn', n, s.split(None, 1)[1] if len(s.split()) > 1 else '', attrs))
                i += 1
            elif word in ['fi', 'done', 'endfunc', 'end'] or s.startswith('else'):
                i += 1                                     # stray block end (not opened) -> ignore, like AMOS error
            else:
                body.append(('cmd', n, s))
                i += 1
        return body, i

    # ---------------------------------------------------------------- run
    def mos_init(self, variables: dict) -> None:
        self.mom = tmo_mom.load_mom(self.usid, self.node)
        self.mv, self.groups, self.funcs = {'nr_of_mos': '0', **variables}, {}, {}
        self.shadow, self.args, self.line_prefix = 0, [], ''
        self.not_in_xml, self.not_resolved, self.no_match, self.xml_lines = [], [], [], 0

    def mos_run(self, script_list: list) -> bool:
        """ run MOS lines on the model (state kept between calls). False if the script ends with 'return' (abort). """
        prog, _ = self.mos_parse(self.mos_clean_lines(script_list))
        try: self._exec(prog)
        except _Return: return False
        return True

    def _exec(self, body: list) -> None:
        for st in body:
            kind = st[0]
            if kind == 'if':
                for cond, blk in st[2]:
                    res = True if cond is None else self._cond(cond)
                    if res is True: self._exec(blk); break
                    if res is UNK:
                        self.shadow += 1
                        for _c, _b in st[2]: self._exec(_b)
                        self.shadow -= 1
                        break
            elif kind == 'for': self._for(st)
            elif kind == 'func': self.funcs[st[2]] = st[3]
            elif kind == 'crn': self._crn(st)
            else: self._cmd(st[1], st[2])

    def _for(self, st) -> None:
        _k, n, var, src, blk = st
        if src.startswith('$'):
            arr = self.mv.get(src[1:])
            items = list(arr.keys()) if isinstance(arr, dict) else UNK
        else:
            items = self.groups.get(src, [])
        if items is UNK or self.shadow:
            self.shadow += 1
            self.mv[var] = UNK
            self._exec(blk)
            self.shadow -= 1
            return
        for it in items:
            self.mv[var] = it
            self._exec(blk)

    # ---------------------------------------------------------------- variables / conditions
    def _sub(self, text: str):
        """ replace $var, $arr[key], $1 ; UNK if a used variable is unknown """
        unknown = False

        def rep(m):
            nonlocal unknown
            name, key = m.group(1), m.group(3)
            if name.isdigit():
                idx = int(name) - 1
                if 0 <= idx < len(self.args) and self.args[idx] is not UNK: return self.args[idx]
                unknown = True                            # AMOS splits the value into words, not known in tool
                return ''
            val = self.mv.get(name, UNK)
            if key is not None:
                key = self._sub(key)
                if key is UNK or val is UNK: unknown = True; return ''
                val = val.get(key, '') if isinstance(val, dict) else ''      # not a struct / array -> empty (AMOS)
            if val is UNK: unknown = True; return ''
            return self._str(val)
        out = re.sub(r'\$(\w+)(\[([^\]]*)\])?', rep, text)
        return UNK if unknown else out

    @staticmethod
    def _str(val) -> str:
        if isinstance(val, dict): return ','.join(F'{k}={tmo_mos2xml._str(v)}' for k, v in val.items())
        if isinstance(val, list): return ' '.join(tmo_mos2xml._str(_) for _ in val)
        return str(val)

    def _assign(self, s: str) -> None:
        m = re.match(r'^\$(\w+)(\[(.*?)\])?\s*=\s*(.*)$', s)
        name, key, expr = m.group(1), m.group(3), m.group(4).strip()
        strip_space = False
        fm = re.match(r'^(.*?)\s+-s\s+\\x020\s+-g$', expr)
        if fm: expr, strip_space = fm.group(1), True
        if re.fullmatch(r'\$\w+\[[^\]]*\]|\$\w+', expr):      # keep struct values (productData)
            vm = re.fullmatch(r'\$(\w+)(\[([^\]]*)\])?', expr)
            val = self.mv.get(vm.group(1), UNK)
            if vm.group(3) is not None:
                k = self._sub(vm.group(3))
                val = UNK if (val is UNK or k is UNK) else (val.get(k, '') if isinstance(val, dict) else '')
        else:
            val = self._sub(expr)
        if strip_space and val is not UNK: val = self._str(val).replace(' ', '')
        if self.shadow: val = UNK
        if key is not None:
            k = self._sub(key)
            arr = self.mv.get(name)
            if not isinstance(arr, dict): arr = {}
            if k is UNK: self.mv[name] = UNK; return
            arr[k] = val
            self.mv[name] = arr
        else:
            self.mv[name] = val

    def _cond(self, cond: str):
        ors = []
        for part in re.split(r'\|\|', cond):
            ands = [self._atom(a) for a in re.split(r'&&', part)]
            ors.append(False if False in ands else (UNK if UNK in ands else True))
        return True if True in ors else (UNK if UNK in ors else False)

    def _atom(self, atom: str):
        m = re.match(r'^\s*(.*?)\s*(!~|~|!=|>=|<=|=|>|<)\s*(.*?)\s*$', atom)
        if m is None: return UNK
        lhs, op, rhs = self._sub(m.group(1)), m.group(2), self._sub(m.group(3))
        if lhs is UNK or rhs is UNK: return UNK
        if op in ['~', '!~']:
            try: found = re.search(rhs, lhs) is not None
            except re.error: return UNK
            return found if op == '~' else not found
        try: a, b = float(lhs), float(rhs)
        except ValueError: a, b = lhs, rhs
        if op in ['>', '<', '>=', '<='] and isinstance(a, str): return UNK
        return {'=': a == b, '!=': a != b, '>': a > b, '<': a < b, '>=': a >= b, '<=': a <= b}[op]

    def model_add_system_created(self) -> int:
        """ no DCGK (new site): add system created child MOs (id 1) under the MOs of the model, as the node creates them """
        added, todo = 0, [''] + sorted(self.model_ldns())
        while todo:
            ldn = todo.pop()
            moc = self.moc_of(ldn) if ldn else 'ManagedElement'
            for child in self.mom['children'].get(moc, []):
                if not (self.mom['classes'].get(child) or {}).get('sys'): continue
                if child in ['FeatureState', 'QciProfilePredefined']: continue        # ids not 1
                prefix = (ldn + ',' if ldn else '') + child + '='
                if any(_.startswith(prefix) for _ in self.model): continue
                self.model[prefix + '1'] = self.model.get(prefix + '1') or {}
                todo.append(prefix + '1')
                added += 1
        return added

    # ---------------------------------------------------------------- MO selection
    @staticmethod
    def _rx(flt: str):
        try: return re.compile(flt, re.I)
        except re.error: return None

    def mo_match(self, flt: str) -> list:
        """ AMOS MO filter: regex on the LDN, '^' may anchor at any RDN (^EUtranCellFDD= matches ENodeBFunction=1,EUtranCellFDD=x) """
        rx = self._rx(flt)
        if rx is None: return []
        out = []
        for ldn in self.model_ldns():
            parts = ldn.split(',')
            if any(rx.search(','.join(parts[i:])) for i in range(len(parts))): out.append(ldn)
        return sorted(out)

    def mo_select(self, target: str):
        """ target = group name / MO (from a loop) / filter -> list of LDN or UNK """
        if target in self.groups: return self.groups[target]
        t = self._sub(target)
        if t is UNK: return UNK
        if t in self.groups: return self.groups[t]
        if t in self.model or t in self.model_ldns(): return [t]
        return self.mo_match(t)

    @staticmethod
    def moc_of(ldn: str) -> str: return ldn.split(',')[-1].split('=')[0]

    def mom_attrs(self, moc: str) -> dict: return (self.mom['classes'].get(moc) or {}).get('attrs', {})

    def attr_names(self, ldn: str, attr_rx: str) -> list:
        rx = self._rx(attr_rx)
        names = set(self.mom_attrs(self.moc_of(ldn)).keys()) | set((self.model.get(ldn) or {}).keys())
        return sorted(_ for _ in names if rx is not None and rx.search(_))

    # ---------------------------------------------------------------- values
    def mo_value(self, ldn: str, attr: str):
        """ value on the node model, MOM default for MOs created in this job, CIQ for cells; UNK if not known """
        if attr.lower() == self.moc_of(ldn).lower() + 'id': return ldn.split('=')[-1]     # RDN value
        val = self.get(ldn, attr)
        if val is None:
            val = self.ciq_cell_value(ldn, attr)
        if val is None and attr == 'freqBand' and self.moc_of(ldn) == 'EUtranFrequency':      # read only, from DL EARFCN
            earfcn = str(self.get(ldn, 'arfcnValueEUtranDl') or ldn.split('=')[-1])
            val = next((str(b) for b, (lo, hi) in self.EARFCN_DL.items() if earfcn.isdigit() and lo <= int(earfcn) <= hi), None)
        if val is None and ldn not in self.model_initial_dcgk:                  # MO created in this job: MOM default
            cls = self.mom['classes'].get(self.moc_of(ldn)) or {}
            val = cls.get('default', {}).get(attr)
            if val is None and cls.get('attrs', {}).get(attr, ('',))[0] == 'seq': val = []
        return UNK if val is None else val

    def ciq_cell_value(self, ldn: str, attr: str):
        m = re.search(r'EUtranCell[FT]DD=([^,]+)$', ldn)
        if m is None: return None
        row = self.df_enb_cell.loc[self.df_enb_cell.postcell == m.group(1)]
        if row.shape[0] == 0: return None
        col = {'isdlonly': 'isdlonly', 'dlchannelbandwidth': 'dlchannelbandwidth', 'freqband': 'freqband',
               'earfcnul': 'earfcnul', 'earfcndl': 'earfcndl'}.get(attr.lower())
        if col is None or col not in row.columns: return None
        val = row.iloc[0][col]
        if val is None or str(val) in ['', 'nan', 'None']: return None
        if col == 'isdlonly': return str(val).lower()
        try:
            num = int(float(val))
            return str(num * 1000 if col == 'dlchannelbandwidth' and num < 100 else num)
        except ValueError: return str(val)

    def show_value(self, ldn: str, attr: str, val) -> str:
        """ value as AMOS prints it: enum '1 (ACTIVATED)', struct k=v,k=v, list space separated """
        dt = self.mom_attrs(self.moc_of(ldn)).get(attr, ('scalar',))
        if dt[0] == 'seq': dt = dt[1]
        if dt[0] == 'enum':
            enum = self.mom['enums'].get(dt[1], {})
            def one(v):
                v = re.sub(r'^.*\((\w+)\)$', r'\1', str(v).strip())
                num = v if v in enum else next((k for k, n in enum.items() if n == v), None)
                return F'{num} ({enum[num]})' if num is not None else v
            return ' '.join(one(_) for _ in val) if isinstance(val, list) else one(val)
        return self._str(val)

    def xml_value(self, ldn: str, attr: str, text: str, moc: str = None):
        """ MOS value text -> XML value for the attribute (MOM data type); raises ValueError if enum not known """
        cls = self.mom['classes'].get(moc or self.moc_of(ldn)) or {}
        dt = cls.get('attrs', {}).get(attr) or next((v for k, v in cls.get('attrs', {}).items() if k.lower() == attr.lower()), ('scalar',))
        return self._conv(dt, str(text).strip().strip('"'), attr)

    def _conv(self, dt, text: str, attr: str):
        if dt[0] == 'seq':
            if text in ['', '[]']: return []
            inner = dt[1]
            if inner[0] == 'struct': return [self._conv(inner, _, attr) for _ in text.split(';') if _.strip()]
            sep = r'\s+' if inner[0] == 'moref' else r'[\s,]+'
            return [self._conv(inner, _, attr) for _ in re.split(sep, text.strip()) if _]
        if dt[0] == 'struct':
            members = self.mom['structs'].get(dt[1], {})
            out = {}
            for k, v in self._split_struct(text):
                mdt = members.get(k) or next((d for n, d in members.items() if n.lower() == k.lower()), ('scalar',))
                out[next((n for n in members if n.lower() == k.lower()), k)] = self._conv(mdt, v, k)
            return out
        if dt[0] == 'enum':
            enum = self.mom['enums'].get(dt[1], {})
            m = re.fullmatch(r'-?\d+\s*\((\w+)\)', text)
            if m: return m.group(1)
            if text in enum: return enum[text]
            if text.upper() in enum.values(): return text.upper()
            raise ValueError(F'enum value {text} not in {dt[1][1]} {enum}')
        if dt[0] == 'bool': return text.lower()
        if dt[0] == 'moref':
            ref = re.sub(r'^.*?ManagedElement=[^,]+,', '', text)
            if ref.endswith('=') or ref not in self.model_ldns():               # wrong reference fails the whole rpc
                raise ValueError(F'reference {ref} not on node model')
            return ref
        return text

    @staticmethod
    def _split_struct(text: str) -> list:
        """ 'a=1,bRef=ENodeBFunction=1,X=2,c=3' -> [(a,1),(bRef,ENodeBFunction=1,X=2),(c,3)] (member names start lower case) """
        out, cur = [], None
        for part in text.split(','):
            m = re.match(r'^([a-z]\w*)=(.*)$', part)
            if m: cur = [m.group(1), m.group(2)]; out.append(cur)
            elif cur is not None: cur[1] += ',' + part
        return [tuple(_) for _ in out]

    # ---------------------------------------------------------------- commands
    def _cmd(self, n: int, s: str) -> None:
        if s.startswith('$'):
            return self._assign(s)
        p = s.split()
        word = p[0]
        if word in self.funcs:
            saved = self.args
            args = self._sub(' '.join(p[1:]))
            self.args = [UNK] * 9 if args is UNK else args.split()
            try: self._exec(self.funcs[word])
            except _Return: pass
            self.args = saved
            return
        if word == 'return':
            if self.shadow: return
            raise _Return()
        if word in ['pr', 'st']:
            mos = self.mo_select(p[1]) if len(p) > 1 else UNK
            if mos is not UNK and word == 'st':            # st: only MOs with a state
                mos = [_ for _ in mos if {'operationalState', 'administrativeState'} & set(self.mom_attrs(self.moc_of(_)))]
            self.mv['nr_of_mos'] = UNK if (mos is UNK or self.shadow) else str(len(mos))
            return
        if word in ['get', 'lget']:
            return self._get(s)
        if word == 'ma':
            return self._ma(s)
        if word == 'mr':
            if len(p) > 1: self.groups.pop(p[1], None)
            return
        if word in SET_CMDS:
            return self._set(n, s)
        if word == 'cr':
            return self._create(n, s, p[1] if len(p) > 1 else '', [])
        if word in ['del', 'rdel', 'ldel']:
            return self._delete(n, s, p[1] if len(p) > 1 else '')
        if word in INFO_ONLY: return
        if word in MOS_ONLY:
            self.not_in_xml.append(F'{self.line_prefix}line {n}: {s}')
            return
        self.not_in_xml.append(F'{self.line_prefix}line {n}: {s}  (command not known)')

    def _get_raw(self, s: str) -> None:
        m = re.match(r'^l?get\s+(\S+)\s*(\S*)\s*(.*?)\s*(?:>\s*(\$\w+(?:\[[^\]]*\])?))?$', s)
        if m is None: self.mv['nr_of_mos'] = UNK; return
        target, attr_rx, val_rx, var = m.group(1), m.group(2) or '.', m.group(3), m.group(4)
        if var: var = '__get__'                          # stored by _get into $var / $arr[key]
        mos = self.mo_select(target)
        if mos is UNK or self.shadow or (len(mos) == 0 and var and len(self.model_initial_dcgk) == 0):
            self.mv['nr_of_mos'] = UNK                     # no DCGK: MO may be on the node but not in the model
            if var: self.mv[var] = UNK
            return
        virtual = self.virtual_get(target, attr_rx, val_rx)
        if virtual is not None and len([_ for _ in mos if self.moc_of(_) == 'FieldReplaceableUnit' and
                                       self.get(_, 'productData') is not None]) == 0:
            self.mv['nr_of_mos'] = str(virtual)
            if var: self.mv[var] = UNK
            return
        count, first, unknown = 0, None, False
        val_rx = self._sub(val_rx) if val_rx else ''
        if val_rx is UNK:
            self.mv['nr_of_mos'] = UNK
            if var: self.mv[var] = UNK
            return
        rx = self._rx(val_rx) if val_rx else None
        for ldn in mos:
            names = self.attr_names(ldn, attr_rx)
            hit = False
            for a in names:
                val = self.mo_value(ldn, a)
                if val is UNK: unknown = True; continue
                if first is None: first = val
                if val_rx == '' or (rx is not None and rx.search(self.show_value(ldn, a, val))): hit = True
            if hit: count += 1
        if unknown and (count == 0 or val_rx):
            self.mv['nr_of_mos'] = UNK
            if var: self.mv[var] = UNK
            return
        self.mv['nr_of_mos'] = str(count)
        if var: self.mv[var] = '' if first is None else first          # attribute not on the MOs -> empty

    def _get(self, s: str) -> None:
        self._get_raw(s)
        m = re.search(r'>\s*(\$\w+(?:\[[^\]]*\])?)\s*$', s)
        if m is None or '__get__' not in self.mv: return
        val = self.mv.pop('__get__')
        if self.shadow: val = UNK
        vm = re.fullmatch(r'\$(\w+)(\[([^\]]*)\])?', m.group(1))
        name, key = vm.group(1), vm.group(3)
        if key is None:
            self.mv[name] = val
            return
        k = self._sub(key)
        arr = self.mv.get(name)
        if k is UNK or arr is UNK: self.mv[name] = UNK; return
        arr = arr if isinstance(arr, dict) else {}
        arr[k] = val
        self.mv[name] = arr

    def virtual_get(self, target: str, attr_rx: str, val_rx: str):
        """ FieldReplaceableUnit productData not on the model (new site) -> CIQ BB type / radio types. None = not used """
        if 'FieldReplaceableUnit' not in target or 'productdata' not in attr_rx.lower() or not val_rx: return None
        names = []
        bb = str(self.enbdata.get('BBType', '') or '')
        if bb: names += [F'Baseband {bb}', F'Processor {bb}', F'BB{bb}']
        for col in ['frutypecix', 'prefrutype', 'radiotype']:
            if col in self.df_enb_cell.columns:
                for v in self.df_enb_cell[col]:
                    names += [str(_) for _ in (v if isinstance(v, list) else [v]) if _ not in [None, '']]
        rx = self._rx(val_rx)
        return len([_ for _ in set(names) if rx is not None and rx.search(_)])

    def _ma(self, s: str) -> None:
        p = s.split()
        if len(p) < 3: return
        name, target = p[1], p[2]
        attr_rx, val_rx = (p[3] if len(p) > 3 else ''), (' '.join(p[4:]) if len(p) > 4 else '')
        mos = self.mo_select(target)
        if mos is UNK or self.shadow: self.groups[name] = UNK; self.mv['nr_of_mos'] = UNK; return
        if attr_rx:
            keep, unknown = [], False
            val_rx = self._sub(val_rx) if val_rx else ''
            if val_rx is UNK: self.groups[name] = UNK; self.mv['nr_of_mos'] = UNK; return
            rx = self._rx(val_rx) if val_rx else None
            for ldn in mos:
                hit = False
                for a in self.attr_names(ldn, attr_rx):
                    val = self.mo_value(ldn, a)
                    if val is UNK: unknown = True; continue
                    if rx is None or rx.search(self.show_value(ldn, a, val)): hit = True
                if hit: keep.append(ldn)
            if unknown: self.groups[name] = UNK; self.mv['nr_of_mos'] = UNK; return
            mos = keep
        self.groups[name] = sorted(set((self.groups.get(name) or []) if self.groups.get(name) is not UNK else []) | set(mos))
        self.mv['nr_of_mos'] = str(len(mos))

    # ---------------------------------------------------------------- XML operations
    def _unresolved(self, n: int, s: str, why: str) -> None:
        self.not_resolved.append(F'{self.line_prefix}line {n}: {s}  ({why})')

    def set_targets(self, target: str, attr: str):
        """ MOs for set: matched MOs whose class has the attribute (MOM). Concrete LDN of a system created MO -> as is. """
        mos = self.mo_select(target)
        if mos is UNK: return UNK
        mos = [_ for _ in mos if attr.lower() in [a.lower() for a in self.mom_attrs(self.moc_of(_))]]
        if len(mos) == 0:
            t = self._sub(target)
            ldn = t.rstrip('$').lstrip('^') if isinstance(t, str) else ''
            if ldn and not re.search(r'[\[\]\*\.\|\(\)\\^$?+]', ldn) and '=' in ldn and not ldn.endswith('='):
                cls = self.mom['classes'].get(self.moc_of(ldn)) or {}
                if cls.get('sys') or self.moc_of(ldn) in ['FeatureState']: mos = [ldn]
        return mos

    def group_of(self, ldn: str) -> str:
        moc = self.moc_of(ldn)
        if moc == 'FeatureState': return 'Feature'
        if ldn.startswith('Equipment=') or ldn.startswith('NodeSupport=1,Sector'): return 'Equipment'
        if ldn.startswith('SystemFunctions=') or ldn.startswith('NodeSupport='): return 'System'
        if re.search(r'Relation=|ExternalENodeBFunction=|ExternalEUtranCell|UtranFrequency=', ldn): return 'Relation'
        if re.search(r'EUtranCell[FT]DD=|NbIotCell=', ldn): return 'Cell'
        return 'Node'

    def _set(self, n: int, s: str) -> None:
        p = s.split(None, 3)
        if len(p) < 3: return
        target, attr, text = p[1], p[2], (p[3] if len(p) > 3 else '')
        if self.shadow: return self._unresolved(n, s, 'check not known in tool')
        mos = self.set_targets(target, attr)
        val = self._sub(text)
        if mos is UNK or val is UNK: return self._unresolved(n, s, 'MO / value not known in tool')
        if len(mos) == 0:
            self.no_match.append(F'{self.line_prefix}line {n}: {s}')
            return
        for ldn in mos:
            a = next((x for x in self.mom_attrs(self.moc_of(ldn)) if x.lower() == attr.lower()), attr)
            try: xv = self.xml_value(ldn, a, val)
            except ValueError as e: self._unresolved(n, s, str(e)); continue
            self.x_set(ldn, {a: xv}, group=self.group_of(ldn), force=True)
            self.xml_lines += 1

    def _create(self, n: int, s: str, target: str, attrs: list) -> None:
        if self.shadow: return self._unresolved(n, s, 'check not known in tool')
        ldn = self._sub(target)
        if ldn is UNK: return self._unresolved(n, s, 'MO name not known in tool')
        ldn = ldn.rstrip('$')
        moc, vals = self.moc_of(ldn), {}
        for k, v in attrs:
            v = self._sub(v)
            if v is UNK: return self._unresolved(n, s, F'value of {k} not known in tool')
            try: vals[k] = self.xml_value(ldn, k, v, moc)
            except ValueError as e: return self._unresolved(n, s, str(e))
        if not self.x_set(ldn, vals, create=True, group=self.group_of(ldn)):
            return self._unresolved(n, s, 'parent MO not on node model')
        self.xml_lines += 1

    def _crn(self, st) -> None:
        _k, n, target, attrs = st
        self._create(n, F'crn {target}', target, attrs)

    def _delete(self, n: int, s: str, target: str) -> None:
        if self.shadow: return self._unresolved(n, s, 'check not known in tool')
        mos = self.mo_select(target)
        if mos is UNK: return self._unresolved(n, s, 'MO not known in tool')
        for ldn in mos:
            self.x_delete(ldn)
            self.xml_lines += 1

    def _attr(self, doc, mo, key, val):
        """ struct members with list values -> repeated leaves, nested struct -> element (base handles one level) """
        if val == self.XC_DELETE or not isinstance(val, (dict, list)) or (
                isinstance(val, list) and not any(isinstance(_, dict) for _ in val)) or (
                isinstance(val, dict) and not any(isinstance(_, (dict, list)) for _ in val.values())):
            return super()._attr(doc, mo, key, val)
        for v in (val if isinstance(val, list) else [val]):
            if not isinstance(v, dict): mo.appendChild(self._leaf(doc, key, self._value(key, v))); continue
            e = doc.createElement(key)
            for sk, sv in v.items(): self._attr(doc, e, sk, sv)
            mo.appendChild(e)
