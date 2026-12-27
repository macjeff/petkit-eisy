import asyncio
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import udi_interface

LOGGER = udi_interface.LOGGER

# Bump when drivers/units change. eisy keeps each node's original units in memory for the life of the
# process, so the nodes are deleted in one start and re-added in the next (see start_phase).
SCHEMA = '0.3.0'

# Manual-feed amounts the Fresh Element Solo (d4) accepts (pypetkitapi MANUAL_FEED_VALID_VALUES);
# the Petkit app calls them 1/10, 1/5, 3/10, 2/5 and 1/2 cup.
PORTIONS = (10, 20, 30, 40, 50)
# A second Feed Now on the same feeder inside this many seconds is ignored. 0 = no limit.
# Set from the plugin setting feed_lockout_seconds (default 300).
DEFAULT_LOCKOUT_SECONDS = 300
_opts = {'lockout': DEFAULT_LOCKOUT_SECONDS, 'hopper': 12.0, 'daily': 0.5, 'low': 12.5, 'door': True,
         'stale_h': 48.0, 'refill_d': 7.0, 'refill_by': {}}

# Fountains get their own layout marker so a fountain change never resets the feeders (see start_phase).
FOUNTAIN_SCHEMA = '2'


def _num(params, key, default, minimum):
    raw = (params or {}).get(key)
    try:
        value = default if raw in (None, '') else float(str(raw).strip())
    except (TypeError, ValueError):
        LOGGER.error('Petkit: %s %r is not a number; using %s', key, raw, default)
        value = default
    return max(minimum, value)


def set_options(params):
    raw = (params or {}).get('feed_lockout_seconds')
    try:
        value = DEFAULT_LOCKOUT_SECONDS if raw in (None, '') else max(0, int(float(str(raw).strip())))
    except (TypeError, ValueError):
        LOGGER.error('Petkit: feed_lockout_seconds %r is not a number; using %d', raw, DEFAULT_LOCKOUT_SECONDS)
        value = DEFAULT_LOCKOUT_SECONDS
    _opts['lockout'] = value
    _opts['hopper'] = _num(params, 'hopper_cups', 12.0, 1.0)
    _opts['daily'] = _num(params, 'daily_cups', 0.5, 0.0)
    _opts['low'] = _num(params, 'low_percent', 12.5, 0.0)
    _opts['stale_h'] = _num(params, 'stale_hours', 48.0, 0.0)
    _opts['refill_d'] = _num(params, 'refill_days', 7.0, 0.0)
    by = {}
    for k in (params or {}):
        if str(k).lower().startswith('refill_days_'):
            by[str(k)[len('refill_days_'):].strip().lower()] = _num(params, k, _opts['refill_d'], 0.0)
    _opts['refill_by'] = by
    door_raw = str((params or {}).get('door_supported', 'yes')).strip().lower()
    _opts['door'] = door_raw not in ('no', 'n', 'false', '0', 'off')
    LOGGER.info('Petkit: Feed Now repeat protection is %s', ('%d seconds' % value) if value else 'off')
    LOGGER.info('Petkit: food estimate hopper %.1f cups, daily %.2f cups, low at %.1f percent',
                _opts['hopper'], _opts['daily'], _opts['low'])
    LOGGER.info('Petkit: fountain stale after %.0f h (0 = off), refill reminder after %.0f days (0 = off), per fountain %s',
                _opts['stale_h'], _opts['refill_d'], _opts['refill_by'])
    LOGGER.info('Petkit: door reading is %s', 'used' if _opts['door'] else 'not reported (door_supported is no)')

# One background event loop and one logged-in client (Petkit allows a single session per account).
_cloud = {'loop': None, 'client': None, 'session': None, 'ctl': None}
_last_feed = {}
_feed_lock = threading.Lock()
_query_lock = threading.Lock()

# Food-left estimate per feeder, saved in persist/foodlevel.json so it survives restarts and reboots.
_food = {'path': None, 'data': None}
_food_lock = threading.Lock()

_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


def _now(tzname):
    try:
        return datetime.now(ZoneInfo(tzname))
    except Exception:
        return datetime.now().astimezone()


def _hours_since(dt, tzname):
    try:
        return round((_now(tzname) - dt).total_seconds() / 3600.0, 1)
    except Exception:
        return -1


def _hours_until(desc, tzname):
    m = re.search(r'(\d{1,2}):(\d{2})\s*([AaPp][Mm])', desc or '')
    if not m:
        return -1, ''
    h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == 'pm' else 0)
    now = _now(tzname)
    target = now.replace(hour=h, minute=int(m.group(2)), second=0, microsecond=0)
    d = re.search(r'\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)', desc)
    if d:
        delta = (_DAYS.index(d.group(1)) - now.weekday()) % 7
        target += timedelta(days=delta)
        if target <= now:
            target += timedelta(days=7)
    elif target <= now:
        target += timedelta(days=1)
    return round((target - now).total_seconds() / 3600.0, 1), desc.replace('Next Dispense:', '').strip()


def summarize_feeder(ent, tzname):
    st = getattr(ent, 'state', None)
    # state.pim: 1 = online on mains power, 2 = online on battery (per the Home Assistant Petkit integration)
    online = 1 if getattr(st, 'pim', None) in (1, 2) else 0
    last_h = -1
    best = None
    recs = getattr(getattr(ent, 'device_records', None), 'feed', None) or []
    for day in recs:
        for it in (getattr(day, 'items', None) or []):
            s = getattr(it, 'state', None)
            done = getattr(s, 'completed_at', None)
            if not done or not getattr(s, 'real_amount', 0):
                continue
            try:
                dt = datetime.fromisoformat(str(done).replace('Z', '+00:00'))
            except Exception:
                continue
            if best is None or dt > best:
                best = dt
    if best is not None:
        last_h = _hours_since(best, tzname)
    # Petkit only returns today's feedings, so food_update() remembers the newest one it has ever seen.
    last_dt = best.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00') if best is not None else None
    next_h, next_txt = _hours_until(getattr(ent, 'desc', '') or '', tzname)
    food = getattr(st, 'food', None)
    door = getattr(st, 'door', None)
    fs = getattr(st, 'feed_state', None)
    pim = getattr(st, 'pim', None)
    bstat = getattr(st, 'battery_status', None)
    return {
        'pwr_src': None if pim is None else (1 if pim == 2 else 0),
        'bat_lvl': getattr(st, 'battery_power', None),
        'bat_low': None if bstat is None else (0 if bstat == 0 else 1),
        'fw': _fwnum(getattr(ent, 'firmware', None)),
        'fed_g': getattr(fs, 'real_amount_total', None),
        'plan_g': getattr(fs, 'plan_amount_total', None),
        'feeds': getattr(fs, 'times', None),
        'id': str(ent.id),
        'name': getattr(ent, 'name', None) or 'Petkit Feeder',
        'online': online,
        'desiccant': getattr(st, 'desiccant_left_days', None),
        'last_h': last_h, 'last_dt': last_dt,
        'next_h': next_h, 'next_txt': next_txt,
        # 0 = empty, anything else = OK (matches the Home Assistant Petkit integration for this model)
        'food': None if food is None else (0 if food == 0 else 1),
        # 0 = closed, 1 = open
        'door': None if door is None else (1 if door else 0),
        'tz': tzname,
    }


def _fwnum(v):
    try:
        return round(float(v), 3)
    except (TypeError, ValueError):
        return None


def _drink_info(ent, tzname):
    """Drinks today = Petkit's work records for today (one per visit to the fountain), newest time as a number."""
    recs = getattr(ent, 'device_records', None) or []
    try:
        today = _now(tzname).date()
        zone = ZoneInfo(tzname)
    except Exception:
        today = datetime.now().astimezone().date()
        zone = None
    count = 0
    newest = None
    for r in recs:
        ts = getattr(r, 'work_time', None)
        if not ts:
            continue
        try:
            when = datetime.fromtimestamp(float(ts), zone) if zone else datetime.fromtimestamp(float(ts)).astimezone()
        except Exception:
            continue
        if newest is None or ts > newest:
            newest = ts
        if when.date() == today:
            count += 1
    return count, newest


def _days_until(iso, tzname):
    try:
        when = datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
        return max(0, int((when - _now(tzname)).total_seconds() // 86400))
    except Exception:
        return None


def summarize_fountain(ent, tzname='America/New_York'):
    status = getattr(ent, 'status', None)
    drinks, drink_ts = _drink_info(ent, tzname)
    sched = getattr(ent, 'schedule', None)
    elec2 = getattr(ent, 'electricity', None)
    sv = getattr(elec2, 'supply_voltage', None)
    bv = getattr(elec2, 'battery_voltage', None)
    elec = getattr(ent, 'electricity', None)
    # ble_connection_state 2 = connected (fountains reach the cloud through a feeder hub)
    online = 1 if getattr(ent, 'ble_connection_state', None) == 2 else 0
    pump_secs = getattr(ent, 'today_pump_run_time', None)
    return {
        'id': str(ent.id),
        'name': getattr(ent, 'name', None) or 'Petkit Fountain',
        'online': online,
        'filter': getattr(ent, 'filter_percent', None),
        'waterlow': 1 if getattr(ent, 'lack_warning', 0) else 0,
        'pump': 1 if getattr(status, 'run_status', 0) == 1 else 0,
        'battery': getattr(elec, 'battery_percent', None),
        'pumphrs': None if pump_secs is None else round(pump_secs / 3600.0, 1),
        'pump_secs': pump_secs,
        'drinks': drinks, 'drink_ts': drink_ts,
        'fw': _fwnum(getattr(ent, 'firmware', None)),
        'supply_v': None if not sv else round(sv / 1000.0, 2),
        'bat_v': None if not bv else round(bv / 1000.0, 2),
        'fault': 1 if getattr(ent, 'breakdown_warning', 0) else 0,
        'clean_days': _days_until(getattr(sched, 'time', None), tzname),
    }


def _food_load(ctl=None):
    if ctl is not None:
        _food['path'] = os.path.join(ctl.persist_dir, 'foodlevel.json')
    if _food['data'] is None:
        data = {}
        try:
            with open(_food['path']) as f:
                data = json.load(f)
        except Exception:
            data = {}
        _food['data'] = data if isinstance(data, dict) else {}
    return _food['data']


def _food_save():
    if not _food['path']:
        return
    try:
        tmp = _food['path'] + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(_food['data'], f)
        os.replace(tmp, _food['path'])
    except Exception as e:
        LOGGER.error('Petkit: could not save the food estimate: %s', e)


def _food_entry(device_id):
    data = _food_load()
    e = data.get(device_id)
    if not isinstance(e, dict):
        e = {'pct': 100.0, 'day': '', 'food': 1}
        data[device_id] = e
    return e


def _food_result(e):
    pct = max(0.0, min(100.0, float(e.get('pct', 100.0))))
    return int(round(pct)), (1 if pct <= _opts['low'] else 0)


def food_update(ctl, d):
    """Per poll: Empty sets 0, Empty then OK sets 100, and once a day at 23:50 the daily amount is
    subtracted when the feeder has a feeding plan. Returns (percent, low flag)."""
    with _food_lock:
        _food_load(ctl)
        e = _food_entry(d['id'])
        food = d.get('food')
        if food is not None:
            if food == 0:
                e['pct'] = 0.0
            elif e.get('food') == 0:
                e['pct'] = 100.0
                LOGGER.info('Petkit %s: Empty then OK, food estimate set to 100', d.get('name'))
            e['food'] = food
        # Remember the newest feeding ever seen (Petkit only reports today's), so Hours Since Last Feeding
        # keeps counting after midnight and while no feeding is planned.
        ld = d.get('last_dt')
        if ld and ld > (e.get('last_feed') or ''):
            e['last_feed'] = ld
        if e.get('last_feed'):
            try:
                d['last_h'] = _hours_since(datetime.fromisoformat(e['last_feed']), d.get('tz'))
            except Exception:
                pass
        now = _now(d.get('tz'))
        day = now.strftime('%Y-%m-%d')
        if e.get('day') != day and now.hour * 60 + now.minute >= 23 * 60 + 50:
            if d.get('next_h', -1) >= 0:
                drop = _opts['daily'] / _opts['hopper'] * 100.0
                e['pct'] = max(0.0, float(e['pct']) - drop)
                LOGGER.info('Petkit %s: daily subtract %.1f percent, estimate now %.1f', d.get('name'), drop, e['pct'])
            e['day'] = day
        _food_save()
        return _food_result(e)


def food_fed(device_id, amount):
    """A Feed Now of `amount` (10 = 1/10 cup) was sent: subtract it."""
    with _food_lock:
        _food_load()
        e = _food_entry(str(device_id))
        drop = (amount / 100.0) / _opts['hopper'] * 100.0
        e['pct'] = max(0.0, float(e['pct']) - drop)
        _food_save()
        return _food_result(e)


def food_refill(device_id):
    with _food_lock:
        _food_load()
        e = _food_entry(str(device_id))
        e['pct'] = 100.0
        _food_save()
        return _food_result(e)


def food_set(device_id, pct):
    """Set the estimate to `pct` percent (0 to 100) by hand."""
    with _food_lock:
        _food_load()
        e = _food_entry(str(device_id))
        e['pct'] = max(0.0, min(100.0, float(pct)))
        _food_save()
        return _food_result(e)


def query_now(who):
    """Query: refresh everything from Petkit right now, in a background thread so eisy gets its answer at
    once. Skipped when another query is already running."""
    ctl = _cloud.get('ctl')
    if ctl is None:
        LOGGER.error('Petkit query on %s: plugin is not ready yet', who)
        return
    if not _query_lock.acquire(blocking=False):
        LOGGER.info('Petkit query on %s skipped: a refresh is already running', who)
        return

    def _run():
        try:
            LOGGER.info('Petkit query on %s: refreshing now', who)
            poll(ctl, add_nodes=False)
        except Exception as e:
            LOGGER.error('Petkit query on %s failed: %s: %s', who, type(e).__name__, e)
        finally:
            _query_lock.release()

    threading.Thread(target=_run, daemon=True).start()


class Feeder(udi_interface.Node):
    id = 'feeder'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 2},
        {'driver': 'FOOD', 'value': 1, 'uom': 25},
        {'driver': 'FOODPCT', 'value': 100, 'uom': 51},
        {'driver': 'FOODLOW', 'value': 0, 'uom': 25},
        {'driver': 'DESICCANT', 'value': 0, 'uom': 10},
        {'driver': 'LASTFEED', 'value': -1, 'uom': 20},
        {'driver': 'NEXTFEED', 'value': -1, 'uom': 20},
        {'driver': 'DOOR', 'value': 0, 'uom': 25},
        {'driver': 'GV9', 'value': 0, 'uom': 56},
        {'driver': 'GV10', 'value': 0, 'uom': 56},
        {'driver': 'GV11', 'value': 0, 'uom': 56},
        {'driver': 'GV12', 'value': 0, 'uom': 25},
        {'driver': 'GV13', 'value': 0, 'uom': 56},
        {'driver': 'GV14', 'value': 0, 'uom': 25},
        {'driver': 'GV15', 'value': 0, 'uom': 56},
    ]

    def __init__(self, polyglot, primary, address, name):
        super().__init__(polyglot, primary, address, name)
        self.device_id = None

    def update(self, d):
        self.setDriver('ST', d['online'])
        if d['food'] is not None:
            self.setDriver('FOOD', d['food'])
        if d.get('foodpct') is not None:
            self.setDriver('FOODPCT', d['foodpct'])
            self.setDriver('FOODLOW', d['foodlow'])
        if d['desiccant'] is not None:
            self.setDriver('DESICCANT', d['desiccant'])
        self.setDriver('LASTFEED', d['last_h'])
        if d.get('fed_g') is not None:
            self.setDriver('GV9', d['fed_g'])
        if d.get('plan_g') is not None:
            self.setDriver('GV10', d['plan_g'])
        if d.get('feeds') is not None:
            self.setDriver('GV11', d['feeds'])
        # GV12 = Power Source (0 mains, 1 backup battery), GV13 = backup battery level, GV14 = backup battery low,
        # GV15 = firmware
        if d.get('pwr_src') is not None:
            self.setDriver('GV12', d['pwr_src'])
        if d.get('bat_lvl') is not None:
            self.setDriver('GV13', d['bat_lvl'])
        if d.get('bat_low') is not None:
            self.setDriver('GV14', d['bat_low'])
        if d.get('fw') is not None:
            self.setDriver('GV15', d['fw'])
        self.setDriver('NEXTFEED', d['next_h'], text=d['next_txt'] or None)
        if not _opts['door']:
            # 2 = Not reported (the setting door_supported is no)
            self.setDriver('DOOR', 2)
        elif d['door'] is not None:
            self.setDriver('DOOR', d['door'])

    def query(self, command=None):
        # eisy's built-in Query arrives here as a query() call (not as a command).
        self.reportDrivers()
        query_now('%s (%s)' % (self.address, self.name))

    def feed(self, command):
        # eisy calls this as fun(self, command); command['value'] is the chosen portion in grams.
        try:
            amount = int(float(command.get('value')))
        except Exception:
            LOGGER.error('Petkit feed on %s: bad command %s', self.address, command)
            return
        ok, msg = feed_now(self.device_id, amount)
        if ok:
            pct, low = food_fed(self.device_id, amount)
            self.setDriver('FOODPCT', pct)
            self.setDriver('FOODLOW', low)
            LOGGER.info('Petkit feed on %s (%s): %s g sent, food estimate %s percent', self.address, self.name, amount, pct)
        else:
            LOGGER.error('Petkit feed on %s (%s) NOT sent: %s', self.address, self.name, msg)

    def refill(self, command):
        if self.device_id is None:
            LOGGER.error('Petkit refill on %s: unknown device id', self.address)
            return
        pct, low = food_refill(self.device_id)
        self.setDriver('FOODPCT', pct)
        self.setDriver('FOODLOW', low)
        LOGGER.info('Petkit refill on %s (%s): food estimate set to %s percent', self.address, self.name, pct)

    def setfood(self, command):
        if self.device_id is None:
            LOGGER.error('Petkit set food on %s: unknown device id', self.address)
            return
        try:
            want = float(command.get('value'))
        except Exception:
            LOGGER.error('Petkit set food on %s: bad command %s', self.address, command)
            return
        pct, low = food_set(self.device_id, want)
        self.setDriver('FOODPCT', pct)
        self.setDriver('FOODLOW', low)
        LOGGER.info('Petkit set food on %s (%s): food estimate set to %s percent', self.address, self.name, pct)

    commands = {'FEED': feed, 'REFILL': refill, 'SETFOOD': setfood}


# Per-fountain bookkeeping saved in persist/fountainstate.json: when the pump seconds last moved (to spot a
# sleeping unit that stopped reporting), when it was last refilled, and the last Water Low seen.
_fstate = {'data': None}
_fs_lock = threading.Lock()

ALERT_OK, ALERT_LOW, ALERT_STALE, ALERT_REFILL, ALERT_OFFLINE = 0, 1, 2, 3, 4


def _fs_path():
    ctl = _cloud.get('ctl')
    return os.path.join(ctl.persist_dir, 'fountainstate.json') if ctl is not None else None


def _fs_load():
    if _fstate['data'] is None:
        data = {}
        try:
            with open(_fs_path()) as f:
                data = json.load(f)
        except Exception:
            data = {}
        _fstate['data'] = data
    return _fstate['data']


def _fs_save():
    try:
        tmp = _fs_path() + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(_fstate['data'], f)
        os.replace(tmp, _fs_path())
    except Exception as e:
        LOGGER.error('Petkit: could not save fountain state: %s', e)


def _refill_limit(name):
    first = (name or '').strip().split(' ')[0].lower()
    return _opts['refill_by'].get(first, _opts['refill_d'])


def fountain_status(addr, name, d, refilled=False):
    """Returns (alert, days_since_refill, hours_since_update) for one fountain and saves the bookkeeping."""
    now = time.time()
    with _fs_lock:
        data = _fs_load()
        e = data.setdefault(addr, {'refill': now, 'change': now, 'secs': d.get('pump_secs'), 'low': d['waterlow']})
        secs = d.get('pump_secs')
        if secs is not None:
            old = e.get('secs')
            # A drop to a smaller non-zero number is the daily reset followed by new use; a drop to 0 is just midnight.
            if old is None or secs > old or (secs < old and secs > 0):
                e['change'] = now
            e['secs'] = secs
        if refilled or (e.get('low') == 1 and d['waterlow'] == 0):
            e['refill'] = now
        e['low'] = d['waterlow']
        _fs_save()
        staleh = round((now - e['change']) / 3600.0, 1)
        days = int((now - e['refill']) // 86400)
    limit = _refill_limit(name)
    if not d['online']:
        alert = ALERT_OFFLINE
    elif d['waterlow']:
        alert = ALERT_LOW
    elif _opts['stale_h'] > 0 and staleh >= _opts['stale_h']:
        alert = ALERT_STALE
    elif limit > 0 and days >= limit:
        alert = ALERT_REFILL
    else:
        alert = ALERT_OK
    return alert, days, staleh


def drink_hours(addr, d):
    """Hours since the newest drink Petkit has ever reported for this fountain (-1 = none seen yet)."""
    ts = d.get('drink_ts')
    with _fs_lock:
        data = _fs_load()
        e = data.setdefault(addr, {'refill': time.time(), 'change': time.time(), 'secs': d.get('pump_secs'),
                                   'low': d['waterlow']})
        if ts and ts > (e.get('last_drink') or 0):
            e['last_drink'] = ts
            _fs_save()
        last = e.get('last_drink')
    if not last:
        return -1
    return round(max(0.0, (time.time() - last) / 3600.0), 1)


class Fountain(udi_interface.Node):
    id = 'fountain'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 2},
        {'driver': 'FILTER', 'value': 0, 'uom': 51},
        {'driver': 'WATERLOW', 'value': 0, 'uom': 25},
        {'driver': 'PUMP', 'value': 0, 'uom': 25},
        {'driver': 'BATLVL', 'value': 0, 'uom': 51},
        {'driver': 'PUMPHRS', 'value': 0, 'uom': 20},
        {'driver': 'GV4', 'value': 0, 'uom': 25},
        {'driver': 'GV5', 'value': 0, 'uom': 10},
        {'driver': 'GV6', 'value': 0, 'uom': 20},
        {'driver': 'GV12', 'value': 0, 'uom': 56},
        {'driver': 'GV13', 'value': -1, 'uom': 20},
        {'driver': 'GV14', 'value': 0, 'uom': 25},
        {'driver': 'GV15', 'value': 0, 'uom': 10},
        {'driver': 'GV16', 'value': 0, 'uom': 56},
        {'driver': 'GV17', 'value': 0, 'uom': 72},
        {'driver': 'GV18', 'value': 0, 'uom': 72},
        {'driver': 'GV19', 'value': 0, 'uom': 56},
    ]

    def __init__(self, polyglot, primary, address, name):
        super().__init__(polyglot, primary, address, name)
        self._d = None

    def _status(self, d, refilled=False):
        # GV4 = Alert (0 OK, 1 Water low, 2 No update, 3 Refill due, 4 Offline), GV5 = days since refill,
        # GV6 = hours since the pump readings last moved.
        alert, days, staleh = fountain_status(self.address, self.name, d, refilled)
        self.setDriver('GV4', alert)
        self.setDriver('GV5', days)
        self.setDriver('GV6', staleh)

    def _drinks(self, d):
        # GV12 = Drinks Today, GV13 = hours since the last drink Petkit reported (remembered, so it keeps
        # counting after midnight), GV14 = Fault, GV15 = days until the next cleaning reminder.
        self.setDriver('GV12', d.get('drinks', 0))
        self.setDriver('GV13', drink_hours(self.address, d))
        self.setDriver('GV14', d.get('fault', 0))
        if d.get('clean_days') is not None:
            self.setDriver('GV15', d['clean_days'])
        else:
            self.setDriver('GV15', -1)   # no cleaning reminder set, so no cleaning alert
        # GV16 = firmware, GV17 = supply voltage (the power adapter or USB), GV18 = battery voltage
        if d.get('fw') is not None:
            self.setDriver('GV16', d['fw'])
        if d.get('supply_v') is not None:
            self.setDriver('GV17', d['supply_v'])
        if d.get('bat_v') is not None:
            self.setDriver('GV18', d['bat_v'])
        # GV19 = drinks today added up over all fountains (what the Petkit app's Drinking page shows)
        if d.get('drinks_all') is not None:
            self.setDriver('GV19', d['drinks_all'])

    def refill(self, command):
        if self._d is None:
            LOGGER.error('Petkit refill on %s: no reading yet', self.address)
            return
        self._status(self._d, refilled=True)
        LOGGER.info('Petkit refill on %s (%s): days since refill reset', self.address, self.name)

    commands = {'REFILL': refill}

    def update(self, d):
        self._d = d
        self.setDriver('ST', d['online'])
        if d['filter'] is not None:
            self.setDriver('FILTER', d['filter'])
        self.setDriver('WATERLOW', d['waterlow'])
        self.setDriver('PUMP', d['pump'])
        if d['battery'] is not None:
            self.setDriver('BATLVL', d['battery'])
        if d['pumphrs'] is not None:
            self.setDriver('PUMPHRS', d['pumphrs'])
        self._status(d)
        self._drinks(d)

    def query(self, command=None):
        # eisy's built-in Query arrives here as a query() call (not as a command).
        self.reportDrivers()
        query_now('%s (%s)' % (self.address, self.name))


def start_loop():
    if _cloud['loop'] is None:
        _cloud['loop'] = asyncio.new_event_loop()
        threading.Thread(target=_cloud['loop'].run_forever, daemon=True).start()


async def _fetch(p):
    import ssl
    import aiohttp
    import certifi
    from pypetkitapi import PetKitClient
    if _cloud['client'] is None:
        ctx = ssl.create_default_context(cafile=certifi.where())
        _cloud['session'] = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ctx))
        client = PetKitClient(p['username'], p['password'], region=p.get('region') or 'US',
                              timezone=p.get('timezone') or 'America/New_York', session=_cloud['session'])
        await client.login()
        _cloud['client'] = client
    try:
        await _cloud['client'].get_devices_data()
    except Exception:
        await _close()
        raise
    return _cloud['client'].petkit_entities


async def _close():
    _cloud['client'] = None
    if _cloud['session'] is not None:
        try:
            await _cloud['session'].close()
        except Exception:
            pass
        _cloud['session'] = None


def close_cloud():
    if _cloud['loop'] is not None:
        try:
            asyncio.run_coroutine_threadsafe(_close(), _cloud['loop']).result(timeout=10)
        except Exception:
            pass


def feed_now(device_id, amount):
    """Dispense `amount` grams from one feeder. Returns (sent, message)."""
    if device_id is None:
        return False, 'unknown device id'
    if amount not in PORTIONS:
        return False, 'amount %s g is not one of %s' % (amount, list(PORTIONS))
    client = _cloud['client']
    loop = _cloud['loop']
    if client is None or loop is None:
        return False, 'not connected to Petkit yet (wait for a poll or check the login)'
    # With a lockout set, it starts BEFORE the request, so a retry or a looping program cannot double-feed.
    lockout = _opts['lockout']
    with _feed_lock:
        now = time.time()
        last = _last_feed.get(device_id, 0)
        if lockout > 0 and now - last < lockout:
            return False, 'ignored: fed %d seconds ago (lockout %d s)' % (now - last, lockout)
        _last_feed[device_id] = now
    from pypetkitapi import FeederCommand

    async def _go():
        return await client.send_api_request(int(device_id), FeederCommand.MANUAL_FEED, {'amount': amount})

    try:
        result = asyncio.run_coroutine_threadsafe(_go(), loop).result(timeout=60)
    except Exception as e:
        return False, '%s: %s' % (type(e).__name__, e)
    if result is False:
        return False, 'Petkit refused the feed request'
    return True, 'ok'


def _marker(ctl):
    return os.path.join(ctl.persist_dir, 'schema.txt')


def _read_marker(ctl):
    try:
        with open(_marker(ctl)) as f:
            return f.read().strip()
    except Exception:
        return ''


def _write_marker(ctl, value):
    try:
        with open(_marker(ctl), 'w') as f:
            f.write(value)
    except Exception as e:
        LOGGER.error('Petkit: could not write schema marker: %s', e)


def _fmarker(ctl):
    return os.path.join(ctl.persist_dir, 'fountain_schema.txt')


def _read_fmarker(ctl):
    try:
        with open(_fmarker(ctl)) as f:
            return f.read().strip()
    except Exception:
        return ''


def _write_fmarker(ctl, value):
    try:
        with open(_fmarker(ctl), 'w') as f:
            f.write(value)
    except Exception as e:
        LOGGER.error('Petkit: could not write fountain schema marker: %s', e)


_skip_fountains = {'on': False}


def _fountain_gate(ctl):
    """Fountains got new values (Alert, Days Since Refill, Hours Since Update). Only the fountain nodes are
    reset, in two starts, so the feeders and the programs that use them are left alone.
    Returns True when this start must not re-add the fountains yet."""
    m = _read_fmarker(ctl)
    if m == FOUNTAIN_SCHEMA:
        return False
    if m == FOUNTAIN_SCHEMA + ':deleted':
        return False  # normal add; the marker is finished once Petkit answers
    items = _fetch_items(ctl)
    if items is None:
        return False
    removed = 0
    for addr, d, cls in items:
        if cls is Fountain:
            try:
                ctl.poly.delNode(addr)
                removed += 1
            except Exception as e:
                LOGGER.error('Petkit: delNode %s failed: %s', addr, e)
    time.sleep(8)
    _write_fmarker(ctl, FOUNTAIN_SCHEMA + ':deleted')
    ctl.poly.Notices['petkit_restart'] = ('The Petkit fountain nodes were reset for new values. Restart this plugin once '
                                          'to add them again. They MAY have moved out of their folder: please refile.')
    LOGGER.warning('Petkit: fountain layout reset, %d nodes removed; restart to add them again', removed)
    return True


def _fetch_items(ctl):
    """Fetch Petkit and return [(address, summary, node_class)] or None on failure."""
    p = getattr(ctl, '_params', {}) or {}
    if not p.get('username') or not p.get('password'):
        return None
    start_loop()
    tz = p.get('timezone') or 'America/New_York'
    try:
        ents = asyncio.run_coroutine_threadsafe(_fetch(p), _cloud['loop']).result(timeout=90)
    except Exception as e:
        LOGGER.error('Petkit poll failed: %s: %s', type(e).__name__, e)
        ctl._fails = getattr(ctl, '_fails', 0) + 1
        if ctl._fails >= 3:
            ctl.poly.Notices['petkit_error'] = 'Petkit: connection lost, restart plugin'
        return None
    ctl._fails = 0
    ctl.poly.Notices.delete('petkit_error')
    items = []
    for dev_id, ent in ents.items():
        kind = type(ent).__name__
        if kind == 'Feeder':
            d, cls, prefix = summarize_feeder(ent, tz), Feeder, 'fd'
        elif kind == 'WaterFountain':
            d, cls, prefix = summarize_fountain(ent, tz), Fountain, 'wf'
        else:
            continue
        items.append((ctl.poly.getValidAddress(prefix + d['id'][-10:]), d, cls))
    # The Petkit app's Drinking page adds all fountains together, so every fountain also gets that total.
    total = sum(x.get('drinks', 0) for _a, x, c in items if c is Fountain)
    for _a, x, c in items:
        if c is Fountain:
            x['drinks_all'] = total
    return items


def start_phase(ctl):
    """Called from start(). Phase 1 (new SCHEMA): delete our nodes, record it, add nothing -- restart the plugin
    afterwards. Phase 2 (marker says deleted, or marker current): normal add/update."""
    _cloud['ctl'] = ctl
    marker = _read_marker(ctl)
    if not marker:
        # Brand new install: nothing to reset, so record both layout markers now.
        _write_marker(ctl, SCHEMA)
        _write_fmarker(ctl, FOUNTAIN_SCHEMA)
        marker = SCHEMA
    if marker == SCHEMA:
        _skip_fountains['on'] = _fountain_gate(ctl)
        if poll(ctl, add_nodes=True) and not _skip_fountains['on'] and _read_fmarker(ctl) != FOUNTAIN_SCHEMA:
            _write_fmarker(ctl, FOUNTAIN_SCHEMA)
        return
    if marker == SCHEMA + ':deleted':
        if poll(ctl, add_nodes=True):
            _write_marker(ctl, SCHEMA)
            _write_fmarker(ctl, FOUNTAIN_SCHEMA)
        return
    items = _fetch_items(ctl)
    if items is None:
        return
    for addr, d, cls in items:
        try:
            ctl.poly.delNode(addr)
        except Exception as e:
            LOGGER.error('Petkit: delNode %s failed: %s', addr, e)
    time.sleep(8)
    _write_marker(ctl, SCHEMA + ':deleted')
    ctl.poly.Notices['petkit_restart'] = ('Petkit nodes were reset for a new layout. Restart this plugin once to re-add them. '
                                          'Nodes MAY have moved out of their folders: please check and refile if needed.')


def poll(ctl, add_nodes=False):
    """Returns True when Petkit was reached and nodes were updated."""
    _cloud['ctl'] = ctl
    if _read_marker(ctl) == SCHEMA + ':deleted' and not add_nodes:
        return False
    items = _fetch_items(ctl)
    if items is None:
        return False
    ctl.poly.Notices.delete('petkit_restart')
    for addr, d, cls in items:
        node = ctl.poly.getNode(addr)
        if node is None:
            if not add_nodes or (cls is Fountain and _skip_fountains['on']):
                continue
            node = ctl.poly.addNode(cls(ctl.poly, ctl.address, addr, ctl.poly.getValidName(d['name'])))
        if cls is Feeder:
            node.device_id = d['id']
            d['foodpct'], d['foodlow'] = food_update(ctl, d)
        node.update(d)
    return True
