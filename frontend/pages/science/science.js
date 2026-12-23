const { articles } = require('../../utils/content');
const api = require('../../utils/api');
const { mapBackendArticle } = require('../../utils/article');

const TABS = ['全部', '饮食', '监测', '用药', '运动', '生活'];

Page({
  data: {
    tabs: TABS,
    activeTab: '全部',
    keyword: '',
    list: [],
    featured: [],
    featuredIndex: 0,
    total: articles.length,
  },

  onLoad() {
    this.allArticles = articles;
    this.setData({
      list: articles,
      featured: articles.slice(0, 3),
      total: articles.length,
    });
    this.loadRemoteArticles();
  },

  async loadRemoteArticles() {
    if (!api.isLoggedIn()) return;
    try {
      const res = await api.listArticles({ page: 1, page_size: 50 });
      const remote = (res.items || [])
        .map(mapBackendArticle)
        .filter((item) => item && item.title);
      if (!remote.length) return;

      this.allArticles = remote;
      this.setData({
        total: remote.length,
        featured: remote.slice(0, 3),
      });
      this.applyFilter(this.data.activeTab, this.data.keyword);
    } catch (error) {
      console.warn('加载后端科普文章失败，继续使用本地文章:', error);
    }
  },

  onFeaturedChange(e) {
    this.setData({ featuredIndex: e.detail.current });
  },

  switchTab(e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ activeTab: tab });
    this.applyFilter(tab, this.data.keyword);
  },

  onSearchInput(e) {
    const keyword = e.detail.value;
    this.setData({ keyword });
    this.applyFilter(this.data.activeTab, keyword);
  },

  applyFilter(tab, keyword) {
    const kw = (keyword || '').trim();
    const source = this.allArticles || articles;
    let list = source;

    if (tab !== '全部') {
      list = list.filter((item) => item.category === tab);
    }
    if (kw) {
      list = list.filter(
        (item) =>
          String(item.title || '').indexOf(kw) > -1 ||
          String(item.summary || '').indexOf(kw) > -1 ||
          String(item.tag || '').indexOf(kw) > -1
      );
    }

    this.setData({ list, total: source.length });
  },

  clearSearch() {
    this.setData({ keyword: '' });
    this.applyFilter(this.data.activeTab, '');
  },

  goArticle(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/article/article?id=${id}` });
  },

  goAI() {
    wx.navigateTo({ url: '/pages/ai/ai' });
  },

  goFav() {
    wx.navigateTo({ url: '/pages/favorites/favorites' });
  },

  onShareAppMessage() {
    return {
      title: '糖康科普 - 控糖知识一站学',
      path: '/pages/science/science',
    };
  },
});
