import argparse, json, os, shutil, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import load_measure as lm
import perf_routes

PORT = 7790
FONT = os.path.expanduser('~/.local/share/fonts/Space_Mono/SpaceMono-Regular.ttf')
LEAD = 1.0


def window(pid):
    for _ in range(120):
        r = subprocess.run(['xdotool', 'search', '--pid', str(pid), '--onlyvisible'], capture_output=True, text=True)
        if r.stdout.split():
            return r.stdout.split()[-1]
        time.sleep(1)
    raise SystemExit('sin ventana del juego')


def geometry(w):
    subprocess.run(['xdotool', 'windowmove', '--sync', w, '0', '0'])
    subprocess.run(['xdotool', 'windowactivate', '--sync', w])
    time.sleep(1)
    out = subprocess.run(['xdotool', 'getwindowgeometry', '--shell', w], capture_output=True, text=True).stdout
    return dict(l.split('=') for l in out.split())


def first_frame(rec):
    for line in rec.stderr:
        if 'start:' in line:
            return float(line.split('start:')[1].split(',')[0])
    raise SystemExit('ffmpeg no dio la hora del primer frame')


def until(game, test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if test(game.cmd('state')):
            return time.time()
    raise SystemExit('el juego no llegó a tiempo')


def turned(game, seconds):
    yaw = game.cmd('camera')['yaw']
    end = time.time() + seconds
    while time.time() < end:
        if abs(game.cmd('camera')['yaw'] - yaw) > 1:
            return time.time()
    return None


def record(exe, out, place):
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    env = lm.game_env(out, [], PORT)
    del env['SAVAGEWIND_HIDDEN']
    proc, _ = lm.start(exe, out, env)
    rec = None
    try:
        game = perf_routes.Game(PORT)
        lm.wait_load(proc, out, 1, lm.BOOT_SECONDS, 'Continuar')
        game.cmd('travel', lm.SHRINES[lm.CIRCUIT[lm.CIRCUIT.index(place) - 1]])
        lm.wait_load(proc, out, 2, lm.LOAD_SECONDS, 'calentamiento')
        time.sleep(3)
        g = geometry(window(proc.pid))
        rec = subprocess.Popen(['ffmpeg', '-y', '-nostats', '-f', 'x11grab', '-framerate', '60', '-video_size', '{}x{}'.format(g['WIDTH'], g['HEIGHT']),
                                '-i', ':0.0+{},{}'.format(g['X'], g['Y']), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
                                '-pix_fmt', 'yuv420p', os.path.join(out, 'viaje.mp4')],
                               stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        start = first_frame(rec)
        time.sleep(LEAD)
        travel = time.time()
        game.cmd('travel', lm.SHRINES[place])
        game.cmd('hold', 'zl')
        until(game, lambda s: s['loading_screen'], 30)
        control = until(game, lambda s: not s['loading_screen'] and not s['event'], lm.LOAD_SECONDS)
        camera = turned(game, 3)
        times = {'start': start, 'travel': travel, 'control': control, 'camera': camera}
        with open(os.path.join(out, 'tiempos.json'), 'w') as f:
            json.dump(times, f)
        time.sleep(2)
    finally:
        if rec:
            rec.communicate('q', timeout=30)
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
    return times


def label(text, y):
    return "drawtext=fontfile={}:text='{}':x=24:y={}:fontsize=40:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=10".format(FONT, text, y)


def clock(ms, y):
    return ("drawtext=fontfile={}:text='%{{eif\\:clip(t-{}\\,0\\,{})*1000\\:d}} ms':x=24:y={}:fontsize=56:"
            "fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=10").format(FONT, LEAD, ms / 1000, y)


def montage(clips, out):
    args, chains = [], []
    for i, (name, d, t) in enumerate(clips):
        ms = round((t['control'] - t['travel']) * 1000)
        args += ['-ss', '{:.3f}'.format(t['travel'] - t['start'] - LEAD), '-i', os.path.join(d, 'viaje.mp4')]
        chains.append('[{}:v]{},{},{}[v{}]'.format(i, label(name, 24), clock(ms, 90),
                      label('control a los {} ms'.format(ms), 170) + ":enable='gte(t,{})'".format(LEAD + ms / 1000), i))
    stack = ''.join('[v{}]'.format(i) for i in range(len(clips)))
    tail = ';{}hstack=inputs={}[o]'.format(stack, len(clips)) if len(clips) > 1 else ';[v0]null[o]'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + args + ['-filter_complex', ';'.join(chains) + tail, '-map', '[o]',
                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-pix_fmt', 'yuv420p', out], check=True)


def main():
    p = argparse.ArgumentParser(description='Graba el viaje rápido de cada ejecutable, con un reloj que para cuando Link tiene el control')
    p.add_argument('clips', nargs='+', metavar='NOMBRE=EXE')
    p.add_argument('--place', default='Rito', choices=lm.CIRCUIT)
    p.add_argument('--out', required=True)
    a = p.parse_args()
    clips = []
    for c in a.clips:
        name, exe = c.split('=', 1)
        d = os.path.join(a.out, name)
        t = record(exe, d, a.place)
        print('{}: control a los {:.0f} ms, la cámara gira a los {}'.format(
            name, (t['control'] - t['travel']) * 1000, 'nunca' if t['camera'] is None else '{:.0f} ms'.format((t['camera'] - t['travel']) * 1000)))
        clips.append((name, d, t))
    montage(clips, os.path.join(a.out, 'viaje.mp4'))
    print(os.path.join(a.out, 'viaje.mp4'))


if __name__ == '__main__':
    main()
