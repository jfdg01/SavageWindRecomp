#!/usr/bin/env python3
import argparse
import csv
import ctypes
import datetime
import glob
import hashlib
import json
import math
import mmap
import os
import random
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

try:
    from . import botw_save_convert, perf_routes, swctl, travel_check
    from .travel_check import Broken, ImageDiffers
except ImportError:
    import botw_save_convert
    import perf_routes
    import swctl
    import travel_check
    from travel_check import Broken, ImageDiffers

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INI = os.path.join(ROOT, 'tools', 'load_measure.ini')
GAME_FILES = os.path.join(ROOT, 'extracted')
SAVE = os.path.join(ROOT, 'build', 'load-save', 'save_0')
CACHE = os.path.join(ROOT, 'build', 'load-cache')
SAVE_URL = 'https://github.com/Torphedo/BOTW-CompletedSaveFile/releases/download/1.0/Switch-100.zip'
SAVE_ZIP_SHA256 = 'ea56c064c2674cc926e2273eca2f4ba3c1df143f4dba6af993444168ff25b020'
SAVE_SLOT = '3'
REFERENCE = os.path.join(ROOT, 'build', 'travel-reference')
CHECKED = os.path.join(ROOT, 'build', 'loads', 'comprobados.json')
SAVE_DATA = os.path.join(ROOT, 'tools', 'travel_save_data.txt')
BOOTUP = os.path.join(GAME_FILES, 'romfs', 'Pack', 'Bootup.pack')
SHOTS = 6
FIRST_SAVE = 3
FULL_SETTINGS = {'frame_rate': '60', 'weather': 'cloudy'}

CIRCUIT = ('Kakariko', 'Rito', 'Gerudo', 'Zora')
SHRINES = {'Kakariko': "Ta'loh Naeg", 'Rito': 'Akh Va\'quot', 'Gerudo': 'Daqo Chisay', 'Zora': "Ne'ez Yohma"}
LOADS = [('Continuar', 0)] + [(place, lap) for lap in (1, 2) for place in CIRCUIT]
GROUPS = (('Continuar', lambda r: r['lap'] == 0), ('Primera vuelta', lambda r: r['lap'] == 1),
          ('Segunda vuelta', lambda r: r['lap'] == 2))
MODES = {'warm': 'caliente', 'cold': 'frío'}

BUSY_CPU_SHARE = 0.10
COLD_LEFT_SHARE = 0.01
DISK_CHANGE_SHARE = 0.03
BOOT_SECONDS = 180
LOAD_SECONDS = 120
RESAMPLES = 10000
HOUR = '12'
GOVERNORS = '/sys/devices/system/cpu/cpufreq/policy*/scaling_governor'
TURBO = '/sys/devices/system/cpu/cpufreq/boost'

LOAD_LINE = re.compile(r'(?:([\d.]+) t\d+ )?\[load\] (cost|after) (.*)')
VERSION_LINE = re.compile(r'\[savagewind\] (.*)$', re.M)
GPU_LINE = re.compile(r'\[vk\] (?:GPU|device|Vulkan device)[^\n]*')


class Discard(Exception):
    pass


def parse_loads(text):
    loads = []
    for stamp, kind, pairs in LOAD_LINE.findall(text):
        values = {k: float(v) for k, v in (p.split('=', 1) for p in pairs.split())}
        if kind == 'cost':
            loads.append(dict(values, end_s=float(stamp or 0)))
        elif loads:
            loads[-1].update(('post_' + k, v) for k, v in values.items())
    return loads


def boot_rows(text):
    loads = parse_loads(text)
    if len(loads) != len(LOADS):
        raise Broken('una carga falla: el log tiene {} cargas de {}'.format(len(loads), len(LOADS)))
    for load, (place, lap) in zip(loads, LOADS):
        if 'post_seconds' not in load:
            raise Broken('una carga falla: falta la línea de después de {}'.format(place))
        load.update(place=place, lap=lap)
    return loads


def check_governor():
    found = {read_text(p) for p in glob.glob(GOVERNORS)}
    if found != {'performance'}:
        raise SystemExit('El governor de la CPU es {}, y la medida pide performance. Cámbialo con: '
                         'echo performance | sudo tee {}'.format(', '.join(sorted(found)) or 'desconocido', GOVERNORS))


def conditions(load, marks, samples):
    start = max(m for m in marks if m[0] <= load['end_s'] - load['total_ms'] / 1000)
    end = min(m for m in marks if m[0] >= load['end_s'])
    window = samples[start[3]:end[3]]
    out = {'game_disk_mb': end[1] - start[1], 'other_disk_mb': max(0.0, end[2] - start[2])}
    for key, i in (('gpu_mhz', 0), ('gpu_temp_c', 3), ('cpu_mhz', 4), ('cpu_temp_c', 5)):
        out[key] = statistics.fmean(s[i] for s in window) if window else -1
    return out


def check_machine(games, other_cpu):
    if games:
        raise Discard('hay otro juego abierto: {}'.format(', '.join(games)))
    if other_cpu > BUSY_CPU_SHARE:
        raise Discard('la CPU está ocupada con otra cosa: {:.0%} de todos los núcleos'.format(other_cpu))


def t_over_normal(df, alpha=0.05):
    z = statistics.NormalDist().inv_cdf(1 - alpha / 2)
    return 1 + (z * z + 1) / (4 * df) + (5 * z ** 4 + 16 * z * z + 3) / (96 * df * df)


def difference(a, b, alpha=0.05):
    middle = statistics.fmean(b) - statistics.fmean(a)
    rng = random.Random(1)
    means = sorted(statistics.fmean(rng.choices(b, k=len(b))) - statistics.fmean(rng.choices(a, k=len(a)))
                   for _ in range(RESAMPLES))
    n = min(len(a), len(b))
    widen = math.sqrt(n / (n - 1)) * t_over_normal(len(a) + len(b) - 2, alpha)
    low, high = means[int(RESAMPLES * alpha / 2)], means[int(RESAMPLES * (1 - alpha / 2)) - 1]
    return middle, middle + (low - middle) * widen, middle + (high - middle) * widen


def verdict(low, high):
    return 'mejor' if high < 0 else 'peor' if low > 0 else 'no se distingue'


def per_boot(rows, version, mode, key, keep):
    boots = {}
    for r in rows:
        if r['version'] == version and r['mode'] == mode and keep(r):
            boots.setdefault(r['boot'], []).append(r[key])
    return [statistics.fmean(v) for v in boots.values()]


def alpha(boots):
    return 0.05 / max(1, boots - 1)


def after_window(rows, names, mode):
    seconds = {n: int(statistics.median(r['post_seconds'] for r in rows if r['version'] == n and r['mode'] == mode))
               for n in names if any(r['version'] == n and r['mode'] == mode for r in rows)}
    if len(set(seconds.values())) > 1:
        raise ValueError('Las versiones miden ventanas de después distintas, y no las comparo: {}.'.format(
            ', '.join('{} {} s'.format(n, s) for n, s in seconds.items())))
    return next(iter(seconds.values()), 0)


def compare(rows, names, mode, boots=2):
    saves = {r['save_sha256'] for r in rows}
    if len(saves) > 1:
        raise ValueError('Los resultados vienen de partidas distintas: {}'.format(', '.join(sorted(saves))))
    window = after_window(rows, names, mode)

    def change(key, keep):
        a, b = (per_boot(rows, n, mode, key, keep) for n in names)
        return None if min(len(a), len(b)) < 2 else (statistics.fmean(a), statistics.fmean(b)) + difference(a, b, alpha(boots))

    total = change('total_ms', lambda r: r['lap'] != 1)
    if not total:
        return {'verdict': 'sin veredicto: faltan arranques', 'rows': [], 'warnings': []}
    table = [(name,) + change('total_ms', keep) for name, keep in GROUPS]
    table.append(('Continuar y segunda vuelta',) + total)
    warnings = []
    a, b, middle, low, high = change('disk_mb', lambda r: True)
    if (low > 0 or high < 0) and abs(middle) > DISK_CHANGE_SHARE * a:
        warnings.append('Cambian los MB leídos por carga: {:.1f} → {:.1f}.'.format(a, b))
    for key, what in (('post_slowest_frame_ms', 'el frame más lento, en ms'),
                      ('post_frames_over_33ms', 'los frames de más de 33 ms'),
                      ('post_pipeline_wait_ms', 'la espera por pipelines, en ms')):
        a, b, middle, low, high = change(key, lambda r: True)
        if low > 0:
            warnings.append('Empeoran los {} s de después: {}, {:.1f} → {:.1f}.'.format(window, what, a, b))
    return {'verdict': verdict(total[3], total[4]), 'rows': table, 'warnings': warnings}


def summary(rows, names, facts, discards, boots=2):
    out = ['# Medida de carga: {} y {}'.format(*names), '']
    out += ['- {}: {}'.format(k, v) for k, v in facts]
    for mode in MODES:
        if not any(r['mode'] == mode for r in rows):
            continue
        result = compare(rows, names, mode, boots)
        out += ['', '## En {}: {}'.format(MODES[mode], result['verdict']), '']
        if result['rows']:
            out += ['| Espera total | {} (ms) | {} (ms) | Diferencia (ms) | Intervalo del {:g} % |'.format(
                *names, round(100 * (1 - alpha(boots)), 2)),
                    '|---|---|---|---|---|']
            out += ['| {} | {:.0f} | {:.0f} | {:+.0f} | {:+.0f} a {:+.0f} |'.format(*r) for r in result['rows']]
        if result['warnings']:
            out += [''] + ['- **Aviso:** ' + w for w in result['warnings']]
    if discards:
        out += ['', '## Arranques descartados', ''] + ['- ' + d for d in discards]
    return '\n'.join(out) + '\n'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def prepare_save():
    data = os.path.join(SAVE, SAVE_SLOT, 'game_data.sav')
    if not os.path.isfile(data):
        work = os.path.join(ROOT, 'build', 'load-save-download')
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(os.path.join(work, 'zip'))
        archive = os.path.join(work, 'Switch-100.zip')
        print('Descargo la partida:', SAVE_URL, flush=True)
        with urllib.request.urlopen(SAVE_URL, timeout=60) as r, open(archive, 'wb') as f:
            shutil.copyfileobj(r, f)
        if sha256(archive) != SAVE_ZIP_SHA256:
            raise SystemExit('El SHA-256 de Switch-100.zip no es el esperado: no uso el archivo.')
        with zipfile.ZipFile(archive) as z:
            z.extractall(os.path.join(work, 'zip'))
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'botw_save_convert.py'), '--src',
                        os.path.join(work, 'zip'), '--dst', SAVE, '--slots', SAVE_SLOT], check=True)
        shutil.rmtree(work)
    return sha256(data)


def copy_save(run_dir):
    profile = os.path.join(run_dir, 'save', 'save_0')
    shutil.copytree(os.path.join(SAVE, SAVE_SLOT), os.path.join(profile, '0'))
    for name in os.listdir(SAVE):
        path = os.path.join(SAVE, name)
        if os.path.isfile(path):
            shutil.copy(path, profile)
        elif not name.isdigit():
            shutil.copytree(path, os.path.join(profile, name))
    return os.path.dirname(profile)


def drop_game_files():
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mmap.restype = ctypes.c_void_p
    libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
    libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]
    total = left = 0
    for folder, _, names in os.walk(GAME_FILES):
        for name in names:
            fd = os.open(os.path.join(folder, name), os.O_RDONLY)
            try:
                size = os.fstat(fd).st_size
                if not size:
                    continue
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                at = libc.mmap(None, size, mmap.PROT_READ, mmap.MAP_SHARED, fd, 0)
                if at == ctypes.c_void_p(-1).value:
                    raise Discard('mmap falla en {}'.format(name))
                pages = (size + mmap.PAGESIZE - 1) // mmap.PAGESIZE
                resident = ctypes.create_string_buffer(pages)
                if libc.mincore(at, size, resident):
                    raise Discard('mincore falla en {}'.format(name))
                libc.munmap(at, size)
                total += pages
                left += sum(b & 1 for b in resident.raw) if any(resident.raw) else 0
            finally:
                os.close(fd)
    if left > COLD_LEFT_SHARE * total:
        raise Discard('los archivos del juego siguen en memoria: {:.0f} MB'.format(left * mmap.PAGESIZE / 1048576))


def cpu_seconds(pid=None):
    tick = os.sysconf('SC_CLK_TCK')
    if pid:
        with open('/proc/{}/stat'.format(pid)) as f:
            return sum(map(int, f.read().rsplit(')', 1)[1].split()[11:13])) / tick
    with open('/proc/stat') as f:
        v = list(map(int, f.readline().split()[1:9]))
    return (sum(v) - v[3] - v[4]) / tick


def read_text(path):
    with open(path) as f:
        return f.read().strip()


def process_io(pid):
    io = dict(line.split(': ') for line in read_text('/proc/{}/io'.format(pid)).splitlines())
    return int(io['read_bytes']), int(io['write_bytes'])


def game_files_disk():
    dev = os.stat(GAME_FILES).st_dev
    path = os.path.realpath('/sys/dev/block/{}:{}'.format(os.major(dev), os.minor(dev)))
    return os.path.basename(os.path.dirname(path) if os.path.exists(os.path.join(path, 'partition')) else path)


def disk_bytes(disk):
    for line in read_text('/proc/diskstats').splitlines():
        v = line.split()
        if v[2] == disk:
            return (int(v[5]) + int(v[9])) * 512
    raise ValueError('{} no está en /proc/diskstats'.format(disk))


def disk_mb(pid, disk):
    game = process_io(pid)
    return game[0] / 1048576, (disk_bytes(disk) - sum(game) - sum(process_io(os.getpid()))) / 1048576


def other_cpu_share(busy, own, seconds):
    return max(0.0, busy - own) / (seconds * os.cpu_count())


def executable(path):
    for exe in (path, os.path.join(path, 'savagewind'), os.path.join(path, 'build', 'savagewind')):
        if os.path.isfile(exe):
            return os.path.abspath(exe)
    raise SystemExit('No hay un savagewind en {}'.format(path))


def write_ini(run_dir, changes):
    changes = dict(changes)
    path = os.path.join(run_dir, 'settings.ini')
    with open(INI, encoding='utf-8') as f, open(path, 'w', encoding='utf-8') as out:
        for line in f:
            key = line.split('=', 1)[0].strip()
            out.write('{} = {}\n'.format(key, changes.pop(key)) if key in changes else line)
        out.writelines('{} = {}\n'.format(k, v) for k, v in changes.items())
    return path


def read_log(run_dir):
    with open(os.path.join(run_dir, 'log.txt'), encoding='utf-8', errors='replace') as f:
        return f.read()


def wait_load(proc, run_dir, count, seconds, what, mark=lambda: None, line='post_seconds'):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if sum(line in load for load in parse_loads(read_log(run_dir))) >= count:
            return
        if proc.poll() is not None:
            raise Broken('una carga falla: el juego se cierra en {} (código {})'.format(what, proc.returncode))
        mark()
        time.sleep(0.5)
    raise Broken('una carga falla: {} no acaba en {} s'.format(what, seconds))


def game_env(run_dir, changes, port):
    env = {k: v for k, v in os.environ.items() if not k.startswith('SAVAGEWIND_')}
    env.update(SAVAGEWIND_NO_LAUNCHER='1', SAVAGEWIND_SAVE_DIR=copy_save(run_dir), SAVAGEWIND_LOG_TIME='1',
               SAVAGEWIND_SETTINGS=write_ini(run_dir, changes), SAVAGEWIND_CONTROL=str(port), SAVAGEWIND_CACHE_DIR=CACHE,
               SAVAGEWIND_MEASURE=run_dir, SAVAGEWIND_SCRIPT_CLOCK='1', SAVAGEWIND_INPUT=perf_routes.CONTINUE,
               SAVAGEWIND_TEST_TIME=HOUR, SAVAGEWIND_HIDDEN='1')
    return env


def start(exe, run_dir, env):
    log = open(os.path.join(run_dir, 'log.txt'), 'wb')
    proc = subprocess.Popen([exe, 'extracted', '--no-launch-flags'], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    perf_routes.MY_SESSIONS.add(proc.pid)
    return proc, log


def shoot(game):
    path = os.path.join(ROOT, 'build', 'travel-shot.png')
    game.cmd('shot', os.path.relpath(path, ROOT))
    return travel_check.read_png(path), path


def saved_changes(game, run_dir, i, names, since):
    def kept(n):
        return os.path.join(run_dir, 'partida-{}.sav'.format(n)) if n else os.path.join(SAVE, SAVE_SLOT, 'game_data.sav')
    shutil.copy(travel_check.ask_save(game, os.path.join(run_dir, 'save'), LOADS[i][0]), kept(i))
    return travel_check.changed(*(travel_check.read_save(kept(n)) for n in (since, i)), names)


def save_names():
    return {h: flag.name for h, flag in botw_save_convert.Format(BOOTUP).flags.items()}


def checker(reference, full, names):
    allowed = set(read_text(SAVE_DATA).splitlines())

    def visit(game, run_dir, i):
        place = LOADS[i][0]
        wanted = reference['places'][place]
        if not full:
            return travel_check.check_state(game.cmd('state'), game.cmd('pos'), place, wanted['pos'])
        here = travel_check.wait_state(game, place, wanted['pos'])
        travel_check.check_image(place, wanted, lambda: shoot(game)[0], os.path.join(run_dir, 'imagen-{}-{}.png'.format(i, place)))
        if i >= FIRST_SAVE:
            since = i - 1 if i > FIRST_SAVE else 0
            travel_check.check_save(', '.join(p for p, _ in LOADS[since + 1:i + 1]), saved_changes(game, run_dir, i, names, since),
                                    set().union(*reference['always'][since + 1:i + 1]), allowed)
        travel_check.check_stick(place, travel_check.move_stick(game), wanted['stick'])
        return here
    return visit


def recorder(seen, names):
    def visit(game, run_dir, i):
        if i == 0:
            seen.clear()
        place = LOADS[i][0]
        here = travel_check.check_state(game.cmd('state'), game.cmd('pos'), place)
        grids, pngs = [], []
        for n in range(SHOTS):
            image, path = shoot(game)
            pngs.append(shutil.move(path, os.path.join(run_dir, 'captura-{}-{}-{}.png'.format(i, place, n))))
            grids.append(travel_check.grid(image))
        seen.append({'place': place, 'pos': here, 'grids': grids, 'pngs': pngs,
                     'changed': saved_changes(game, run_dir, i, names, i - 1) if i else [], 'stick': travel_check.move_stick(game)})
        return here
    return visit


def load_again(args, exe, run_dir, env, target):
    run_dir = os.path.join(run_dir, 'recarga')
    os.makedirs(run_dir)
    proc, log = start(exe, run_dir, env)
    game = None
    try:
        game = perf_routes.Game(args.port)
        wait_load(proc, run_dir, 1, BOOT_SECONDS, 'la partida guardada', line='total_ms')
        travel_check.wait_state(game, 'la partida guardada', target)
    finally:
        perf_routes.stop_game(game, proc, log)


def boot(args, exe, mode, run_dir, visit=None, full=False):
    check_governor()
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(run_dir)
    check_machine(perf_routes.others(ROOT), 0)
    disk = game_files_disk()
    env = game_env(run_dir, args.set + list(FULL_SETTINGS.items()) * full, args.port)
    if full and args.visible:
        del env['SAVAGEWIND_HIDDEN']
    if mode == 'cold':
        drop_game_files()
    t0, busy0, own0 = time.monotonic(), cpu_seconds(), cpu_seconds(os.getpid())
    proc, log = start(exe, run_dir, env)
    game = None
    marks, samples, stop = [], [], threading.Event()
    sampler = threading.Thread(target=perf_routes.gpu_sampler, args=(stop, samples), daemon=True)
    sampler.start()

    def mark():
        marks.append((time.monotonic() - t0, *disk_mb(proc.pid, disk), len(samples)))

    try:
        try:
            mark()
            game = perf_routes.Game(args.port)
            for i, (place, _) in enumerate(LOADS):
                if i:
                    if mode == 'cold':
                        drop_game_files()
                    mark()
                    game.cmd('travel', SHRINES[place])
                wait_load(proc, run_dir, i + 1, LOAD_SECONDS if i else BOOT_SECONDS, place, mark,
                          'total_ms' if full and not args.record else 'post_seconds')
                if full:
                    game.cmd('time', HOUR)
                here = visit(game, run_dir, i) if visit else None
            own = cpu_seconds(proc.pid) + cpu_seconds(os.getpid()) - own0
            share = other_cpu_share(cpu_seconds() - busy0, own, time.monotonic() - t0)
            check_machine(perf_routes.others(ROOT), share)
        finally:
            stop.set()
            perf_routes.stop_game(game, proc, log)
        if full:
            load_again(args, exe, run_dir, env, here)
    except (OSError, ValueError, RuntimeError) as e:
        check_machine(perf_routes.others(ROOT), 0)
        raise e if isinstance(e, Broken) else Broken('una carga falla: {}'.format(e))
    finally:
        shutil.rmtree(os.path.join(run_dir, 'save'), ignore_errors=True)
    if full:
        return True
    turbo = read_text(TURBO) if os.path.exists(TURBO) else ''
    return [dict(load, turbo=turbo, **conditions(load, marks, samples)) for load in boot_rows(read_log(run_dir))]


def boot_twice(args, exe, mode, run_dir, discards, visit=None, full=False):
    for attempt in ('', '-repetido'):
        try:
            return boot(args, exe, mode, run_dir + attempt, visit, full)
        except Discard as e:
            discards.append('{}{}: {}'.format(os.path.basename(run_dir), attempt, e))
            print('Descartado', discards[-1], flush=True)
    return None


def log_dir(run_dir):
    return run_dir + '-repetido' if os.path.isdir(run_dir + '-repetido') else run_dir


def loaded_gamelib(run_dir):
    for line in read_log(run_dir).splitlines():
        if '[gamelib] ' in line and ' (game version ' in line:
            return line.split('[gamelib] ', 1)[1].split(' (game version ', 1)[0]
    raise SystemExit('El log de {} no dice qué gamelib carga.'.format(run_dir))


def version_key(exe, gamelib):
    files = (exe, gamelib, os.path.join(REFERENCE, 'reference.json'), os.path.abspath(__file__), travel_check.__file__)
    return hashlib.sha256(''.join(map(sha256, files)).encode()).hexdigest()


def read_checked():
    return json.loads(read_text(CHECKED)) if os.path.exists(CHECKED) else []


def cache_files():
    return sorted(os.path.relpath(os.path.join(d, n), CACHE) for d, _, names in os.walk(CACHE) for n in names)


def checked(exe):
    keys = {}
    for entry in read_checked():
        if not os.path.isfile(entry['gamelib']) or not all(os.path.isfile(os.path.join(CACHE, f)) for f in entry['cache']):
            continue
        if entry['gamelib'] not in keys:
            keys[entry['gamelib']] = version_key(exe, entry['gamelib'])
        if keys[entry['gamelib']] == entry['key']:
            return True
    return False


def mark_checked(exe, run_dir):
    gamelib = loaded_gamelib(run_dir)
    key = version_key(exe, gamelib)
    entries = [e for e in read_checked() if e['key'] != key] + [{'key': key, 'gamelib': gamelib, 'cache': cache_files()}]
    os.makedirs(os.path.dirname(CHECKED), exist_ok=True)
    with open(CHECKED + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(entries, f)
    os.replace(CHECKED + '.tmp', CHECKED)


def driver():
    try:
        return subprocess.run(['nvidia-smi', '--query-gpu=name,driver_version', '--format=csv,noheader'],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run_facts(versions, changes, save):
    facts = []
    for name, (exe, run_dir) in versions.items():
        text = read_log(run_dir)
        facts.append((name, '{} (`savagewind` {})'.format(VERSION_LINE.search(text).group(1), sha256(exe)[:12])))
    return facts + [('GPU y driver', driver() or GPU_LINE.search(text).group(0)),
                    ('Ajustes', '`tools/load_measure.ini`' + ''.join(', `{} = {}`'.format(k, v) for k, v in changes)),
                    ('Partida', '`{}`'.format(save))]


def reference_facts(changes, save):
    changes = dict(changes, **FULL_SETTINGS)
    return {'GPU y driver': driver(), 'Partida': save,
            'Ajustes': 'load_measure.ini {}'.format(sha256(INI)[:12]) +
                       ''.join(', {} = {}'.format(*c) for c in sorted(changes.items()))}


def read_reference(facts):
    path = os.path.join(REFERENCE, 'reference.json')
    if not os.path.exists(path):
        raise SystemExit('Falta la referencia de la prueba de viaje. Grábala con la versión sin tocar y --record.')
    reference = json.loads(read_text(path))
    for key, value in facts.items():
        if reference['facts'][key] != value:
            raise SystemExit('La referencia es de otra máquina o de otros ajustes: {}, {} → {}. Grábala otra vez con la '
                             'versión sin tocar y --record.'.format(key, reference['facts'][key], value))
    return reference


def record(args, exe, facts, out):
    visits, names, discards = [], save_names(), []
    origin = dict(facts, Ejecutable=sha256(exe))
    for i in range(1, args.boots + 1):
        done = os.path.join(out, 'arranque-{}.json'.format(i))
        if os.path.exists(done):
            kept = json.loads(read_text(done))
            if kept['origin'] != origin:
                raise SystemExit('{} es de otra versión, otra máquina u otros ajustes. Usa otra carpeta.'.format(done))
            visits.append(kept['seen'])
            continue
        print('Grabo la referencia, arranque', i, flush=True)
        seen = []
        try:
            if not boot_twice(args, exe, 'warm', os.path.join(out, 'referencia-{}'.format(i)), discards, recorder(seen, names), True):
                raise SystemExit('La referencia no se graba: {}'.format('; '.join(discards)))
        except Broken as e:
            raise SystemExit('La referencia está rota: {}'.format(e))
        with open(done + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'origin': origin, 'seen': seen}, f, default=sorted)
        os.replace(done + '.tmp', done)
        visits.append(seen)
    reference = dict(travel_check.merge(visits), facts=facts)
    shutil.rmtree(REFERENCE, ignore_errors=True)
    os.makedirs(REFERENCE)
    for place, wanted in reference['places'].items():
        wanted['pngs'] = [shutil.copy(png, os.path.join(REFERENCE, '{}-{}.png'.format(place, n)))
                          for n, png in enumerate(wanted['pngs'], 1)]
    with open(os.path.join(REFERENCE, 'reference.json'), 'w', encoding='utf-8') as f:
        json.dump(reference, f)
    new = travel_check.unlisted(set().union(*(v['changed'] for boot_visits in visits for v in boot_visits)),
                                read_text(SAVE_DATA).splitlines())
    print('Referencia grabada en', REFERENCE)
    print('Datos de la partida fuera de {}:'.format(os.path.relpath(SAVE_DATA, ROOT)), *sorted(new) or ['ninguno'], sep='\n')


def run(args):
    versions = {'A': executable(args.a)}
    if args.b:
        versions['B'] = executable(args.b)
    names = list(versions)
    save = prepare_save()
    facts = reference_facts(args.set, save)
    reference = None if args.record else read_reference(facts)
    out = args.out or os.path.join(ROOT, 'build', 'loads', datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    os.makedirs(out, exist_ok=args.record)
    with open(os.path.join(out, 'measure.pid'), 'w') as f:
        f.write('{}\n'.format(os.getpid()))
    if args.record:
        return record(args, versions['A'], facts, out)
    try:
        measure(args, versions, names, save, reference, out)
    except Broken as e:
        what = 'La versión rompe' if not args.b else 'B rompe' if e.version == 'B' else 'La referencia está rota:'
        text = '{}: {}'.format(e.version, e) if isinstance(e, ImageDiffers) else '{} {}'.format(what, e)
        with open(os.path.join(out, 'summary.md'), 'w', encoding='utf-8') as f:
            f.write('# Prueba de viaje\n\n{}\n'.format(text))
        raise SystemExit('{}\n{}'.format(text, out))


def measure(args, versions, names, save, reference, out):
    full, cheap = checker(reference, True, save_names()), checker(reference, False, {})

    def judged(name, *boot_args):
        try:
            return boot_twice(args, versions[name], *boot_args)
        except Broken as e:
            e.version = name
            raise
    discards, rows = [], []
    for name in names:
        if args.b and checked(versions[name]):
            print('La versión {} ya pasó la prueba de viaje: la salto.'.format(name), flush=True)
            continue
        print('Prueba de viaje y caché de shaders con', name, flush=True)
        trial = os.path.join(out, 'cache-' + name)
        if not judged(name, 'warm', trial, discards, full, True):
            raise SystemExit('La versión {} no acaba el recorrido.'.format(name))
        mark_checked(versions[name], log_dir(trial))
    if not args.b:
        print('La prueba de viaje pasa.\n' + out)
        return
    modes, done = list(MODES) if args.mode == 'both' else [args.mode], {}
    for mode in modes:
        for i in range(1, args.boots + 1):
            for name in names if i % 2 else names[::-1]:
                run_dir = os.path.join(out, '{}-{}-{}'.format(mode, name, i))
                loads = judged(name, mode, run_dir, discards, cheap) or []
                rows += [dict(version=name, mode=mode, boot=i, save_sha256=save, **load) for load in loads]
                print(mode, name, i, *('{:.0f}'.format(load['total_ms']) for load in loads), flush=True)
                if rows:
                    with open(os.path.join(out, 'loads.csv'), 'w', newline='', encoding='utf-8') as f:
                        w = csv.DictWriter(f, list(rows[0]))
                        w.writeheader()
                        w.writerows(rows)
            done[mode] = i
            try:
                now = compare(rows, names, mode, args.boots)['verdict']
            except ValueError as e:
                raise SystemExit(str(e))
            if now in ('mejor', 'peor'):
                print('En {}: {} tras {} arranques por versión.'.format(MODES[mode], now, i), flush=True)
                break
    facts = run_facts({name: (exe, log_dir(os.path.join(out, '{}-{}-1'.format(modes[0], name))))
                       for name, exe in versions.items()}, args.set, save)
    facts.append(('Arranques', '{} por versión, de {} como tope'.format(
        ', '.join('{} en {}'.format(done[m], MODES[m]) for m in done), args.boots)))
    text = summary(rows, names, facts, discards, args.boots)
    with open(os.path.join(out, 'summary.md'), 'w', encoding='utf-8') as f:
        f.write(text)
    print('\n' + text + '\n' + out)


def setting(text):
    key, value = text.split('=', 1)
    return key.strip(), value.strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description='Mide la espera total de dos versiones del runtime, y dice si B mejora a A.')
    ap.add_argument('a', help='la versión de referencia: un savagewind, su carpeta o su árbol')
    ap.add_argument('b', nargs='?', help='la versión que se juzga; sin ella, solo la prueba de viaje de a')
    ap.add_argument('--record', action='store_true',
                    help='graba la referencia de la prueba de viaje con a, en --boots arranques; con la misma --out sigue tras un corte')
    ap.add_argument('--visible', action='store_true', help='la prueba de viaje corre con la ventana a la vista')
    ap.add_argument('--mode', choices=('both', 'warm', 'cold'), default='both',
                    help='con los archivos del juego en memoria (warm), fuera de ella (cold) o los dos')
    ap.add_argument('--boots', type=int, default=5,
                    help='el tope de arranques por versión y modo: la medida para en el primer veredicto')
    ap.add_argument('--set', type=setting, action='append', default=[], metavar='AJUSTE=VALOR',
                    help='cambia un ajuste del ini de medida en las dos versiones')
    ap.add_argument('--port', type=swctl.port_number, default=7790)
    ap.add_argument('--out', help='la carpeta del experimento (build/loads/<fecha>)')
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('Parada.'))
    run(ap.parse_args(argv))


if __name__ == '__main__':
    main()
