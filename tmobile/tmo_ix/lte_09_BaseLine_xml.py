"""
16-Dec-2026 | Asked by: Sarfraz A. Raja | Changed by: Vinay Gupta
lte_09_BaseLine as XML (NETCONF) -> 02_REMOTE/<node>/lte_09_BaseLine_<node>.xml, next to the MOS.
  1. The lte_09_BaseLine MOS (same text as the .mos file) is run in the tool on the node model (tmo_mos2xml):
     node checks (pr / get / if / for / func) on DCGK (BB same) + XMLs of this job, set / cr / crn / del -> XML.
  2. Baseline sheet (condition_defination / condition_parameters, tmo_baseline_sheet) is applied on the XML only,
     after the lte_09 values, so the sheet value wins. The MOS file is not changed.
  Lines not in XML (scw, bl / deb, checks not known in the tool, enum not in MOM) -> job log 'lte_09_BaseLine_xml'.
ON / OFF: key 'lte09_xml' in test_features.py (sheet values: key 'baseline_sheet').
TO REVERT: remove 'lte_09_BaseLine_xml' from tmobile_jobs.script_job_files.
"""
from collections import Counter
from .tmo_usid_data import tmo_usid_data
from .tmo_xml_base import tmo_xml_base
from .tmo_xml_mos_model import tmo_xml_mos_model
from .tmo_mos2xml import tmo_mos2xml
from .lte_09_BaseLine import lte_09_BaseLine
from .test_features import is_on
from . import tmo_baseline_sheet


class lte_09_BaseLine_xml(tmo_mos2xml, tmo_xml_mos_model, tmo_xml_base):
    MODEL_DATA = 'enbdata'
    RPC_ORDER = ['Feature', 'System', 'Equipment', 'Node', 'Cell', 'Relation']

    def __init__(self, usid: tmo_usid_data, node: str):
        super().__init__(usid=usid, node=node)
        if len(self.enbdata) == 0: return
        self.motype = 'Lrat'
        if not is_on(self.usid, 'lte09_xml'): return
        self.relative_path[-1] = F'lte_09_BaseLine_{self.node}.xml'
        try:
            mos = lte_09_BaseLine(usid=usid, node=node)
            if len(mos.script_list) == 0: return
            # rpcs = self.xml_baseline(self.mos_files_start() + mos.script_list + self.mos_files_end())
            # 30-Dec-2026 | Asked by: Sawan Gupta (UST) - MOC value_source dcgk also in lte_09 XML | Changed by: Vinay Gupta
            # Same as the MOS file: value_source filter on the lte_09 lines, and the 'DCGK value again' block is run at the end,
            # after the baseline sheet values (old MO -> DCGK value, new MO -> rule / sheet value).
            # TO REVERT: use the line above again and remove the 3 lines below + vs_tail in xml_baseline
            vs_list = mos.value_source_mos_filter(mos.script_list)
            vs_body, vs_tail = vs_list[:len(mos.script_list)], vs_list[len(mos.script_list):]
            rpcs = self.xml_baseline(self.mos_files_start() + vs_body + self.mos_files_end(), vs_tail)
            self.script_list = [self.rcp_msg_capabilities()] + rpcs + [self.rcp_msg_close()] if len(rpcs) > 0 else []
        except Exception as e:
            self.usid.log.exception(F'lte_09_BaseLine_xml {self.node}: XML not created ({e}), use the MOS')
            self.script_list = []

    # def xml_baseline(self, mos_lines: list) -> list:
    def xml_baseline(self, mos_lines: list, vs_tail: list = None) -> list:  # 30-Dec-2026 Vinay Gupta: vs_tail added. TO REVERT: line above
        self.model_init(skip_files=('lte_09_BaseLine',))
        self.model_initial_dcgk = set(self.model_fdn)
        self.mos_init({'nodename': self.node, 'momversion': 'MSRBS_NODE_MODEL', 'mibprefix': self.usid.client.mname,
                       'date': 'date'})
        if len(self.model_initial_dcgk) == 0:
            n = self.model_add_system_created()
            self.usid.log.info(F'lte_09_BaseLine_xml {self.node}: no DCGK (new BB / site), {n} system created MOs added to node model')
        self.model_initial = self.model_ldns()
        log = self.usid.log.info
        if not self.mos_run(mos_lines):
            log(F'lte_09_BaseLine_xml {self.node}: MOS ends with return (node check) -> no XML')
            return []
        n_mos = self.xml_lines
        # baseline sheet, applied on the XML only (after lte_09, sheet value wins)
        items = tmo_baseline_sheet.build_items(self) if self.df_enb_cell.loc[self.df_enb_cell.addcell].shape[0] > 0 else []
        self.line_prefix = 'sheet MOS '
        if len(items) > 0: self.mos_run(tmo_baseline_sheet.mos_lines(self, items))
        # 30-Dec-2026 Vinay Gupta (Sawan Gupta UST): MOC value_source dcgk -> DCGK value of old MOs set again after the sheet values.
        # TO REVERT: remove these 3 lines
        if vs_tail:
            self.line_prefix = 'value_source dcgk '
            self.mos_run(vs_tail)
        log(F'lte_09_BaseLine_xml {self.node}: XML set/create/delete from lte_09 MOS: {n_mos}, from baseline sheet: '
            F'{self.xml_lines - n_mos} ({len(items)} sheet items)')
        for title, lines in [('MOS only (not in XML)', self.not_in_xml), ('no MO matched (same as MOS, nothing to set)', self.no_match),
                             ('not resolved in tool (not in XML, use MOS)', self.not_resolved)]:
            for line, cnt in Counter(lines).items(): log(F'lte_09_BaseLine_xml {self.node}: {title} --> {line}' + (F'  x{cnt}' if cnt > 1 else ''))
        return self.build_rpc_list(msg_prefix='lte09', group_order=self.RPC_ORDER)
