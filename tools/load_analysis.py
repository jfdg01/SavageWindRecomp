#!/usr/bin/env python3
import argparse
import bisect
import collections
import os

try:
    from . import swprof
except ImportError:
    import swprof

CAPTURE = 'carga.swprof'
EXE = 'savagewind'
PHASE_COUNTER = 'load phase'
ASK, SCREEN, CONTROL = 1, 2, 3
UNKNOWN = swprof.UNKNOWN
SYSTEM = 'en el sistema'
TIMEOUT = 'su plazo'
STILL = 'sigue esperando'
LATE = 'tarda en despertar'
IDLE = swprof.IDLE
KERNEL_ZONES = ('kernel wait', 'kernel wait (handles)')
UNEXPLAINED = (UNKNOWN, SYSTEM)
NO_ZONE = 'sin zona'
NO_ROLE = 'sin papel'
WORK, WAIT = 'trabajo', 'espera'
WAITS = swprof.WAITS
KNOWN_WAITS = set(WAITS.values()) - {UNKNOWN}
STACK_WAITS = {'core_acquire': 'ficha de núcleo', 'vk_wait_seq': 'GPU', 'guest_sleep': 'duerme'}
ROLES = {'file read': 'lee disco', 'yaz0': 'descomprime Yaz0', 'astc decode': 'descodifica ASTC',
         'nvnQueuePresentTexture': 'presenta', 'present pace': 'presenta', 'backend_execute': 'ejecuta comandos',
         'record packets': 'graba comandos'}
CHAIN_ROLES = ('presenta', 'lee disco')
PRESENTS = 'presenta'
MARKS = ('event ', 'fade ')
LAST_LINKS = 8
SHOWN_SHARE = 0.02
CHANGES = 15


def phases(cap):
    marks = sorted(cap.counters.get(PHASE_COUNTER, []))
    screen = next((t for t, v in marks if v == SCREEN), None)
    if screen is None:
        return [('toda la traza', 0.0, cap.duration_ms)]
    ask = max((t for t, v in marks if v == ASK and t <= screen), default=0.0)
    control = next((t for t, v in marks if v == CONTROL and t > screen), cap.duration_ms)
    return [('antes de la pantalla', ask, screen), ('pantalla de carga', screen, control),
            ('después', control, cap.duration_ms)]


def marks(cap):
    out = []
    for name, vals in cap.counters.items():
        if not name.startswith(MARKS):
            continue
        begin = 0.0
        for t, v in sorted(vals):
            if v:
                begin = t
            elif begin is not None:
                out.append((name, begin, t))
                begin = None
        if begin is not None:
            out.append((name, begin, cap.duration_ms))
    return sorted(out, key=lambda m: (m[1], m[0]))


class Zones:
    def __init__(self, cap, ti):
        _, events = swprof.build_tree(cap.zones[ti], cap.sites)
        self.events = sorted(events)
        self.starts = [e[0] for e in self.events]

    def path(self, t):
        i = bisect.bisect_right(self.starts, t) - 1
        return self.events[i][2] if i >= 0 and t < self.events[i][1] else ()

    def between(self, start, end):
        i = max(bisect.bisect_right(self.starts, start) - 1, 0)
        while i < len(self.events) and self.events[i][0] < end:
            a, b, path = self.events[i]
            if b > start:
                yield max(a, start), min(b, end), path
            i += 1


class Wakes:
    def __init__(self, cap):
        self.names = [name for name, _ in cap.threads]
        self.guests = cap.guests
        by_number = {number: ti for ti, (number, _) in cap.guests.items()}
        self.known = bool(cap.wakes)
        self.to = collections.defaultdict(list)
        for t, waker, number in cap.wakes:
            if number in by_number:
                self.to[by_number[number]].append((t, waker))
        self.waits = {ti: sorted((a, b) for a, b, site in zones if cap.sites.get(site) in KERNEL_ZONES)
                      for ti, zones in enumerate(cap.zones)}
        self.to = {ti: [w for i, w in enumerate(to) if not i or self.wait_start(ti, w[0], w[0]) > to[i - 1][0]]
                   for ti, to in self.to.items()}
        self.end = cap.duration_ms - 1e-6
        self.timeouts = {ti: [(b, a) for a, b in waits if b < self.end and self.first(ti, a, b) is None]
                         for ti, waits in self.waits.items()}

    def first(self, ti, start, end):
        to = self.to.get(ti, [])
        i = bisect.bisect_left(to, (start, -1))
        return to[i] if i < len(to) and to[i][0] <= end else None

    def cause(self, ti, t):
        waits = self.waits[ti]
        i = bisect.bisect_right(waits, (t, float('inf'))) - 1
        if not self.known or i < 0 or t >= waits[i][1]:
            return UNKNOWN
        if self.first(ti, *waits[i]) is None:
            return STILL if waits[i][1] >= self.end else TIMEOUT
        wake = self.first(ti, t, waits[i][1])
        return self.woken_by(wake[1]) if wake else LATE

    def woken_by(self, waker):
        return 'lo despierta {}'.format(self.names[waker])

    def wait_start(self, ti, t, default):
        waits = self.waits[ti]
        i = bisect.bisect_right(waits, (t, float('inf'))) - 1
        return waits[i][0] if i >= 0 and t <= waits[i][1] else default


def chain(wakes, ti, start, end):
    links, t = [], end
    while t > start:
        to, timeouts = wakes.to.get(ti, []), wakes.timeouts[ti]
        i = bisect.bisect_left(to, (t, -1)) - 1
        j = bisect.bisect_left(timeouts, (t, -1)) - 1
        woken, waker = to[i] if i >= 0 else (start, None)
        expired, asleep = timeouts[j] if j >= 0 else (start, None)
        ran = max(woken, expired, start)
        links.append((ti, None, ran, t))
        if ran == start:
            break
        if expired > woken:
            links.append((ti, TIMEOUT, max(asleep, start), ran))
            t = asleep
        elif waker in wakes.guests:
            ti, t = waker, ran
        else:
            t = wakes.wait_start(ti, ran, start)
            links.append((ti, wakes.woken_by(waker), max(t, start), ran))
    return links


def chain_totals(links, zones):
    out = collections.Counter()
    for ti, wait, start, end in links:
        left = end - start
        if not wait:
            for a, b, path in zones(ti).between(start, end):
                cause = next((WAITS[n] for n in reversed(path) if n in WAITS), None)
                cause = LATE if cause == UNKNOWN else cause
                out[(ti, WAIT if cause else WORK, cause or path[-1])] += b - a
                left -= b - a
        if left > 0:
            out[(ti, WAIT if wait else WORK, wait or NO_ZONE)] += left
    return out


def kind(path, pcs, module_of, symbols, kernel_cause):
    for name in reversed(path):
        if name in KERNEL_ZONES:
            return WAIT, kernel_cause()
        if name in WAITS:
            return WAIT, WAITS[name]
    if path:
        return WORK, path[-1]
    mods = [module_of(a) for a in pcs]
    if mods[0] and mods[0][3] == swprof.MOD_GAME:
        return WORK, NO_ZONE
    runtime = [a for a, m in zip(pcs, mods) if m and m[3] == swprof.MOD_RUNTIME]
    name = symbols.name(runtime[0]) if runtime else ''
    if name in swprof.WAIT_FUNCS:
        return WAIT, STACK_WAITS.get(name, UNKNOWN)
    if not runtime and mods[0] and mods[0][3] == swprof.MOD_OTHER:
        return WAIT, SYSTEM
    return WORK, NO_ZONE


def role(counts):
    by_zone = collections.Counter()
    for (_, cause), n in counts.items():
        by_zone[cause] += n
    zones = dict(ROLES)
    zones.update((WAITS[z], r) for z, r in ROLES.items() if z in WAITS)
    return next((zones[c] for c, _ in by_zone.most_common() if c in zones), NO_ROLE)


def analyse(folder):
    cap = swprof.Capture(os.path.join(folder, CAPTURE))
    exe = os.path.join(folder, EXE)
    symbols = swprof.Symbols(exe if os.path.isfile(exe) else None,
                             next((m for m in cap.modules if m[3] == swprof.MOD_RUNTIME), None))
    mods = sorted(cap.modules)
    starts = [m[0] for m in mods]

    def module_of(addr):
        i = bisect.bisect_right(starts, addr) - 1
        return mods[i] if i >= 0 and addr < mods[i][0] + mods[i][1] else None

    by_tid = {tid: ti for ti, (name, tid) in enumerate(cap.threads) if name != 'gpu'}
    wakes = Wakes(cap)
    zones, times, samples = {}, collections.defaultdict(list), []
    running = collections.defaultdict(list)
    lost = 0

    def zones_of(ti):
        if ti not in zones:
            zones[ti] = Zones(cap, ti)
        return zones[ti]

    for t, tid, _, pcs in cap.samples:
        ti = by_tid.get(tid)
        if ti is None or not pcs:
            lost += 1
            continue
        times[ti].append(t)
        k = kind(zones_of(ti).path(t), pcs, module_of, symbols, lambda: wakes.cause(ti, t))
        samples.append((t, ti, k))
        if k[0] == WORK or k[1] in KNOWN_WAITS:
            running[ti].append(t)
    gaps = sorted(b - a for ts in times.values() for a, b in zip(ts, ts[1:]) if b - a < 50)
    step = swprof.percentile(gaps, 50) if gaps else 1.0

    whole = collections.defaultdict(collections.Counter)
    for _, ti, k in samples:
        whole[ti][k] += 1
    names = {ti: (role(whole[ti]) if ti in cap.guests else name, name)
             for ti, (name, _) in enumerate(cap.threads) if name != 'gpu'}
    busy = sorted((a, b) for a, b, site, _ in cap.gpu if cap.sites.get(site) != swprof.GPU_IDLE)
    result = {'file': os.path.join(folder, CAPTURE), 'symbols': symbols.note, 'step_ms': step, 'lost_samples': lost,
              'phases': [],
              'roles': {name: r for r, name in names.values()},
              'priorities': {cap.threads[ti][0]: priority for ti, (_, priority) in cap.guests.items()}}
    for name, start, end in phases(cap):
        threads = collections.defaultdict(collections.Counter)
        working = collections.defaultdict(set)
        for t, ti, k in samples:
            if start <= t < end:
                threads[names[ti]][k] += step
                if k[0] == WORK:
                    working[int((t - start) / step)].add(ti)
        buckets = max(int(round((end - start) / step)), 1)
        parallel = [0.0] * 5
        for n in map(len, working.values()):
            parallel[min(n, 4)] += step
        parallel[0] = max(buckets * step - sum(parallel[1:]), 0.0)
        idle = [start + (i + 0.5) * step for i in range(buckets) if i not in working]
        chains = []
        for ti in sorted(whole):
            i = bisect.bisect_left(running[ti], end) - 1
            if wakes.known and names[ti][0] in CHAIN_ROLES and i >= 0 and running[ti][i] >= start:
                links = chain(wakes, ti, start, running[ti][i])
                chains.append({
                    'from': names[ti], 'idle_ms': end - running[ti][i], 'links': len(links),
                    'totals': {(names[i], k, c): v
                               for (i, k, c), v in chain_totals(links, zones_of).items()},
                    'last': [(names[i], wait, b - a) for i, wait, a, b in links[:LAST_LINKS]]})
        result['phases'].append({
            'chains': chains,
            'name': name, 'ms': end - start, 'threads': {k: dict(v) for k, v in threads.items()},
            'parallel': parallel, 'gpu_busy': sum(max(0.0, min(b, end) - max(a, start)) for a, b in busy),
            'cpu_idle': len(idle) * step, 'gpu_busy_cpu_idle': sum(step for t in idle if inside(busy, t))})
    result['critical'] = critical(cap, wakes, running, names, zones_of, samples, step, busy)
    return result


def critical(cap, wakes, running, names, zones_of, samples, step, busy):
    found = phases(cap)
    ti = next((ti for ti, (r, _) in names.items() if r == PRESENTS and ti in wakes.guests), None)
    if len(found) < 3 or ti is None or not wakes.known:
        return None
    start, end = found[0][1], found[1][2]
    i = bisect.bisect_left(running[ti], end) - 1
    if i < 0 or running[ti][i] < start:
        return None
    links = chain(wakes, ti, start, running[ti][i])

    def totals(a, b):
        clipped = [(t, w, max(x, a), min(y, b)) for t, w, x, y in links if y > a and x < b]
        return {(names[t], k, c): v for (t, k, c), v in chain_totals(clipped, zones_of).items()}

    spans = []
    for name, a, b in marks(cap):
        a, b = max(a, start), min(b, end)
        if b > a:
            spans.append({'name': name, 'at': a - start, 'ms': b - a, 'totals': totals(a, b),
                          'others': sum(step for t, th, k in samples if a <= t < b and th != ti and k[0] == WORK),
                          'gpu': sum(max(0.0, min(y, b) - max(x, a)) for x, y in busy)})
    return {'from': names[ti], 'ms': end - start, 'idle_ms': end - running[ti][i], 'links': len(links),
            'totals': totals(start, end), 'spans': spans}


def inside(intervals, t):
    i = bisect.bisect_right(intervals, (t, float('inf'))) - 1
    return i >= 0 and intervals[i][0] <= t < intervals[i][1]


def share(part, whole):
    return '{:.0f} %'.format(100 * part / whole) if whole else '-'


def listing(counts, what):
    items = sorted(((v, c) for (k, c), v in counts.items() if k == what), reverse=True)
    return ', '.join('{} {:.0f}'.format(c, v) for v, c in items)


def chain_report(c, ms):
    label = '{0[0]} [{0[1]}]'.format
    out = ['Cadena de despertares de {}, hacia atrás desde su último trabajo, {:.1f} ms antes del final ({} eslabones):'.format(
        label(c['from']), c['idle_ms'], c['links'])]
    shown = sorted(((v, key) for key, v in c['totals'].items() if v >= SHOWN_SHARE * ms), reverse=True)
    out += ['    {} · {} {}: {:.0f}'.format(label(who), k, cause, v) for v, (who, k, cause) in shown]
    out.append('    el final: ' + ' ← '.join('{} {}{:.2f}'.format(who[1], wait + ' ' if wait else '', v)
                                             for who, wait, v in c['last']))
    return out


def report(res):
    out = ['Análisis de carga: {}'.format(res['file']),
           'Un hilo trabaja o espera según su zona; sin zona, según su pila. Una pila que acaba en una librería del '
           'sistema, sin el runtime, espera. Tiempos en ms, de muestras cada {:.2f} ms.'.format(res['step_ms'])]
    if res['symbols']:
        out.append('Aviso: {}. Sin símbolos, una espera sin zona cuenta como trabajo sin zona.'.format(res['symbols']))
    if res['lost_samples']:
        out.append('Aviso: {} muestras fuera del análisis, de hilos sin nombre en la traza.'.format(res['lost_samples']))
    for p in res['phases']:
        out += ['', '## {}: {:.0f} ms'.format(p['name'], p['ms'])]
        out.append('Hilos trabajando a la vez: ' + ' · '.join(
            '{}: {:.0f}'.format(n, v) for n, v in zip(('0', '1', '2', '3', '4+'), p['parallel'])))
        out.append('GPU: ocupada {:.0f} ({} de la fase). Con ningún hilo trabajando ({:.0f}), ocupada {}.'.format(
            p['gpu_busy'], share(p['gpu_busy'], p['ms']), p['cpu_idle'], share(p['gpu_busy_cpu_idle'], p['cpu_idle'])))
        shown, rest = [], 0
        for (r, name), counts in p['threads'].items():
            work = sum(v for (k, _), v in counts.items() if k == WORK)
            caused = sum(v for (k, c), v in counts.items() if k == WAIT and c not in UNEXPLAINED + ('duerme', STILL))
            if max(work, caused) >= SHOWN_SHARE * p['ms']:
                shown.append((work, r, name, counts))
            else:
                rest += 1
        unexplained = collections.Counter()
        out.append('{:<36}{:>9}{:>9}{:>14}'.format('Hilo', 'trabajo', 'espera', 'sin explicar'))
        for work, r, name, counts in sorted(shown, key=lambda s: -s[0]):
            wait = sum(v for (k, _), v in counts.items() if k == WAIT)
            unexplained[WORK] += counts.get((WORK, NO_ZONE), 0)
            unexplained[WAIT] += sum(counts.get((WAIT, c), 0) for c in UNEXPLAINED)
            lost = counts.get((WORK, NO_ZONE), 0) + sum(counts.get((WAIT, c), 0) for c in UNEXPLAINED)
            out.append('{:<36}{:>9.0f}{:>9.0f}{:>14.0f}'.format('{} [{}]'.format(r, name)[:35], work, wait, lost))
            for what in (WORK, WAIT):
                if listing(counts, what):
                    out.append('    {}: {}'.format(what, listing(counts, what)))
        out.append('Sin explicar en estos hilos: trabajo sin zona {:.0f}, espera sin causa o en el sistema {:.0f}. {} hilos más, '
                   'casi parados, fuera de la tabla.'.format(unexplained[WORK], unexplained[WAIT], rest))
        for c in p['chains']:
            out += chain_report(c, p['ms'])
    if res.get('critical'):
        out += critical_report(res['critical'])
    return '\n'.join(out) + '\n'


def split(totals):
    return [sum(v for (_, k, _), v in totals.items() if k == what) for what in (WORK, WAIT)]


def critical_report(c):
    label = '{0[0]} [{0[1]}]'.format
    work, wait = split(c['totals'])
    out = ['', '## Camino crítico: {:.0f} ms, del aviso de carga al control de Link'.format(c['ms']),
           'La cadena de despertares de {}, hacia atrás desde su último trabajo, {:.1f} ms antes del control '
           '({} eslabones). Trabajo {:.0f}, espera {:.0f}.'.format(label(c['from']), c['idle_ms'], c['links'], work, wait)]
    shown = sorted(((v, key) for key, v in c['totals'].items() if v >= SHOWN_SHARE * c['ms']), reverse=True)
    out += ['    {} · {} {}: {:.0f}'.format(label(who), k, cause, v) for v, (who, k, cause) in shown]
    if c['spans']:
        out.append('Eventos y fundidos (desde el aviso, ms): en el camino, trabajo y espera; fuera del camino, '
                   'el trabajo de los hilos que no presentan (ms-hilo) y la GPU ocupada.')
    for s in c['spans']:
        w, x = split(s['totals'])
        out.append('    {} · {:.0f}–{:.0f} ({:.0f}) · camino: trabajo {:.0f}, espera {:.0f} · otros hilos {:.0f} · GPU {:.0f}'.format(
            s['name'], s['at'], s['at'] + s['ms'], s['ms'], w, x, s['others'], s['gpu']))
        top = sorted(((v, key) for key, v in s['totals'].items() if v >= SHOWN_SHARE * s['ms']), reverse=True)[:3]
        out += ['        {} · {} {}: {:.0f}'.format(label(who), k, cause, v) for v, (who, k, cause) in top]
    return out


def totals(res):
    out = collections.Counter()
    for p in res['phases']:
        for (_, name), counts in p['threads'].items():
            for (k, c), v in counts.items():
                out[(p['name'], name, k, c)] += v
    return out


def changes(a, b):
    ta, tb = totals(a), totals(b)
    rows = [key + (ta[key], tb[key]) for key in set(ta) | set(tb) if key[1] in a['roles'] and key[1] in b['roles']]
    return sorted(rows, key=lambda r: -abs(r[5] - r[4]))


def only_in(res, other, mark):
    spent = collections.Counter()
    for (_, name, k, _), v in totals(res).items():
        spent[name, k] += v
    return ['{} [{}] · solo en {}: trabajo {:.0f}, espera {:.0f}'.format(
        res['roles'][name], name, mark, spent[name, WORK], spent[name, WAIT])
        for name in sorted(set(res['roles']) - set(other['roles']), key=lambda n: (-spent[n, WORK], n))]


def compare(a, b):
    out = ['', '# Lo que más cambia de A ({}) a B ({})'.format(a['file'], b['file']), '',
           'Duración de cada fase: ' + ' · '.join('{} {:.0f} → {:.0f}'.format(pa['name'], pa['ms'], pb['ms'])
                                                  for pa, pb in zip(a['phases'], b['phases']))]
    for name, priority in a['priorities'].items():
        other = b['priorities'].get(name, priority)
        if other != priority:
            out.append('Aviso: {} tiene prioridad {} en A y {} en B. El orden de creación puede haber cambiado, '
                       'y el número puede ser de otro hilo.'.format(name, priority, other))
    for phase, name, k, cause, va, vb in changes(a, b)[:CHANGES]:
        roles = ' → '.join(dict.fromkeys((a['roles'][name], b['roles'][name])))
        out.append('{} · {} [{}] · {} {}: {:.0f} → {:.0f} ({:+.0f})'.format(phase, roles, name, k, cause, va, vb, vb - va))
    out += only_in(a, b, 'A') + only_in(b, a, 'B')
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description='Dice qué hace cada hilo en cada fase de un viaje grabado por load_trace.py, '
                                             'y con dos trazas, qué cambia más.')
    ap.add_argument('trace', help='la carpeta de una traza de load_trace.py')
    ap.add_argument('other', nargs='?', help='la carpeta de otra traza, para comparar')
    args = ap.parse_args(argv)
    a = analyse(args.trace)
    text = report(a)
    if args.other:
        b = analyse(args.other)
        text += '\n' + report(b) + compare(a, b)
    print(text, end='')


if __name__ == '__main__':
    main()
