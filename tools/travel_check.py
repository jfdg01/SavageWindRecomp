import fnmatch
import glob
import math
import os
import struct
import time
import zlib

try:
    from . import botw_save_convert as save_convert
except ImportError:
    import botw_save_convert as save_convert

GRID_W, GRID_H = 64, 36
STABLE = 12
COLOR_MARGIN = 20
CELLS_ALLOWED = 10
PLATFORM_ROWS, PLATFORM_COLUMNS = range(27, 36), range(46)
ARRIVAL_SECONDS = 8
SAVE_SECONDS = 60
LOAD_SECONDS = 120
TURN_SECONDS = 2
TURN_DEGREES = 90
METERS = 0.5


def read_png(path):
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('{} no es un PNG'.format(path))
    width, height, depth, kind, _, _, interlace = struct.unpack('>IIBBBBB', data[16:29])
    if (depth, kind, interlace) != (8, 6, 0):
        raise ValueError('{} no es un PNG RGBA de 8 bits'.format(path))
    at, packed = 8, []
    while at < len(data):
        size, = struct.unpack_from('>I', data, at)
        if data[at + 4:at + 8] == b'IDAT':
            packed.append(data[at + 8:at + 8 + size])
        at += size + 12
    raw = zlib.decompress(b''.join(packed))
    stride = width * 4
    up, rows = bytearray(stride), []
    for y in range(height):
        start = y * (stride + 1)
        row = unfilter(raw[start], bytearray(raw[start + 1:start + 1 + stride]), up)
        rows.append(row)
        up = row
    return width, height, rows


def unfilter(kind, row, up):
    if kind == 2:
        return bytearray((a + b) & 255 for a, b in zip(row, up))
    if kind == 0:
        return row
    for c in range(4):
        left = corner = 0
        out = []
        add = out.append
        if kind == 1:
            for x in row[c::4]:
                left = (x + left) & 255
                add(left)
        elif kind == 3:
            for x, b in zip(row[c::4], up[c::4]):
                left = (x + (left + b >> 1)) & 255
                add(left)
        else:
            for x, b in zip(row[c::4], up[c::4]):
                pa, pb = b - corner, left - corner
                pc = pa + pb
                if pa < 0:
                    pa = -pa
                if pb < 0:
                    pb = -pb
                if pc < 0:
                    pc = -pc
                left = (x + (left if pa <= pb and pa <= pc else b if pb <= pc else corner)) & 255
                corner = b
                add(left)
        row[c::4] = bytes(out)
    return row


def grid(image):
    width, height, rows = image
    cells = []
    for gy in range(GRID_H):
        band = rows[gy * height // GRID_H:(gy + 1) * height // GRID_H]
        for gx in range(GRID_W):
            left, right = gx * width // GRID_W * 4, (gx + 1) * width // GRID_W * 4
            count = len(band) * (right - left) // 4
            cells.append([sum(sum(r[left + c:right:4]) for r in band) / count for c in range(3)])
    return cells


class Broken(RuntimeError):
    pass


class ImageDiffers(Broken):
    pass


def write_png(path, width, rows):
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, len(rows), 8, 6, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(b''.join(b'\0' + r for r in rows), 1)) + chunk(b'IEND', b''))


def spread(grids):
    return [[[pick(g[i][c] for g in grids) for c in range(3)] for pick in (min, max)] for i in range(GRID_W * GRID_H)]


def counts(cell):
    return all(high - low <= STABLE for low, high in zip(*cell))


def failed_cells(cells, seen):
    return {i for i, cell in enumerate(cells) if counts(cell) and
            any(not low - COLOR_MARGIN <= v <= high + COLOR_MARGIN for low, high, v in zip(*cell, seen[i]))}


def write_comparison(path, reference_png, image, cells, failed):
    width, height, rows = image
    marks = []
    for y, row in enumerate(rows):
        row = bytearray(row)
        for gx in range(GRID_W):
            i = y * GRID_H // height * GRID_W + gx
            left, right = gx * width // GRID_W * 4, (gx + 1) * width // GRID_W * 4
            if i in failed:
                row[left:right:4] = b'\xff' * ((right - left) // 4)
            elif not counts(cells[i]):
                row[left:right] = b'\x28\x28\x28\xff' * ((right - left) // 4)
        marks.append(row)
    write_png(path, width * 3, [a + b + c for a, b, c in zip(read_png(reference_png)[2], rows, marks)])


def check_state(state, pos, place, target=None):
    for key, what in (('loading_screen', 'la pantalla de carga sigue'), ('event', 'un evento sigue abierto'),
                      ('game_menu', 'un menú sigue abierto'), ('overlay_menu', 'el menú de Savage Wind sigue abierto')):
        if state[key]:
            raise Broken('el estado en {}: {}'.format(place, what))
    here = [pos[k] for k in 'xyz']
    if target and math.dist(here, target) > METERS:
        raise Broken('el estado en {}: Link está a {:.1f} m del destino'.format(place, math.dist(here, target)))
    return here


def wait_state(game, place, target=None, seconds=ARRIVAL_SECONDS):
    end = time.monotonic() + seconds
    while True:
        try:
            return check_state(game.cmd('state'), game.cmd('pos'), place, target)
        except Broken:
            if time.monotonic() > end:
                raise
        time.sleep(0.2)


def check_image(place, reference, shoot, comparison, seconds=ARRIVAL_SECONDS):
    end = time.monotonic() + seconds
    while True:
        image = shoot()
        failed = failed_cells(reference['cells'], grid(image))
        if len(failed) <= CELLS_ALLOWED or time.monotonic() > end:
            break
    if len(failed) > CELLS_ALLOWED:
        write_comparison(comparison, reference['pngs'][0], image, reference['cells'], failed)
        raise ImageDiffers(
            'imagen por revisar en {}: fallan {} celdas. Antes de dar un veredicto, mira {} y las visitas sanas, {}. '
            'Si el juego está sano, la referencia no tiene este estado: añade arranques con --record, la misma --out y '
            'más --boots. Si no, la versión rompe la imagen.'.format(place, len(failed), comparison, ', '.join(reference['pngs'])))


def changed(before, after, names):
    return {names.get(h) or hex(h) for h in before.keys() | after.keys() if before.get(h) != after.get(h)}


def unlisted(names, patterns):
    return {n for n in names if not any(fnmatch.fnmatchcase(n, p) for p in patterns)}


def check_save(place, found, always, allowed):
    families = [p for p in allowed if '*' in p]
    extra, missing = sorted(unlisted(found, allowed)), sorted(unlisted(set(always) - found, families))
    if extra:
        raise Broken('la partida en {}: cambia {}'.format(place, ', '.join(extra)))
    if missing:
        raise Broken('la partida en {}: no cambia {}'.format(place, ', '.join(missing)))


def check_save_position(place, entries, names, here):
    word = next(h for h, name in names.items() if name == 'PlayerSavePos')
    away = math.dist([struct.unpack('<f', v)[0] for v in entries[word]], here)
    if away > METERS:
        raise Broken('la partida en {}: guarda a Link a {:.1f} m de donde está'.format(place, away))


def save_files(save_dir):
    return {p: os.stat(p).st_mtime_ns for p in glob.glob(os.path.join(save_dir, 'save_0', '*', 'game_data.sav'))}


def ask_save(game, save_dir, place):
    before = save_files(save_dir)
    end = time.monotonic() + SAVE_SECONDS
    ask = 0
    seen = {}
    while time.monotonic() < end:
        if not seen and time.monotonic() >= ask:
            game.cmd('save')
            ask = time.monotonic() + 2
        new = {p: m for p, m in save_files(save_dir).items() if before.get(p) != m}
        if new and new == seen:
            return max(new, key=new.get)
        seen = new
        time.sleep(0.3)
    raise Broken('la partida en {}: el juego no guarda en {} s'.format(place, SAVE_SECONDS))


def read_save(path):
    with open(path, 'rb') as f:
        return save_convert.read_entries(f.read())[2]


def camera_yaw(game):
    try:
        return game.cmd('camera')['yaw']
    except RuntimeError:
        return None


def angle(a, b):
    return abs((b - a + 180) % 360 - 180)


def turn_camera(game, place, load_seconds=LOAD_SECONDS, turn_seconds=TURN_SECONDS):
    end = time.monotonic() + load_seconds
    while not game.cmd('state')['loading_screen']:
        if time.monotonic() > end:
            raise Broken('una carga falla: la pantalla de carga de {} no sale'.format(place))
        time.sleep(0.02)
    game.cmd('hold', 'zl')
    start = last = None
    turned, loading = 0, True
    while True:
        yaw = camera_yaw(game)
        if loading:
            loading = game.cmd('state')['loading_screen']
            if not loading:
                end = time.monotonic() + turn_seconds
            elif yaw is not None:
                start = yaw
        if not loading and None not in (start, yaw):
            turned = angle(start, yaw)
            if turned >= TURN_DEGREES and last is not None and angle(last, yaw) < 0.1:
                break
        last = yaw
        if time.monotonic() > end:
            raise Broken('una carga falla: {} no acaba en {} s'.format(place, load_seconds) if loading else
                         'el mando en {}: con ZL, la cámara gira {:.0f} grados'.format(place, turned))
        time.sleep(0.03)
    game.cmd('release', 'zl')


def hide_platform(cells):
    return [[[0] * 3, [255] * 3] if i // GRID_W in PLATFORM_ROWS and i % GRID_W in PLATFORM_COLUMNS else cell
            for i, cell in enumerate(cells)]


def merge(boots):
    places = {}
    for boot in boots:
        for visit in boot['visits']:
            place = places.setdefault(visit['place'], {'pos': visit['pos'], 'pngs': [], 'grids': []})
            place['pngs'] += visit['pngs'][:1]
            place['grids'] += visit['grids']
    for place in places.values():
        grids = place.pop('grids')
        if grids:
            place['cells'] = hide_platform(spread(grids))
    return {'always': sorted(set.intersection(*(set(b['changed']) for b in boots))), 'places': places}
