"""Render a UTF-8 GFM article as a self-contained, copyable WeChat preview (Upgraded Tencent Tech Engineering Style)."""
import argparse
import base64
import glob
import html
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

TEMPLATE = Path(__file__).resolve().parents[1] / 'assets' / 'wechat-template.html'

FONT_MONO = "Menlo,Consolas,'SFMono-Regular',monospace"
COLOR_PRIMARY = '#3b82d6'
COLOR_PRIMARY_LIGHT = '#f0f6fd'
COLOR_PRIMARY_TEXT = '#2463a8'
COLOR_TH_BG = '#eaf3fc'
COLOR_TH_TEXT = '#1d5494'
COLOR_TH_BORDER = '#cfe0f2'
COLOR_BODY = '#3e4753'
COLOR_STRONG = '#1b2736'
COLOR_HEADING = '#111111'
COLOR_MUTED = '#6b7785'
COLOR_QUOTE_BG = '#f7f9fc'
COLOR_QUOTE_BORDER = '#64748b'
COLOR_QUOTE_TEXT = '#53667a'
COLOR_BORDER = '#dce6f0'
COLOR_ZEBRA = '#f8fafd'
COLOR_HR = '#e2eaf2'
COLOR_CODE_BG = '#282c34'
COLOR_CODE_FG = '#abb2bf'

CELL = f'padding:8px 10px;border:1px solid {COLOR_BORDER};line-height:23px;overflow-wrap:anywhere;'
SUB = 'font-weight:700;line-height:1.48;text-align:left;'
STYLES = {
    'h2': SUB + f'color:{COLOR_HEADING};margin:34px 0 16px;padding-left:12px;border-left:4px solid {COLOR_PRIMARY};font-size:19.5px;letter-spacing:0.3px;',
    'h3': SUB + f'color:{COLOR_STRONG};margin:26px 0 12px;font-size:17px;letter-spacing:0.2px;',
    'h4': SUB + 'color:#283745;margin:18px 0 10px;font-size:15.5px;',
    'p': f'font-size:15.5px;line-height:1.85;letter-spacing:0.4px;color:{COLOR_BODY};margin:0 0 18px;padding:0;',
    'blockquote': f'margin:20px 0;padding:14px 16px;border-left:3px solid {COLOR_QUOTE_BORDER};background:{COLOR_QUOTE_BG};border-radius:0 4px 4px 0;',
    'a': f'color:{COLOR_PRIMARY};text-decoration:none;border-bottom:1px solid #b6d4f4;overflow-wrap:anywhere;',
    'strong': f'font-weight:700;color:{COLOR_STRONG};',
    'table': 'width:100%;border-collapse:collapse;margin:10px 0 22px;table-layout:auto;font-size:14px;',
    'th': f'padding:9px 10px;border:1px solid {COLOR_TH_BORDER};background:{COLOR_TH_BG};color:{COLOR_TH_TEXT};font-weight:700;text-align:center;font-size:14px;line-height:22px;overflow-wrap:anywhere;',
    'td': CELL + 'font-size:14px;color:#283745;',
    'code': f'font:13.5px/1.6 {FONT_MONO};color:{COLOR_PRIMARY_TEXT};background:{COLOR_PRIMARY_LIGHT};padding:2px 5px;border-radius:3px;',
    'pre': f'margin:18px 0;padding:14px 16px;background:{COLOR_CODE_BG};color:{COLOR_CODE_FG};border-radius:6px;box-shadow:0 2px 10px rgba(0,0,0,0.16);overflow-x:auto;white-space:pre-wrap;overflow-wrap:anywhere;text-align:left;',
    'img': 'display:block;max-width:100%;height:auto;margin:20px auto 8px;border-radius:6px;border:1px solid #e6edf5;',
    'hr': f'border:0;border-top:1px solid {COLOR_HR};margin:30px 0;',
    'ul': 'margin:10px 0 18px;padding-left:22px;list-style:disc;',
    'ol': 'margin:10px 0 18px;padding-left:22px;list-style:decimal;',
    'li': f'margin:8px 0;line-height:1.82;letter-spacing:0.3px;font-size:15.5px;color:{COLOR_BODY};',
}

PY_JS_KEYWORDS = (
    'def|class|return|if|elif|else|for|while|break|continue|pass|import|from|as|with|'
    'try|except|finally|raise|async|await|yield|lambda|and|or|not|in|is|True|False|None|'
    'function|const|let|var|new|this|typeof|interface|type|export|default|switch|case|'
    'SELECT|FROM|WHERE|JOIN|GROUP|BY|ORDER|LIMIT|INSERT|UPDATE|DELETE|CREATE|TABLE'
)

TOKEN_RE = re.compile(
    r'(?P<comment>(?:#|//)[^\n]*)'
    r'|(?P<string>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')'
    r'|(?P<keyword>\b(?:' + PY_JS_KEYWORDS + r')\b)'
    r'|(?P<number>\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:%|ms|s|GB|TB|MB|KB|B|K|M|T)?\b)'
    r'|(?P<arrow>→|←|⇒|≈|≤|≥|!=|==|->|=>)'
)

SOFT_TOKEN_RE = re.compile(
    r'(?P<comment>(?:#|//)[^\n]*)'
    r'|(?P<arrow>→|←|⇒|≈|≤|≥|->|=>)'
    r'|(?P<number>\b\d+(?:[.,]\d+)?(?:%|ms|s|GB|TB|MB|KB|B|K|M|T)?\b)'
)

TOKEN_COLORS = {
    'comment': '#5c6370;font-style:italic',
    'string': '#98c379',
    'keyword': '#c678dd;font-weight:600',
    'number': '#d19a66',
    'arrow': '#56b6c2;font-weight:600',
}


def fix_cjk_bold_markdown(md_text):
    """Pre-convert **bold** outside fenced/inline code to <strong> so CJK punctuation never breaks bold."""
    out_lines = []
    in_fence = False
    fence_marker = ''
    inline_code_re = re.compile(r'(`+[^`]*`+)')
    bold_re = re.compile(r'\*\*([^\n*]+?(?:\*[^\n*]+?)*)\*\*')

    def _convert_segment(seg):
        if '**' not in seg:
            return seg
        # Protect inline code spans with placeholders so **foo `bar` baz** matches as one bold span
        codes = {}
        def _stash(m):
            k = f'ZXQIC{len(codes)}ZXQ'
            codes[k] = m.group(0)
            return k
        protected = inline_code_re.sub(_stash, seg)
        converted = bold_re.sub(
            lambda m: f'<strong>{m.group(1)}</strong>' if m.group(1).strip() else m.group(0),
            protected,
        )
        for k, v in codes.items():
            converted = converted.replace(k, v)
        return converted

    for line in md_text.splitlines():
        m_fence = re.match(r'^\s*(`{3,}|~{3,})', line)
        if m_fence:
            marker = m_fence.group(1)[0] * len(m_fence.group(1))
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif line.strip().startswith(fence_marker):
                in_fence = False
            out_lines.append(line)
            continue
        if in_fence or '**' not in line:
            out_lines.append(line)
            continue
        # For Markdown table rows, process each cell independently so bold never crosses '|'
        if line.lstrip().startswith('|') and line.rstrip().endswith('|'):
            cells = line.split('|')
            out_lines.append('|'.join(_convert_segment(c) for c in cells))
        else:
            out_lines.append(_convert_segment(line))
    return '\n'.join(out_lines)


def split_meta_and_body(md_text):
    """Extract # title, optional leading 备选标题/公众号摘要 meta blockquote, and main body."""
    lines = md_text.splitlines()
    title = ''
    idx = 0
    while idx < len(lines) and not lines[idx].strip():
        idx += 1
    if idx >= len(lines) or not lines[idx].startswith('# '):
        raise ValueError('发布稿需要以唯一的 # 文章标题 开头，并包含正文')
    title = lines[idx][2:].strip()
    rest = '\n'.join(lines[idx + 1:]).lstrip('\n')

    meta_md = ''
    body_md = rest
    if rest.startswith('>'):
        m_sep = re.search(r'\n---\s*\n', rest)
        if m_sep:
            candidate = rest[:m_sep.start()].strip()
            if '备选标题' in candidate or '公众号摘要' in candidate:
                meta_md = '\n'.join(re.sub(r'^>\s?', '', l) for l in candidate.splitlines()).strip()
                body_md = rest[m_sep.end():].lstrip('\n')
    return title, meta_md, body_md


def embed(src, root):
    path = urlsplit(src)
    if path.scheme or path.netloc or path.path.startswith('/'):
        raise ValueError(f'请使用发布目录内的本地相对路径图片：{src}')
    file = (root / unquote(path.path)).resolve()
    file.relative_to(root)
    if not file.is_file():
        raise ValueError(f'找不到图片：{file}')
    if file.suffix.lower() == '.svg':
        png = file.with_suffix('.png')
        png.resolve().relative_to(root)
        if not png.exists() or png.stat().st_mtime < file.stat().st_mtime:
            if not shutil.which('sips'):
                raise ValueError(f'请先渲染同名 PNG：{file}')
            with tempfile.TemporaryDirectory() as tmp:
                tmpfile = Path(tmp) / 'render.png'
                subprocess.run(['sips', '-s', 'format', 'png', str(file), '--out', str(tmpfile)],
                               check=True, stdout=subprocess.DEVNULL)
                data = tmpfile.read_bytes()
        else:
            data = png.read_bytes()
        fmt = 'png'
    else:
        fmt = file.suffix[1:].lower()
        fmt = 'jpeg' if fmt == 'jpg' else fmt
        if fmt not in ('png', 'jpeg', 'gif', 'webp'):
            raise ValueError(f'不支持的图片格式：{file}')
        data = file.read_bytes()
    return f'data:image/{fmt};base64,' + base64.b64encode(data).decode('ascii')


def apply_syntax_highlight(code_node, raw_code, lang):
    """Populate <code> node with Atom One Dark inline-styled <span> children."""
    code_node.text = None
    for child in list(code_node):
        code_node.remove(child)

    lang_l = (lang or '').lower().strip()
    is_ascii = any(ch in raw_code for ch in '┌┐└┘├┤┬┴┼│─▼▲►◄')
    regex = SOFT_TOKEN_RE if (is_ascii or lang_l in ('', 'text', 'plain', 'plaintext')) else TOKEN_RE

    last = 0
    prev_span = None
    for m in regex.finditer(raw_code):
        prefix = raw_code[last:m.start()]
        if prefix:
            if prev_span is None:
                code_node.text = (code_node.text or '') + prefix
            else:
                prev_span.tail = (prev_span.tail or '') + prefix
        kind = m.lastgroup
        color_css = '#7f848e' if (regex is SOFT_TOKEN_RE and kind == 'comment') else TOKEN_COLORS[kind]
        sp = ET.SubElement(code_node, 'span')
        sp.set('style', f'color:{color_css};')
        sp.text = m.group(0)
        prev_span = sp
        last = m.end()

    suffix = raw_code[last:]
    if suffix:
        if prev_span is None:
            code_node.text = (code_node.text or '') + suffix
        else:
            prev_span.tail = (prev_span.tail or '') + suffix


def normalize_li_for_wechat(doc):
    """Wrap direct inline children of <li> inside <section> so WeChat editor never splits leading <strong> onto its own line."""
    block_tags = {'ul', 'ol', 'blockquote', 'pre', 'table', 'section', 'div'}
    for li in doc.iter('li'):
        for child in list(li):
            if child.tag == 'p':
                child.tag = 'section'
                child.set('_li_wrap', '1')
        has_direct_inline = bool((li.text or '').strip()) or any(c.tag not in block_tags for c in li)
        if not has_direct_inline:
            continue
        new_children = []
        buf = None

        def flush_buf():
            nonlocal buf
            if buf is not None:
                new_children.append(buf)
                buf = None

        if li.text:
            buf = ET.Element('section')
            buf.set('_li_wrap', '1')
            buf.text = li.text
            li.text = None
        for child in list(li):
            li.remove(child)
            if child.tag in block_tags:
                flush_buf()
                tail = child.tail
                child.tail = None
                new_children.append(child)
                if tail and tail.strip():
                    buf = ET.Element('section')
                    buf.set('_li_wrap', '1')
                    buf.text = tail
            else:
                if buf is None:
                    buf = ET.Element('section')
                    buf.set('_li_wrap', '1')
                buf.append(child)
        flush_buf()
        for nc in new_children:
            li.append(nc)


def style_tree(node, root, state, parent='', in_th=False, in_lead=False, in_quote=False, zebra_bg=''):
    tag = node.tag
    attrs = dict(node.attrib)
    node.attrib.clear()
    style = STYLES.get(tag, '')
    text = ''.join(node.itertext()).strip()

    next_in_th = in_th or (tag == 'th')
    next_in_lead = in_lead
    next_in_quote = in_quote or (tag == 'blockquote')

    if tag == 'h2':
        state['seen_h2'] = True

    if tag == 'blockquote':
        if not state['lead_done'] and not state['seen_h2']:
            state['lead_done'] = True
            next_in_lead = True
            style = (
                f'margin:18px 0 22px;padding:14px 18px;border-left:4px solid {COLOR_PRIMARY};'
                f'background:{COLOR_QUOTE_BG};border-radius:0 6px 6px 0;'
            )
            # Defensively strip legacy leading "**导语**" label if present
            first_p = node.find('p')
            if first_p is not None and len(first_p) > 0 and first_p[0].tag == 'strong':
                if (first_p[0].text or '').strip() == '导语' and not (first_p.text or '').strip():
                    tail = (first_p[0].tail or '').lstrip('　 ：:')
                    first_p.remove(first_p[0])
                    first_p.text = tail + (first_p.text or '')
    elif tag == 'p' and parent == 'blockquote':
        if in_lead:
            style = 'margin:0;padding:0;color:#283745;font-size:15px;line-height:1.85;letter-spacing:0.3px;'
        else:
            style = f'margin:6px 0;padding:0;color:{COLOR_QUOTE_TEXT};font-size:14.5px;line-height:1.8;letter-spacing:0.3px;'
    elif tag == 'li' and in_quote:
        style = f'margin:5px 0;line-height:1.8;letter-spacing:0.2px;font-size:14.5px;color:{COLOR_QUOTE_TEXT};'
    elif tag == 'section' and attrs.get('_li_wrap') == '1':
        if in_quote:
            style = f'margin:0;padding:0;line-height:1.8;letter-spacing:0.2px;font-size:14.5px;color:{COLOR_QUOTE_TEXT};'
        else:
            style = f'margin:0;padding:0;line-height:1.82;letter-spacing:0.3px;font-size:15.5px;color:{COLOR_BODY};'
    elif tag == 'p' and len(node) == 1 and node[0].tag == 'strong' and not (node.text or '').strip() and not (node[0].tail or '').strip() and re.match(r'^表\s*\d', text):
        style = f'font-size:14.5px;line-height:24px;color:{COLOR_STRONG};padding:14px 0 4px;margin:0;'
    elif tag == 'p' and len(node) == 1 and node[0].tag == 'em' and not (node.text or '').strip() and not (node[0].tail or '').strip() and re.match(r'^图\s*\d', text):
        style = f'font-size:13.5px;color:{COLOR_MUTED};text-align:center;line-height:1.65;padding:2px 8px 16px;margin:0;'
        node[0].set('_caption_em', '1')
    elif tag == 'em' and attrs.get('_caption_em') == '1':
        style = 'font-style:normal;'
    elif tag == 'strong':
        if attrs.get('_lead_label') == '1':
            style = f'font-weight:700;color:{COLOR_PRIMARY};margin-right:4px;'
        elif in_th:
            style = f'font-weight:700;color:{COLOR_TH_TEXT};'
    elif tag == 'pre':
        cls = attrs.get('class', '')
        lang_m = re.search(r'(?:language-|sourceCode\s+)?([a-zA-Z0-9_+-]+)', cls)
        lang = lang_m.group(1) if lang_m and lang_m.group(1) != 'sourceCode' else ''
        code_el = node.find('code')
        if code_el is not None:
            c_cls = code_el.attrib.get('class', '')
            if not lang:
                m2 = re.search(r'language-([a-zA-Z0-9_+-]+)', c_cls)
                lang = m2.group(1) if m2 else ''
            raw_code = ''.join(code_el.itertext()).rstrip('\n')
            code_el.attrib.clear()
            code_el.set(
                'style',
                f'font:13.5px/1.68 {FONT_MONO};color:{COLOR_CODE_FG};background:transparent;padding:0;'
                'white-space:pre-wrap;overflow-wrap:anywhere;',
            )
            apply_syntax_highlight(code_el, raw_code, lang)
            if attrs.get('id'):
                node.set('id', attrs['id'])
            node.set('style', style)
            return
    elif tag == 'code' and in_th:
        style = (
            f'font:13.5px/1.5 {FONT_MONO};color:{COLOR_TH_TEXT};background:rgba(59,130,214,0.12);'
            'padding:1px 5px;border-radius:3px;'
        )
    elif tag == 'img':
        node.set('alt', attrs.get('alt', ''))
        node.set('src', embed(attrs['src'], root))
        state['img_count'] += 1
    elif tag == 'a':
        href = attrs.get('href', '')
        if urlsplit(href).scheme.lower() in ('https', 'http', 'mailto') or href.startswith('#'):
            node.set('href', href)
        else:
            raise ValueError(f'请先处理内部或不支持的链接：{href}')
    elif tag == 'ol' and 'start' in attrs:
        node.set('start', attrs['start'])
    elif tag == 'input':
        node.tag = 'span'
        node.text = '☑ ' if 'checked' in attrs else '☐ '
    elif tag in ('th', 'td'):
        align = re.search(r'text-align:\s*(left|center|right)', attrs.get('style', ''))
        if align:
            style += 'text-align:' + align[1] + ';'
        if tag == 'td' and zebra_bg:
            style += f'background:{zebra_bg};'

    if attrs.get('id'):
        node.set('id', attrs['id'])
    if style:
        node.set('style', style)

    if tag == 'tbody':
        for row_i, child in enumerate(node, 1):
            bg = COLOR_ZEBRA if row_i % 2 == 0 else '#ffffff'
            style_tree(child, root, state, tag, next_in_th, next_in_lead, next_in_quote, zebra_bg=bg)
    elif tag == 'tr':
        for child in node:
            style_tree(child, root, state, tag, next_in_th, next_in_lead, next_in_quote, zebra_bg=zebra_bg)
    else:
        for child in node:
            style_tree(child, root, state, tag, next_in_th, next_in_lead, next_in_quote, zebra_bg='')


def pandoc_to_html(md_text):
    fixed = fix_cjk_bold_markdown(md_text)
    return subprocess.check_output(
        ['pandoc', '-f', 'gfm', '-t', 'html5', '--wrap=none', '--syntax-highlighting=none'],
        input=fixed,
        encoding='utf-8',
    )


def render(source):
    if not shutil.which('pandoc'):
        raise ValueError('需要 Pandoc 3，请检查 pandoc 是否在 PATH 中')
    md_text = source.read_text(encoding='utf-8-sig')
    title, meta_md, body_md = split_meta_and_body(md_text)

    # Render optional meta card
    meta_html = ''
    if meta_md:
        meta_inner = pandoc_to_html(meta_md).strip()
        covers = [fn for fn in ('首图-主图-2.35比1.png', '首图-转发图-1比1.png') if (source.parent / fn).is_file()]
        if covers:
            cover_tags = ' 与 '.join(f'<code>{c}</code>' for c in covers)
            meta_inner += f'\n<p><strong>首图文件：</strong>同目录下 {cover_tags}。</p>'
        meta_html = (
            '<details class="meta-card">'
            '<summary>展开查看：备选标题 / 公众号摘要 / 首图清单（复制正文时不会带入）</summary>'
            f'{meta_inner}</details>\n'
        )

    raw_body = pandoc_to_html(body_md)
    # Normalize self-closing void tags so XML parser accepts HTML5 cleanly
    xml_body = raw_body.replace('&nbsp;', '&#160;')
    xml_body = re.sub(r'<(img|hr|br|input)([^>]*?)(?<!/)>', r'<\1\2 />', xml_body)
    doc = ET.fromstring('<article>' + xml_body + '</article>')
    if doc.findall('h1'):
        raise ValueError('正文中存在多余的 # 一级标题，请仅在文首保留唯一主标题')

    normalize_li_for_wechat(doc)
    state = {'img_count': 0, 'lead_done': False, 'seen_h2': False}
    style_tree(doc, source.parent, state)
    body = ''.join(ET.tostring(node, encoding='unicode', method='html') for node in doc)

    img_cnt = state['img_count']
    status = (
        f'正文已内嵌 {img_cnt} 张插图（升级版腾讯技术工程风），可直接复制到公众号编辑器'
        if img_cnt
        else '升级版腾讯技术工程风，可直接复制到公众号编辑器'
    )

    template = TEMPLATE.read_text(encoding='utf-8')
    parts = {'TITLE': html.escape(title), 'META': meta_html, 'ARTICLE': body, 'STATUS': status}
    rendered = re.sub(r'@@(TITLE|META|ARTICLE|STATUS)@@', lambda m: parts[m[1]], template)

    # Self-check for leaked ** outside <pre>
    no_pre = re.sub(r'<pre[^>]*>.*?</pre>', '', body, flags=re.S)
    leaked = no_pre.count('**')
    return rendered, img_cnt, leaked


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path, help='Markdown file path (or root dir when --all is set)')
    cli.add_argument('-o', '--output', type=Path, help='Output .html path (single-file mode)')
    cli.add_argument('--all', action='store_true', help='Batch render all */*.md under source directory to sibling .html')
    args = cli.parse_args()

    try:
        if args.all:
            md_files = sorted(Path(p) for p in glob.glob(str(args.source / '*' / '*.md')))
            if not md_files:
                cli.error(f'目录下未找到 */*.md：{args.source}')
            total_leaked = 0
            for src in md_files:
                src = src.resolve()
                dest = src.with_suffix('.html')
                result, img_cnt, leaked = render(src)
                dest.write_text(result, encoding='utf-8')
                total_leaked += leaked
                print(f'OK | imgs={img_cnt} | leaked_**={leaked} | {dest.name}')
            if total_leaked:
                cli.error(f'检测到 {total_leaked} 处未渲染的 ** 粗体符号')
        else:
            src = args.source.resolve()
            dest = args.output or src.with_name(src.stem + '-公众号.html')
            if dest.suffix.lower() != '.html' or dest.resolve() in (src, TEMPLATE):
                cli.error('请选择独立的 .html 输出文件')
            result, img_cnt, leaked = render(src)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(result, encoding='utf-8')
            print(f'{dest} (imgs={img_cnt}, leaked_**={leaked})')
            if leaked:
                cli.error(f'检测到 {leaked} 处未渲染的 ** 粗体符号')
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))
