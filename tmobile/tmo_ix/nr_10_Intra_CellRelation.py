from .tmo_usid_data import tmo_usid_data
from .tmo_xml_base import tmo_xml_base


class nr_10_Intra_CellRelation(tmo_xml_base):
    def __init__(self, usid: tmo_usid_data, node: str):
        super().__init__(usid=usid, node=node)
        if len(self.gnbdata) == 0: return
        if len(self.df_gnb_cell.loc[self.df_gnb_cell.addcell].index) == 0: return

        self.relative_path.insert(-2, 'NR_NR_Relations')
        self.nrnwmo = F'GNBCUCPFunction=1,NRNetwork={self.gnbdata.get("NRNetwork")}'
        # 25-Nov-2026 | Requested by: Amit Kumar (UST) | Changed by: Vinay Gupta
        # nr_09c / nr_09d commands that cannot be sent in XML (scw, FmAlarmType, load monitoring) are added at the
        # end of this script, because NR10 runs after all nodes / cells / relations are live. Lines are added only
        # when the nr_09c / nr_09d XML was created (see NR10_POST_MOS in those modules, set it False to revert).
        post_mos = getattr(self.usid, 'nr10_post_mos', {}).get(self.node, [])
        # self.script_list += self.activity_check('Pre') + self.nr_freqrel_intera_site_relation() + post_mos + self.activity_check('Post')
        # 31-Dec-2026 Vinay Gupta (Sawan Gupta UST): extra frequencies from CIQ tab 'NR-NR FreqRelation' after the normal relations.
        # TO REVERT: use the line above again and remove the 2 lines below
        self.script_list += self.activity_check('Pre') + self.nr_freqrel_intera_site_relation() + self.ciq_extra_nr_freq_rel() + \
            post_mos + self.activity_check('Post')

    def nr_freqrel_intera_site_relation(self):
        lines = []
        nr_freq_id = '$arfcnval-$smtcscs'
        lines.extend(self.get_nr_freq_rel_cellrel_functions())
        lines.extend([
            F'####:----------------> NRFrequency, NRFreqRelation & NRCellRelation <----------------:####',
            F'func val_cr_nrfreq_rel_cellrel',
            F'    for $cu_cell in cucells',
            F'        get $cu_cell ^nRCellCUId$ > $scellcuid',
            F'        $nrcellldn = ldn($cu_cell)',
            F'        $nrfreqrelldn = $nrcellldn,NRFreqRelation=$arfcnval',
            F'        $nrcellrelldn = $nrcellldn,NRCellRelation=$ducelllid',
            F'        createnrfreqrelation',
            F'        if $scellcuid != $ducelllid',
            F'            createnrcellrelation',
            F'        fi',
            F'    done',
            F'endfunc',
            F'',
            
            F'',
            F'mr ducells',
            F'mr cucells',
            F'ma ducells GNBDUFunction=1,NRCellDU=',
            F'ma cucells GNBCUCPFunction=1,NRCellCU=',
            F'for $mo in ducells',
            F'    $ducellldn = ldn($MO)',
            F'    get $mo ^ssbPeriodicity$ > $smtcperiodicity',
            F'    get $mo ^ssbSubCarrierSpacing$ > $smtcscs',
            F'    get $mo ^ssbOffset$ > $smtcoffset',
            F'    if $smtcoffset = ',
            F'        get $mo ^ssbOffsetAutoSelected$ > $smtcoffset',
            F'    fi',
            F'    get $mo ^ssbDuration$ > $smtcduration',
            F'    if $smtcduration = ',
            F'        get $mo ^ssbDurationAutoSelected$ > $smtcduration',
            F'    fi',
            F'    get $mo ^ssbFrequency$ > $arfcnval',
            F'    if $arfcnval = 0 || $arfcnval = ',
            F'        get $mo ^ssbFrequencyAutoSelected$ > $arfcnval',
            F'    fi',
            F'    get $mo ^nRCellDUId$ > $ducelllid',
            F'    $targetcucell = GNBCUCPFunction=1,NRCellCU=$ducelllid',
            F'    pr GNBCUCPFunction=1,NRCellCU=$ducelllid$',
            F'    if $nr_of_mos > 0 && $arfcnval !=',
            F'        $frqldn = GNBCUCPFunction=1,NRNetwork=1,NRFrequency={nr_freq_id}',
            F'        $targetcucell = GNBCUCPFunction=1,NRCellCU=$ducelllid',
            F'        createnrfrequency',
            F'        createnrfreqprofile',
            F'        val_cr_nrfreq_rel_cellrel',
            F'    else',
            F'        print ERROR: !!! ssbFrequencyAutoSelected for NRCellDU ---> $ducelllid <--- is empty, Please Validate !!!',
            F'    fi',
            F'done',
            F'mr ducells',
            F'mr cucells',
            F'',
        ])
        ll = []
        for _, s_row in self.df_gnb_cell.iterrows():
            for _, t_row in self.usid.df_gnb_cell.iterrows():
                if s_row.postcell[0] == t_row.postcell[0] == 'A' and s_row.postcell[-1] == '1' and t_row.postcell[-1] == '2' and \
                        s_row.postcell[-2] == t_row.postcell[-2]:
                    t_nci = int(self.usid.gnodeb.get(t_row.postsite).get("nodeid")) * \
                            (2 ** (36 - int(self.usid.gnodeb.get(t_row.postsite).get("gNBIdLength")))) + int(t_row.cellid)
                    ll.extend([
                        F'####:----------------> NR CA Enablement for N41 {s_row.postcell} to {t_row.postcell} <----------------:####',
                        F'pr GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation={t_row.postcell}$',
                        F'if $nr_of_mos > 0',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation={t_row.postcell}$ coverageIndicator 2',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation={t_row.postcell}$ isHoAllowed true',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation={t_row.postcell}$ isRemoveAllowed false',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation={t_row.postcell}$ sCellCandidate 1',
                        F'fi',
                        F'pr GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation=auto{t_nci}$',
                        F'if $nr_of_mos > 0',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation=auto{t_nci}$ coverageIndicator 2',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation=auto{t_nci}$ isHoAllowed true',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation=auto{t_nci}$ isRemoveAllowed false',
                        F'    set GNBCUCPFunction=1,NRCellCU={s_row.postcell},NRCellRelation=auto{t_nci}$ sCellCandidate 1',
                        F'fi',
                        F'',
                    ])
        if len(ll) > 0: ll = ['####:----------------> NR CA Enablement for N41 1st Carrier and N41 2nd Carrier <----------------:####'] + ll
        lines = lines + ll
        lines.extend([
            F'####:----------------> Parameter Setting <----------------:####',
            F'pr GNBCUCPFunction=1,NRCellCU=',
            F'set GNBCUCPFunction=1,NRCellCU= transmitSib2 true',
            F'set GNBCUCPFunction=1,NRCellCU= transmitSib5 true',
            F'set GNBCUCPFunction=1,NRCellCU= mcpcPCellEnabled true',
            F'',
        ])
        return lines
    
    def ciq_extra_nr_freq_rel(self):
        """
        31-Dec-2026 | Asked by: Sawan Gupta / Amit Kumar (UST) - Extra frequency relations | Changed by: Vinay Gupta
        CIQ tab 'NR-NR FreqRelation' (optional): NRFrequency, the 4 freq relation profiles and NRFreqRelation for frequencies
        that are not on the node (e.g. N41 when the site has no N41 cell). Every MO is created only if it is not there
        ('pr' check), so existing relations keep their values (Sawan Gupta). Profile name <ssb>_<source band>_<carrier>,
        same as nr_11 (e.g. 507870_N1900_1). Priorities from the CIQ tab, other values as in the team sample script
        (NR_NR_frqrelations_Additional.MOS). TO REVERT: remove this method and its call in __init__
        """
        df = getattr(self.usid, 'ciq_extra', {}).get('XNrNrFreqRel')
        if df is None or df.shape[0] == 0 or 'nrfreqrelation' not in df.columns or 'nrfreqrelationid' not in df.columns: return []
        df = df.loc[df.nrfreqrelation.isin(self.df_gnb_cell.postcell) & df.nrfreqrelationid.notna()]
        if df.shape[0] == 0: return []
        # 31-Dec-2026 Vinay Gupta (Sawan Gupta UST, 4BN1044F test): SSB of this node's NR cells are made by the normal part
        # (nr_freqrel_intera_site_relation), so only the missing frequencies are taken from the CIQ. TO REVERT: remove the 3 lines below
        own = [self.ciq_is_own_nr_freq(self.df_gnb_cell, _.get('nrfreqrelationid'), _.get('nrarfcn')) for _ in df.to_dict('records')]
        df = df.loc[[not _ for _ in own]]
        if df.shape[0] == 0: return []
        sband_dict = {'A': 'N2500', 'K': 'N600', 'J': 'N1900', 'I': 'N2100'}
        nw_id = self.gnbdata.get("NRNetwork")
        lines = ['', '####:----------------> Extra frequencies from CIQ (NR-NR FreqRelation): NRFrequency, Profiles, '
                     'NRFreqRelation <----------------:####',
                 '## Created only if not on the node, existing relations are not changed']
        freq_ids = {}
        for arfcn in df.nrfreqrelationid.unique():
            band, scs = self.ciq_nr_band_scs(arfcn)
            freq_ids[arfcn] = F'{arfcn}-{scs}'
            lines.extend([
                F'pr {self.nrnwmo},NRFrequency={freq_ids[arfcn]}$',
                F'if $nr_of_mos = 0',
                F'    crn {self.nrnwmo},NRFrequency={freq_ids[arfcn]}',
                F'    arfcnValueNRDl {arfcn}',
                F'    smtcDuration 1',
                F'    smtcOffset 0',
                F'    smtcPeriodicity 20',
                F'    smtcScs {scs}',
                F'    end',
                F'fi',
            ])
        prof_mos = ['Mcpc=1,McpcPCellNrFreqRelProfile', 'Mcpc=1,McpcPSCellNrFreqRelProfile',
                    'TrafficSteering=1,TrStSaNrFreqRelProfile', 'UeMC=1,UeMCNrFreqRelProfile']
        done_prof = set()
        for row in df.to_dict('records'):
            cell, arfcn = row['nrfreqrelation'], row['nrfreqrelationid']
            sband = sband_dict.get(cell[0])
            prof = F'{arfcn}_{sband}_{cell[10] if len(cell) > 10 else "1"}' if sband else None
            if prof and prof not in done_prof:
                done_prof.add(prof)
                for p in prof_mos:
                    lines.extend([F'pr GNBCUCPFunction=1,{p}={prof}$', F'if $nr_of_mos = 0', F'    crn GNBCUCPFunction=1,{p}={prof}',
                                  F'    ueConfGroupType 0', F'    end', F'fi'])
            rel_ldn = F'GNBCUCPFunction=1,NRCellCU={cell},NRFreqRelation={arfcn}'
            lines.extend([
                F'pr {rel_ldn}$',
                F'if $nr_of_mos = 0',
                F'    crn {rel_ldn}',
                F'    addSCellCandThresh 15',
                F'    anrMeasOn true',
                F'    caFreqRelMeasProfileRef CarrierAggregation=1,CaFreqRelMeasProfile=Default',
            ] + [F'    {a} {row.get(c)}' for a, c in [('cellReselectionPriority', 'cellreselectionpriority'),
                                                     ('cellReselectionSubPriority', 'cellreselectionsubpriority')]
                 if row.get(c) is not None] + ([
                F'    mcpcPCellNrFreqRelProfileRef Mcpc=1,McpcPCellNrFreqRelProfile={prof}',
                F'    mcpcPSCellNrFreqRelProfileRef Mcpc=1,McpcPSCellNrFreqRelProfile={prof}',
            ] if prof else []) + [
                F'    mdtMeasOn true',
                F'    nRFrequencyRef NRNetwork={nw_id},NRFrequency={freq_ids[arfcn]}',
                F'    nrdcA4ThrRsrpFreqOffset 0',
                F'    offloadNrFreqRelProfileRef TrafficOffload=1,OffloadNrFreqRelProfile=Default',
                F'    pMax 30',
                F'    plmnRestriction false',
                F'    qOffsetFreq 0',
                F'    qRxLevMin -118',
                F'    redCapEnabled false',
                F'    removeSCellCandThresh 5',
                F'    sIntraSearchP 62',
                F'    tReselectionNR 2',
                F'    threshXHighP 4',
                F'    threshXLowP 0',
                F'    trStPSCellNrFreqRelProfileRef TrafficSteering=1,TrStPSCellNrFreqRelProfile=Default',
            ] + ([F'    trStSaNrFreqRelProfileRef TrafficSteering=1,TrStSaNrFreqRelProfile={prof}'] if prof else []) + [
                F'    ucmNrFreqRelProfileRef UeCovMeas=1,UcmNrFreqRelProfile=Default',
            ] + ([F'    ueMCNrFreqRelProfileRef UeMC=1,UeMCNrFreqRelProfile={prof}'] if prof else []) + [
                F'    end',
                F'fi',
            ])
        return lines + ['']

    def nr_ca_b41_1c_2c(self):
        lines = []
        if self.df_gnb_cell.loc[self.df_gnb_cell.addcell].shape[0] > 0:
            aa = 1
        return lines
    
    @staticmethod
    def activity_check(activity):
        return [
            F'####:----------------> {activity} Check <----------------:####',
            F'hget GNBDUFunction=1,RadioBearerTable=1,DataRadioBearer=1$ dlMaxRetxThreshold',
            F'hget ^NRCellDU=.* ^ssb(FrequencyAutoSelected|Frequency|SubCarrierSpacing|Periodicity|Offset|Duration)$',
            F'hget ^NRCellCU=.* ^smtc(Periodicity|Offset|Duration)$|transmitSib(2|4|5)$',
            F'hget ^NRFrequency=.* arfcnValueNRDl|^band(List|ListManual)|gscn$|^smtc(Duration|Offset|Periodicity|Scs)$',
            F'hget ^NRFreqRelation=.* cellReselectionPriority|nRFrequencyRef|qRxLevMin|^tReselectionNR$|threshXHighP|threshXLowP',
        ]
    
    def cr_file_path(self):
        if len(self.script_list) == 0: return
        import os
        self.script_file = os.path.join(self.usid.base_dir, *self.relative_path)
        out_dir = os.path.dirname(self.script_file)
        if not os.path.exists(out_dir): os.makedirs(out_dir)
