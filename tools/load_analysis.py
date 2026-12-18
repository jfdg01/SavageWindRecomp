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
UNKNOWN = 'sin causa'
SYSTEM = 'en el sistema'
UNEXPLAINED = (UNKNOWN, SYSTEM)
NO_ZONE = 'sin zona'
NO_ROLE = 'sin papel'
WORK, WAIT = 'trabajo', 'espera'
WAITS = {'file read': 'disco', 'core wait': 'ficha de núcleo', 'guest sleep': 'duerme', 'gpu_wait': 'GPU',
         'nvnSyncWait': 'GPU', 'present pace': 'ritmo de frames', 'kernel wait': UNKNOWN,
         'kernel wait (handles)': UNKNOWN, 'wait for recorder submit': 'grabador', 'recorder drain': 'grabador',
         'recorder ring full': 'grabador'}
STACK_WAITS = {'core_acquire': 'ficha de núcleo', 'vk_wait_seq': 'GPU', 'guest_sleep': 'duerme'}
ROLES = {'file read': 'lee disco', 'yaz0': 'descomprime Yaz0', 'astc decode': 'descodifica ASTC',
         'nvnQueuePresentTexture': 'presenta', 'present pace': 'presenta', 'backend_execute': 'ejecuta comandos',
         'record packets': 'graba comandos'}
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


class Zones:
    def __init__(self, cap, ti):
        _, events = swprof.build_tree(cap.zones[ti], cap.sites)
        self.events = sorted(events)
        self.starts = [e[0] for e in self.events]

    def path(self, t):
        i = bisect.bisect_right(self.starts, t) - 1
        return self.events[i][2] if i >= 0 and t < self.events[i][1] else ()


def kind(path, pcs, module_of, symbols):
    for name in reversed(path):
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


def role(name, counts):
    if not name.startswith('guest-'):
        return name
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
    zones, times, samples = {}, collections.defaultdict(list), []
    for t, tid, _, pcs in cap.samples:
        ti = by_tid.get(tid)
        if ti is None or not pcs:
            continue
        if ti not in zones:
            zones[ti] = Zones(cap, ti)
        times[ti].append(t)
        samples.append((t, ti, kind(zones[ti].path(t), pcs, module_of, symbols)))
    gaps = sorted(b - a for ts in times.values() for a, b in zip(ts, ts[1:]) if b - a < 50)
    step = swprof.percentile(gaps, 50) if gaps else 1.0

    whole = collections.defaultdict(collections.Counter)
    for _, ti, k in samples:
        whole[ti][k] += 1
    names = {ti: (role(cap.threads[ti][0], whole[ti]), cap.threads[ti][0]) for ti in whole}
    busy = sorted((a, b) for a, b, site, _ in cap.gpu if cap.sites.get(site) != swprof.GPU_IDLE)
    result = {'file': os.path.join(folder, CAPTURE), 'symbols': symbols.note, 'step_ms': step, 'phases': []}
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
        result['phases'].append({
            'name': name, 'ms': end - start, 'threads': {k: dict(v) for k, v in threads.items()},
            'parallel': parallel, 'gpu_busy': sum(max(0.0, min(b, end) - max(a, start)) for a, b in busy),
            'cpu_idle': len(idle) * step, 'gpu_busy_cpu_idle': sum(step for t in idle if inside(busy, t))})
    return result


def inside(intervals, t):
    i = bisect.bisect_right(intervals, (t, float('inf'))) - 1
    return i >= 0 and intervals[i][0] <= t < intervals[i][1]


def share(part, whole):
    return '{:.0f} %'.format(100 * part / whole) if whole else '-'


def listing(counts, what):
    items = sorted(((v, c) for (k, c), v in counts.items() if k == what), reverse=True)
    return ', '.join('{} {:.0f}'.format(c, v) for v, c in items)


def report(res):
    out = ['Análisis de carga: {}'.format(res['file']),
           'Un hilo trabaja o espera según su zona; sin zona, según su pila. Una pila que acaba en una librería del '
           'sistema, sin el runtime, espera. Tiempos en ms, de muestras cada {:.2f} ms.'.format(res['step_ms'])]
    if res['symbols']:
        out.append('Aviso: {}. Sin símbolos, una espera sin zona cuenta como trabajo sin zona.'.format(res['symbols']))
    for p in res['phases']:
        out += ['', '## {}: {:.0f} ms'.format(p['name'], p['ms'])]
        out.append('Hilos trabajando a la vez: ' + ' · '.join(
            '{}: {:.0f}'.format(n, v) for n, v in zip(('0', '1', '2', '3', '4+'), p['parallel'])))
        out.append('GPU: ocupada {:.0f} ({} de la fase). Con ningún hilo trabajando ({:.0f}), ocupada {}.'.format(
            p['gpu_busy'], share(p['gpu_busy'], p['ms']), p['cpu_idle'], share(p['gpu_busy_cpu_idle'], p['cpu_idle'])))
        shown, rest = [], 0
        for (r, name), counts in p['threads'].items():
            work = sum(v for (k, _), v in counts.items() if k == WORK)
            caused = sum(v for (k, c), v in counts.items() if k == WAIT and c not in UNEXPLAINED + ('duerme',))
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
    return '\n'.join(out) + '\n'


def totals(res):
    out = collections.Counter()
    for p in res['phases']:
        for (r, _), counts in p['threads'].items():
            for (k, c), v in counts.items():
                out[(p['name'], r, k, c)] += v
    return out


def changes(a, b):
    ta, tb = totals(a), totals(b)
    rows = [key + (ta.get(key, 0), tb.get(key, 0)) for key in set(ta) | set(tb)]
    return sorted(rows, key=lambda r: -abs(r[5] - r[4]))


def compare(a, b):
    out = ['', '# Lo que más cambia de A ({}) a B ({})'.format(a['file'], b['file']), '',
           'Duración de cada fase: ' + ' · '.join('{} {:.0f} → {:.0f}'.format(pa['name'], pa['ms'], pb['ms'])
                                                  for pa, pb in zip(a['phases'], b['phases']))]
    out += ['{} · {} · {} {}: {:.0f} → {:.0f} ({:+.0f})'.format(*r, r[5] - r[4]) for r in changes(a, b)[:CHANGES]]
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
