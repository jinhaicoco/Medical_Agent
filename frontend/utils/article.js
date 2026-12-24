/**
 * 后端科普文章 -> 小程序页面展示结构
 * 后端文章 content 为纯文本，这里按句子拆分成段落，并补齐封面、阅读时长等展示字段。
 */
const { BASE_URL } = require('./request');

const CATEGORY_TO_TAB = {
  饮食: '饮食',
  血糖监测: '监测',
  监测: '监测',
  运动: '运动',
  用药: '用药',
  急救: '生活',
  老年关怀: '生活',
  生活: '生活',
};

const TAB_IMAGES = {
  饮食: '/images/index/science-banner-1.jpg',
  监测: '/images/index/science-banner-2.jpg',
  用药: '/images/index/science-banner-3.jpg',
  运动: '/images/index/science-banner-4.jpg',
  生活: '/images/index/science-banner-5.jpg',
};

/**
 * 解析文章封面地址：http 绝对地址与 /images 本地路径直接使用，
 * 其余相对路径拼接后端 BASE_URL；无封面时按栏目取默认图。
 *
 * @param {string} coverUrl 后端返回的封面地址
 * @param {string} tab 栏目（饮食/监测/用药/运动/生活）
 * @returns {string} 可直接用于 image 组件的地址
 */
const resolveImage = (coverUrl, tab) => {
  if (coverUrl) {
    if (/^https?:\/\//.test(coverUrl)) return coverUrl;
    if (coverUrl.indexOf('/images/') === 0) return coverUrl;
    return `${BASE_URL}${coverUrl}`;
  }
  return TAB_IMAGES[tab] || TAB_IMAGES['生活'];
};

/**
 * 把后端纯文本正文拆成适合小程序渲染的段落数组。
 *
 * 先按换行分句，再按中英文句末标点切句，最后每两句合成一段；
 * 正文为空时退回摘要，摘要也为空则返回空数组。
 *
 * @param {string} content 正文纯文本
 * @param {string} summary 摘要（正文为空时的兜底）
 * @returns {Array<string>} 段落文本数组
 */
const splitParagraphs = (content, summary) => {
  const text = String(content || '').replace(/\r/g, '').trim();
  if (!text) return summary ? [summary] : [];

  const lines = text.split(/\n+/).map((line) => line.trim()).filter(Boolean);
  const sentences = [];
  lines.forEach((line) => {
    const matched = line.match(/[^。！？!?]+[。！？!?]?/g);
    if (matched && matched.length) {
      matched.forEach((item) => {
        const value = item.trim();
        if (value) sentences.push(value);
      });
    } else {
      sentences.push(line);
    }
  });

  const paragraphs = [];
  for (let i = 0; i < sentences.length; i += 2) {
    paragraphs.push(sentences.slice(i, i + 2).join(''));
  }
  return paragraphs.length ? paragraphs : [text];
};

/**
 * 把后端 /articles 返回的文章条目映射为科普页面使用的数据结构。
 *
 * 同时计算阅读时长（按 260 字/分钟估算）、栏目标签、正文段落与收藏状态。
 *
 * @param {Object} item 后端文章对象
 * @returns {Object|null} 页面文章对象；入参为空返回 null
 */
const mapBackendArticle = (item) => {
  if (!item) return null;
  const rawCategory = item.category || '科普';
  const tab = CATEGORY_TO_TAB[rawCategory] || '生活';
  const content = item.content || '';
  const paragraphs = splitParagraphs(content, item.summary || '');
  const minutes = Math.max(1, Math.ceil(String(content || item.summary || '').length / 260));
  const tags = String(item.tags || '')
    .split(/[,，、]/)
    .map((tag) => tag.trim())
    .filter(Boolean);

  return {
    id: item.id,
    rawCategory,
    category: tab,
    tag: rawCategory,
    title: item.title || '科普文章',
    summary: item.summary || '',
    image: resolveImage(item.cover_url, tab),
    readCount: Number(item.view_count) || 0,
    readTime: `${minutes} 分钟`,
    updatedAt: String(item.published_at || item.created_at || '').slice(0, 10),
    author: item.author || '',
    sections: [{ heading: '正文', paragraphs }],
    tips: tags.slice(0, 4),
    isFavorite: !!item.is_favorite,
  };
};

module.exports = {
  CATEGORY_TO_TAB,
  mapBackendArticle,
};
