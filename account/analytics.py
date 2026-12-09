# 09-Dec-2026 Home page analytics dashboard ka data (sirf read, koi table/flow change nahi)
# Visibility list pages jaisi: superuser / tmobile_all -> sab jobs, tmobile / vz group -> apne jobs, dbupdate -> apne DB updates
# TO REVERT: ye file + templates/analytics_dashboard.html delete, index.html se include hatao, home view me context {} karo
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import Count, Max
from django.utils import timezone

from tmobile.models import ScriptJob, Client as TmoClient
from vz.models import VZJob, Client as VzClient
from .models import DBUpdate

CACHE_TTL = 10 * 60
HISTORY_DAYS = 730
STATUS_CODE = {'Completed': 'C', 'Failed': 'F'}   # baaki (Queued/Running) -> 'R'


def _scope(user):
    groups = set(user.groups.values_list('name', flat=True))
    su = user.is_superuser
    tmo = 'all' if (su or 'tmobile_all' in groups) else ('own' if 'tmobile' in groups else None)
    vz = 'all' if su else ('own' if 'vz' in groups else None)
    db = 'all' if su else ('own' if 'dbupdate' in groups else None)
    return {'tmo': tmo, 'vz': vz, 'db': db}


def _fingerprint(qs):
    agg = qs.aggregate(n=Count('id'), last=Max('update_dt'))
    return F"{agg['n']}-{agg['last'].timestamp() if agg['last'] else 0}"


class _Dim:
    # value -> index, JSON chhota rakhne ke liye
    def __init__(self): self.items, self.idx = [], {}

    def __call__(self, val):
        val = val if val not in (None, '') else '(blank)'
        if val not in self.idx:
            self.idx[val] = len(self.items)
            self.items.append(val)
        return self.idx[val]


def _user_label(u):
    name = F'{u.first_name or ""} {u.last_name or ""}'.strip()
    return name or u.username


def build_dashboard_data(user):
    scope = _scope(user)
    since = timezone.now() - timedelta(days=HISTORY_DAYS)

    tmo_qs = vz_qs = db_qs = None
    if scope['tmo']:
        tmo_qs = ScriptJob.objects.filter(create_dt__gte=since)
        if scope['tmo'] == 'own': tmo_qs = tmo_qs.filter(user=user)
    if scope['vz']:
        vz_qs = VZJob.objects.filter(create_dt__gte=since)
        if scope['vz'] == 'own': vz_qs = vz_qs.filter(user=user)
    if scope['db']:
        db_qs = DBUpdate.objects.all()
        if scope['db'] == 'own': db_qs = db_qs.filter(user=user)

    # naya job aaya / update hua to cache refresh
    key_scope = '-'.join(F"{k}{v or 'x'}" for k, v in sorted(scope.items()))
    owner = '' if all(v in ('all', None) for v in scope.values()) else F'u{user.id}'
    fp = '|'.join(_fingerprint(q) if q is not None else 'x' for q in (tmo_qs, vz_qs, db_qs))
    cache_key = F"mscripter:analytics:v1:{key_scope}:{owner}:{'a' if user.is_superuser else ''}"
    cached = cache.get(cache_key)
    if cached and cached.get('_fp') == fp: return cached

    markets, enms, sws, users = _Dim(), _Dim(), _Dim(), _Dim()
    user_ids = {}
    rows = []

    def add(app, create_dt, update_dt, site, status, market, enm, sw, uid):
        dur = int((update_dt - create_dt).total_seconds()) if (update_dt and create_dt) else -1
        if uid not in user_ids: user_ids[uid] = users(uid)
        rows.append([int(create_dt.timestamp()), dur, site or '', STATUS_CODE.get(status, 'R'),
                     markets(market), enms(enm), sws(sw), user_ids[uid], app])

    if tmo_qs is not None:
        for r in tmo_qs.values_list('create_dt', 'update_dt', 'sites', 'status', 'client__mname', 'client__enm',
                                    'client__software__swname', 'user_id').iterator():
            add('T', *r)
    if vz_qs is not None:
        for r in vz_qs.values_list('create_dt', 'update_dt', 'site', 'status', 'client__market', 'client__usm',
                                   'client__sw', 'user_id').iterator():
            add('V', *r)

    names = {u.id: _user_label(u) for u in User.objects.filter(id__in=list(user_ids))}
    user_labels = [names.get(uid, F'User {uid}') for uid in users.items]

    configured = {}
    if scope['tmo']: configured['T'] = sorted(set(TmoClient.objects.values_list('mname', flat=True)))
    if scope['vz']:
        configured['V'] = sorted(set(m for m in VzClient.objects.values_list('market', flat=True)
                                     if m and m not in ('Removed', 'Test')))

    db_info = []
    if db_qs is not None:
        for app in ('tmobile', 'vz'):
            q = db_qs.filter(appname=app)
            last = q.order_by('-create_dt').values('create_dt', 'status').first()
            if last:
                db_info.append({'app': app, 'n': q.count(), 'last': int(last['create_dt'].timestamp()),
                                'status': last['status'] or ''})

    data = {
        '_fp': fp,
        'scope': scope,
        'me': user_ids.get(user.id, -1),
        'admin': user.is_superuser,   # user wise table sirf admin ko
        'dims': {'market': markets.items, 'enm': enms.items, 'sw': sws.items, 'user': user_labels},
        'cols': ['t', 'dur', 'site', 'st', 'market', 'enm', 'sw', 'user', 'app'],
        'rows': rows,
        'configured': configured,
        'db': db_info,
    }
    cache.set(cache_key, data, CACHE_TTL)
    return data


def dashboard_context(user):
    # error aaye to bhi home page khulna chahiye (dashboard ke bina)
    try:
        data = build_dashboard_data(user)
        if not data['scope']['tmo'] and not data['scope']['vz'] and not data['scope']['db']:
            return {'analytics': None}
        return {'analytics': data}
    except Exception:
        import logging
        logging.getLogger(__name__).exception('analytics dashboard build failed')
        return {'analytics': None, 'analytics_error': True}
