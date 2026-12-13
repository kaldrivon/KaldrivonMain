#!/usr/bin/env python3
"""Build the Hungarian page (/hu/) from index.html at deploy time.

index.html carries every English text between <!--l10n:N--> markers, the English
originals in window.siteText and the Hungarian dictionary in #site-translations.
The language controller swaps these in the browser; this script applies the same
translation ahead of time, so the Hungarian site also works with JavaScript off.

Usage: python3 scripts/build-hungarian.py index.html hu/index.html
"""
import html
import json
import os
import re
import sys
from urllib.parse import quote, unquote

MONTHS = ['január', 'február', 'március', 'április', 'május', 'június', 'július',
          'augusztus', 'szeptember', 'október', 'november', 'december']


def main(source, target):
    s = open(source, encoding='utf-8').read()

    start = s.index('>', s.index('id="site-translations"')) + 1
    dictionary = json.loads(s[start:s.index('</script>', start)])
    start = s.index('window.siteText=') + len('window.siteText=')
    originals = json.loads(s[start:s.index('</script>', start)].strip().rstrip(';'))

    def t(text):
        return dictionary.get(text) or text

    def encode_uri_component(text):
        return quote(text, safe="-_.!~*'()")

    head_end = s.index('</head>')
    head, body = s[:head_end], s[head_end:]

    # 1. Text segments in the body (scripts and styles left untouched).
    def segment(match):
        key = int(match.group(1))
        if key >= len(originals):
            return match.group(0)
        return f'<!--l10n:{key}-->{html.escape(t(originals[key]), quote=False)}<!--/l10n-->'

    parts = re.split(r'(<(?:script|style)\b.*?</(?:script|style)>)', body, flags=re.S)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r'<!--l10n:(\d+)-->(.*?)<!--/l10n-->', segment, parts[i], flags=re.S)
    body = ''.join(parts)
    s = head + body

    # 2. Translated attributes (data-l10n-attrs keeps the English originals).
    def set_attribute(tag, name, value):
        value = html.escape(value, quote=True)
        pattern = r'(\s' + re.escape(name) + r')="[^"]*"'
        if re.search(pattern, tag):
            return re.sub(pattern, lambda m: f'{m.group(1)}="{value}"', tag, count=1)
        return re.sub(r'\s*(/?)>$', lambda m: f' {name}="{value}"{m.group(1)}>', tag, count=1)

    def attributes(match):
        tag = match.group(0)
        spec = json.loads(html.unescape(re.search(r'data-l10n-attrs="([^"]*)"', tag).group(1)))
        for name, value in spec.items():
            if name == 'data-email-subject':
                translated = encode_uri_component(t(unquote(value)))
            else:
                translated = t(value)
            tag = set_attribute(tag, name, translated)
        if 'data-email-link' in tag:
            subject = re.search(r'data-email-subject="([^"]*)"', tag)
            href = 'mailto:info@kaldrivon.com' + (f'?subject={subject.group(1)}' if subject else '')
            tag = set_attribute(tag, 'href', href)
        return tag

    s = re.sub(r'<[a-zA-Z][^<>]*\sdata-l10n-attrs="[^"]*"[^<>]*>', attributes, s)

    # 3. Dates, written the way Intl.DateTimeFormat('hu-HU', {dateStyle: long}) does.
    def date(match):
        attrs, inner = match.group(2), match.group(3)
        year, month, day = (int(x) for x in match.group(1).split('-'))
        english = html.unescape(re.sub(r'<[^>]*>|<!--.*?-->', '', inner, flags=re.S))
        hungarian = f'{year}. {MONTHS[month - 1]} {day}.'
        return (f'<time datetime="{match.group(1)}"{attrs} data-original-date="{html.escape(english)}">'
                f'{hungarian}</time>')

    s = re.sub(r'<time datetime="(\d{4}-\d{2}-\d{2})"([^>]*)>(.*?)</time>', date, s, flags=re.S)

    # 4. Title, document language and the language controller's defaults.
    title_match = re.search(r'<title>(.*?)</title>', s, flags=re.S)
    title = re.sub(r'\s+', ' ', html.unescape(title_match.group(1))).strip()
    s = s.replace(title_match.group(0), f'<title>{html.escape(t(title), quote=False)}</title>', 1)
    s = s.replace('<html lang="en">',
                  f'<html lang="hu" data-page-language="hu" data-original-title="{html.escape(title)}">', 1)

    # 5. Structured data: translate the same keys the controller does.
    def schema_translation(value, key=None):
        if isinstance(value, list):
            return [schema_translation(item, key) for item in value]
        if isinstance(value, dict):
            return {k: schema_translation(v, k) for k, v in value.items()}
        if isinstance(value, str) and key in ('description', 'jobTitle', 'knowsAbout', 'name'):
            return t(value)
        return value

    def schema(match):
        original = match.group(1)
        translated = schema_translation(json.loads(original))
        translated['inLanguage'] = 'hu'
        text = json.dumps(translated, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
        return (f'<script type="application/ld+json" data-original="{html.escape(original.strip())}">'
                f'{text}</script>')

    s = re.sub(r'<script type="application/ld\+json">(.*?)</script>', schema, s, flags=re.S)

    # 6. Language picker, canonical address and social locale.
    s = s.replace('data-language="en" lang="en" aria-pressed="true"',
                  'data-language="en" lang="en" aria-pressed="false"', 1)
    s = s.replace('data-language="hu" lang="hu" aria-pressed="false"',
                  'data-language="hu" lang="hu" aria-pressed="true"', 1)
    s = s.replace('class="language-picker" role="group" aria-label="Select language"',
                  f'class="language-picker" role="group" aria-label="{html.escape(t("Select language"))}"', 1)
    s = s.replace('<a href="/" hreflang="en" lang="en" aria-current="page">English</a>'
                  '<a href="/hu/" hreflang="hu" lang="hu">Magyar</a>',
                  '<a href="/" hreflang="en" lang="en">English</a>'
                  '<a href="/hu/" hreflang="hu" lang="hu" aria-current="page">Magyar</a>', 1)
    s = s.replace('<link href="https://kaldrivon.com/" rel="canonical"/>',
                  '<link href="https://kaldrivon.com/hu/" rel="canonical"/>', 1)
    s = s.replace('</head>', '<meta content="hu_HU" property="og:locale"/>'
                             '<meta content="en_CA" property="og:locale:alternate"/></head>', 1)

    os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
    with open(target, 'w', encoding='utf-8', newline='') as out:
        out.write(s)
    remaining = len(re.findall(r'<html lang="en"', s))
    print(f'{target}: {len(s):,} bytes, {len(originals)} segments, english html tag left: {remaining}')


if __name__ == '__main__':
    main(*sys.argv[1:3])
