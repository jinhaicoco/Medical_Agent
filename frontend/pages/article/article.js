/**
 * 「健康文章」页面逻辑（JS）。
 */

const { articles, getArticle } = require('../../utils/content');
const api = require('../../utils/api');
const { mapBackendArticle } = require('../../utils/article');

/**
 * 判断是否数字ID
 *
 * @param {*} id 记录 ID
 * @returns {Promise<*>} 异步处理结果
 */
const isNumericId = (id) => /^\d+$/.test(String(id || ''));

Page({
  data: {
    article: null,
    isFavorite: false,
    related: [],
    remoteMode: false,
    loading: false,
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @param {Object} options 配置选项或页面参数
   * @returns {void} 无返回值
   */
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

  /**
   * 应用本地
   *
   * @param {*} article 文章
   * @returns {Promise<*>} 异步处理结果
   */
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

  /**
   * 加载远程
   *
   * @param {*} id 记录 ID
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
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

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.syncFavorite();
  },

  /**
   * 同步收藏
   *
   * @returns {Promise<*>} 异步处理结果
   */
  syncFavorite() {
    if (this.remoteMode) return;
    const ids = wx.getStorageSync('articleFavorites') || [];
    const article = this.data.article;
    this.setData({ isFavorite: !!article && ids.indexOf(article.id) > -1 });
  },

  /**
   * 切换收藏
   *
   * @returns {Promise<*>} 异步处理结果
   */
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

  /**
   * 跳转到文章页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  goArticle(e) {
    const id = e.currentTarget.dataset.id;
    wx.redirectTo({ url: `/pages/article/article?id=${id}` });
  },

  /**
   * 跳转到科普页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goScience() {
    wx.navigateTo({ url: '/pages/science/science' });
  },

  /**
   * 跳转到收藏页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goFav() {
    wx.navigateTo({ url: '/pages/favorites/favorites' });
  },

  /**
   * 向 AI 提问
   *
   * @returns {Object} 封装后的结果对象
   */
  askAI() {
    const question = this.data.article ? `请解释一下：${this.data.article.title}` : '糖尿病日常管理要注意什么？';
    wx.navigateTo({ url: `/pages/ai/ai?question=${encodeURIComponent(question)}` });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    const article = this.data.article;
    return {
      title: article ? article.title : '糖康智护科普',
      path: article ? `/pages/article/article?id=${article.id}` : '/pages/science/science',
    };
  },
});
