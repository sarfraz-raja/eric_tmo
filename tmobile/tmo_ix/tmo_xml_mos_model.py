import os
import re
import glob
import xml.dom.minidom as md


class tmo_xml_mos_model:
    """
    20-Nov-2026 | Changed by: Vinay Gupta
    Helper for MOS template scripts converted to XML (nr_09c_N41_Para, nr_09d_N41_BWP).
    The MOS template checks the node at run time (pr / get / if). For XML the same checks are done in the tool on a
    node model:
      - DCGK MOs (only when BB Type is same, BBChange = False)
      - MOs created by the XML scripts already written for this node in this job (nr_03, nr_04, ...)
    'set' on a MO that is not in the model is skipped (same as MOS, where set on a missing MO fails).
    rpc order: Delete -> groups (caller order) -> Ref (references to MOs created by this script).
    The MOS script is kept in BACKUP_SCRIPT.
    """
    XC_NS = 'urn:ietf:params:xml:ns:netconf:base:1.0'
    XC_DELETE = '__XC_DELETE__'
    # mandatory references, must stay in the create rpc of the MO
    KEEP_REF = {('BWPSetCfg', 'bWPDlRef'), ('BWPSetCfg', 'bWPUlRef')}
    MODEL_DATA = 'gnbdata'      # node data with BBChange (DCGK used only when BB is same)

    # ---------------- node model ----------------
    def model_init(self, skip_files=()):
        self.model, self.model_fdn = {}, {}
        self.ops, self.op_group, self.del_ops, self.unset_ops, self.deleted = {}, {}, [], {}, set()
        site = self.usid.sites.get(F'site_{self.node}')
        # 16-Dec-2026 | Changed by: Vinay Gupta | MODEL_DATA: 'gnbdata' (NR scripts) / 'enbdata' (lte_09_BaseLine_xml)
        if site is not None and not getattr(self, self.MODEL_DATA).get('BBChange', True):
            self.model_site = site
            for fdn in site.mo_list:
                ldn = re.sub(r'^.*?ManagedElement=[^,]+,?', '', fdn)
                if ldn: self.model[ldn], self.model_fdn[ldn] = None, fdn
        for f in sorted(glob.glob(os.path.join(self.usid.base_dir, '02_REMOTE', self.node, '*.xml'))):
            if os.path.basename(f).split(F'_{self.node}')[0] in skip_files: continue
            try:
                parts = [p.strip() for p in open(f, encoding='utf-8').read().split(']]>]]>') if p.strip()]
                for p in parts:
                    doc = md.parseString(p)
                    for me in doc.getElementsByTagName('ManagedElement'): self._model_walk(me, '')
            except Exception as e:
                self.usid.log.info(F'{self.__class__.__name__} {self.node}: node model skip {os.path.basename(f)} ({e})')
        self._model_mos_features(skip_files)
        self.model_initial = self.model_ldns()

    def _model_mos_features(self, skip_files=()) -> None:
        """
        24-Nov-2026 | Changed by: Vinay Gupta (UST review on UP30976A)
        MOS scripts already written for this node in this job (e.g. nr_09a) run before this script on the node.
        Their unconditional 'set ...FeatureState=CXCxxxxxxx featureState 1' lines (not inside if / func) are added
        to the model, so feature checks (e.g. NR Capacity Boost, CXC4012510) give the same result as the MOS.
        """
        for f in sorted(glob.glob(os.path.join(self.usid.base_dir, '02_REMOTE', self.node, '*.mos'))):
            if os.path.basename(f).split(F'_{self.node}')[0] in skip_files: continue   # 16-Dec-2026 Vinay Gupta: own MOS (lte_09_BaseLine_xml)
            try:
                depth = 0
                for line in open(f, encoding='utf-8', errors='replace'):
                    s = line.strip()
                    if re.match(r'^(if|func)\b', s): depth += 1; continue
                    if re.match(r'^(fi|endfunc)\b', s): depth = max(depth - 1, 0); continue
                    m = re.match(r'^set\s+(?:SystemFunctions=1,Lm=1,)?FeatureState=(CXC\w+)\s+featureState\s+1$', s, re.I)
                    if depth == 0 and m:
                        ldn = F'SystemFunctions=1,Lm=1,FeatureState={m.group(1)}'
                        self.model[ldn] = {**(self.model.get(ldn) or {}), 'featureState': 'ACTIVATED'}
            except Exception as e:
                self.usid.log.info(F'{self.__class__.__name__} {self.node}: node model skip {os.path.basename(f)} ({e})')

    def _model_walk(self, elem, ldn):
        kids = [_ for _ in elem.childNodes if _.nodeType == 1]
        id_tag = elem.tagName[0].lower() + elem.tagName[1:] + 'Id'
        ids = [_ for _ in kids if _.tagName == id_tag]
        if elem.tagName != 'ManagedElement':
            if len(ids) != 1: return
            ldn = F"{ldn},{elem.tagName}={self._text(ids[0])}".lstrip(',')
            attrs = self.model.get(ldn) or {}
            for c in kids:
                if c.tagName == id_tag or c.tagName[0].isupper(): continue
                sub = [_ for _ in c.childNodes if _.nodeType == 1]
                val = {_.tagName: self._text(_) for _ in sub} if sub else re.sub(r'^ManagedElement=[^,]+,', '', self._text(c))
                if c.tagName in attrs and not isinstance(attrs[c.tagName], list): attrs[c.tagName] = [attrs[c.tagName]]
                if isinstance(attrs.get(c.tagName), list): attrs[c.tagName].append(val)
                else: attrs[c.tagName] = val
            self.model[ldn] = attrs
        for c in kids:
            if c.tagName[0].isupper(): self._model_walk(c, ldn)

    @staticmethod
    def _text(e): return ''.join(t.data for t in e.childNodes if t.nodeType == 3).strip()

    def model_ldns(self) -> set:
        out = set()
        for ldn in self.model:
            parts = ldn.split(',')
            out.update(','.join(parts[:i]) for i in range(1, len(parts) + 1))
        return out

    def exists(self, ldn: str) -> bool:
        return ldn in self.model or any(_.startswith(ldn + ',') for _ in self.model)

    def find(self, pattern: str, moc: str = None) -> list:
        """AMOS like MO filter: regex search on the LDN, end class must be moc (if given)."""
        rx = re.compile(pattern, re.I)
        return sorted(_ for _ in self.model_ldns() if rx.search(_) and (moc is None or _.split(',')[-1].split('=')[0] == moc))

    def get(self, ldn: str, attr: str):
        attrs = self.model.get(ldn)
        if attrs is None and ldn in self.model_fdn:
            attrs = self.model_site.site_extract_data(self.model_fdn[ldn]) or {}
            self.model[ldn] = attrs
        val = (attrs or {}).get(attr)
        if val is None:
            val = next((v for k, v in (attrs or {}).items() if k.lower() == attr.lower()), None)
        if isinstance(val, str): val = re.sub(r'^.*?ManagedElement=[^,]+,', '', val)
        return val

    @staticmethod
    def is_val(val, *names) -> bool:
        """enum / boolean check, DCGK value may be '1 (ACTIVATED)', XML value 'ACTIVATED'."""
        if val is None: return False
        val = str(val).strip()
        return any(re.fullmatch(F'{n}|{n} \\(.*\\)|.*\\({n}\\)', val, re.I) for n in names)

    # ---------------- XML operations ----------------
    def x_set(self, ldn: str, attrs: dict, create: bool = False, group: str = None, force: bool = False) -> bool:
        """
        set (only if MO exists) or cr/crn (create=True, parent must exist) -> merged into XML.
        force=True: system MO (FeatureState, TimeSettings ...) always present on node, no model check.
        """
        if not force:
            if create:
                parent = ldn.rsplit(',', 1)[0] if ',' in ldn else ''
                if parent and not self.exists(parent):
                    self.usid.log.info(F'{self.__class__.__name__} {self.node}: XML skip create {ldn} (parent not present)')
                    return False
            elif not self.exists(ldn):
                return False
        self.ops.setdefault(ldn, {}).update(attrs)
        self.op_group.setdefault(ldn, group or ldn.split(',')[0].split('=')[0])
        self.model[ldn] = {**(self.model.get(ldn) or {}), **attrs}
        return True

    def x_set_all(self, pattern: str, moc: str, attrs: dict, group: str = None) -> list:
        ldns = self.find(pattern, moc)
        for ldn in ldns: self.x_set(ldn, attrs, group=group)
        return ldns

    def x_unset(self, ldn: str, attrs: list) -> None:
        """attribute removal before the MO deletes (same Delete rpc), only for MOs already on the node."""
        if ldn not in self.model_initial: return
        attrs = [_ for _ in attrs if self.get(ldn, _) not in [None, '', [], '[]']]
        if len(attrs) > 0: self.unset_ops.setdefault(ldn, []).extend(attrs)

    def x_delete(self, ldn: str) -> None:
        if not self.exists(ldn): return
        for k in [_ for _ in self.ops if _ == ldn or _.startswith(ldn + ',')]: self.ops.pop(k); self.op_group.pop(k, None)
        for k in [_ for _ in self.model_ldns() if _ == ldn or _.startswith(ldn + ',')]:
            self.model.pop(k, None)
            self.deleted.add(k)
        if ldn in self.model_initial and ldn not in self.del_ops: self.del_ops.append(ldn)

    def build_rpc_list(self, msg_prefix: str, group_order: list) -> list:
        rpcs = []
        if len(self.del_ops) > 0 or len(self.unset_ops) > 0:
            items = [(ldn, {a: self.XC_DELETE for a in attrs}) for ldn, attrs in self.unset_ops.items()]
            rpcs.append(self._rpc_doc(F'{msg_prefix}_Delete', items + [(ldn, None) for ldn in self.del_ops]))
        current = self.model_ldns()
        new_mos = (current - self.model_initial) | (current & self.deleted)     # created, or deleted and created again
        groups, refs = {}, {}
        for ldn, attrs in self.ops.items():
            moc, keep = ldn.split(',')[-1].split('=')[0], {}
            for k, v in attrs.items():
                if v == [] and ldn not in self.model_initial: continue          # cleared list on a new MO -> not sent
                if v == []: v = self.XC_DELETE
                vals = v if isinstance(v, list) else [v]
                if k.lower().endswith('ref') and (moc, k) not in self.KEEP_REF and any(str(_) in new_mos for _ in vals):
                    refs.setdefault(ldn, {})[k] = v
                else:
                    keep[k] = v
            if len(keep) == 0 and ldn in self.model_initial: continue           # existing MO, only references left -> Ref rpc
            groups.setdefault(self.op_group[ldn], []).append((ldn, keep))
        order = [g for g in group_order if g in groups] + [g for g in groups if g not in group_order]
        for g in order: rpcs.append(self._rpc_doc(F'{msg_prefix}_{g}', groups[g]))
        if len(refs) > 0: rpcs.append(self._rpc_doc(F'{msg_prefix}_Ref', list(refs.items())))
        return rpcs

    def _rpc_doc(self, msg_id: str, items: list):
        doc, config = self.main_rcp_msg_start(msg_id=msg_id)
        config.setAttribute('xmlns:xc', self.XC_NS)
        me = self.mo_add_form_dict_xml({'managedElementId': self.node}, 'ManagedElement')
        config.appendChild(me)
        nodes = {'': me}
        for ldn, attrs in items:
            mo = self._mo_elem(doc, nodes, ldn)
            if attrs is None: mo.setAttribute('xc:operation', 'delete'); continue
            for k, v in attrs.items(): self._attr(doc, mo, k, v)
        return doc

    def _mo_elem(self, doc, nodes: dict, ldn: str):
        if ldn in nodes: return nodes[ldn]
        parent_ldn = ldn.rsplit(',', 1)[0] if ',' in ldn else ''
        parent = self._mo_elem(doc, nodes, parent_ldn)
        moc, moid = ldn.split(',')[-1].split('=', 1)
        mo = doc.createElement(moc)
        if self.mo_attr.get(moc): mo.setAttribute('xmlns', F'urn:com:ericsson:ecim:{self.mo_attr.get(moc)}')
        mo.appendChild(self._leaf(doc, moc[0].lower() + moc[1:] + 'Id', moid))
        parent.appendChild(mo)
        nodes[ldn] = mo
        return mo

    def _attr(self, doc, mo, key, val):
        if val == self.XC_DELETE:
            e = doc.createElement(key); e.setAttribute('xc:operation', 'delete'); mo.appendChild(e); return
        for v in (val if isinstance(val, list) else [val]):
            if isinstance(v, dict):
                e = doc.createElement(key)
                for sk, sv in v.items(): e.appendChild(self._leaf(doc, sk, self._value(sk, sv)))
                mo.appendChild(e)
            else:
                mo.appendChild(self._leaf(doc, key, self._value(key, v)))

    def _value(self, key: str, val) -> str:
        val = str(val)
        if key.lower().endswith('ref') and '=' in val and not val.startswith('ManagedElement='):
            return F'ManagedElement={self.node},{val}'
        return val

    @staticmethod
    def _leaf(doc, tag, text):
        e = doc.createElement(tag)
        e.appendChild(doc.createTextNode(str(text)))
        return e

    def radio_match(self, pattern: str) -> bool:
        """radio product check (MOS: get FieldReplaceableUnit productData <pattern>) from CIQ, plus DCGK when BB same."""
        rx = re.compile(pattern, re.I)
        radios = [r for frus in self.df_gnb_cell.frutypecix for r in (frus if isinstance(frus, list) else [frus]) if r]
        if any(rx.search(str(_)) for _ in radios): return True
        for ldn in self.find(r'FieldReplaceableUnit=', 'FieldReplaceableUnit'):
            pdata = self.get(ldn, 'productData')
            name = pdata.get('productName') if isinstance(pdata, dict) else pdata
            if name and rx.search(str(name)): return True
        return False
