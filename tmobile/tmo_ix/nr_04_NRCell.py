import copy
import re
from .tmo_usid_data import tmo_usid_data
from .tmo_xml_base import tmo_xml_base


class nr_04_NRCell(tmo_xml_base):
    # Struct members sent as empty tags when blank (A cells: csiRsControl OFF needs an empty restriction)
    KEEP_EMPTY = {'csiRsConfig2P': ['aRestriction'], 'csiRsConfig4P': ['i11Restriction']}
    # 24-Nov-2026 | Requested by: Amit Kumar (UST) | Changed by: Vinay Gupta
    # UPNY market (Subnetwork Salina), A cells only: dlAvailableCrbs/ulAvailableCrbs 135, dlStartCrb/ulStartCrb 0.
    # 24-Nov-2026 (Amit Kumar, UST): only for 60 MHz A cells (bSChannelBwDL 60), not 100 MHz.
    # Node error before: DL available bandwidth must be inside UL available bandwidth when advancedDlSuMimoEnabled=true.
    # TO REVERT: set A_CELL_CRBS_SALINA = False (old behaviour comes back, no other change needed).
    A_CELL_CRBS_SALINA = True

    def __init__(self, usid: tmo_usid_data, node: str):
        super().__init__(usid=usid, node=node)
        if len(self.gnbdata) == 0: return
        if len(self.df_gnb_cell.loc[self.df_gnb_cell.addcell].index) == 0: return
        self.write_backup_script_file(script_list=self.create_mos_msg())
        self.rpc_parts = []
        try:
            self.script_list = [self.rcp_msg_capabilities()] + self.create_rpc_msg() + [self.rcp_msg_close()]
        except Exception as e:
            self.usid.log.info(F'nr_04_NRCell {self.node}: XML not created ({e}), MOS script available in BACKUP_SCRIPT')
            self.script_list, self.rpc_parts = [], []

    def write_script_file(self) -> None:
        if len(self.script_list) == 0 or len(self.rpc_parts) == 0: return super().write_script_file()
        file_name = self.relative_path[-1]
        for index, label, docs in self.rpc_parts:
            ordinal = F'{index}{"th" if 10 <= index % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(index % 10, "th")}'
            self.relative_path[-1] = F'{file_name[:-4]}_{ordinal}_{label}.xml'
            self.script_list = [self.rcp_msg_capabilities()] + docs + [self.rcp_msg_close()]
            super().write_script_file()

    def create_mos_msg(self):
        self.xml_mo_list, self.xml_set_dict = [], {}
        lines = []
        for _, row in self.df_gnb_cell.loc[self.df_gnb_cell.addcell].iterrows():
            lines.append(F'####:----------------> NRSectorCarrier, CommonBeamforming, NRCellDU & NRCellCU for {row.postcell} <----------------:####')
            self.motype = 'GNBDU'
            sc_ldn = F'GNBDUFunction=1,NRSectorCarrier={row.sc}'
            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('NRSectorCarrier', row.presite, row.scfdn)
            temp_dict.update({
                'nRSectorCarrierId': row.sc, 'administrativeState': '0 (LOCKED)',
                'arfcnDL': row.arfcndl, 'arfcnUL': row.arfcnul,
                'bSChannelBwDL': row.bschannelbwdl, 'bSChannelBwUL': row.bschannelbwul,
                'configuredMaxTxPower': row.confpow,
                'sectorEquipmentFunctionRef': F'NodeSupport=1,SectorEquipmentFunction={row.sef}',
            })
            if str(row.postcell)[0] == 'A': temp_dict.update({'ueAssistedPrecodingOptEnabled': 'false'})
            elif str(row.postcell)[0] == 'M': temp_dict.update({'ueAssistedPrecodingOptEnabled': 'false'})
            elif str(row.postcell)[0] == 'N': temp_dict.update({'ueAssistedPrecodingOptEnabled': 'false'})
            elif str(row.postcell)[0] == 'O': temp_dict.update({'ueAssistedPrecodingOptEnabled': 'false'})
            lines.extend(self.add_mo(temp_dict, 'NRSectorCarrier', sc_ldn))
            if str(row.postcell)[0] == 'A':
                temp_dict = self.update_db_with_mo_for_siteid_and_fdn('CommonBeamforming', row.presite, F'{row.scfdn},CommonBeamforming=1')
                temp_dict.update({'commonBeamformingId': '1'})
                lines.extend(self.add_mo(temp_dict, 'CommonBeamforming', F'{sc_ldn},CommonBeamforming=1'))
            # CgSwitchCfg, CgSwitch, CgSwitchUeCfg
            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('CgSwitchCfg', None, None)
            temp_dict.update({'cgSwitchCfgId': row.postcell, 'dlScgLowQualThresh': '-30' if str(row.postcell)[0] == 'A' else '30'})
            lines.extend(self.add_mo(temp_dict, 'CgSwitchCfg', F'GNBDUFunction=1,UeCC=1,CgSwitchCfg={row.postcell}'))
            tmp_ldn = F'GNBDUFunction=1,UeCC=1,CgSwitch={row.postcell}'
            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('CgSwitch', None, None)
            temp_dict.update({'cgSwitchId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'CgSwitch', tmp_ldn))
            lines.extend([
                F'ld {tmp_ldn},CgSwitchUeCfg=Base',
                F'set {tmp_ldn},CgSwitchUeCfg=Base$ cgSwitchCfgRef GNBDUFunction=1,UeCC=1,CgSwitchCfg={row.postcell}',
                F'',
            ])
            self.add_set(F'{tmp_ldn},CgSwitchUeCfg=Base', {'cgSwitchCfgRef': F'GNBDUFunction=1,UeCC=1,CgSwitchCfg={row.postcell}'})

            # UlCgSwitchCfg, UlCgSwitch, UlCgSwitchUeCfg
            # if self.usid.client.software.swname[:9] > 'TMO_24_Q3' and self.bbversion in 'G3G4':
            if self.bbversion in 'G3G4':
                tmp_ldn = F'GNBDUFunction=1,UeCC=1,UlCgSwitchCfg={row.postcell}'
                temp_dict = self.update_db_with_mo_for_siteid_and_fdn('UlCgSwitchCfg', None, None)
                temp_dict.update({'ulCgSwitchCfgId': row.postcell, 'ulScgLowQualHyst': '40'})
                if str(row.postcell)[0] == 'A': temp_dict.update({'ulScgLowQualThresh': '100'})
                else: temp_dict.update({'ulScgLowQualThresh': '70'})
                lines.extend(self.add_mo(temp_dict, 'UlCgSwitchCfg', tmp_ldn))
                tmp_ldn = F'GNBDUFunction=1,UeCC=1,UlCgSwitch={row.postcell}'
                temp_dict = self.update_db_with_mo_for_siteid_and_fdn('UlCgSwitch', None, None)
                temp_dict.update({'ulCgSwitchId': row.postcell})
                lines.extend(self.add_mo(temp_dict, 'UlCgSwitch', tmp_ldn))
                lines.extend([
                    F'ld {tmp_ldn},UlCgSwitchUeCfg=Base',
                    F'set {tmp_ldn},UlCgSwitchUeCfg=Base$ ulCgSwitchCfgRef GNBDUFunction=1,UeCC=1,UlCgSwitchCfg={row.postcell}',
                    F'',
                ])
                self.add_set(F'{tmp_ldn},UlCgSwitchUeCfg=Base', {'ulCgSwitchCfgRef': F'GNBDUFunction=1,UeCC=1,UlCgSwitchCfg={row.postcell}'})



            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('NRCellDU', None, None)
            temp_dict.update({
                'nRCellDUId': row.postcell,
                'cellLocalId': row.cellid,
                'nRPCI': row.nrpci,
                'nRSectorCarrierRef': sc_ldn,
                'nRTAC': row.nrtac,
                'rachRootSequence': row.rachrootsequence,
                'ssbSubCarrierSpacing': row.ssbsubcarrierspacing,
                'subCarrierSpacing': row.ssbsubcarrierspacing,
                'ssbFrequency': '0',
                'administrativeState': '0 (LOCKED)',
                'cellBarred': '0 (BARRED)',
                'cellReservedForOperator': '0 (RESERVED)',
                'endcCgSwitchRef': F'GNBDUFunction=1,UeCC=1,CgSwitch={row.postcell}',
                'nrdcCgSwitchRef': F'GNBDUFunction=1,UeCC=1,CgSwitch={row.postcell}'
            })
            if self.bbversion in 'G3G4':
                temp_dict.update({'endcUlCgSwitchRef': F'GNBDUFunction=1,UeCC=1,UlCgSwitch={row.postcell}',
                              'nrdcUlCgSwitchRef': F'GNBDUFunction=1,UeCC=1,UlCgSwitch={row.postcell}'})
            if row.arfcndl == row.arfcnul:
                temp_dict.update({'tddUlDlPattern': '1 (TDD_ULDL_PATTERN_01)',
                                  'tddSpecialSlotPattern': '1 (TDD_SPECIAL_SLOT_PATTERN_01)'})
            # N600
            if row.postcell[0] == 'K':
                temp_dict.update({
                    'qRxLevMin': '-116', 'pdcchSymbConfig': '4 (STATIC_3)', 'redCap1RxEnabled': 'true', 'redCap2RxEnabled': 'true',
                    'redCapUeLimit': '1 (BASIC)', 'bandListManual': ['71'],
                    'puschModeOnFddSCell': '1 (SHORT_SRS_CONSEC_SL_OVERLAP)',
                })
                if row.bschannelbwdl == '20': temp_dict.update({'pdcchSymbConfig': '3 (ADAPT_MAX_3)'})
            # N1900
            if row.postcell[0] == 'J':
                temp_dict.update({
                    'qRxLevMin': '-120', 'pdcchLaBfGainFraction': '0', 'pdcchLaSinrOffset': '-15',
                    'pdcchSymbConfig': '1 (STATIC_2)', 'redCap1RxEnabled': 'true', 'redCap2RxEnabled': 'true',
                    'redCapUeLimit': '1 (BASIC)', 'dlDmrsMuxSinrThresh': '-10',
                    'bandListManual': ['25'],
                    'puschModeOnFddSCell': '1 (SHORT_SRS_CONSEC_SL_OVERLAP)',
                })
                if row.arfcndl == '398000' and row.bschannelbwdl == '10':
                    temp_dict.update({'ulAvailableCrbs': '27'})
                elif row.arfcndl == '397500' and row.bschannelbwdl == '15':
                    temp_dict.update({'ulAvailableCrbs': '52'})
                elif row.arfcndl == '397000' and row.bschannelbwdl == '20':
                    temp_dict.update({'ulAvailableCrbs': '79'})
                elif row.arfcndl == '396500' and row.bschannelbwdl == '25':
                    temp_dict.update({'ulAvailableCrbs': '106'})
            # N2100
            if row.postcell[0] == 'I':
                temp_dict.update({
                    'qRxLevMin': '-120', 'pdcchLaSinrOffset': '-15', 'pdcchSymbConfig': '1 (STATIC_2)',
                    'bandListManual': ['66'], 'puschModeOnFddSCell': '1 (SHORT_SRS_CONSEC_SL_OVERLAP)',
                })

            # N2500
            if str(row.postcell)[0] == 'A':
                temp_dict.update({
                    'tddSpecialSlotPattern': '1 (TDD_SPECIAL_SLOT_PATTERN_01)',
                    'tddUlDlPattern': '1 (TDD_ULDL_PATTERN_01)',
                    'dlDmrsMuxSinrThresh': '-10', 'qRxLevMin': '-118', 'pZeroUePuschOffset256Qam': '0',
                    'pdcchSymbConfig': '2 (ADAPT_MAX_2)',
                    'nrLteCoexistence': 'true', 'ulCaTimeAlignmentMode': '0 (N_TA_O_STANDARD)',
                    'puschModeOnFddSCell': '0 (LONG)',
                    'subCarrierSpacing': '30', 'ssbSubCarrierSpacing': '30', 'ssbTimeShiftEnabled': 'true',
                    'csiRsConfig16P': {'csiRsControl16Ports': '0 (OFF)', 'i11Restriction': '', 'i12Restriction': ''},
                    'csiRsConfig2P': {'aRestriction': '', 'csiRsControl2Ports': '0 (OFF)'},
                    'csiRsConfig32P': {'csiRsControl32Ports': '1 (EIGHT_TWO_N1AZ)', 'i11Restriction': 'FFFFFFFF', 'i12Restriction': 'FF'},
                    'csiRsConfig4P': {'csiRsControl4Ports': '0 (OFF)', 'i11Restriction': ''},
                    'csiRsConfig8P': {'csiRsControl8Ports': '1 (FOUR_ONE_N1AZ)', 'i11Restriction': 'FFFF', 'i12Restriction': ''},
                    'csiRsShiftingPrimary': '1 (ACTIVATED_AUTOMATIC)', 'csiRsShiftingSecondary': '1 (ACTIVATED_AUTOMATIC)',
                    'bandListManual': ['41'],
                })
                if row.bschannelbwdl == '60': temp_dict.update({'ulAvailableCrbs': '135'})

                if len([_ for _ in row.frutypecix if re.match('AIR.*64.*', _)]) > 0:
                    temp_dict.update({
                        'ssbPowerBoostMMimoSleep': '3', 'advancedDlSuMimoEnabled': 'true',
                        'advDlBfWhenAllSrsPortsUsable': 'true', 'maxNoOfAdvancedDlMuMimoLayers': '16',
                        'dlMaxMuMimoLayers': '8', 'ulMaxMuMimoLayers': '4',
                        'pairwiseSrsCorrelationThresh': ['850', '990'],
                    })
                # 24-Nov-2026 (Amit Kumar, UST): Salina A cells CRBs, see A_CELL_CRBS_SALINA
                if self.A_CELL_CRBS_SALINA and str(self.usid.client.mname) == 'Salina' and row.bschannelbwdl == '60':
                    temp_dict.update({'dlAvailableCrbs': '135', 'ulAvailableCrbs': '135', 'dlStartCrb': '0', 'ulStartCrb': '0'})
            # CBAND
            if row.postcell[0] == 'Q' or row.postcell[0] == 'S':
                temp_dict.update({'bandListManual': ['77'], })
            # mmWave
            if row.postcell[0] == 'M':
                temp_dict.update({
                    'bandListManual': ['261'], 'ul256QamEnabled': 'false', 'ssbDuration': '3',
                    'rachPreambleFormat': '3 (RACH_PREAMBLE_FORMAT_03)', 'maxUeSpeed': '0 (UP_TO_10KMPH)',
                    'pdcchSymbConfig': '0 (MINIMUM)', 'fixWideBeamsForPeriodicSr': '0 (FIX_WB_FOR_PERIODIC_SR_NONE)',
                    'cellRange': '1100', 'tddUlDlPattern': '0 (TDD_ULDL_PATTERN_00)', 'secondaryCellOnly': 'true',
                })
            # mmWave
            if row.postcell[0] == 'N':
                temp_dict.update({
                    'bandListManual': ['260'], 'ul256QamEnabled': 'false', 'ssbDuration': '3',
                    'rachPreambleFormat': '3 (RACH_PREAMBLE_FORMAT_03)', 'maxUeSpeed': '0 (UP_TO_10KMPH)',
                    'pdcchSymbConfig': '0 (MINIMUM)', 'fixWideBeamsForPeriodicSr': '0 (FIX_WB_FOR_PERIODIC_SR_NONE)',
                    'cellRange': '1100', 'tddUlDlPattern': '0 (TDD_ULDL_PATTERN_00)', 'secondaryCellOnly': 'true',
                })
            # mmWave
            if row.postcell[0] == 'O':
                temp_dict.update({
                    'cellRange': '1100',
                    'bandListManual': ['258'], 'ul256QamEnabled': 'false', 'ssbDuration': '3',
                    'rachPreambleFormat': '3 (RACH_PREAMBLE_FORMAT_03)', 'maxUeSpeed': '0 (UP_TO_10KMPH)',
                    'pdcchSymbConfig': '0 (MINIMUM)', 'fixWideBeamsForPeriodicSr': '0 (FIX_WB_FOR_PERIODIC_SR_NONE)',
                    'tddSpecialSlotPattern': '6 (TDD_SPECIAL_SLOT_PATTERN_06)',
                    'tddUlDlPattern': '5 (TDD_ULDL_PATTERN_05)', 'additionalPucchForCaEnabled': 'false',
                    'caPerCcFairnessWeightUlEnabled': 'false', 'caSCellHandlingRef': '', 'dftSOfdmMsg3Enabled': 'false',
                    'dftSOfdmPuschEnabled': 'false', 'dlDmrsMuxSinrThresh': '-10', 'dlSmallDataRobustness': '0 (OFF)',
                    'imsEmSupportEnabled': 'false', 'pZeroNomPucch': '-96', 'pZeroNomPuschGrant': '-100',
                    'pZeroUePuschOffset256Qam': '0', 'pdcchLaBfGainFraction': '100', 'pdschAllowedInDmrsSym': 'false',
                    'qRxLevMin': '-116', 'rachPreambleDetThrFraction': '10', 'rachPreambleRecTargetPower': '-110',
                    'secondaryCellOnly': 'true', 'rimDetectionEnabled': 'false',
                })
            # 08-Dec-2026 | IX error LA03104K (Suresh Uniyal / Sawan Gupta, UST) | Changed by: Vinay Gupta
            # Node rejects DB default N_TA_O_39936 / SHORT_SRS_CONSEC_SL_OVERLAP on mid/high band cells (mmW M/N/O, C-band Q/S).
            # Baseline: 39936 only for FDD with collocated TDD, otherwise N_TA_O_STANDARD; Short PUSCH only for low band -> LONG.
            # Set only if the attribute is in the DB list (ulCaTimeAlignmentMode is G3G4 only). TO REVERT: remove this block.
            if row.postcell[0] in ['M', 'N', 'O', 'Q', 'S']:
                if 'ulCaTimeAlignmentMode' in temp_dict: temp_dict['ulCaTimeAlignmentMode'] = '0 (N_TA_O_STANDARD)'
                if 'puschModeOnFddSCell' in temp_dict: temp_dict['puschModeOnFddSCell'] = '0 (LONG)'
            # energyOptSymAllocRef
            if self.bbversion in 'G3G4':
                if row.postcell[0] in ['A', 'Q', 'S', 'M', 'N', 'O'] or int(row.bschannelbwdl) < 10:
                    temp_dict['energyOptSymAllocRef'] = 'GNBDUFunction=1,EnergyEfficiency=1,EnergyOptSymAlloc=Default'
                elif row.postcell[0] in ['I', 'J', 'K'] or int(row.bschannelbwdl) >= 10:
                    temp_dict['energyOptSymAllocRef'] = 'GNBDUFunction=1,EnergyEfficiency=1,EnergyOptSymAlloc=EOSyA'
            # 21-Dec-2026 | Kummara Raghuram (UST) 3ESA429B, Sarfraz A. Raja: sNSSAIList from DCGK | Changed by: Vinay Gupta
            # same TAC cell / CUUP on this node, else old cell (moved cell), else MOC sheet. TO REVERT: remove these lines
            snssai = self.dcgk_snssai(row.postsite, row.nrtac)
            if not snssai and row.presite and row.fdn and self.usid.sites.get(F'site_{row.presite}'):
                snssai = self.snssai_norm(self.usid.sites.get(F'site_{row.presite}').site_extract_data(row.fdn).get('sNSSAIList'))
            if snssai: temp_dict['sNSSAIList'] = snssai
            # 21-Dec-2026 | Sawan Gupta (UST) A02865C DCGK mismatch, Sarfraz A. Raja: MOC sheet value_source (moc/dcgk/skip/ciq) | Changed by: Vinay Gupta
            # old cell = row.presite / row.fdn (K cells of A02865C come from MLA02865C). TO REVERT: remove the next 3 lines and the NRCellCU ones
            du_ldn = F'GNBDUFunction=1,NRCellDU={row.postcell}'
            temp_dict = self.apply_value_source(temp_dict, 'NRCellDU', du_ldn, row.presite, row.fdn, row)
            if row.presite and row.fdn: self.__dict__.setdefault('csv_dcgk_map', {})[du_ldn] = (row.presite, self.csv_ldn(row.fdn))

            lines.extend(self.add_mo(temp_dict, 'NRCellDU',
                                                          F'GNBDUFunction=1,NRCellDU={row.postcell}'))

            if self.usid.client.mname not in ['Norton', 'EastProvidence', 'Bloomfield']:
                temp_dict = self.update_db_with_mo_for_siteid_and_fdn('AdditionalPLMNInfo', row.presite, row.scfdn)
                temp_dict.update({'additionalPLMNInfoId': '1', 'nRTAC': row.nrtac})
                lines.extend(self.add_mo(temp_dict, 'AdditionalPLMNInfo',
                                                              F'GNBDUFunction=1,NRCellDU={row.postcell},AdditionalPLMNInfo=1'))

            # NRCellCU
            self.motype = 'GNBCUCP'
            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('IntraFreqMCCellProfile', None, None)
            temp_dict.update({'intraFreqMCCellProfileId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'IntraFreqMCCellProfile',
                                                          F'GNBCUCPFunction=1,IntraFreqMC=1,IntraFreqMCCellProfile={row.postcell}'))

            # temp_dict = self.update_db_with_mo_for_siteid_and_fdn('IntraFreqMCCellProfileUeCfg', None, None)
            # temp_dict.update({'intraFreqMCCellProfileUeCfgId': 'Base'})
            # lines.extend(self.create_mos_script_from_dict(temp_dict, 'IntraFreqMCCellProfileUeCfg', F'GNBCUCPFunction=1,IntraFreqMC=1,IntraFreqMCCellProfile={row.postcell},IntraFreqMCCellProfileUeCfg=Base'))

            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('McfbCellProfile',  None, None)
            temp_dict.update({'mcfbCellProfileId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'McfbCellProfile',
                                                          F'GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell}'))

            # temp_dict = self.update_db_with_mo_for_siteid_and_fdn('McfbCellProfileUeCfg', None, None)
            # temp_dict.update({'mcfbCellProfileUeCfgId': 'Base'})
            # lines.extend(self.create_mos_script_from_dict(temp_dict, 'McfbCellProfileUeCfg', F'GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell},McfbCellProfileUeCfg=Base'))
            
            lines += [
                F'ld GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell},McfbCellProfileUeCfg=Base',
                F'set GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell},McfbCellProfileUeCfg=Base$ epsFallbackOperation 2',
                F'set GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell},McfbCellProfileUeCfg=Base$ epsFallbackOperationEm 1',
                F'',
            ]
            self.add_set(F'GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell},McfbCellProfileUeCfg=Base',
                         {'epsFallbackOperation': '2 (FORCED)', 'epsFallbackOperationEm': '1 (FORCED)'})

            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('McpcPCellProfile',  None, None)
            temp_dict.update({'mcpcPCellProfileId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'McpcPCellProfile', F'GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell}'))
            if row.postcell[0] == 'A' and row.postcell[-1] == '1':
                lines.extend([F"""
ld GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base
set GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base rsrpCriticalPcOffset powerClass=PC_1_5,thresholdOffset=-3
set GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base rsrpSearchZonePcOffset powerClass=PC_1_5,thresholdOffset=-3
set GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base rsrpCandidateA5PcOffset powerClass=PC_1_5,threshold1Offset=-3,threshold2Offset=-3
set GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base rsrpCandidateB2PcOffset powerClass=PC_1_5,threshold1Offset=-3
set GNBCUCPFunction=1,TrafficSteering=1,TrStSaCellProfile=Default,TrStSaCellProfileUeCfg=Base rsrpPCellCandidatePcOffset powerClass=PC_1_5,threshold2Offset=-3
                """])
                self.add_set(F'GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base', {
                    'rsrpCriticalPcOffset': [{'powerClass': 'PC_1_5', 'thresholdOffset': '-3'}],
                    'rsrpSearchZonePcOffset': [{'powerClass': 'PC_1_5', 'thresholdOffset': '-3'}],
                    'rsrpCandidateA5PcOffset': [{'powerClass': 'PC_1_5', 'threshold1Offset': '-3', 'threshold2Offset': '-3'}],
                    'rsrpCandidateB2PcOffset': [{'powerClass': 'PC_1_5', 'threshold1Offset': '-3'}],
                })
                self.add_set('GNBCUCPFunction=1,TrafficSteering=1,TrStSaCellProfile=Default,TrStSaCellProfileUeCfg=Base',
                             {'rsrpPCellCandidatePcOffset': [{'powerClass': 'PC_1_5', 'threshold2Offset': '-3'}]})
            temp_dict = self.get_mo_attributes(moc='McpcPCellProfileUeCfg', moid='CU,VoNR')
            temp_dict.update({'mcpcPCellProfileUeCfgId': 'VoNR'})
            lines.extend(self.add_mo(temp_dict, 'McpcPCellProfileUeCfg',
                                                          F'GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=VoNR'))

            # temp_dict = self.update_db_with_mo_for_siteid_and_fdn('McpcPCellProfileUeCfg', None, None)
            # temp_dict.update({'mcpcPCellProfileUeCfgId': 'Base'})
            # lines.extend(self.create_mos_script_from_dict(temp_dict, 'McpcPCellProfileUeCfg', F'GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell},McpcPCellProfileUeCfg=Base'))

            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('McpcPSCellProfile',  None, None)
            temp_dict.update({'mcpcPSCellProfileId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'McpcPSCellProfile', F'GNBCUCPFunction=1,Mcpc=1,McpcPSCellProfile={row.postcell}'))

            # temp_dict = self.update_db_with_mo_for_siteid_and_fdn('McpcPSCellProfileUeCfg', None, None)
            # temp_dict.update({'mcpcPSCellProfileUeCfgId': 'Base'})
            # lines.extend(self.create_mos_script_from_dict(temp_dict, 'McpcPSCellProfileUeCfg', F'GNBCUCPFunction=1,Mcpc=1,McpcPSCellProfile={row.postcell},McpcPSCellProfileUeCfg=Base'))

            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('UeMCCellProfile',  None, None)
            temp_dict.update({'ueMCCellProfileId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'UeMCCellProfile', F'GNBCUCPFunction=1,UeMC=1,UeMCCellProfile={row.postcell}'))

            ca_ldn = F'GNBCUCPFunction=1,CarrierAggregation=1,CaCellMeasProfile={row.postcell}'
            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('CaCellMeasProfile', None, None)
            temp_dict.update({'caCellMeasProfileId': row.postcell})
            lines.extend(self.add_mo(temp_dict, 'CaCellMeasProfile', ca_ldn))

            lines += [
                F'ld {ca_ldn},CaCellMeasProfileUeCfg=Base',
                F'set {ca_ldn},CaCellMeasProfileUeCfg=Base$ rsrpBetterSCell hysteresis=150,offset=150,timeToTrigger=5120',
                F'set {ca_ldn},CaCellMeasProfileUeCfg=Base$ rsrpSCellCoverage hysteresis=10,threshold=-122,timeToTrigger=640,timeToTriggerA1=-1',
                F'set {ca_ldn},CaCellMeasProfileUeCfg=Base$ rsrqSCellCoverage hysteresis=10,threshold=-430,timeToTrigger=640,timeToTriggerA1=-1',
                F'',
            ]
            self.add_set(F'{ca_ldn},CaCellMeasProfileUeCfg=Base', {
                'rsrpBetterSCell': {'hysteresis': '150', 'offset': '150', 'timeToTrigger': '5120'},
                'rsrpSCellCoverage': {'hysteresis': '10', 'threshold': '-122', 'timeToTrigger': '640', 'timeToTriggerA1': '-1'},
                'rsrqSCellCoverage': {'hysteresis': '10', 'threshold': '-430', 'timeToTrigger': '640', 'timeToTriggerA1': '-1'},
            })

            temp_dict = self.update_db_with_mo_for_siteid_and_fdn('NRCellCU', None, None)
            temp_dict.update({
                'nRCellCUId': row.postcell, 'cellLocalId': row.cellid,
                'transmitSib2': 'false', 'transmitSib4': 'false', 'transmitSib5': 'false',
                'intraFreqMCCellProfileRef': F'GNBCUCPFunction=1,IntraFreqMC=1,IntraFreqMCCellProfile={row.postcell}',
                'mcfbCellProfileRef': F'GNBCUCPFunction=1,Mcfb=1,McfbCellProfile={row.postcell}',
                'mcpcPCellProfileRef': F'GNBCUCPFunction=1,Mcpc=1,McpcPCellProfile={row.postcell}',
                'mcpcPSCellProfileRef': F'GNBCUCPFunction=1,Mcpc=1,McpcPSCellProfile={row.postcell}',
                'ueMCCellProfileRef': F'GNBCUCPFunction=1,UeMC=1,UeMCCellProfile={row.postcell}',
                'caCellMeasProfileRef': ca_ldn,
                'nRFrequencyRef': '',
            })
            # mmWave
            if row.postcell[0] == 'O':
                temp_dict.update({
                    'hiPrioDetEnabled': 'false', 'interfaceSupervision': '3 (X2_ONLY)', 'sNonIntraSearchP': '0',
                })
            # 21-Dec-2026 | value_source for NRCellCU, old cell CU = row.fdn with NRCellDU -> NRCellCU | Changed by: Vinay Gupta
            cu_ldn, cu_fdn = F'GNBCUCPFunction=1,NRCellCU={row.postcell}', str(row.fdn or '').replace('GNBDUFunction=1,NRCellDU=', 'GNBCUCPFunction=1,NRCellCU=')
            temp_dict = self.apply_value_source(temp_dict, 'NRCellCU', cu_ldn, row.presite, cu_fdn, row)
            if row.presite and cu_fdn: self.__dict__.setdefault('csv_dcgk_map', {})[cu_ldn] = (row.presite, self.csv_ldn(cu_fdn))
            lines.extend(self.add_mo(temp_dict, 'NRCellCU',
                                                          F'GNBCUCPFunction=1,NRCellCU={row.postcell}'))

        # Parameter Setting and Post Values
        lines += [
            """
ld ,McpcPCellProfileUeCfg=
lset McpcPCellProfileUeCfg= lowHighFreqPrioClassification 5
lset McpcPCellProfileUeCfg= mcpcQuantityList 0
lset McpcPCellProfileUeCfg= rsrpCriticalEnabled true
lset McpcPCellProfileUeCfg= rsrpSearchTimeRestriction -1
lset McpcPCellProfileUeCfg= rsrpSearchZone hysteresis=20,threshold=-50,timeToTrigger=320,timeToTriggerA1=320

####:----------------> Post Check <----------------:####
lt all
hget ^SectorCarrier|NRSectorCarrier= configuredMaxTxPower|noOf.xAntennas|sectorFunctionRef|reservedBy|arfcn|bSChannelBw
st sec
hget ^EUtranCell.DD|^NbIotCell|^NRCellDU [el]State|primaryPlmnReserved|cellBarred|sectorCarrierRef|^cellReservedForOperator$|^cellid$|^cellLocalId$|^physicalLayerCellId$|^earfcndl$|^channelBandwidth$|^dlchannelBandwidth$|^earfcn$|sectorCarrierRef|^cellReservedForOperator$
hget ^NRCellCU=.* ^cellLocalId$|^transmitSib|CellProfileRef
get McpcPCellProfileUeCfg=Base rsrpCriticalPcOffset|rsrpSearchZonePcOffset|rsrpCandidateA5PcOffset|rsrpCandidateB2PcOffset
get TrStSaCellProfileUeCfg=Base rsrpPCellCandidatePcOffset
"""
        ]
        lset_dict = {'lowHighFreqPrioClassification': '5', 'mcpcQuantityList': ['RSRP'], 'rsrpCriticalEnabled': 'true',
                     'rsrpSearchTimeRestriction': '-1',
                     'rsrpSearchZone': {'hysteresis': '20', 'threshold': '-50', 'timeToTrigger': '320', 'timeToTriggerA1': '320'}}
        for ldn in [_[0] for _ in self.xml_mo_list if _[1] == 'McpcPCellProfile']:
            self.add_set(F'{ldn},McpcPCellProfileUeCfg=Base', lset_dict)
        for ldn in [_[0] for _ in self.xml_mo_list if _[1] == 'McpcPCellProfileUeCfg']:
            self.add_set(ldn, lset_dict)

        return lines + ['', '']

    def add_mo(self, para_dict, moname, moc='', change_me=True) -> list:
        self.xml_mo_list.append((moc, moname, copy.deepcopy(para_dict)))
        return self.create_mos_script_from_dict(para_dict, moname, moc, change_me)

    def add_set(self, ldn: str, para_dict: dict) -> None:
        self.xml_set_dict.setdefault(ldn, {}).update(copy.deepcopy(para_dict))

    def create_rpc_msg(self) -> list:
        # Files in load order: 1st MOs (one rpc per MO type under the Function, NRCellCU as the last rpc), 2nd parameters (same split)
        # File number is fixed by position, so para is always 2nd even when the 1st file is empty
        self.create_mos_msg()
        rpc_msgs = []
        set_list = [(ldn, ldn.split(',')[-1].split('=')[0], para) for ldn, para in self.xml_set_dict.items()]
        files = [('nr_cell_mos', self.group_by_function_child([_ for _ in self.xml_mo_list if self.function_child(_[0]) != 'NRCellCU'], 'nr_cell_mos') +
                  [('nr_cell_cu', [_ for _ in self.xml_mo_list if self.function_child(_[0]) == 'NRCellCU'])]),
                 ('nr_cell_para', self.group_by_function_child(set_list, 'nr_cell_para'))]
        for index, (label, groups) in enumerate(files, start=1):
            docs = []
            for msg_id, mo_list in groups:
                if len(mo_list) == 0: continue
                doc, config = self.main_rcp_msg_start(msg_id=msg_id)
                me_mo = self.mo_add_form_dict_xml({'managedElementId': self.node}, 'ManagedElement')
                config.appendChild(me_mo)
                xml_mos = {'': me_mo}
                for ldn, moc, para_dict in mo_list: self.add_xml_mo(xml_mos, ldn, moc, para_dict)
                docs.append(doc)
            if len(docs) == 0: continue
            rpc_msgs += docs
            self.rpc_parts.append((index, label, docs))
        return rpc_msgs

    @staticmethod
    def function_child(ldn: str) -> str:
        # MO type right under the Function: 'GNBDUFunction=1,UeCC=1,CgSwitch=X' -> 'UeCC'
        parts = ldn.split(',')
        return parts[1 if len(parts) > 1 else 0].split('=')[0]

    def group_by_function_child(self, mo_list: list, prefix: str) -> list:
        groups = {}
        for item in mo_list: groups.setdefault((item[0].split(',')[0].split('=')[0], self.function_child(item[0])), []).append(item)
        mocs = [moc for _, moc in groups]
        return [(F'{prefix}_{moc}' if mocs.count(moc) == 1 else F'{prefix}_{func.replace("Function", "")}_{moc}', items)
                for (func, moc), items in groups.items()]

    def add_xml_mo(self, xml_mos: dict, ldn: str, moc: str, para_dict: dict) -> None:
        parent_ldn = ldn.rsplit(',', 1)[0] if ',' in ldn else ''
        if parent_ldn not in xml_mos: self.add_xml_mo(xml_mos, parent_ldn, parent_ldn.split(',')[-1].split('=')[0], {})
        moc_id = self.get_moc_id(moc=moc)
        para = {moc_id: ldn.split('=')[-1]} | {k: v for k, v in para_dict.items() if k.lower() != moc_id.lower() and
                                              not (type(v) in [dict, list] and self.is_empty_value(v))}
        xml_mo = self.mo_add_form_dict_xml(para, moc)
        if ldn in xml_mos:
            for child in [_ for _ in xml_mo.childNodes if _.nodeType == 1 and _.tagName != moc_id]: xml_mos[ldn].appendChild(child)
        else:
            xml_mos[parent_ldn].appendChild(xml_mo)
            xml_mos[ldn] = xml_mo

    def mo_add_form_dict_xml(self, para_dict: dict, moname: str = 'ManagedElement', change_me: bool = True):
        cmo = super().mo_add_form_dict_xml(para_dict, moname, change_me)
        for key in self.KEEP_EMPTY.get(moname, []):
            if para_dict.get(key) == '' and len(cmo.getElementsByTagName(key)) == 0:
                cmo.insertBefore(cmo.ownerDocument.createElement(key), cmo.firstChild if key == list(para_dict)[0] else None)
        return cmo

    def is_empty_value(self, value) -> bool:
        if type(value) is dict: return all(self.is_empty_value(_) for _ in value.values())
        if type(value) is list: return all(self.is_empty_value(_) for _ in value)
        return value is None or self.check_text_element(str(value)) in ['', 'None']
