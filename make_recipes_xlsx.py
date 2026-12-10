# -*- coding: utf-8 -*-
"""Собирает шаблон recipes.xlsx для владельца (без сторонних библиотек).

Шапка совпадает с import_xlsx.py. Одна заполненная строка — пример.

    python make_recipes_xlsx.py recipes.xlsx
"""

import os
import sys
import zipfile

HEADERS = ['title', 'section', 'time', 'portions', 'tags',
           'ingredients', 'steps', 'photo', 'story']

EXAMPLE = [
    'Овсяные оладьи с бананом',
    'Завтрак',
    '20',
    '2',
    'kids, budget',
    '2 шт. банан\n100 г овсяные хлопья\n1 шт. яйцо\n2 ст. л. мука ; можно рисовую',
    'Банан размять вилкой до однородности\nДобавить яйцо и хлопья, оставить на 5 минут || 5\nЖарить на среднем огне по 2 минуты с каждой стороны || 2',
    'images/a1-cover.jpg',
    'Оладьи придумались, когда бананы перезрели и есть их просто так уже никто не хотел.\nСекрет в том, чтобы не добавлять много муки: иначе получатся плотные, как биточки.',
]


def col_letter(idx):
    letters = ''
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def cell(ref, text):
    text = (text or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    text = text.replace('"', '&quot;').replace('\n', '&#10;')
    return ('<c r="%s" t="inlineStr" s="0"><is><t xml:space="preserve">%s</t></is></c>'
            % (ref, text))


def sheet_xml(rows):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<cols>']
    widths = [34, 14, 8, 10, 18, 46, 60, 24, 60]
    for i, w in enumerate(widths):
        out.append('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w))
    out.append('</cols><sheetData>')
    for r, row in enumerate(rows, start=1):
        cells = ''.join(cell(col_letter(c) + str(r), val) for c, val in enumerate(row))
        out.append('<row r="%d">%s</row>' % (r, cells))
    out.append('</sheetData></worksheet>')
    return ''.join(out)


CONTENT_TYPES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>'''

ROOT_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>'''

WORKBOOK = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="recipes" sheetId="1" r:id="rId1"/></sheets>
</workbook>'''

WORKBOOK_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>'''


def build(path):
    rows = [HEADERS, EXAMPLE]
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', CONTENT_TYPES)
        zf.writestr('_rels/.rels', ROOT_RELS)
        zf.writestr('xl/workbook.xml', WORKBOOK)
        zf.writestr('xl/_rels/workbook.xml.rels', WORKBOOK_RELS)
        zf.writestr('xl/worksheets/sheet1.xml', sheet_xml(rows))
    return path


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'recipes.xlsx'
    build(target)
    print('готово:', target, os.path.getsize(target), 'байт')
