# -*- coding: utf-8 -*-
"""Единый цикл сборки сайта с импортом контента.

    python pipeline.py                      # только сборка и проверка
    python pipeline.py recipes.xlsx         # импорт из Excel, затем сборка
    python pipeline.py recipes.docx         # импорт из Word, затем сборка
    python pipeline.py recipes.xlsx --dry-run

Порядок: import -> sync_embedded -> build -> check -> deploy.
check.py — обязательный предохранитель: при провалах цикл останавливается
до деплоя, ничего не публикуется.

Коды выхода: 0 — всё прошло, 1 — остановлено на проверке или импорте.
"""

import argparse
import os
import subprocess
import sys

SRC = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable or 'python'


def run(title, args, stop_on_fail=True):
    print('\n=== %s ===' % title)
    print('    ' + ' '.join([os.path.basename(PY)] + args))
    proc = subprocess.run([PY] + args, cwd=SRC, capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    out = (proc.stdout or '').strip()
    err = (proc.stderr or '').strip()
    if out:
        tail = out.splitlines()
        for line in tail[-12:]:
            print('    ' + line)
    if err:
        for line in err.splitlines()[-8:]:
            print('    ! ' + line)
    if proc.returncode != 0:
        print('    КОД ВЫХОДА: %d' % proc.returncode)
        if stop_on_fail:
            print('\nОстановлено на шаге «%s»' % title)
            sys.exit(1)
    return proc.returncode


def main():
    ap = argparse.ArgumentParser(description='Импорт и публикация сайта')
    ap.add_argument('file', nargs='?', help='recipes.xlsx или recipes.docx')
    ap.add_argument('--dry-run', action='store_true',
                    help='импорт без записи, сборка тоже не выполняется')
    ap.add_argument('--status', default='draft',
                    choices=['draft', 'pending', 'published'])
    ap.add_argument('--no-deploy', action='store_true',
                    help='остановиться после проверки')
    args = ap.parse_args()

    imported = False
    if args.file:
        ext = os.path.splitext(args.file)[1].lower()
        if ext in ('.xlsx', '.xlsm'):
            script = 'import_xlsx.py'
        elif ext in ('.docx',):
            script = 'import_docx.py'
        else:
            print('НЕ ПОДДЕРЖИВАЕТСЯ расширение:', ext)
            print('Нужен .xlsx или .docx')
            return 1

        cmd = [script, args.file, '--status', args.status]
        if args.dry_run:
            cmd.append('--dry-run')
        run('импорт', cmd)
        imported = not args.dry_run
    else:
        print('Файл импорта не указан: только сборка')

    if args.dry_run:
        print('\nСухой прогон: сборка не запускалась')
        return 0

    run('sync_embedded', ['sync_embedded.py'])
    run('build', ['build.py'])
    run('sitemap', ['gen_sitemap.py'])
    run('check (предохранитель)', ['check.py'])

    if args.no_deploy:
        print('\nПроверка пройдена, деплой пропущен по --no-deploy')
        return 0

    run('deploy', ['deploy.py'])

    print('\nГотово.')
    if imported:
        print('Дальше: git add -A && git commit -m "контент: импорт" && git push')
    return 0


if __name__ == '__main__':
    sys.exit(main())
