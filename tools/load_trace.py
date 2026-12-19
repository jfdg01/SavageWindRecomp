#!/usr/bin/env python3
import argparse
import datetime
import functools
import os
import re
import shutil
import subprocess
import sys
import time

try:
    from . import load_analysis as la, load_measure as lm, perf_routes, swctl
except ImportError:
    import load_analysis as la
    import load_measure as lm
    import perf_routes
    import swctl

WROTE_LINE = re.compile(r'\[prof\] wrote (\S+):')
WRITE_SECONDS = 120
CONTINUE = lm.LOADS[0][0]


def warmup_place(place):
    return lm.CIRCUIT[lm.CIRCUIT.index(place) - 1]


def written_capture(log_text):
    m = WROTE_LINE.search(log_text)
    return m and os.path.join(lm.ROOT, m.group(1))


def record(game, place, mode, wait, drop):
    last, seconds, travel = 1, lm.BOOT_SECONDS, None
    if place != CONTINUE:
        wait(1, lm.BOOT_SECONDS, CONTINUE)
        warmup = warmup_place(place)
        game.cmd('travel', lm.SHRINES[warmup])
        wait(2, lm.LOAD_SECONDS, warmup)
        last, seconds, travel = 3, lm.LOAD_SECONDS, lm.SHRINES[place]
        if mode == 'cold':
            drop()
    game.cmd('prof', 'start')
    if travel:
        game.cmd('travel', travel)
    wait(last, seconds, place)
    game.cmd('prof', 'stop')


def capture(args, exe, out):
    lm.check_machine(perf_routes.others(lm.ROOT), 0)
    env = lm.game_env(out, args.set, args.port)
    env['SAVAGEWIND_PROF_MB'] = str(args.prof_mb)
    proc, log = lm.start(exe, out, env)
    game = None
    try:
        game = perf_routes.Game(args.port)
        record(game, args.place, args.mode, functools.partial(lm.wait_load, proc, out), lm.drop_game_files)
        end = time.monotonic() + WRITE_SECONDS
        while not written_capture(lm.read_log(out)):
            if time.monotonic() > end:
                raise lm.Discard('el juego no escribe la captura en {} s'.format(WRITE_SECONDS))
            time.sleep(1)
    except (OSError, ValueError, RuntimeError) as e:
        raise lm.Discard('la traza falla: {}'.format(e))
    finally:
        perf_routes.stop_game(game, proc, log)
        shutil.rmtree(os.path.join(out, 'save'), ignore_errors=True)
    path = os.path.join(out, la.CAPTURE)
    shutil.move(written_capture(lm.read_log(out)), path)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description='Graba la traza por hilos de una carga, con la partida y los ajustes de load_measure.py.')
    ap.add_argument('exe', help='un savagewind, su carpeta o su árbol')
    ap.add_argument('--place', choices=(CONTINUE,) + lm.CIRCUIT, default='Rito',
                    help='la carga que se graba: Continuar, o el viaje a un destino')
    ap.add_argument('--set', type=lm.setting, action='append', default=[], metavar='AJUSTE=VALOR',
                    help='cambia un ajuste del ini de medida')
    ap.add_argument('--mode', choices=tuple(lm.MODES), default='warm',
                    help='la carga grabada con los archivos del juego en memoria (warm) o fuera de ella (cold)')
    ap.add_argument('--prof-mb', type=int, default=2048, help='la memoria de la captura')
    ap.add_argument('--port', type=swctl.port_number, default=7790)
    ap.add_argument('--out', help='la carpeta de la traza (build/traces/<fecha>)')
    args = ap.parse_args(argv)
    if args.place == CONTINUE and args.mode == 'cold':
        ap.error('Continuar solo se graba en caliente')
    exe = lm.executable(args.exe)
    save = lm.prepare_save()
    out = args.out or os.path.join(lm.ROOT, 'build', 'traces', datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    os.makedirs(out)
    with open(os.path.join(out, 'measure.pid'), 'w') as f:
        f.write('{}\n'.format(os.getpid()))
    discards = []
    print('Lleno la caché de shaders', flush=True)
    try:
        if not lm.boot_twice(args, exe, 'warm', os.path.join(out, 'cache'), discards):
            raise SystemExit('El ejecutable no acaba el recorrido: {}'.format('; '.join(discards)))
        path = capture(args, exe, out)
    except (lm.Discard, lm.Broken) as e:
        raise SystemExit(str(e))
    facts = lm.run_facts({'Versión': (exe, os.path.join(out, 'cache'))}, args.set, save)
    facts += [('Carga', args.place), ('Modo', lm.MODES[args.mode])]
    with open(os.path.join(out, 'datos.md'), 'w', encoding='utf-8') as f:
        f.write('# Traza de carga\n\n' + ''.join('- {}: {}\n'.format(k, v) for k, v in facts))
    with open(os.path.join(out, 'informe.txt'), 'w', encoding='utf-8') as f:
        subprocess.run([sys.executable, os.path.join(lm.ROOT, 'tools', 'swprof.py'), path, '--exe', exe], stdout=f, check=True)
    shutil.copy(exe, os.path.join(out, la.EXE))
    with open(os.path.join(out, 'analisis.txt'), 'w', encoding='utf-8') as f:
        f.write(la.report(la.analyse(out)))
    print(out)


if __name__ == '__main__':
    main()
