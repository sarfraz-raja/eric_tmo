from .tmo_usid_data import tmo_usid_data
from .tmo_xml_base import tmo_xml_base


class nr_12_NR_CA(tmo_xml_base):
    def __init__(self, usid: tmo_usid_data, node: str):
        super().__init__(usid=usid, node=node)
        if len(self.gnbdata) == 0: return
        # if self.gnbdata.get('IDLE') is None or len(self.usid.gnodeb.keys()) == 0: return
        # 31-Dec-2026 | Asked by: Sawan Gupta / Amit Kumar (UST) - NR CA from CIQ tab 'NR Carrier Aggregation' | Changed by: Vinay Gupta
        # CIQ CA lines are made also without IDLE (CA inside one node does not need the IDLE port). Old IDLE part is the same.
        # TO REVERT: use the commented line above again and remove the lines marked 'ciq_ca'
        ciq_ca = self.ciq_nr_ca_lines()  # ciq_ca
        if self.gnbdata.get('IDLE') is None or len(self.usid.gnodeb.keys()) == 0:
            if len(ciq_ca) > 0:  # ciq_ca
                self.relative_path.insert(-2, 'NR_NR_Relations')  # ciq_ca
                self.script_list.extend(ciq_ca)  # ciq_ca
            return

        self.relative_path.insert(-2, 'NR_NR_Relations')
        if self.gnbdata.get('IDLE') and len(self.usid.gnodeb.keys()) > 0:
            self.script_list.extend(self.get_nsa_nr_ca_para())
            if len(self.script_list) > 0:
                self.script_list += self.activity_check('Pre') + self.idle_activation() + self.script_list + self.activity_check('Post')
        self.script_list.extend(ciq_ca)  # ciq_ca

    def ciq_nr_ca_lines(self):
        """
        31-Dec-2026 | Asked by: Sawan Gupta / Amit Kumar (UST) - NR CA from CIQ | Changed by: Vinay Gupta
        CIQ tab 'NR Carrier Aggregation' (optional): NRCellCU (source cell on this node), NRCellRelation (target nCI),
        sCellCandidate, coverageIndicator. Target cell is found from the nCI (gNBId * 2^(36 - gNBIdLength) + cellId).
        Same as the team sample script (nr_12_NRCA_Scripts.mos): set only if the relation is there, checked with the
        target cell name and with auto<nCI> (ANR name). TO REVERT: remove this method and the lines marked 'ciq_ca'
        """
        df = getattr(self.usid, 'ciq_extra', {}).get('XNrCA')
        # 31-Dec-2026 Vinay Gupta (Sawan Gupta UST, 4BN1044F test): in the tool CIQ the 1st column header is 'NR Carrier Aggregation'
        # (customer CIQ: 'NRCellCU'), so the 1st column is taken as the source cell. TO REVERT: remove the 2 lines below
        if df is not None and df.shape[1] > 0 and 'nrcellcu' not in df.columns:
            df = df.rename(columns={df.columns[0]: 'nrcellcu'})
        if df is None or df.shape[0] == 0 or 'nrcellcu' not in df.columns or 'nrcellrelation' not in df.columns: return []
        df = df.loc[df.nrcellcu.isin(self.df_gnb_cell.postcell) & df.nrcellrelation.notna()]
        if df.shape[0] == 0: return []
        nci_cell = {}
        for t_row in self.usid.df_gnb_cell.itertuples():
            gnb = self.usid.gnodeb.get(t_row.postsite, {})
            try: nci_cell[str(int(gnb.get('nodeid')) * (2 ** (36 - int(gnb.get('gNBIdLength')))) + int(t_row.cellid))] = t_row.postcell
            except (TypeError, ValueError): continue
        lines = []
        for row in df.to_dict('records'):
            s_cell, t_nci = row['nrcellcu'], str(row['nrcellrelation']).split('.')[0]
            sets = [(a, row.get(c)) for a, c in [('coverageIndicator', 'coverageindicator'), ('sCellCandidate', 'scellcandidate')]
                    if row.get(c) is not None]
            if len(sets) == 0: continue
            # for rel_id in [nci_cell.get(t_nci), F'auto{t_nci}']:
            # 31-Dec-2026 Vinay Gupta (Sawan Gupta UST, 4BN1044F CIQ rows 74-76, 89-91): NRCellRelation can be the target cell
            # name instead of the nCI; then the name is the relation id (no auto<nCI>). TO REVERT: use the line above again
            for rel_id in ([nci_cell.get(t_nci), F'auto{t_nci}'] if t_nci.isdigit() else [t_nci]):
                if rel_id is None: continue
                rel_ldn = F'GNBCUCPFunction=1,NRCellCU={s_cell},NRCellRelation={rel_id}'
                lines.extend([F'pr {rel_ldn}$', F'if $nr_of_mos > 0'] + [F'  set {rel_ldn}$ {a} {v}' for a, v in sets] + [F'fi'])
        if len(lines) > 0:
            lines = ['', '####:----------------> NR CA from CIQ (NR Carrier Aggregation) <----------------:####'] + lines + ['']
        return lines
    
    def idle_activation(self):
        lines = [F"""
####:----------------> NSA NR CA Enablement, IDL Port {self.gnbdata.get("IDLE")} <----------------:####
get Equipment=1,FieldReplaceableUnit={self.gnbdata.get("BBId")},TnPort={self.gnbdata["IDLE"]}$
get Transport=1,EthernetPort=ERAN$
get Transport=1,VlanPort=ERAN_NR$
get Transport=1,VlanPort=ERAN_NR$ vlanId 4060

pr ^GNBDUFunction=1$
if $nr_of_mos > 0
    set GNBDUFunction=1$ caVlanPortRef Transport=1,VlanPort=ERAN_NR
    set GNBDUFunction=1,NRCellDU= additionalPucchForCaEnabled true
    set SystemFunctions=1,Lm=1,FeatureState=CXC4012477$ featureState 1
    set SystemFunctions=1,Lm=1,FeatureState=CXC4012478$ featureState 1
fi
"""]
        for gnb in self.usid.gnodeb.keys():
            if gnb == self.node: continue
            if self.usid.gnodeb.get(gnb, {}).get('IDLE', False):
                lines.extend([F"""
pr GNBDUFunction=1,ExtGNBDUPartnerFunction={self.usid.gnodeb[gnb]["nodeid"]}$
if $nr_of_mos = 0
    crn GNBDUFunction=1,ExtGNBDUPartnerFunction={self.usid.gnodeb[gnb]["nodeid"]}
    caVlanPortRef Transport=1,VlanPort=ERAN_NR
    gNBDUId 1
    gNBId {self.usid.gnodeb[gnb]["nodeid"]}
    gNBIdLength {self.usid.gnodeb[gnb]["gNBIdLength"]}
    end
fi
"""])
        return lines
    
    def get_nsa_nr_ca_para(self):
        lines = []
        nsa_nr_ca_flag = False
        for _, row in self.df_gnb_cell.iterrows():
            for _, t_row in self.usid.df_gnb_cell.loc[self.usid.df_gnb_cell.postsite != self.node].iterrows():
                if not self.usid.gnodeb.get(t_row.postsite).get('IDLE'): continue
                if row.postcell[-2] == t_row.postcell[-2]:
                    nsa_nr_ca_flag = True
                    t_nci = int(self.usid.gnodeb.get(t_row.postsite).get("nodeid")) * \
                            (2 ** (36 - int(self.usid.gnodeb.get(t_row.postsite).get("gNBIdLength")))) + int(t_row.cellid)
                    lines.extend([
                        F'pr GNBCUCPFunction=1,NRCellCU={row.postcell},NRCellRelation=auto{t_nci}$',
                        F'if $nr_of_mos > 0',
                        F'  set GNBCUCPFunction=1,NRCellCU={row.postcell},NRCellRelation=auto{t_nci}$ coverageIndicator 3',
                        F'  set GNBCUCPFunction=1,NRCellCU={row.postcell},NRCellRelation=auto{t_nci}$ sCellCandidate 1',
                        F'fi',
                        F'pr GNBCUCPFunction=1,NRCellCU={row.postcell},NRCellRelation={t_row.postcell}$',
                        F'if $nr_of_mos > 0',
                        F'  set GNBCUCPFunction=1,NRCellCU={row.postcell},NRCellRelation={t_row.postcell}$ coverageIndicator 3',
                        F'  set GNBCUCPFunction=1,NRCellCU={row.postcell},NRCellRelation={t_row.postcell}$ sCellCandidate 1',
                        F'fi',
                    ])
        if nsa_nr_ca_flag:
            lines = [F'####:----------------> N41 NSA NR CA Enablement <----------------:####'] + lines + ['', '']
        return lines
    
    @staticmethod
    def activity_check(activity=''):
        return [
            '',
            F'####:----------------> {activity} Check <----------------:####',
            F'pr TnPort=',
            F'hget Transport=1,VlanPort= encapsulation|vlanId|isTagged|lowLatencySwitching|reservedBy',
            F'hget Transport=1,EthernetPort= admOperatingMode|encapsulation|autoNegEnable|reservedBy',
            F'get (ENodeB|GNBDU)Function=1|ExtGNBDUPartnerFunction=.* ^eranVlanPortRef$|^eNBId$|^caVlanPortRef$|^gNBId$|^gNBIdLength$|^gNBDUName$',
            F'st InterMeLink|EthernetPort|BbLink',
            F'hget ^FeatureState=(CXC4012478|CXC4012477)$ ^FeatureState$|^description$|^serviceState$|^licenseState$',
            F'get ^NRCellRelation= sCellCandidate 1',
            F'get ^NRCellRelation= coverageIndicator 3',
            F'get ^NRCellRelation= caStatusActive true',
            '',
            '',
        ]
    
    def cr_file_path(self):
        if len(self.script_list) == 0: return
        import os
        self.script_file = os.path.join(self.usid.base_dir, *self.relative_path)
        out_dir = os.path.dirname(self.script_file)
        if not os.path.exists(out_dir): os.makedirs(out_dir)


#### pr Equipment=1,FieldReplaceableUnit={self.gnbdata.get("BBId")},TnPort={self.gnbdata["IDLE"]}$
#### if $nr_of_mos = 0
####     cr Equipment=1,FieldReplaceableUnit={self.gnbdata.get("BBId")},TnPort={self.gnbdata["IDLE"]}
#### fi
####
#### pr Transport=1,EthernetPort=ERAN$
#### if $nr_of_mos = 0
####     crn Transport=1,EthernetPort=ERAN
####     administrativeState 1
####     autoNegEnable false
####     admOperatingMode 9
####     encapsulation Equipment=1,FieldReplaceableUnit={self.gnbdata.get("BBId")},TnPort={self.gnbdata.get("IDLE")}
####     userLabel {self.gnbdata.get("IDLE")}
####     end
#### fi
####
#### pr Transport=1,VlanPort=ERAN_NR$
#### if $nr_of_mos = 0
####     crn Transport=1,VlanPort=ERAN_NR
####     vlanId 4060
####     userLabel ERAN_NR
####     encapsulation Transport=1,EthernetPort=ERAN
####     end
#### else
####     set Transport=1,VlanPort=ERAN_NR$ vlanId 4060
#### fi