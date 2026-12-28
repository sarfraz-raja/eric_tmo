import sys
import os
import pandas as pd
from django.db import transaction
from common_func.custom_log import Custom_Log

from tmobile.models import MMEPool, TermPointToMme
from tmobile.models import AMFPool, TermPointToAmf
from tmobile.models import Software
from tmobile.models import Client
from tmobile.models import MoRelation
from tmobile.models import MoAttribute
from tmobile.models import MoName, MoDetail

from django.conf import settings
custom_log_db = Custom_Log(log_file=os.path.join(settings.MEDIA_ROOT, 'dbupdate', F'test.log'), activity='Updating DB Tables')

sw = Software()
pd_sheets = None
# 21-Dec-2026 | value_source types known to the scripts (tmo_xml_base.apply_value_source) | Changed by: Vinay Gupta
VALUE_SOURCE_TYPES = ['moc', 'dcgk', 'skip', 'ciq', 'baseline', 'file', 'script']
sw_name = 'test'


@transaction.atomic
def load_mme_pool_list():
    table_name = 'TermPointToMme'
    df = dataprocess_form_excell(table_name)
    if len(df.index) > 0:
        df = df[['MMEPoolID', 'mmeName', 'termPointToMmeId', 'ipAddress1', 'ipAddress2', 'ipv6Address1', 'ipv6Address2',
                 'mmeSupportLegacyLte', 'mmeSupportNbIoT']]
        df.mmeSupportLegacyLte = df.mmeSupportLegacyLte.str.lower()
        df.mmeSupportNbIoT = df.mmeSupportNbIoT.str.lower()
        for name in df.MMEPoolID.unique():
            obj, created = MMEPool.objects.update_or_create(name=name, defaults={'name': name})
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        for index, row in df.iterrows():
            o_d = row.to_dict()
            o_d.update({'mmepool': MMEPool.objects.get(name=o_d.get('MMEPoolID'))})
            del o_d['MMEPoolID']
            obj, created = TermPointToMme.objects.update_or_create(mmepool=o_d['mmepool'], mmeName=o_d['mmeName'], defaults=o_d)
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        custom_log_db.log.info(F'{table_name} Updated Complete!!!')
    else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')


@transaction.atomic
def load_anf_pool_list():
    table_name = 'TermPointToAmf'
    df = dataprocess_form_excell(table_name)
    if len(df.index) > 0:
        df = df[['AMFPoolID', 'amfName', 'termPointToAmfId', 'defaultAmf', 'ipv4Address1', 'ipv4Address2', 'ipv6Address1', 'ipv6Address2']]
        df.defaultAmf = df.defaultAmf.str.lower()
        for name in df.AMFPoolID.unique():
            obj, created = AMFPool.objects.update_or_create(name=name, defaults={'name': name})
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        for index, row in df.iterrows():
            o_d = row.to_dict()
            o_d |= {'amfpool': AMFPool.objects.get(name=o_d['AMFPoolID'])}
            del o_d['AMFPoolID']
            obj, created = TermPointToAmf.objects.update_or_create(amfpool=o_d['amfpool'], amfName=o_d['amfName'], defaults=o_d)
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        custom_log_db.log.info(F'{table_name} Updated Complete!!!')
    else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')


@transaction.atomic
def load_software():
    table_name = 'Software'
    df = dataprocess_form_excell(table_name)
    if len(df.index) > 0:
        df = df[['swname']]
        df = df.loc[df.swname == sw_name].head(1)
        for index, row in df.iterrows():
            o_d = row.to_dict()
            obj, created = Software.objects.update_or_create(swname=o_d['swname'], defaults=o_d)
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        custom_log_db.log.info(F'{table_name} Updated Complete!!!')
    else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')


@transaction.atomic
def load_customer():
    table_name = 'Client'
    df = dataprocess_form_excell(table_name)
    if len(df.index) == 0:  # 16-Dec-2026 Vinay Gupta: sheet not in workbook (e.g. only baseline sheets uploaded) -> skip
        custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')
        return
    df = df.loc[(~((df.mname == 'nan') | (df.mname.isna()) | (df.software == 'nan') | (df.software.isna()) |
                   (df.mmepool == 'nan') | (df.mmepool.isna()) |
                   (df.amfpool == 'nan') | (df.amfpool.isna())))]
    if len(df.index) > 0:
        df = df[['mname', 'enm', 'software', 'mmepool', 'amfpool', 'NTPServer1', 'NTPServer2', 'NTPServer3', 'NTPServer4', 'timeZone']]
        df = df.loc[df.software == sw_name]
        df['software'] = sw
        if len(df.index) > 0:
            for index, row in df.iterrows():
                o_d = row.to_dict()
                o_d |= {'mmepool': MMEPool.objects.get(name=o_d.get('mmepool')), 'amfpool': AMFPool.objects.get(name=o_d.get('amfpool'))}
                obj, created = Client.objects.update_or_create(mname=o_d['mname'], software=o_d['software'], enm=o_d['enm'], defaults=o_d)
                custom_log_db.log.info(F'{table_name}--{created}---{obj}')
            custom_log_db.log.info(F'Client Updated Complete!!!')
        else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')
    else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')


@transaction.atomic
def load_morelation():
    table_name = 'MoRelation'
    df = dataprocess_form_excell(table_name)
    if len(df.index) == 0:  # 16-Dec-2026 Vinay Gupta: sheet not in workbook (e.g. only baseline sheets uploaded) -> skip
        custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')
        return
    df = df.loc[(~((df.parent == 'nan') | (df.parent.isna()) | (df.child == 'nan') | (df.child.isna()) | (df.tag == 'nan') | (df.tag.isna())))]
    if len(df.index) > 0:
        df = df[['parent', 'child', 'tag']].drop_duplicates()
        df['software'] = sw
        for index, row in df.iterrows():
            o_d = row.to_dict()
            obj, created = MoRelation.objects.update_or_create(parent=o_d['parent'], child=o_d['child'], tag=o_d['tag'], software=o_d['software'],
                                                               defaults=o_d)
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        custom_log_db.log.info(F'{table_name} Updated Complete!!!')
    else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')


@transaction.atomic
def load_moattribute():
    table_name = 'MoAttribute'
    df = dataprocess_form_excell(table_name)
    if len(df.index) == 0:  # 16-Dec-2026 Vinay Gupta: sheet not in workbook (e.g. only baseline sheets uploaded) -> skip
        custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')
        return
    df = df.loc[(~((df.moc == 'nan') | (df.moc.isna()) | (df.attribute == 'nan') | (df.attribute.isna())))]
    if len(df.index) > 0:
        df = df[['moc', 'attribute']]
        df = df.drop_duplicates()
        df = df.dropna()
        df['software'] = sw
        for index, row in df.iterrows():
            o_d = row.to_dict()
            obj, created = MoAttribute.objects.update_or_create(software=o_d['software'], moc=o_d['moc'], defaults=o_d)
            custom_log_db.log.info(F'{table_name}--{created}---{obj}')
        custom_log_db.log.info(F'{table_name} Updated Complete!!!')
    else: custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')


@transaction.atomic
def load_moname_modetail():
    table_name = 'MOC'
    df_moc = dataprocess_form_excell(table_name)
    if len(df_moc.index) == 0:  # 16-Dec-2026 Vinay Gupta: sheet not in workbook (e.g. only baseline sheets uploaded) -> skip
        custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')
        return
    df_moc = df_moc.loc[(~((df_moc.motype == 'nan') | (df_moc.moc == 'nan') | (df_moc.parameter == 'nan') |
                           (df_moc.motype.isna()) | (df_moc.moc.isna()) | (df_moc.parameter.isna())))]
    if len(df_moc.index) > 0:
        if 'backupflag' not in df_moc.columns: df_moc['backupflag'] = 'nan'
        # 21-Dec-2026 | Sawan Gupta (UST) A02865C DCGK mismatch, Sarfraz A. Raja: value_source column | Changed by: Vinay Gupta
        # column missing in the Excel -> DB value_source is not touched. TO REVERT: remove has_vs lines below
        has_vs = 'value_source' in df_moc.columns
        if not has_vs: df_moc['value_source'] = ''
        df_moc = df_moc[['motype', 'moc', 'moid', 'parameter', 'value', 'bbversion', 'flag', 'backupflag', 'value_source']]
        df_moc.replace({'': '""', 'nan': '""'}, inplace=True)
        df_moc['moid'] = df_moc.moid.replace({'nan': '', None: '', '""': '', 'None': '', '[]': '', '{}': ''})
        df_moc['flag'] = df_moc.flag.str.lower().replace({'true': True, 'false': False})
        df_moc['bbversion'] = df_moc.bbversion.str.upper().replace({'""': '', 'nan': ''})
        df_moc['backupflag'] = df_moc.backupflag.str.lower().map({'true': True, 'false': False})
        df_moc['backupflag'] = df_moc.backupflag.astype(object).where(df_moc.backupflag.notna(), None)
        df_moc['value_source'] = df_moc.value_source.replace({'""': '', 'nan': '', 'None': ''}).str.replace(' ', '')
        for idx, row in df_moc.loc[df_moc.value_source != ''].iterrows():
            bad = [src for src in row.value_source.split(',') if src and src.split(':')[0].lower() not in VALUE_SOURCE_TYPES]
            if bad: custom_log_db.log.info(F'WARNING value_source not known {bad} -> ignored by script: {row.moc} {row.parameter} "{row.value_source}"')
        df_moc['software'] = sw
        # MoName
        df = df_moc[['software', 'motype', 'moc', 'moid']].drop_duplicates()
        if len(df.index) > 0:
            for index, row in df.iterrows():
                o_d = row.to_dict()
                obj, created = MoName.objects.update_or_create(software=o_d['software'], motype=o_d['motype'],
                                                               moc=o_d['moc'], moid=o_d['moid'], defaults=o_d)
                custom_log_db.log.info(F'MoName--{created}---{obj}')
            custom_log_db.log.info(F'MoName Updated Complete!!!')
        else: custom_log_db.log.info(F'--------------> No Data for MoName <--------------')
        # MoDetail
        if len(df_moc.index) > 0:
            for index, row in df_moc.iterrows():
                mo = MoName.objects.get(software=row.software, motype=row.motype, moc=row.moc, moid=row.moid)
                defaults = {'mo': mo, 'parameter': row.parameter, 'value': row.value, 'bbversion': row.bbversion, 'flag': row.flag,
                            'backupflag': row.backupflag}
                if has_vs: defaults['value_source'] = row.value_source
                obj, created = MoDetail.objects.update_or_create(mo=mo, parameter=row.parameter, defaults=defaults)
                custom_log_db.log.info(F'MoDetail--{table_name}--{created}---{obj}')
            custom_log_db.log.info(F'MoDetail Updated Complete!!!')
        else: custom_log_db.log.info(F'--------------> No Data for MoDetail <--------------')
    else: custom_log_db.log.info(F'--------------> No Data for MoName, MoDetail <--------------')


# 16-Dec-2026 | Asked by: Sarfraz A. Raja / Sawan Gupta (UST) - LTE baseline sheets | Changed by: Vinay Gupta
# Sheets 'condition_defination' + 'condition_parameters': rows of this software are replaced by the sheet (only if the sheet is present).
# TO REVERT: remove this function and its call in dbupdate_tmobile().
@transaction.atomic
def load_baseline_sheet():
    from tmobile.models import BaselineCondition, BaselineParameter
    from tmobile.tmo_ix.tmo_baseline_sheet import check_rows
    clean = lambda v: '' if str(v).strip() in ['nan', 'None', 'NaT'] else str(v).strip()
    for table_name, model, cols in [('condition_defination', BaselineCondition, ['condition', 'moc']),
                                    ('condition_parameters', BaselineParameter, ['condition', 'moc', 'parameter_name', 'parameter_value', 'Remark'])]:
        df = dataprocess_form_excell(table_name)
        if len(df.index) == 0:
            custom_log_db.log.info(F'--------------> No Data for {table_name} <--------------')
            continue
        df = df.loc[(df.Config_Id == sw_name) & ~(df.condition.isin(['nan', ''])) & ~(df.moc.isin(['nan', '']))]
        model.objects.filter(software=sw).delete()
        objs = []
        for _, row in df.iterrows():
            o_d = {'software': sw, 'condition': clean(row.condition), 'moc': clean(row.moc)}
            if model is BaselineParameter:
                o_d |= {'parameter': clean(row.parameter_name), 'value': clean(row.parameter_value), 'remark': clean(row.get('Remark', ''))}
            else:  # 24-Dec-2026 Vinay Gupta: column D 'internal' (condition logic) of condition_defination. TO REVERT: remove these 2 lines
                o_d |= {'internal': clean(row.get('internal', ''))}
            objs.append(model(**o_d))
        model.objects.bulk_create(objs)
        custom_log_db.log.info(F'{table_name} Updated Complete!!! rows: {len(objs)}')
    for msg in check_rows(sw): custom_log_db.log.info(F'Baseline sheet row skipped --> {msg}')


def dataprocess_form_excell(sheets_name):
    df_sheet = pd.DataFrame([])
    if sheets_name in pd_sheets.sheet_names:
        df_sheet = pd_sheets.parse(sheets_name).astype(str)
        if len(df_sheet.index):
            df_sheet = df_sheet.apply(lambda x: x.str.strip() if x.dtype == "object" else x)
    return df_sheet


def dbupdate_tmobile(db_update_file, custom_log_defined):
    global custom_log_db
    global pd_sheets
    global sw
    global sw_name
    try:
        custom_log_db = custom_log_defined
        sw_name = os.path.basename(db_update_file).split('.')[0]
        pd_sheets = pd.ExcelFile(db_update_file)

        load_mme_pool_list()
        load_anf_pool_list()
        load_software()
        sw = Software.objects.get(swname=sw_name)
        load_customer()
        load_morelation()
        load_moattribute()
        load_moname_modetail()
        load_baseline_sheet()
        return True
    except all:
        return False
