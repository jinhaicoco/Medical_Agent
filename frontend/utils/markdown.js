/**
 * 轻量 Markdown -> HTML（供微信小程序 rich-text 渲染 AI 回复）
 * 支持：标题、段落、加粗/斜体/删除线、行内代码、代码块、无序/有序列表（含缩进）、
 * 引用、表格、分割线、链接（仅显示文字样式）、图片（显示替代文字）。
 * 输出全部使用内联样式，避免 rich-text 内不继承页面 wxss。
 */

const FONT = "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;";

/**
 * 转义 HTML 特殊字符（仅 & < >，引号保持原样）
 *
 * @param {string} text 待转义文本
 * @returns {string} 可直接嵌入 HTML 文本节点的字符串
 */
const escapeHtml = (text) =>
  String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

const CODE_INLINE_STYLE =
  'background:#EEF2F8;color:#C7254E;padding:1px 8rpx;border-radius:8rpx;font-family:Menlo,Consolas,monospace;font-size:0.9em;';

/**
 * 渲染行内 Markdown：先抽走 `行内代码` 占位，再处理图片/链接/粗体/斜体/删除线，最后还原代码并保留换行
 *
 * @param {string} text 行内文本（可含换行）
 * @returns {string} 带内联样式的 HTML 片段
 */
const inline = (text) => {
  let s = escapeHtml(text);
  const codes = [];

  // 先抽出 `行内代码`，避免其中的符号被当作 Markdown 语法
  s = s.replace(/`([^`\n]+)`/g, (m, code) => {
    codes.push(code);
    return `\u0000${codes.length - 1}\u0000`;
  });

  // 图片只显示替代文字（rich-text 图片无法保证外链可用）
  s = s.replace(/!\[([^\]]*)\]\([^)\s]+\)/g, '$1');
  // 链接显示为蓝色下划线文字
  s = s.replace(
    /\[([^\]]+)\]\(([^)\s]+)\)/g,
    '<span style="color:#3A7BFF;text-decoration:underline">$1</span>'
  );

  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong style="font-weight:700">$1</strong>');
  s = s.replace(/__([^_]+)__/g, '<strong style="font-weight:700">$1</strong>');
  s = s.replace(
    /~~([^~]+)~~/g,
    '<del style="text-decoration:line-through;color:#8A94A6">$1</del>'
  );
  s = s.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em style="font-style:italic">$2</em>');
  s = s.replace(/(^|[^_])_([^_\n]+)_/g, '$1<em style="font-style:italic">$2</em>');

  s = s.replace(/\u0000(\d+)\u0000/g, (m, idx) => {
    const code = codes[Number(idx)];
    if (code === undefined) return '';
    return `<code style="${CODE_INLINE_STYLE}">${code}</code>`;
  });

  return s.replace(/\n/g, '<br/>');
};

/**
 * 渲染 1~4 级标题段落（字号递减）
 *
 * @param {number} level 标题级别，超出 1~4 时按 4 级处理
 * @param {string} text 标题原文（经行内渲染）
 * @returns {string} 标题 <p> HTML 片段
 */
const heading = (level, text) => {
  const sizes = { 1: '1.3em', 2: '1.2em', 3: '1.1em', 4: '1.02em' };
  const margins = level <= 2 ? '14rpx 0 8rpx' : '12rpx 0 6rpx';
  const size = sizes[level] || sizes[4];
  return `<p style="margin:${margins};font-size:${size};font-weight:700;line-height:1.5;color:#1F2A3D">${inline(
    text
  )}</p>`;
};

/**
 * 渲染单段正文（行内格式由 inline 处理）
 *
 * @param {string} text 段落原文
 * @returns {string} 段落 HTML 片段
 */
const paragraph = (text) =>
  `<p style="margin:0 0 10rpx;line-height:1.7;word-break:break-word">${inline(text)}</p>`;

/**
 * 渲染代码块（保留空白与换行，附带可选语言标签）
 *
 * @param {string} code 代码块原文
 * @param {string} lang 代码块语言名称
 * @returns {string} 代码块 HTML 片段
 */
const codeBlock = (code, lang) => {
  const label = lang
    ? `<p style="margin:0 0 6rpx;font-size:0.78em;color:#8A94A6;text-transform:uppercase">${escapeHtml(
        lang
      )}</p>`
    : '';
  return (
    '<div style="margin:10rpx 0;padding:16rpx 20rpx;background:#F5F7FA;border-radius:14rpx;overflow-x:auto">' +
    label +
    '<pre style="margin:0;white-space:pre;font-family:Menlo,Consolas,monospace;font-size:0.86em;line-height:1.55;color:#24324A">' +
    `<code>${escapeHtml(code)}</code></pre></div>`
  );
};

/**
 * 渲染引用块
 *
 * @param {string} text 引用文本
 * @returns {string} 引用块 HTML 片段
 */
const blockquote = (text) =>
  `<blockquote style="margin:10rpx 0;padding:8rpx 0 8rpx 18rpx;border-left:6rpx solid #C9D6EA;color:#5B6B84;line-height:1.65">${inline(
    text
  )}</blockquote>`;

const HR = '<hr style="margin:16rpx 0;border:none;border-top:2rpx solid #E6EBF2"/>';

/**
 * 渲染有序/无序列表
 *
 * @param {Array} items 列表项数组（含 text、depth、ordered、marker）
 * @returns {string} 列表 HTML 片段
 */
const listBlock = (items) => {
  let html = '<div style="margin:4rpx 0 10rpx">';
  items.forEach((item) => {
    const pad = 12 + item.depth * 22;
    const marker = item.ordered
      ? `${item.marker} `
      : '<span style="color:#3A7BFF">•</span> ';
    html += `<p style="margin:0 0 6rpx;padding-left:${pad}rpx;line-height:1.65;word-break:break-word">${marker}${inline(
      item.text
    )}</p>`;
  });
  html += '</div>';
  return html;
};

/**
 * 把 Markdown 表格行拆分为单元格数组（去掉首尾竖线并 trim）
 *
 * @param {string} line 表格行原文
 * @returns {Array<string>} 单元格文本数组
 */
const splitRow = (line) => {
  let row = line.trim();
  if (row.charAt(0) === '|') row = row.slice(1);
  if (row.charAt(row.length - 1) === '|') row = row.slice(0, -1);
  return row.split('|').map((cell) => cell.trim());
};

/**
 * 判断是否 Markdown 表格分隔行（如 | --- | :---: |）
 *
 * @param {string} line 待判断的单行文本
 * @returns {boolean} 不含 '-' 或存在非 `:?-{2,}:?` 单元格时返回 false
 */
const isTableSeparator = (line) => {
  if (!line || line.indexOf('-') === -1) return false;
  const cells = splitRow(line);
  return cells.length > 0 && cells.every((cell) => /^:?-{2,}:?$/.test(cell));
};

/**
 * 渲染 Markdown 表格（表头 + 数据行）
 *
 * @param {Array<string>} header 表头单元格
 * @param {Array<Array<string>>} rows 数据行（二维数组）
 * @returns {string} 表格 HTML 片段
 */
const tableBlock = (header, rows) => {
  const cellStyle =
    'padding:10rpx 14rpx;border:2rpx solid #E3EBF7;font-size:0.9em;line-height:1.5;vertical-align:top;';
  const headCells = header
    .map(
      (cell) =>
        `<th style="${cellStyle}background:#F2F6FF;font-weight:700;color:#1F2A3D;text-align:left">${inline(
          cell
        )}</th>`
    )
    .join('');
  const bodyRows = rows
    .map(
      (row) =>
        '<tr>' +
        header
          .map(
            (_, idx) =>
              `<td style="${cellStyle}color:#24324A">${inline(row[idx] || '')}</td>`
          )
          .join('') +
        '</tr>'
    )
    .join('');
  return (
    '<div style="margin:10rpx 0;overflow-x:auto">' +
    '<table style="width:100%;border-collapse:collapse;table-layout:auto">' +
    `<thead><tr>${headCells}</tr></thead>` +
    `<tbody>${bodyRows}</tbody></table></div>`
  );
};

const BLOCK_START = [
  /^```/,
  /^#{1,4}\s+/,
  /^(-{3,}|\*{3,}|_{3,})$/,
  /^>\s?/,
  /^\s*([-*+]|\d+[.)])\s+/,
];

/**
 * 判断指定行是否块级语法起点（用于中断正在收集的段落）
 *
 * @param {Array<string>} lines 全文按行拆分后的数组
 * @param {number} index 待判断的行下标
 * @returns {boolean} 空行、代码块/标题/分割线/引用/列表开头，或表格首行时返回 true
 */
const isBlockStart = (lines, index) => {
  const trimmed = (lines[index] || '').trim();
  if (!trimmed) return true;
  if (BLOCK_START.some((re) => re.test(trimmed))) return true;
  if (
    trimmed.indexOf('|') > -1 &&
    index + 1 < lines.length &&
    isTableSeparator(lines[index + 1])
  ) {
    return true;
  }
  return false;
};

/**
 * 将 Markdown 文本转换为 rich-text 可渲染的 HTML 字符串
 * @param {String} source 原始文本
 * @returns {String} HTML
 */
const toHtml = (source) => {
  const text = String(source === null || source === undefined ? '' : source)
    .replace(/\r\n?/g, '\n')
    .replace(/\u0000/g, '');
  if (!text.trim()) return '';

  const lines = text.split('\n');
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // 代码块 ```
    const fence = trimmed.match(/^```\s*([\w+#-]*)\s*$/);
    if (fence) {
      const codeLines = [];
      i += 1;
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        codeLines.push(lines[i]);
        i += 1;
      }
      i += 1; // 跳过结束 ```
      blocks.push(codeBlock(codeLines.join('\n'), fence[1]));
      continue;
    }

    // 标题 # ## ### ####
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.*?)\s*#*$/);
    if (headingMatch) {
      blocks.push(heading(headingMatch[1].length, headingMatch[2]));
      i += 1;
      continue;
    }

    // 分割线
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push(HR);
      i += 1;
      continue;
    }

    // 表格
    if (
      trimmed.indexOf('|') > -1 &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const header = splitRow(trimmed);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim() && lines[i].indexOf('|') > -1) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      blocks.push(tableBlock(header, rows));
      continue;
    }

    // 引用
    if (/^>\s?/.test(trimmed)) {
      const quoteLines = [];
      while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      blocks.push(blockquote(quoteLines.join('\n')));
      continue;
    }

    // 列表（无序 / 有序，含缩进）
    if (/^(\s*)([-*+]|\d+[.)])\s+/.test(raw)) {
      const items = [];
      while (i < lines.length) {
        const match = lines[i].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
        if (match) {
          const indent = match[1].replace(/\t/g, '  ').length;
          items.push({
            ordered: /\d/.test(match[2]),
            marker: /\d/.test(match[2]) ? match[2].replace(/[)]/g, '.') : '',
            depth: Math.min(Math.floor(indent / 2), 3),
            text: match[3],
          });
          i += 1;
        } else if (
          lines[i].trim() &&
          /^\s{2,}/.test(lines[i]) &&
          items.length > 0 &&
          !isBlockStart(lines, i)
        ) {
          // 列表项的续行
          items[items.length - 1].text += ' ' + lines[i].trim();
          i += 1;
        } else {
          break;
        }
      }
      blocks.push(listBlock(items));
      continue;
    }

    // 段落：收集到空行或下一个块级语法为止
    const paraLines = [];
    while (i < lines.length) {
      if (!lines[i].trim()) break;
      if (paraLines.length > 0 && isBlockStart(lines, i)) break;
      paraLines.push(lines[i].trim());
      i += 1;
    }
    if (paraLines.length > 0) blocks.push(paragraph(paraLines.join('\n')));
    else i += 1;
  }

  return `<div style="${FONT}line-height:1.7;word-break:break-word">${blocks.join('')}</div>`;
};

module.exports = {
  toHtml,
  inline,
  escapeHtml,
};
