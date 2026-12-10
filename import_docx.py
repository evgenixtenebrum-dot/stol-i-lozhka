# -*- coding: utf-8 -*-
"""Импорт рецептов из Word в blog-data.json.

Читает .docx без сторонних библиотек (zipfile + xml) по конвенции:

    Заголовок 1  → название рецепта, начинается новый рецепт
    Заголовок 2  → раздел внутри рецепта:
                   «Ингредиенты», «Шаги», «Советы», «История», «Теги», «Служебное»
    Списки       → строки ингредиентов и шагов в соответствующем разделе
    Обычный абзац→ текст истории или совета

«Служебное» — строки вида «раздел: Завтрак», «время: 30», «порций: 3»,
«фото: images/a1-cover.jpg».

Запуск:
    python import_docx.py recipes.docx --dry-run
    python import_docx.py recipes.docx --status draft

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

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
SRC = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(SRC, 'blog-data.json')

TAGS = {
    'fast20': 'ужин за 20 минут', 'airfryer': 'в аэрогриле',
    'budget': 'бюджетно', 'kids': 'детское', 'nosugar': 'без сахара',
    'fromstock': 'из того, что есть', 'teatime': 'к чаю',
}

ING_HEADERS = ('ингредиент', 'состав', 'продукты')
STEP_HEADERS = ('шаг', 'приготовлен', 'процесс', 'как готовить')
TIP_HEADERS = ('совет', 'подсказк', 'заметк')
STORY_HEADERS = ('истори', 'рассказ', 'текст')
TAG_HEADERS = ('тег', 'рубрик')
META_HEADERS = ('служебн', 'параметр', 'настройк')


def qn(tag):
    return '{%s}%s' % (W, tag)


def para_text(p):
    return ''.join(t.text or '' for t in p.iter(qn('t'))).strip()


def para_style(p):
    ppr = p.find(qn('pPr'))
    if ppr is None:
        return ''
    style = ppr.find(qn('pStyle'))
    if style is None:
        return ''
    return (style.get(qn('val')) or '').strip()


def is_list_item(p):
    ppr = p.find(qn('pPr'))
    if ppr is None:
        return False
    return ppr.find(qn('numPr')) is not None


def heading_level(style, text):
    """Heading1/Heading 1/Заголовок 1 -> 1."""
    st = (style or '').lower()
    m = re.search(r'(heading|заголовок)\s*([1-6])', st)
    if m:
        return int(m.group(2))
    if st in ('title', 'название'):
        return 1
    return 0


def read_paragraphs(path):
    """Возвращает [(text, level, is_list)]."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with zipfile.ZipFile(path) as zf:
        if 'word/document.xml' not in zf.namelist():
            raise ValueError('это не .docx: нет word/document.xml')
        root = ET.fromstring(zf.read('word/document.xml'))
    body = root.find(qn('body'))
    if body is None:
        return []
    out = []
    for p in body.iter(qn('p')):
        text = para_text(p)
        style = para_style(p)
        lvl = heading_level(style, text)
        out.append((text, lvl, is_list_item(p)))
    return out


def clean(text):
    text = re.sub(r'\s+', ' ', text or '').strip()
    text = re.sub(r'\s([,.;:!?])', r'\1', text)
    return text


def parse_ingredient(line):
    line = clean(line)
    note = ''
    if '—' in line and line.count('—') == 1:
        head, tail = line.split('—', 1)
        if len(tail) < 60:
            line, note = head.strip(), tail.strip()
    qty, unit, rest = 0, '', line
    m = re.match(r'^(\d+(?:[.,]\d+)?)\s*([^\d\s]{1,6})?\s*(.*)$', line)
    if m:
        try:
            qty = float(m.group(1).replace(',', '.'))
            if qty.is_integer():
                qty = int(qty)
        except ValueError:
            qty = 0
        unit = (m.group(2) or '').strip().strip('.')
        rest = (m.group(3) or '').strip()
        if not rest and unit:
            rest, unit = unit, ''
    item = {'qty': qty, 'unit': unit, 'name': rest or line}
    if note:
        item['note'] = note
    return item


def parse_meta(lines):
    meta = {}
    for line in lines:
        if ':' not in line:
            continue
        key, val = line.split(':', 1)
        meta[key.strip().lower()] = val.strip()
    return meta


def split_recipes(paras):
    """Группирует абзацы по H1."""
    recipes = []
    current = None
    for text, lvl, is_list in paras:
        if lvl == 1 and text:
            current = {'title': clean(text), 'blocks': []}
            recipes.append(current)
            continue
        if current is None:
            continue
        current['blocks'].append((text, lvl, is_list))
    return recipes


def build_article(raw, sections, tags_map, lineno):
    errors = []
    title = raw['title']
    if not title:
        errors.append('рецепт %d: пустое название' % lineno)

    mode = None
    ingredients, steps, tips, story, meta_lines, tag_lines = [], [], [], [], [], []

    for text, lvl, is_list in raw['blocks']:
        if lvl >= 2:
            low = clean(text).lower()
            if any(low.startswith(h) for h in ING_HEADERS):
                mode = 'ing'
            elif any(low.startswith(h) for h in STEP_HEADERS):
                mode = 'step'
            elif any(low.startswith(h) for h in TIP_HEADERS):
                mode = 'tip'
            elif any(low.startswith(h) for h in STORY_HEADERS):
                mode = 'story'
            elif any(low.startswith(h) for h in TAG_HEADERS):
                mode = 'tags'
            elif any(low.startswith(h) for h in META_HEADERS):
                mode = 'meta'
            else:
                mode = 'story'
            continue
        if not text:
            continue
        if mode == 'ing':
            if is_list or re.match(r'^[\d•\-–—]', text):
                ingredients.append(parse_ingredient(text))
            else:
                ingredients.append(parse_ingredient(text))
        elif mode == 'step':
            steps.append({'text': clean(text), 'timerMinutes': 0, 'image': ''})
        elif mode == 'tip':
            tips.append(clean(text))
        elif mode == 'story':
            story.append(clean(text))
        elif mode == 'tags':
            tag_lines.append(text)
        elif mode == 'meta':
            meta_lines.append(text)
        else:
            story.append(clean(text))

    meta = parse_meta(meta_lines)
    section = meta.get('раздел') or meta.get('section') or ''
    if not section:
        errors.append('рецепт %d «%s»: не указан раздел (строка «раздел: …» в блоке «Служебное»)'
                      % (lineno, title))
    elif section not in sections:
        errors.append('рецепт %d «%s»: раздел «%s» не из списка (%s)'
                      % (lineno, title, section, ', '.join(sections)))

    time_val = re.sub(r'[^\d]', '', meta.get('время') or meta.get('time') or '')
    time_val = int(time_val) if time_val else 0
    if not time_val:
        errors.append('рецепт %d «%s»: не указано время' % (lineno, title))
    elif not 1 <= time_val <= 600:
        errors.append('рецепт %d «%s»: время %s мин вне диапазона 1–600'
                      % (lineno, title, time_val))

    portions = re.sub(r'[^\d]', '', meta.get('порций') or meta.get('порции') or '')
    portions = int(portions) if portions else 0
    if not portions:
        errors.append('рецепт %d «%s»: не указано число порций' % (lineno, title))

    if not ingredients:
        errors.append('рецепт %d «%s»: нет ингредиентов (заголовок «Ингредиенты» + список)'
                      % (lineno, title))
    if not steps:
        errors.append('рецепт %d «%s»: нет шагов (заголовок «Шаги» + список)'
                      % (lineno, title))

    photo = (meta.get('фото') or meta.get('photo') or '').strip()
    if photo and not (photo.startswith('images/') or photo.startswith('http')):
        errors.append('рецепт %d «%s»: фото «%s» — путь должен начинаться с images/'
                      % (lineno, title, photo))

    tags = []
    for line in tag_lines:
        for t in re.split(r'[,;]', line):
            t = t.strip().lower()
            if not t:
                continue
            if t in tags_map:
                tags.append(t)
            else:
                by_label = {v: k for k, v in tags_map.items()}
                if t in by_label:
                    tags.append(by_label[t])

    summary = story[0][:160] if story else ''
    if not summary:
        errors.append('рецепт %d «%s»: нет описания (первый абзац или блок «История»)'
                      % (lineno, title))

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
        'summary': summary,
        'tip': ' '.join(tips),
    }
    return article, errors


def next_id(articles):
    nums = [int(a['id'][1:]) for a in articles
            if re.match(r'^a\d+$', a.get('id', ''))]
    return 'a%d' % ((max(nums) if nums else 0) + 1)


def main():
    ap = argparse.ArgumentParser(description='Импорт рецептов из Word')
    ap.add_argument('file', help='путь к recipes.docx')
    ap.add_argument('--data', default=DATA, help='blog-data.json')
    ap.add_argument('--status', default='draft',
                    choices=['draft', 'pending', 'published'])
    ap.add_argument('--author-id', default='umxcv7rrs35o')
    ap.add_argument('--author-name', default='KinkadPro')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    try:
        paras = read_paragraphs(args.file)
    except FileNotFoundError:
        print('НЕ НАЙДЕН файл:', args.file)
        return 2
    except Exception as exc:
        print('НЕ ПРОЧИТАТЬ файл:', exc)
        return 2

    if not paras:
        print('В документе нет текста')
        return 2

    if not os.path.exists(args.data):
        print('НЕ НАЙДЕН blog-data.json:', args.data)
        return 2
    data = json.loads(io.open(args.data, encoding='utf-8').read())
    sections = [s['id'] for s in data.get('sections', [])]
    articles = data.setdefault('articles', [])

    raws = split_recipes(paras)
    if not raws:
        print('Не найдено ни одного заголовка 1 — не с чего начинать рецепт')
        return 1

    problems, created = [], []
    for num, raw in enumerate(raws, start=1):
        article, errors = build_article(raw, sections, TAGS, num)
        if errors:
            problems.extend(errors)
            continue
        article['id'] = next_id(articles)
        article['authorId'] = args.author_id
        article['authorName'] = args.author_name
        article['status'] = args.status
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
        article['imageWidth'] = 0
        article['imageHeight'] = 0
        article['photoCredit'] = ''
        articles.append(article)
        created.append(article)

    print('рецептов в документе:', len(raws))
    print('распознано:', len(created))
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
