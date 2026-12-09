from .tmo_usid_data import tmo_usid_data
from .tmo_xml_base import tmo_xml_base
from .tmo_data import global_amos_logic
from .tmo_xml_mos_model import tmo_xml_mos_model
import re


class nr_09c_N41_Para(tmo_xml_mos_model, tmo_xml_base):
    # 20-Nov-2026 | Changed by: Vinay Gupta | MOS to XML (UST conversion list), MOS kept in BACKUP_SCRIPT
    # rpc load order (message-id n41para_<group>): features first, then CU-CP, CU-UP, DU, references last
    NR10_POST_MOS = True     # 25-Nov-2026 (Amit Kumar, UST): see nr10_post_relations()
    RPC_ORDER = ['SystemFunctions', 'NodeSupport', 'GNBCUCPFunction', 'GNBCUUPFunction', 'GNBDUFunction']

    def __init__(self, usid: tmo_usid_data, node: str):
        super().__init__(usid=usid, node=node)
        if len(self.gnbdata) == 0: return
        if len(self.df_gnb_cell.loc[self.df_gnb_cell.addcell].index) == 0: return
        if self.df_gnb_cell.loc[(self.df_gnb_cell.postcell.str.startswith('A'))].shape[0] == 0: return
        if self.df_gnb_cell.loc[(self.df_gnb_cell.addcell &
                                 self.df_gnb_cell.postcell.str.startswith('A'))].shape[0] == 0: return
        self.air_6648_6649 = len([True for _ in self.df_gnb_cell.frutypecix if
                                  len([radio for radio in _ if re.match('AIR.*64.*', radio)]) > 0]) > 0
        self.script_list += self.get_lock_cells()
        self.script_list += global_amos_logic()
        self.script_list += self.parameter_settings()
        self.script_list += self.software_update()
        self.script_list += self.get_unlock_cells()
        if len(self.script_list) > 0:
            self.script_list = self.activity_check('Pre') + self.script_list + self.activity_check('Post')
            # XML is the main script, the same MOS goes to BACKUP_SCRIPT
            self.write_backup_script_file(script_list=self.script_list)
            try:
                rpcs = self.xml_parameter_settings()
                self.script_list = [self.rcp_msg_capabilities()] + rpcs + [self.rcp_msg_close()] if len(rpcs) > 0 else []
                # 25-Nov-2026 (Amit Kumar, UST): commands not in XML go to the end of NR10 (see nr10_post_relations)
                if self.NR10_POST_MOS and len(rpcs) > 0:
                    self.usid.__dict__.setdefault('nr10_post_mos', {}).setdefault(self.node, []).extend(self.nr10_post_relations())
            except Exception as e:
                self.usid.log.info(F'nr_09c_N41_Para {self.node}: XML not created ({e}), MOS script available in BACKUP_SCRIPT')
                self.script_list = []

    def xml_parameter_settings(self) -> list:
        """
        Same settings as parameter_settings() (MOS), checks done on the node model (see tmo_xml_mos_model).
        Not in XML (MOS only, BACKUP_SCRIPT): lock/unlock cells, scw (RP2508, RC960, RP904, RP3290),
        FmAlarmType isNotified, activity checks.
        """
        self.model_init(skip_files=('nr_09c_N41_Para',))
        a_du = self.find(r'GNBDUFunction=1,NRCellDU=A', 'NRCellDU')
        a_cu = self.find(r'GNBCUCPFunction=1,NRCellCU=A', 'NRCellCU')
        if len(a_du) == 0: return []
        all_du = self.find(r'GNBDUFunction=1,NRCellDU=', 'NRCellDU')
        feature = lambda cxc: self.x_set(F'SystemFunctions=1,Lm=1,FeatureState={cxc}', {'featureState': 'ACTIVATED'}, force=True)
        aas_b41 = self.radio_match(r'AIR.*64...*B41')
        cucp, cuup, du = 'GNBCUCPFunction=1', 'GNBCUUPFunction=1', 'GNBDUFunction=1'

        # ResourcePartition FWA / SA -> 5qi table 2
        for fn, table in [(cucp, 'CUCP5qiTable'), (cuup, 'CUUP5qiTable'), (du, 'DU5qiTable')]:
            for rp in ['FWA', 'SA']:
                self.x_set(F'{fn},ResourcePartitions=1,ResourcePartition={rp}', {'related5qiTableRef': F'{fn},{table}=2'})
        # SrPeriodicityPoolSet
        self.x_set(F'{du},SrPeriodicityPoolSet=1', {
            'fddTddUlDlPattern': 'TDD_ULDL_PATTERN_01', 'noOfSrResourcesPool1': '2', 'noOfSrResourcesPool3': '53',
            'srPeriodicityPool1': 'SR_PERIODICITY_SL10', 'srPeriodicityPool2': 'SR_PERIODICITY_SL20', 'srPeriodicityPool3': 'SR_PERIODICITY_SL40',
            'srPeriodicityPool4': 'SR_PERIODICITY_SL80', 'srPeriodicityPool5': 'SR_PERIODICITY_SL160', 'subCarrierSpacing': '30'})
        if aas_b41: self.x_set_all(r'GNBDUFunction=1,NRCellDU=A', 'NRCellDU', {'ssbPowerBoostMMimoSleep': '3'})
        # CommonBeamforming of the A cell sector carriers
        for cell in a_du:
            sc = self.get(cell, 'nRSectorCarrierRef')
            if sc: self.x_set(F'{sc},CommonBeamforming=1', {'coverageShape': 'MACRO_1', 'digitalTilt': '0'})
        self.x_set(cuup, {'dcDlPdcpInitialScgRate': '100', 'dcDlAggActTime': '1'})
        self.x_set(cucp, {'nasInactivityTime': '10'})
        self.x_set(F'{du},Rrc=1', {'n310': '10'})
        self.x_set(F'{du},DU5qiTable=1,DU5qi=1', {'puschRepRef': F'{du},UeCC=1,PuschRep=VoNR_Dynamic'})
        for qi in ['6', '7', '8', '9', '129']:
            self.x_set(F'{du},DU5qiTable=1,DU5qi={qi}', {'schedulingProfileRef': F'{du},UeCC=1,SchedulingProfile=NSA_5QI{qi}'})
        # 24-Nov-2026 (Vinay Gupta, UST review UP30976A): system created MO, always on the node -> force (was skipped on new BB)
        self.x_set(F'{cucp},QciProfileEndcConfigExt=1', {'initialUplinkConf': 'SCG'}, force=True)
        self.x_set_all(r'GNBCUUPFunction=1,CUUP5qiTable=[12],CUUP5qi=([6789]|128|129)$', 'CUUP5qi', {'estimatedE2ERTT': '100'})

        # UeGroupSelectionProfile=2
        self.x_set(F'{cucp},UeGroupSelection=1', {}, create=not self.exists(F'{cucp},UeGroupSelection=1'))
        ldn = F'{cucp},UeGroupSelection=1,UeGroupSelectionProfile=2'
        self.x_set(ldn, {'ueGroupId': '2', 'ueGroupPriority': '15', 'selectionCriteria': '5qi>=5'}, create=not self.exists(ldn))
        # CaSCellHandling SA / NSA
        self.x_set(F'{du},UeCA=1', {}, create=not self.exists(F'{du},UeCA=1'))
        self.x_set(F'{du},UeCA=1,CaSCellHandling=1', {}, create=not self.exists(F'{du},UeCA=1,CaSCellHandling=1'))
        for cfg, groups in [('SA', ['2', '1']), ('NSA', ['14'])]:
            ldn = F'{du},UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg={cfg}'
            if not self.exists(ldn):
                self.x_set(ldn, {'sCellActDeactDataThres': '100', 'sCellActDeactDataThresHyst': '20', 'sCellDeactDelayTimer': '80',
                                 'sCellActProhibitTimer': '10', 'sCellDeactProhibitTimer': '250', 'ueGroupList': groups}, create=True)
            else:
                self.x_set(ldn, {'sCellActDeactDataThresHyst': '20', 'sCellDeactDelayTimer': '80', 'sCellDeactProhibitTimer': '250'})
        self.x_set_all(r'NRCellDU=', 'NRCellDU', {'caSCellHandlingRef': F'{du},UeCA=1,CaSCellHandling=1'})

        # BoCS 1.5 (AAS radio AIR64xx B41), MOS runs it again for AIR64xx (air_6648_6649)
        ep, tsg = F'{cucp},EnergyPerformance=1,EpBoCS=1', F'{cucp},TimeSchedulingGroup=1'
        adv, prof, tsw = F'{ep},EpBoosterAdvCfg=1', F'{ep},EpBoosterCellProfile=1', F'{tsg},TimeSchedulingWindow=1'
        if aas_b41 or self.air_6648_6649:
            if not self.usid.client.timeZone: self.x_set_all(r'GNBCUCPFunction=1,NRCellCU=', 'NRCellCU', {'epBoCSMode': 'DISABLED'})
            for ldn in [adv, prof, tsg, tsw]: self.x_set(ldn, {}, create=True)
            self.x_set(tsw, {'epBoosterCellProfileRef': prof})
            self.x_set(prof, {'epBoosterAdvCfgRef': adv})
            self.x_set_all(r'GNBCUCPFunction=1,NRCellCU=A', 'NRCellCU', {'epBoCSTimeSchedulingGroupRef': tsg})
            des = self.find(r'NRCellCU=A.*,DESManagementFunction=1$', 'DESManagementFunction')
            if any(self.is_val(self.get(_, 'desSwitch'), 'true') for _ in des):
                for ldn in des: self.x_set(ldn, {'desSwitch': 'false'})
                self.x_set_all(r'GNBCUCPFunction=1,NRCellCU=A', 'NRCellCU', {'epBoCSMode': 'TIME'})
            self.x_set(prof, {'wakeupRequiredTime': '600', 'sleepUcfThreshBooster': '1500', 'wakeupUcfThresh': '2500'})
            self.x_set(adv, {'wakeupPeriodicEsDuration': '120', 'sleepFilterTimePercentage': '90', 'sleepRelBoosterFilterTimePerc': '90',
                             'sleepEvaluateTimeWindow': '360', 'sleepUcfWakeupThreshFactor': '40', 'wakeupFilterTimePercentage': '80',
                             'wakeupEvaluateTimeWindow': '600', 'wakeupMissingSampleTime': '300'})
            feature('CXC4012772')
            self.x_set(F'{du},UeCC=1,ResourceAllocTypeDl=Default,ResourceAllocTypeDlUeCfg=Base',
                       {'prefUeResourceAllocDlTypeFr1': 'RESOURCE_ALLOCATION_TYPE_1'})

        # BoCS 1.5 continuation: epLoadMonitoringEnabled on co-sector relations (relations present on the node)
        sector_map = {301: (1, 21), 302: (2, 22), 303: (3, 23), 304: (4, 24), 311: (1, 21), 312: (2, 22), 313: (3, 23), 314: (4, 24),
                      321: (1, 21), 322: (2, 22), 323: (3, 23), 324: (4, 24)}
        rels = [_ for _ in self.find(r'NRCellCU=A.*NRCellRelation=', 'NRCellRelation')
                if not self.is_val(self.get(_, 'coverageIndicator'), '0', 'NONE')
                and 'NRFreqRelation=5' not in str(self.get(_, 'nRFreqRelationRef') or '')]
        if len(rels) > 0:
            if any(str(self.get(_, 'nRCellRef') or '').startswith(('NRCellCU=', 'GNBCUCPFunction=1,NRCellCU=')) for _ in rels):
                self.x_set(cucp, {'resourceStatusReportF1Enabled': 'true'})
            for rel in rels:
                src = self.get(rel.split(',NRCellRelation=')[0], 'cellLocalId')
                ext = self.get(str(self.get(rel, 'nRCellRef') or ''), 'cellLocalId')
                if str(src).isdigit() and str(ext).isdigit() and int(ext) in sector_map.get(int(src), ()):
                    self.x_set(rel, {'epLoadMonitoringEnabled': 'true'})

        # Auto DST / BoCS time window (UTC) per time zone
        qs_cells = self.find(r'GNBDUFunction=1,NRCellDU=[QS]', 'NRCellDU')
        if (len(a_du) > 0 and len(qs_cells) == 0) or self.air_6648_6649:
            tz = self.usid.client.timeZone
            offset = {'US/Hawaii': '-10:00', 'US/Pacific': '-08:00', 'US/Mountain': '-07:00', 'US/Central': '-06:00', 'US/Eastern': '-05:00'}
            window = {'US/Eastern': ('06:00', '10:45'), 'US/Central': ('07:00', '11:45'), 'US/Mountain': ('08:00', '12:45'),
                      'US/Pacific': ('09:00', '13:45'), 'US/Hawaii': ('11:00', '15:45')}
            if tz in offset: self.x_set('NodeSupport=1,TimeSettings=1', {'timeOffset': offset[tz]}, force=True)
            if tz in window: self.x_set(tsw, {'startTime': window[tz][0], 'stopTime': window[tz][1]})
            if len(a_du) > 0 and len(qs_cells) == 0:
                self.x_set(adv, {'sleepEvaluateTimeWindow': '360', 'sleepUcfWakeupThreshFactor': '60'})
                self.x_set(prof, {'sleepUcfThreshBooster': '3500'})

        # NR Booster Carrier Sleep - TDD traffic based (cells in epBoCSMode TIME)
        time_cells = [_ for _ in self.find(r'NRCellCU=', 'NRCellCU') if self.is_val(self.get(_, 'epBoCSMode'), '1', 'TIME')]
        if len(time_cells) > 0:
            for ldn in time_cells: self.x_set(ldn, {'epBoCSMode': 'MULTI_LAYER_TRAFFIC'})
            self.x_set(adv, {'wakeupPeriodicEsDuration': '0', 'sleepEvaluateTimeWindow': '600'})
            self.x_set(prof, {'sleepUcfThreshBooster': '2500'})

        # NR Capacity Boost MB (Gen3 SW, AIR64xx, < 7 A/Q/S cells, CXC4012510 active)
        aqs = self.find(r'GNBDUFunction=1,NRCellDU=[AQS]', 'NRCellDU')
        gen3 = re.search(r'/2\b', str(self.gnbdata.get('sw') or '')) is not None
        lic = self.is_val(self.get('SystemFunctions=1,Lm=1,FeatureState=CXC4012510', 'featureState'), '1', 'ACTIVATED')
        if gen3 and self.radio_match(r'AIR.*64...*B..') and len(aqs) < 7 and lic:
            for ldn in aqs: self.x_set(ldn, {'srsHoppingBandwidth': 'FULL'})
            ok = [_ for _ in aqs if self.is_val(self.get(_, 'advancedDlSuMimoEnabled'), 'true')
                  and not self.is_val(self.get(_, 'tddSpecialSlotPattern'), '2') and not self.is_val(self.get(_, 'tddUlDlPattern'), '2')]
            feature('CXC4012790')
            for ldn in ok: self.x_set(ldn, {'srsCapacityBoostEnabled': 'true'})

        # CB MU MIMO (AIR64xx B41)
        if aas_b41:
            feature('CXC4012406')
            self.x_set_all(r'GNBDUFunction=1,NRCellDU=A', 'NRCellDU', {'dlMaxMuMimoLayers': '8'})
        # Energy-optimized Slot Allocation
        feature('CXC4012795')
        self.x_set(F'{du},RadioBearerTable=1,SignalingRadioBearer=1', {'rlcAckPduDelayMode': 'NO_DELAY'})
        self.x_set(F'{du},UeCC=1,RadioLinkControl=1,DrbRlc=Default,DrbRlcUeCfg=Base', {'rlcAckPduDelayMode': 'BALANCED'})
        # Priority Paging
        feature('CXC4012781')
        self.x_set(F'{du},AdmissionControl=1', {'pagingPrioThreshold': 'PRIO_LEVEL_6'})
        self.x_set(F'{cucp},UeGroupSelection=1,UeAdmissionGroupDefinition=E911_Users',
                   {'selectionCriteria': 'rrcEstResCause == emergency || arp==6 || pagingPrio == 6'})
        self.x_set(F'{cucp},UeGroupSelection=1,UeAdmissionGroupDefinition=WPS_Users',
                   {'selectionCriteria': '5qi==128 || rrcEstResCause==mps-PriorityAccess || qci==128 || arp<6 || pagingPrio<6'})
        # MPS priority indication
        feature('CXC4012782')
        self.x_set(F'{cucp},PriorityService=1', {'mpsPriorityForRwr': 'true', 'arp5qiPairList': [
            {'arp': '0', 'profile5qi': '128'}, {'arp': '6', 'profile5qi': '1'}]}, create=True)
        # DL L4S
        feature('CXC4012710')
        l4s_up, drb = F'{cuup},UeCC=1,L4sCfg=1', F'{cuup},UeCC=1,Drb=5QI6_L4S'
        self.x_set(l4s_up, {'dlL4sHighThresh': '40', 'dlL4sLowThresh': '20', 'dlL4sMode': 'QUEUE_BASED'}, create=True)
        self.x_set(drb, {}, create=True)
        self.x_set(F'{drb},DrbUeCfg=Base', {'aqmCfgRef': F'{cuup},UeCC=1,AqmCfg=Default_other', 'dcDlCfgRef': F'{cuup},UeCC=1,DcDlCfg=Default',
                                            'l4sCfgRef': l4s_up}, create=True)
        for table in ['1', '2']: self.x_set(F'{cuup},CUUP5qiTable={table},CUUP5qi=6', {'drbRef': drb})
        # UL L4S
        feature('CXC4012749')
        l4s_du = F'{du},UeCC=1,L4sCfg=1'
        self.x_set(l4s_du, {'ulL4sHighThresh': '40', 'ulL4sLowThresh': '20', 'ulL4sMode': 'QUEUE_BASED'}, create=True)
        for table in ['1', '2']: self.x_set(F'{du},DU5qiTable={table},DU5qi=6', {'l4sCfgRef': l4s_du})
        # Uplink Configured Grant
        feature('CXC4012596')

        # SD_6001 UE group, UeBb / ConfiguredGrant / Prescheduling / DRX profiles
        ldn = F'{cucp},UeGroupSelection=1,UeGroupSelectionProfile=SD_6001'
        if not self.exists(ldn):
            self.x_set(ldn, {'selectionCriteria': 'snssai==0x01001771', 'ueGroupId': '6', 'ueGroupPriority': '98'}, create=True)
        self.x_set(ldn, {'ueGroupPriority': '98'})
        uebb = F'{du},UeCC=1,UeBb=1,UeBbProfile=Default'
        for cfg, groups in [('SD_6001', ['6']), ('VoNR', ['1'])]:
            self.x_set(F'{uebb},UeBbProfileUeCfg={cfg}', {'ueGroupList': groups}, create=not self.exists(F'{uebb},UeBbProfileUeCfg={cfg}'))
        self.x_set_all(r'NRCellDU=', 'NRCellDU', {'ueBbProfileRef': uebb})
        cg = F'{du},UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001'
        if not self.exists(cg):
            self.x_set(cg, {'configuredGrantMode': 'SINGLE', 'configuredGrantDataSize': '0', 'configuredGrantPeriodicity': '10',
                            'userLabel': 'UL_grant_SD_6001'}, create=True)
        self.x_set(cg, {'configuredGrantMode': 'SINGLE'})
        self.x_set(F'{uebb},UeBbProfileUeCfg=SD_6001', {'configuredGrantUeCfgRef': cg})
        pre = F'{du},UeCC=1,Prescheduling=1,PreschedulingUeCfg=SD_6001'
        # 24-Nov-2026 (Vinay Gupta): MOS value 0 = DISABLE in GNBDU PreschedulingMode (NO_OVERRIDE is the LTE/Lrat enum)
        self.x_set(pre, {'preschedulingUeMode': 'DISABLE'}, create=not self.exists(pre))
        self.x_set(F'{uebb},UeBbProfileUeCfg=SD_6001', {'preschedulingUeCfgRef': pre})
        drx = F'{du},UeCC=1,DrxProfile=Default,DrxProfileUeCfg=SD_6001'
        self.x_set(drx, {'drxEnabled': 'false', 'ueGroupList': ['6']}, create=not self.exists(drx))
        self.x_set(F'{cucp},CarrierAggregation=1,CaCellProfile=Default,CaCellProfileUeCfg=VoNR', {'ueGroupList': ['1']})
        return self.build_rpc_list(msg_prefix='n41para', group_order=self.RPC_ORDER)

    def parameter_settings(self):
        lines = [F"""

####:----------------> Pre Check <----------------:####
pr GNBDUFunction=1,NRCellDU=A
if $nr_of_mos = 0
    print  ERROR: B41 NR cell found !!!
    l-
    return
fi

####:----------------> Configuration for N41 Cells Only <----------------:####
set GNBCUCPFunction=1,ResourcePartitions=1,ResourcePartition=FWA$ related5qiTableRef GNBCUCPFunction=1,CUCP5qiTable=2
set GNBCUUPFunction=1,ResourcePartitions=1,ResourcePartition=FWA$ related5qiTableRef GNBCUUPFunction=1,CUUP5qiTable=2
set GNBDUFunction=1,ResourcePartitions=1,ResourcePartition=FWA$ related5qiTableRef GNBDUFunction=1,DU5qiTable=2

#### GNBDUFunction=1,SrPeriodicityPoolSet=1
pr GNBDUFunction=1,SrPeriodicityPoolSet=1$
if $nr_of_mos != 0
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ fddTddUlDlPattern 1
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ noOfSrResourcesPool1 2
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ noOfSrResourcesPool3 53
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ srPeriodicityPool1 7
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ srPeriodicityPool2 9
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ srPeriodicityPool3 10
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ srPeriodicityPool4 11
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ srPeriodicityPool5 12
    set1x GNBDUFunction=1,SrPeriodicityPoolSet=1$ subCarrierSpacing 30
    commit
fi

set GNBCUCPFunction=1,ResourcePartitions=1,ResourcePartition=FWA related5qiTableRef GNBCUCPFunction=1,CUCP5qiTable=2
set GNBCUCPFunction=1,ResourcePartitions=1,ResourcePartition=SA related5qiTableRef GNBCUCPFunction=1,CUCP5qiTable=2
set GNBCUUPFunction=1,ResourcePartitions=1,ResourcePartition=FWA related5qiTableRef GNBCUUPFunction=1,CUUP5qiTable=2
set GNBCUUPFunction=1,ResourcePartitions=1,ResourcePartition=SA related5qiTableRef GNBCUUPFunction=1,CUUP5qiTable=2
set GNBDUFunction=1,ResourcePartitions=1,ResourcePartition=FWA related5qiTableRef GNBDUFunction=1,DU5qiTable=2
set GNBDUFunction=1,ResourcePartitions=1,ResourcePartition=SA related5qiTableRef GNBDUFunction=1,DU5qiTable=2


get FieldReplaceableUnit productData AIR.*64...*B41
if $nr_of_mos = 0
    l echo $date1 "Radio does not have AIR6449_6419B41"
else
    set GNBDUFunction=1,NRCellDU=A ssbPowerBoostMMimoSleep 3
fi

func getsectorval
    $var6 = $6
endfunc

mr nrcelldus
ma nrcelldus GNBDUFunction=1,NRCellDU=A
for $mo in nrcelldus
    get $mo nRSectorCarrierRef > $nrseccarrier
    getsectorval $nrseccarrier
    $nrseccarrier = $var6
    pr $nrseccarrier,CommonBeamforming=1$
    if $nr_of_mos > 0
        set $nrseccarrier,CommonBeamforming=1$ coverageShape 1
        set $nrseccarrier,CommonBeamforming=1$ digitalTilt 0
    fi
done
mr nrcelldus
unset $mo
unset $nrseccarrier
unset $var6

set GNBCUUPFunction=1$ dcDlPdcpInitialScgRate 100
set GNBCUCPFunction=1$ nasInactivityTime 10
set GNBCUUPFunction=1$ dcDlAggActTime 1
set GNBDUFunction=1,Rrc=1$ n310 10
set GNBDUFunction=1,DU5qiTable=1,DU5qi=1$ puschRepRef GNBDUFunction=1,UeCC=1,PuschRep=VoNR_Dynamic
set GNBDUFunction=1,DU5qiTable=1,DU5qi=6$ schedulingProfileRef GNBDUFunction=1,UeCC=1,SchedulingProfile=NSA_5QI6
set GNBDUFunction=1,DU5qiTable=1,DU5qi=7$ schedulingProfileRef GNBDUFunction=1,UeCC=1,SchedulingProfile=NSA_5QI7
set GNBDUFunction=1,DU5qiTable=1,DU5qi=8$ schedulingProfileRef GNBDUFunction=1,UeCC=1,SchedulingProfile=NSA_5QI8
set GNBDUFunction=1,DU5qiTable=1,DU5qi=9$ schedulingProfileRef GNBDUFunction=1,UeCC=1,SchedulingProfile=NSA_5QI9
set GNBDUFunction=1,DU5qiTable=1,DU5qi=129$ schedulingProfileRef GNBDUFunction=1,UeCC=1,SchedulingProfile=NSA_5QI129

set GNBCUCPFunction=1,QciProfileEndcConfigExt=1$ initialUplinkConf 1
set GNBCUUPFunction=1,CUUP5qiTable=[12],CUUP5qi=[6789]$ estimatedE2ERTT 100
set GNBCUUPFunction=1,CUUP5qiTable=[12],CUUP5qi=128$ estimatedE2ERTT 100
set GNBCUUPFunction=1,CUUP5qiTable=[12],CUUP5qi=129$ estimatedE2ERTT 100

pr GNBCUCPFunction=1,UeGroupSelection=1$
if $nr_of_mos = 0
    cr GNBCUCPFunction=1,UeGroupSelection=1
fi
pr GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=2$
if $nr_of_mos = 0
    crn GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=2
    ueGroupId 2
    ueGroupPriority 15
    selectionCriteria 5qi>=5
    end
else
    set GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=2$ ueGroupId 2
    set GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=2$ ueGroupPriority 15
    set GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=2$ selectionCriteria 5qi>=5
fi

pr GNBDUFunction=1,UeCA=1$
if $nr_of_mos = 0
    cr GNBDUFunction=1,UeCA=1
fi
pr GNBDUFunction=1,UeCA=1,CaSCellHandling=1$
if $nr_of_mos = 0
    cr GNBDUFunction=1,UeCA=1,CaSCellHandling=1
fi
pr GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=SA
if $nr_of_mos = 0
    crn GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=SA
    sCellActDeactDataThres 100
    sCellActDeactDataThresHyst 20
    sCellDeactDelayTimer 80
    sCellActProhibitTimer 10
    sCellDeactProhibitTimer 250
    ueGroupList 2 1
    end
else
    set GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=SA$ sCellActDeactDataThresHyst 20
    set GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=SA$ sCellDeactDelayTimer 80
    set GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=SA$ sCellDeactProhibitTimer 250
fi
pr GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=NSA
if $nr_of_mos = 0
    crn GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=NSA
    sCellActDeactDataThres 100
    sCellActDeactDataThresHyst 20
    sCellDeactDelayTimer 80
    sCellActProhibitTimer 10
    sCellDeactProhibitTimer 250
    ueGroupList 14
    end
else
    set GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=NSA$ sCellActDeactDataThresHyst 20
    set GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=NSA$ sCellDeactDelayTimer 80
    set GNBDUFunction=1,UeCA=1,CaSCellHandling=1,CaSCellHandlingUeCfg=NSA$ sCellDeactProhibitTimer 250
fi
set GNBDUFunction=1,NRCellDU= caSCellHandlingRef GNBDUFunction=1,UeCA=1,CaSCellHandling=1



##################################################################################
### BoCS 1.5 AAS radio check
##################################################################################
func BOCS_RA1
    ### BoCS 1.5 AAS radio check
    get SysM=1,TimeM=1,DateAndTime=1 timeZone > $TimeZ
    l echo "TimeZone current setting value are" $TimeZ
    if $TimeZ =  
        l echo "No TimeZone is currently set on the node EXIT"
        set GNBCUCPFunction=1,NRCellCU epBoCSMode 0
    fi
    
    cr GNBCUCPFunction=1,EnergyPerformance=1,EPBoCS=1,EPBoosterAdvCfg=1
    cr GNBCUCPFunction=1,EnergyPerformance=1,EPBoCS=1,EPBoosterCellProfile=1
    cr GNBCUCPFunction=1,TimeSchedulingGroup=1
    cr GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1
    set TimeSchedulingGroup=1,TimeSchedulingWindow=1 epBoosterCellProfileRef EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1
    set GNBCUCPFunction=1,EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 epBoosterAdvCfgRef EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1
    set GNBCUCPFunction=1,NRCellCU=A epBoCSTimeSchedulingGroupRef GNBCUCPFunction=1,TimeSchedulingGroup=1
    
    get NRCellCU=A.*,DESManagementFunction=1 desSwitch > $DEAS
    if $DEAS = true
        set NRCellCU=A.*,DESManagementFunction=1 desSwitch false
        set GNBCUCPFunction=1,NRCellCU=A.* epBoCSMode 1
    fi
    
    set GNBCUCPFunction=1,EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 wakeupRequiredTime 600
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1  wakeupPeriodicEsDuration 120
    set EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 sleepUcfThreshBooster 1500
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepFilterTimePercentage 90
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepRelBoosterFilterTimePerc 90
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepEvaluateTimeWindow 360
    set EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 wakeupUcfThresh 2500
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepUcfWakeupThreshFactor 40
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 wakeupFilterTimePercentage 80
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 wakeupEvaluateTimeWindow 600
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 wakeupMissingSampleTime 300
    
    //set GNBCUCPFunction=1 altDepHBoCSEnabled true (in pre script) 
    #### NR Flexible DL Resource Allocation Type - AAS Radio check
    set CXC4012772 featurestate 1
    set GNBDUFunction=1,UeCC=1,ResourceAllocTypeDl=Default,ResourceAllocTypeDlUeCfg=Base prefUeResourceAllocDlTypeFr1 2
endfunc

#####  MUST BE AAS Radio 6449/6419 
mr AAS_check 
ma AAS_check FieldReplaceableUnit productData AIR.*64...*B41
pr AAS_check
if $nr_of_mos != 0
    $BOCS_RA1 = yes
else
    $BOCS_RA1 = no
fi
if $BOCS_RA1 = no
    l echo $date1 "Radio does not have AIR6449_6419B41"
    break
else
    BOCS_RA1
fi

{'' if self.air_6648_6649 else '#### '}BOCS_RA1

""" + self.mos_load_monitor() + F"""
###########################################
## Auto DST for BoCS 1.5
###########################################
func Bocs_TimeWindow_Update
    $dst_var1[dayRule] = 0
    get TimeSettings daylightSavingTimeStartDate > $dst_var1
    if $dst_var1[dayRule] = 0
        ##On U.S, 2nd week of March are DST starting date and 1st week of Nov are DST Ending
        set TimeSettings daylightSavingTimeStartDate dayRule=Sun>=8,month=3,time=02:00
        set TimeSettings daylightSavingTimeEndDate dayRule=Sun>=1,month=11,time=02:00
        set TimeSettings daylightSavingTimeOffset 1:00
    fi
    ### Change the time window to 6 AM till mid night local time. Note that the value we are setting are in LocalTime with timeOffset
    get SysM=1,TimeM=1,DateAndTime=1 timeZone > $TimeZ
    
    if $TimeZ = US/Hawaii
    set TimeSettings timeOffset -10:00
    fi
    if $TimeZ = US/Pacific
    set TimeSettings timeOffset -08:00
    fi
    if $TimeZ = US/Mountain
    set TimeSettings timeOffset -07:00
    fi
    if $TimeZ = US/Central
    set TimeSettings timeOffset -06:00
    fi
    if $TimeZ = US/Eastern
    set TimeSettings timeOffset -05:00
    fi
    
    //Set TimeSchedulingWindow(UTC)
    if $TimeZ = US/Eastern
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 stopTime  10:45
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 startTime 06:00
    fi
    if $TimeZ = US/Central
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 stopTime  11:45
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 startTime 07:00
    fi
    if $TimeZ = US/Mountain
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 stopTime  12:45
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 startTime 08:00
    fi
    if $TimeZ = US/Pacific
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 stopTime  13:45
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 startTime 09:00
    fi
    if $TimeZ = US/Hawaii
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 stopTime  15:45
    set GNBCUCPFunction=1,TimeSchedulingGroup=1,TimeSchedulingWindow=1 startTime 11:00
    fi
endfunc

pr NRCellDU=[QS]
$AutoDST_qs_count = $nr_of_mos
pr NRCellDU=[A]
if $nr_of_mos != 0 && $AutoDST_qs_count = 0
    Bocs_TimeWindow_Update
    ###################################################################################################
    ## BOCS optimized parameters update (TDD NR only)
    ###################################################################################################
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepEvaluateTimeWindow 360
    set EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 sleepUcfThreshBooster 3500
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepUcfWakeupThreshFactor 60
fi

{'' if self.air_6648_6649 else '#### '}Bocs_TimeWindow_Update

##### 25Q2 Updates

#### NR Booster Carrier Sleep-TDD Traffic Based
mr epBoCSMode_1
ma epBoCSMode_1 NRCellCU= epBoCSMode 1
if $nr_of_mos != 0
    set epBoCSMode_1 epBoCSMode 2
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 wakeupPeriodicEsDuration 0
    set EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 sleepUcfThreshBooster 2500
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepEvaluateTimeWindow 600
fi

#### NR Capacity Boost MB - formerly known as Reciprocity Enhancement (2x SRS capacity)*
func NRCapConfiguration
    set NRCellDU=[AQS] srsHoppingBandwidth 0
    hget nrcelldu=[AQS] advancedDlSuMimoEnabled|srsHoppingBandwidth|tddSpecialSlotPattern|tddUlDlPattern true 0 !2 !2
    mr NRCellDUVerification_PreCheck1
    ma NRCellDUVerification_PreCheck1 hget_group
    set FeatureState=CXC4012790 featureState 1
    set1 NRCellDUVerification_PreCheck1 srsCapacityBoostEnabled true
endfunc

pr upgradepackage=.*/2
if $nr_of_mos != 0
    $NRCapBoost_Gen3 = Yes
fi
get FieldReplaceableUnit productData AIR.*64...*B??.*
if $nr_of_mos != 0
    $NRCapBoost_AIR = Yes
fi
pr NRCellDU=[AQS]
$number_of_AQS = $nr_of_mos
if $number_of_AQS < 7
    $NRCapBoost_CellCount = Yes
fi
get FeatureState=CXC4012510 featureState$ > $NRCapBoost_PreLicense1
if $NRCapBoost_Gen3 = Yes && $NRCapBoost_AIR = Yes && $NRCapBoost_CellCount = Yes && $NRCapBoost_PreLicense1 ~ 1
    $PreCheck1 = 1
fi
if $PreCheck1 = 1
    NRCapConfiguration
fi

#### NR Booster Carrier Sleep-TDD Traffic Based
mr epBoCSMode_1
ma epBoCSMode_1 NRCellCU= epBoCSMode 1
if $nr_of_mos != 0
    set epBoCSMode_1 epBoCSMode 2
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 wakeupPeriodicEsDuration 0
    set EnergyPerformance=1,EpBoCS=1,EpBoosterCellProfile=1 sleepUcfThreshBooster 2500
    set EnergyPerformance=1,EpBoCS=1,EpBoosterAdvCfg=1 sleepEvaluateTimeWindow 600
fi

#### NR Capacity Boost MB - formerly known as Reciprocity Enhancement (2x SRS capacity)*
func NRCapConfiguration
    set NRCellDU=[AQS] srsHoppingBandwidth 0
    hget nrcelldu=[AQS] advancedDlSuMimoEnabled|srsHoppingBandwidth|tddSpecialSlotPattern|tddUlDlPattern true 0 !2 !2
    mr NRCellDUVerification_PreCheck1
    ma NRCellDUVerification_PreCheck1 hget_group
    set FeatureState=CXC4012790 featureState 1
    set1 NRCellDUVerification_PreCheck1 srsCapacityBoostEnabled true
endfunc
pr upgradepackage=.*/2
if $nr_of_mos != 0
    $NRCapBoost_Gen3 = Yes
fi
get FieldReplaceableUnit productData AIR.*64...*B??.*
if $nr_of_mos != 0
    $NRCapBoost_AIR = Yes
fi
pr NRCellDU=[AQS]
$number_of_AQS = $nr_of_mos
if $number_of_AQS < 7
    $NRCapBoost_CellCount = Yes
fi
get FeatureState=CXC4012510 featureState$ > $NRCapBoost_PreLicense1
if $NRCapBoost_Gen3 = Yes && $NRCapBoost_AIR = Yes && $NRCapBoost_CellCount = Yes && $NRCapBoost_PreLicense1 ~ 1
    NRCapConfiguration
fi

""" + self.mos_scw_fmalarm() + F"""
//25.Q1-v3 - CB MU MIMO prototype enhancement feature into the 24.Q2 Post upgrade scripts
get FieldReplaceableUnit productData AIR.*64...*B41
if $nr_of_mos != 0
set CXC4012406  featurestate 1
set NRCellDU=A.* dlMaxMuMimoLayers 8
fi

###################################
## Energy-optimized Slot Allocation
###################################
set FeatureState=CXC4012795 featureState 1
set GNBDUFunction=1,RadioBearerTable=1,SignalingRadioBearer=1 rlcAckPduDelayMode 0
set GNBDUFunction=1,UeCC=1,RadioLinkControl=1,DrbRlc=Default,DrbRlcUeCfg=Base rlcAckPduDelayMode 3

####################
## Priority Paging
####################
set SystemFunctions=1,Lm=1,FeatureState=CXC4012781 featureState 1
set GNBDUFunction=1,AdmissionControl=1 pagingPrioThreshold 6
set GNBCUCPFunction=1,UeGroupSelection=1,UeAdmissionGroupDefinition=E911_Users selectionCriteria rrcEstResCause == emergency || arp==6 || pagingPrio == 6
set GNBCUCPFunction=1,UeGroupSelection=1,UeAdmissionGroupDefinition=WPS_Users selectionCriteria 5qi==128 || rrcEstResCause==mps-PriorityAccess || qci==128 || arp<6 || pagingPrio<6

##########################
## MPS priority indication
##########################
set SystemFunctions=1,Lm=1,FeatureState=CXC4012782 featureState 1
cr GNBCUCPFunction=1,PriorityService=1
set GNBCUCPFunction=1,PriorityService=1 mpsPriorityForRwr true
set GNBCUCPFunction=1,PriorityService=1 arp5qiPairList arp=0,profile5QI=128;arp=6,profile5QI=1

####################
## DL L4S 
####################
set SystemFunctions=1,Lm=1,FeatureState=CXC4012710 featureState 1
cr GNBCUUPFunction=1,UeCC=1,L4sCfg=1
set GNBCUUPFunction=1,UeCC=1,L4sCfg=1 dlL4sHighThresh 40
set GNBCUUPFunction=1,UeCC=1,L4sCfg=1 dlL4sLowThresh 20
set GNBCUUPFunction=1,UeCC=1,L4sCfg=1  dlL4sMode 1
cr GNBCUUPFunction=1,UeCC=1,Drb=5QI6_L4S
lt Drb
set GNBCUUPFunction=1,UeCC=1,Drb=5QI6_L4S,DrbUeCfg=Base aqmCfgRef GNBCUUPFunction=1,UeCC=1,AqmCfg=Default_other
set GNBCUUPFunction=1,UeCC=1,Drb=5QI6_L4S,DrbUeCfg=Base dcDlCfgRef GNBCUUPFunction=1,UeCC=1,DcDlCfg=Default
set GNBCUUPFunction=1,UeCC=1,Drb=5QI6_L4S,DrbUeCfg=Base l4sCfgRef GNBCUUPFunction=1,UeCC=1,L4sCfg=1
set GNBCUUPFunction=1,CUUP5qiTable=1,CUUP5qi=6 drbRef GNBCUUPFunction=1,UeCC=1,Drb=5QI6_L4S
set GNBCUUPFunction=1,CUUP5qiTable=2,CUUP5qi=6 drbRef GNBCUUPFunction=1,UeCC=1,Drb=5QI6_L4S

###############################################
## UL L4S
###############################################
set SystemFunctions=1,Lm=1,FeatureState=CXC4012749 featureState 1
cr GNBDUFunction=1,UeCC=1,L4sCfg=1
set GNBDUFunction=1,UeCC=1,L4sCfg=1 ulL4sHighThresh 40
set GNBDUFunction=1,UeCC=1,L4sCfg=1 ulL4slowThresh 20
set GNBDUFunction=1,UeCC=1,L4sCfg=1 ulL4sMode 1     
set DU5qiTable=1,DU5qi=6 l4sCfgRef GNBDUFunction=1,UeCC=1,L4sCfg=1
set DU5qiTable=2,DU5qi=6 l4sCfgRef GNBDUFunction=1,UeCC=1,L4sCfg=1

""" + self.mos_rcds_scw() + F"""
## Uplink Configured Grant 
set CXC4012596 FeatureState 1

## Activate NR Service-Adaptive Prescheduling feature
##set SystemFunctions=1,Lm=1,FeatureState=CXC4012547 featureState 1
## Create UE Grouping for SD_6001

get GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=SD_6001
pr GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=SD_6001
if $nr_of_mos = 0
crn GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=SD_6001
selectionCriteria snssai==0x01001771
ueGroupId 6
ueGroupPriority 98
end
fi

set GNBCUCPFunction=1,UeGroupSelection=1,UeGroupSelectionProfile=SD_6001 ueGroupPriority 98

## Create UeBbProfile for SD_6001
ldc GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default
pr UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=SD_6001
if $nr_of_mos = 0
crn GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=SD_6001
ueGroupList 6
end
fi
set GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=SD_6001 ueGroupList 6

ldc GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default
pr GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=VoNR
if $nr_of_mos = 0
crn GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=VoNR
ueGroupList 1
end
fi
set GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=VoNR ueGroupList 1
set NRCellDU=* ueBbProfileRef GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default

## Create Configure Grant for SD_6001
pr GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001
if $nr_of_mos = 0
crn GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001
configuredGrantMode 1
configuredGrantDataSize 0
configuredGrantPeriodicity 10
userLabel UL_grant_SD_6001
end
fi

set GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001 configuredGrantMode 1
//set GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001 configuredGrantDataSize 0
//set GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001 configuredGrantPeriodicity 10
set GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=SD_6001 configuredGrantUeCfgRef GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=SD_6001

//set GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=VoNR configuredGrantUeCfgRef GNBDUFunction=1,UeCC=1,ConfiguredGrant=1,ConfiguredGrantUeCfg=VoNR

## Create Pre Scheduling for SD_6001
pr GNBDUFunction=1,UeCC=1,Prescheduling=1,PreschedulingUeCfg=SD_6001
if $nr_of_mos = 0
crn GNBDUFunction=1,UeCC=1,Prescheduling=1,PreschedulingUeCfg=SD_6001
preschedulingUeMode 0
end
fi
set GNBDUFunction=1,UeCC=1,Prescheduling=1,PreschedulingUeCfg=SD_6001 preschedulingUeMode 0
set GNBDUFunction=1,UeCC=1,UeBb=1,UeBbProfile=Default,UeBbProfileUeCfg=SD_6001 preschedulingUeCfgRef GNBDUFunction=1,UeCC=1,Prescheduling=1,PreschedulingUeCfg=SD_6001

## Adjust - FOA Testing Value Only - 
set UeGroupSelection=1,UeGroupSelectionProfile=SD_6001 ueGroupPriority 98

## Configure DRX profile
pr GNBDUFunction=1,UeCC=1,DrxProfile=Default,DrxProfileUeCfg=SD_6001
if $nr_of_mos = 0
crn GNBDUFunction=1,UeCC=1,DrxProfile=Default,DrxProfileUeCfg=SD_6001
drxEnabled false
ueGroupList 6
end
fi

set GNBDUFunction=1,UeCC=1,DrxProfile=Default,DrxProfileUeCfg=SD_6001 ueGroupList 6
set GNBDUFunction=1,UeCC=1,DrxProfile=Default,DrxProfileUeCfg=SD_6001 drxEnabled false

## Remove UE group 6 from NRCA profile
set GNBCUCPFunction=1,CarrierAggregation=1,CaCellProfile=Default,CaCellProfileUeCfg=VoNR ueGroupList 1


"""]

        return lines

    # 25-Nov-2026 | Requested by: Amit Kumar (UST) | Changed by: Vinay Gupta
    # MOS commands that cannot be sent in XML (scw, FmAlarmType regex) and load monitoring that needs NR relations.
    # Same text is used in the nr_09c MOS (BACKUP_SCRIPT) and, when the nr_09c XML is created, added at the end of
    # the NR10 script (nr_10_Intra_CellRelation), which runs after all nodes / cells / relations are live.
    # TO REVERT: set NR10_POST_MOS = False (nothing is added to NR10, MOS backup unchanged).
    def mos_load_monitor(self) -> str:
        return """### BoCS 1.5  continuation 
### configure energy performance-related cells , co-sector , inter-frequency , inter-Radio
//NRRelations
// epLoadMonitoringEnabled

func Validate_intra_Inter
    get ENEPER_Cell nRCellRef ^NRCellCU=
    if $nr_of_mos > 0
        set GNBCUCPFunction=1 resourceStatusReportF1Enabled true
    fi
endfunc

func LoadMonitor_Enable
    for $x in ENEPER_Cell
        $TAR_REL = ldn($x) 
        $NRCell = $TAR_REL -s ,NRCellRelation=.*
        get $NRCell cellLocalId > $src_Cellid
        get $TAR_REL nRCellRef > $EXTCell
        get $EXTCell cellLocalId > $Ext_Cellid
        if $src_Cellid  = 301 && $Ext_Cellid = 1
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 301 && $Ext_Cellid = 21
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 302 && $Ext_Cellid = 2
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 302 && $Ext_Cellid = 22
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 303 && $Ext_Cellid = 3
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 303 && $Ext_Cellid = 23
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 304 && $Ext_Cellid = 4
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 304 && $Ext_Cellid = 24
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 311 && $Ext_Cellid = 1
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 311 && $Ext_Cellid = 21
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 312 && $Ext_Cellid = 2
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 312 && $Ext_Cellid = 22
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 313 && $Ext_Cellid = 3
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 313 && $Ext_Cellid = 23
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 314 && $Ext_Cellid = 4
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 314 && $Ext_Cellid = 24
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 321 && $Ext_Cellid = 1
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 321 && $Ext_Cellid = 21
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 322 && $Ext_Cellid = 2
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 322 && $Ext_Cellid = 22
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 323 && $Ext_Cellid = 3
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 323 && $Ext_Cellid = 23
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 324 && $Ext_Cellid = 4
            set $TAR_REL epLoadMonitoringEnabled true
        else if $src_Cellid  = 324 && $Ext_Cellid = 24
            set $TAR_REL epLoadMonitoringEnabled true
        fi
    done
endfunc

ma ENEPER_Cell
ma ENEPER_Cell NRCellCU=A.*NRCellRelation= coverageIndicator !0
for $mo in ENEPER_Cell
    $ldn = ldn($mo) 
    get $ldn  nRFreqRelationRef > $TestFreq
    if $TestFreq ~ NRFreqRelation=5
        mr ENEPER_Cell $ldn
    fi
done

pr ENEPER_Cell
if $nr_of_mos > 0
    Validate_intra_Inter
    LoadMonitor_Enable
fi
"""

    def mos_scw_fmalarm(self) -> str:
        return F"""//24.Q4-v2 SRS Port Validation feature activation
get FieldReplaceableUnit productData AIR.*64...*B41
if $nr_of_mos != 0
    scw RP2508:1
fi
{'' if self.air_6648_6649 else '#### '}scw RP2508:1

set FmAlarmType=Radio.*Alert.* isNotified 0
"""

    def mos_rcds_scw(self) -> str:
        return """####  Activation RCDS parameters, requires baseband restart
get PowerSaving ranCompDeepSleepEnabled > $RCDS
if $RCDS = true
scw RC960:1
fi
"""

    def nr10_post_relations(self) -> list:
        """MOS lines added at the end of NR10 (node checks kept as in the MOS, so the node decides)."""
        return [F"""
####:----------------> nr_09c_N41_Para: commands not in XML (scw, FmAlarmType, load monitoring) <----------------:####
"""] + global_amos_logic() + [self.mos_load_monitor(), self.mos_scw_fmalarm(), self.mos_rcds_scw()] + self.software_update()

    def software_update(self):
        lines = []
        # TMO_25_Q4
        if self.usid.client.software.swname[:9] > 'TMO_25_Q3':
            lines += [F"""
####:----------------> Parameter Setting for 25Q4 SW <----------------:####
################ (BSW) UL SU MIMO / MU-MIMO upto 4L ################
func UL_SU_MIMO_Config
	scw RP904:2
	scw RP3290:0
endfunc

mr ULSU_4L_LayerCheck
ma ULSU_4L_LayerCheck GNBDUFunction=1,NRCellDU=[A] ulMaxMuMimoLayers 4|6|8
pr ULSU_4L_LayerCheck
if $nr_of_mos != 0
	$ULSU_4L_LayerCheck = 1
else
	$ULSU_4L_LayerCheck = 0
fi

$ULSU_4L_RadioCheck = 0
get FieldReplaceableUnit productData AIR.*64...*B41
if $nr_of_mos != 0
	$ULSU_4L_RadioCheck = 1
fi

$UL_SU_MIMO_CXC = 0
$UL_MU_MIMO_CXC = 0
get FeatureState=CXC4012493 featureState$ > $UL_SU_MIMO_CXC
get FeatureState=CXC4012330 featureState$ > $UL_MU_MIMO_CXC
if $GenCheck = Gen3or4 && $A_Cell_Present = 1 && $QSH_Cell_Present = 0 && $UL_SU_MIMO_CXC ~ 1 && $UL_MU_MIMO_CXC ~ 1 && $ULSU_4L_RadioCheck = 1 && $ULSU_4L_LayerCheck = 1
	UL_SU_MIMO_Config
fi

###################################################################################################################################################
###################################################################################################################################################

"""]

        return lines

    @staticmethod
    def activity_check(activity):
        return [F"""
####:----------------> {activity} Check <----------------:####
alt
scg
hget SystemFunctions=1,Lm=1,FeatureState= ^description$|^licenseState$|^featureState$
st EUtranCellTDD|EUtranCellFDD|NRCellDU|SctpEndpoint|TermPointToMme|TermPointToAmf
hget GNBDUFunction=1,NRCellDU=.* nrTAC|secondaryCellOnly|cellBarred|cellReservedForOperator|cellReservedForOperator|state
hget ^NRCellDU= ssbFrequencyAutoSelected|ssbFrequency|subCarrierSpacing|ssbsubcarrierspacing|ssbFrequency|'
ssbPeriodicity|ssbDurationAutoSelected|ssbDuration
hget GNBCUCPFunction=1,NRCellCU= transmitSib|mcfbCellProfileRef|nRFrequencyRef
        """]
