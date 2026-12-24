/**
 * 「科普知识」页面逻辑（JS）。
 */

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

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad() {
    this.allArticles = articles;
    this.setData({
      list: articles,
      featured: articles.slice(0, 3),
      total: articles.length,
    });
    this.loadRemoteArticles();
  },

  /**
   * 加载远程文章
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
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

  /**
   * 处理精选变更事件
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  onFeaturedChange(e) {
    this.setData({ featuredIndex: e.detail.current });
  },

  /**
   * 切换到 tabBar 页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  switchTab(e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ activeTab: tab });
    this.applyFilter(tab, this.data.keyword);
  },

  /**
   * 处理搜索输入事件
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  onSearchInput(e) {
    const keyword = e.detail.value;
    this.setData({ keyword });
    this.applyFilter(this.data.activeTab, keyword);
  },

  /**
   * 应用筛选
   *
   * @param {*} tab 传入的 tab
   * @param {string} keyword 搜索关键词
   * @returns {Object} 封装后的结果对象
   */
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

  /**
   * 清空搜索
   *
   * @returns {Object} 封装后的结果对象
   */
  clearSearch() {
    this.setData({ keyword: '' });
    this.applyFilter(this.data.activeTab, '');
  },

  /**
   * 跳转到文章页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  goArticle(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/article/article?id=${id}` });
  },

  /**
   * 跳转到AI页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goAI() {
    wx.navigateTo({ url: '/pages/ai/ai' });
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
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康科普 - 控糖知识一站学',
      path: '/pages/science/science',
    };
  },
});
