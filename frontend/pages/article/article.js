const { articles, getArticle } = require('../../utils/content');
const api = require('../../utils/api');
const { mapBackendArticle } = require('../../utils/article');

const isNumericId = (id) => /^\d+$/.test(String(id || ''));

Page({
  data: {
    article: null,
    isFavorite: false,
    related: [],
    remoteMode: false,
    loading: false,
  },

  onLoad(options) {
    const id = options && options.id;
    const localArticle = getArticle(id);
    if (localArticle) {
      this.applyLocal(localArticle);
      return;
    }

    if (isNumericId(id) && api.isLoggedIn()) {
      this.setData({ loading: true });
      this.loadRemote(id);
      return;
    }

    this.applyLocal(articles[0]);
  },

  applyLocal(article) {
    if (!article) return;
    this.remoteMode = false;
    this.setData({
      article,
      remoteMode: false,
      loading: false,
      related: articles.filter((item) => item.id !== article.id).slice(0, 2),
    });
    wx.setNavigationBarTitle({ title: article.title });
    this.syncFavorite();
  },

  async loadRemote(id) {
    try {
      const [detail, listRes] = await Promise.all([
        api.articleDetail(id),
        api.listArticles({ page: 1, page_size: 20 }).catch(() => ({ items: [] })),
      ]);
      const article = mapBackendArticle(detail);
      if (!article) throw new Error('文章解析失败');
      const related = (listRes.items || [])
        .map(mapBackendArticle)
        .filter((item) => item && String(item.id) !== String(article.id))
        .slice(0, 2);

      this.remoteMode = true;
      this.setData({
        article,
        related,
        isFavorite: !!article.isFavorite,
        remoteMode: true,
        loading: false,
      });
      wx.setNavigationBarTitle({ title: article.title });
    } catch (error) {
      console.warn('加载后端文章失败，回退本地文章:', error);
      wx.showToast({ title: (error && error.message) || '文章加载失败', icon: 'none' });
      this.applyLocal(articles[0]);
    }
  },

  onShow() {
    this.syncFavorite();
  },

  syncFavorite() {
    if (this.remoteMode) return;
    const ids = wx.getStorageSync('articleFavorites') || [];
    const article = this.data.article;
    this.setData({ isFavorite: !!article && ids.indexOf(article.id) > -1 });
  },

  async toggleFavorite() {
    const article = this.data.article;
    if (!article) return;

    if (this.remoteMode) {
      const exists = this.data.isFavorite;
      try {
        if (exists) {
          await api.unfavoriteArticle(article.id);
        } else {
          await api.favoriteArticle(article.id);
        }
      } catch (error) {
        wx.showToast({ title: (error && error.message) || '操作失败，请稍后重试', icon: 'none' });
        return;
      }
      const next = !exists;
      article.isFavorite = next;
      this.setData({ isFavorite: next, article });
      wx.showToast({
        title: next ? '已收藏' : '已取消收藏',
        icon: 'success',
      });
      return;
    }

    let ids = wx.getStorageSync('articleFavorites') || [];
    const exists = ids.indexOf(article.id) > -1;

    if (exists) {
      ids = ids.filter((id) => id !== article.id);
    } else {
      ids = [article.id, ...ids];
    }

    wx.setStorageSync('articleFavorites', ids);
    this.setData({ isFavorite: !exists });
    wx.showToast({
      title: exists ? '已取消收藏' : '已收藏',
      icon: 'success',
    });
  },

  goArticle(e) {
    const id = e.currentTarget.dataset.id;
    wx.redirectTo({ url: `/pages/article/article?id=${id}` });
  },

  goScience() {
    wx.navigateTo({ url: '/pages/science/science' });
  },

  goFav() {
    wx.navigateTo({ url: '/pages/favorites/favorites' });
  },

  askAI() {
    const question = this.data.article ? `请解释一下：${this.data.article.title}` : '糖尿病日常管理要注意什么？';
    wx.navigateTo({ url: `/pages/ai/ai?question=${encodeURIComponent(question)}` });
  },

  onShareAppMessage() {
    const article = this.data.article;
    return {
      title: article ? article.title : '糖康智护科普',
      path: article ? `/pages/article/article?id=${article.id}` : '/pages/science/science',
    };
  },
});
