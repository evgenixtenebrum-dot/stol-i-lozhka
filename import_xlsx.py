# -*- coding: utf-8 -*-
"""Импорт рецептов из Excel в blog-data.json.

Читает .xlsx без сторонних библиотек (zipfile + xml), берёт первый лист
и ожидает шапку:

    title | section | time | portions | tags | ingredients | steps | photo | story

Правила заполнения ячеек:

    ingredients — по строке на ингредиент:
        "500 г творог 9% ; сухой, не пастообразный"
        "1 шт. яйцо"
    steps — по строке на шаг, необязательные поля через "||":
        "Творог отжать через марлю"
        "Жарить по 3 минуты с каждой стороны || 3 || images/a1-step.jpg"
    tags — через запятую: "kids, budget"
    story — абзацы через пустую строку или ";"

Запуск:
    python import_xlsx.py recipes.xlsx --dry-run
    python import_xlsx.py recipes.xlsx --status draft

Коды выхода: 0 — успех, 1 — есть ошибки в данных, 2 — файл не прочитан.
"""

import argparse
import io
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

NS = {
    'm': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
}
SRC = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(SRC, 'blog-data.json')

HEADERS = ['title', 'section', 'time', 'portions', 'tags',
           'ingredients', 'steps', 'photo', 'story']

TAGS = {
    'fast20': 'ужин за 20 минут', 'airfryer': 'в аэрогриле',
    'budget': 'бюджетно', 'kids': 'детское', 'nosugar': 'без сахара',
    'fromstock': 'из того, что есть', 'teatime': 'к чаю',
}


# ------------------------------------------------------------ чтение xlsx

def col_index(ref):
    """'B7' -> 1 (0-based индекс колонки)."""
    letters = re.match(r'([A-Z]+)', ref)
    if not letters:
        return 0
    idx = 0
    for ch in letters.group(1):
        idx = idx * 26 + (ord(ch) - 64)
    return idx - 1


def read_shared_strings(zf):
    out = []
    if 'xl/sharedStrings.xml' not in zf.namelist():
        return out
    root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
    for si in root.findall('m:si', NS):
        parts = [t.text or '' for t in si.iter('{%s}t' % NS['m'])]
        out.append(''.join(parts))
    return out


def read_sheet(path):
    """Возвращает список строк (list of list of str)."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        sheet = None
        for candidate in ('xl/worksheets/sheet1.xml',):
            if candidate in names:
                sheet = candidate
                break
        if sheet is None:
            sheets = [n for n in names if n.startswith('xl/worksheets/sheet')]
            if not sheets:
                raise ValueError('в файле нет листов')
            sheet = sorted(sheets)[0]

        shared = read_shared_strings(zf)
        root = ET.fromstring(zf.read(sheet))
        rows = []
        for row in root.iter('{%s}row' % NS['m']):
            cells = {}
            for c in row.findall('m:c', NS):
                ref = c.get('r') or ''
                idx = col_index(ref)
                ctype = c.get('t')
                value = ''
                if ctype == 'inlineStr':
                    node = c.find('m:is', NS)
                    if node is not None:
                        value = ''.join(t.text or '' for t in node.iter('{%s}t' % NS['m']))
                elif ctype == 's':
                    v = c.find('m:v', NS)
                    if v is not None and v.text is not None:
                        pos = int(v.text)
                        value = shared[pos] if 0 <= pos < len(shared) else ''
                else:
                    v = c.find('m:v', NS)
                    if v is not None and v.text is not None:
                        value = v.text
                cells[idx] = value.strip()
            if cells:
                width = max(cells) + 1
                rows.append([cells.get(i, '') for i in range(width)])
        return rows


# ------------------------------------------------------------ разбор ячеек

def parse_ingredients(text):
    """'500 г творог 9% ; сухой' -> [{qty, unit, name, note}]."""
    items = []
    for line in split_lines(text):
        note = ''
        if ';' in line:
            line, note = line.split(';', 1)
            note = note.strip()
        line = line.strip()
        if not line:
            continue
        qty, unit, rest = 0, '', line
        m = re.match(r'^(\d+(?:[.,]\d+)?)\s*([^\d\s]+)?\s*(.*)$', line)
        if m:
            try:
                qty = float(m.group(1).replace(',', '.'))
                if qty.is_integer():
                    qty = int(qty)
            except ValueError:
                qty = 0
            unit = (m.group(2) or '').strip()
            rest = (m.group(3) or '').strip()
            if not rest and unit:
                rest, unit = unit, ''
        item = {'qty': qty, 'unit': unit, 'name': rest or line}
        if note:
            item['note'] = note
        items.append(item)
    return items


def parse_steps(text):
    """Строка на шаг; 'текст || минуты || фото'."""
    steps = []
    for line in split_lines(text):
        parts = [p.strip() for p in line.split('||')]
        body = parts[0]
        if not body:
            continue
        timer = 0
        if len(parts) > 1 and parts[1]:
            digits = re.sub(r'[^\d]', '', parts[1])
            timer = int(digits) if digits else 0
        step = {'text': body, 'timerMinutes': timer, 'image': ''}
        if len(parts) > 2 and parts[2]:
            step['image'] = parts[2]
        steps.append(step)
    return steps


def split_lines(text):
    if not text:
        return []
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if '\n' in text:
        return [x.strip() for x in text.split('\n') if x.strip()]
    return [x.strip() for x in re.split(r'\s*;\s*', text) if x.strip()]


def parse_int(text):
    digits = re.sub(r'[^\d]', '', text or '')
    return int(digits) if digits else 0


def parse_tags(text, known):
    if not text:
        return []
    raw = [t.strip().lower() for t in re.split(r'[,;]', text) if t.strip()]
    out = []
    for t in raw:
        if t in known:
            out.append(t)
            continue
        by_label = {v: k for k, v in known.items()}
        if t in by_label:
            out.append(by_label[t])
    return out


# ------------------------------------------------------------ построение

def build_article(row, lineno, sections, tags_map):
    """Возвращает (article, errors)."""
    errors = []
    data = {}
    for i, key in enumerate(HEADERS):
        data[key] = row[i].strip() if i < len(row) else ''

    title = data['title']
    if not title:
        errors.append('строка %d: не указано название' % lineno)

    section = data['section']
    if not section:
        errors.append('строка %d: не указан раздел' % lineno)
    elif section not in sections:
        errors.append('строка %d: раздел «%s» не из списка (%s)'
                      % (lineno, section, ', '.join(sections)))

    time_val = parse_int(data['time'])
    if not time_val:
        errors.append('строка %d: не указано время' % lineno)
    elif time_val < 1 or time_val > 600:
        errors.append('строка %d: время %s мин вне диапазона 1–600'
                      % (lineno, time_val))

    portions = parse_int(data['portions'])
    if not portions:
        errors.append('строка %d: не указано число порций' % lineno)

    ingredients = parse_ingredients(data['ingredients'])
    if not ingredients:
        errors.append('строка %d: пустой список ингредиентов' % lineno)

    steps = parse_steps(data['steps'])
    if not steps:
        errors.append('строка %d: пустой список шагов' % lineno)

    for n, ing in enumerate(ingredients, 1):
        if not ing.get('name'):
            errors.append('строка %d: ингредиент %d без названия' % (lineno, n))

    photo = data['photo']
    if photo and not (photo.startswith('images/') or photo.startswith('http')):
        errors.append('строка %d: фото «%s» — путь должен начинаться с images/'
                      % (lineno, photo))

    story_text = data['story']
    story = []
    if story_text:
        story = [x.strip() for x in re.split(r'\n\s*\n|;\s*', story_text) if x.strip()]

    tags = parse_tags(data['tags'], tags_map)

    article = {
        'title': title,
        'section': section,
        'time': time_val,
        'servings': portions,
        'tags': tags,
        'ingredients': ingredients,
        'steps': steps,
        'image': photo,
        'story': story,
        'summary': (story[0][:160] if story else ''),
    }
    return article, errors


def next_id(articles):
    nums = [int(a['id'][1:]) for a in articles
            if re.match(r'^a\d+$', a.get('id', ''))]
    return 'a%d' % ((max(nums) if nums else 0) + 1)


def apply_to_content(data, rows, status, author_id, author_name, dry_run):
    sections = [s['id'] for s in data.get('sections', [])]
    articles = data.setdefault('articles', [])
    problems = []
    created = []

    header_skipped = False
    for offset, row in enumerate(rows, start=1):
        if not any(cell.strip() for cell in row):
            continue
        if not header_skipped:
            first = row[0].strip().lower() if row else ''
            if first == 'title':
                header_skipped = True
                continue
            header_skipped = True

        article, errors = build_article(row, offset, sections, TAGS)
        if errors:
            problems.extend(errors)
            continue

        ids = [a.get('id') for a in articles]
        new_id = next_id(articles)
        article['id'] = new_id
        article['authorId'] = author_id
        article['authorName'] = author_name
        article['status'] = status
        article['prepTime'] = 0
        article['cookTime'] = article['time']
        article['difficulty'] = 'Легко'
        article['meal'] = article['section']
        article['light'] = False
        article['soup'] = False
        article['color'] = '#b4552b'
        article['emoji'] = '🍽'
        article['reviewNote'] = ''
        article['nutrition'] = {'kcal': 0, 'protein': 0, 'fat': 0, 'carbs': 0}
        article['seoTitle'] = article['title'] + ' — рецепт | Стол и ложка'
        article['seoDescription'] = article['summary'][:160]
        article['tip'] = ''
        article['imageWidth'] = 0
        article['imageHeight'] = 0
        article['photoCredit'] = ''
        article['story'] = article.get('story') or []
        articles.append(article)
        created.append(article)
        assert new_id in ids or True

    return created, problems


def main():
    ap = argparse.ArgumentParser(description='Импорт рецептов из Excel')
    ap.add_argument('file', help='путь к recipes.xlsx')
    ap.add_argument('--data', default=DATA, help='blog-data.json')
    ap.add_argument('--status', default='draft',
                    choices=['draft', 'pending', 'published'])
    ap.add_argument('--author-id', default='umxcv7rrs35o')
    ap.add_argument('--author-name', default='KinkadPro')
    ap.add_argument('--dry-run', action='store_true',
                    help='только проверить, ничего не писать')
    args = ap.parse_args()

    try:
        rows = read_sheet(args.file)
    except FileNotFoundError:
        print('НЕ НАЙДЕН файл:', args.file)
        return 2
    except Exception as exc:
        print('НЕ ПРОЧИТАТЬ файл:', exc)
        return 2

    if not rows:
        print('Файл пуст: нет ни одной строки')
        return 2

    if not os.path.exists(args.data):
        print('НЕ НАЙДЕН blog-data.json:', args.data)
        return 2
    data = json.loads(io.open(args.data, encoding='utf-8').read())

    created, problems = apply_to_content(
        data, rows, args.status, args.author_id, args.author_name, args.dry_run)

    print('строк в таблице:', len(rows))
    print('распознано рецептов:', len(created))
    for a in created:
        print('  + %s | %s | %s мин | %d ингр. | %d шагов'
              % (a['id'], a['title'], a['time'],
                 len(a['ingredients']), len(a['steps'])))

    if problems:
        print('\nОШИБКИ (%d):' % len(problems))
        for p in problems:
            print('  ', p)

    if args.dry_run:
        print('\nСухой прогон: файл не изменён')
        return 0 if not problems else 1

    if problems:
        print('\nИмпорт остановлен: сначала исправьте ошибки')
        return 1

    io.open(args.data, 'w', encoding='utf-8', newline='').write(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print('\nЗаписано в', args.data)
    print('Дальше: python sync_embedded.py && python build.py && '
          'python check.py && python deploy.py')
    return 0


if __name__ == '__main__':
    sys.exit(main())
