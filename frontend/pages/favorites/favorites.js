/**
 * 「我的收藏」页面逻辑（JS）。
 */

const { articles } = require('../../utils/content');
const api = require('../../utils/api');
const { mapBackendArticle } = require('../../utils/article');

const TABS = ['全部', '饮食', '监测', '用药', '运动', '生活'];

Page({
  data: {
    tabs: TABS,
    activeTab: '全部',
    list: [],
    total: 0,
    remoteMode: false,
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.loadFavorites();
  },

  /**
   * 加载收藏
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async loadFavorites() {
    if (api.isLoggedIn()) {
      try {
        const res = await api.listFavoriteArticles({ page: 1, page_size: 50 });
        const all = (res.items || []).map(mapBackendArticle).filter(Boolean);
        this.allItems = all;
        this.setData({ total: all.length, remoteMode: true });
        this.applyFilter(all, this.data.activeTab);
        return;
      } catch (error) {
        console.warn('加载后端收藏失败，回退本地收藏:', error);
      }
    }

    let ids = wx.getStorageSync('articleFavorites');
    if (!ids) {
      ids = ['diet-three-meals', 'monitor-home'];
      wx.setStorageSync('articleFavorites', ids);
    }

    const all = ids
      .map((id) => articles.find((item) => item.id === id))
      .filter(Boolean);

    this.allItems = all;
    this.setData({ total: all.length, remoteMode: false });
    this.applyFilter(all, this.data.activeTab);
  },

  /**
   * 切换到 tabBar 页面
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  switchTab(e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ activeTab: tab });
    this.applyFilter(this.allItems || [], tab);
  },

  /**
   * 应用筛选
   *
   * @param {*} all 全部
   * @param {*} tab 传入的 tab
   * @returns {Promise<*>} 异步处理结果
   */
  applyFilter(all, tab) {
    const list = tab === '全部' ? all : all.filter((item) => item.category === tab);
    this.setData({ list });
  },

  /**
   * 跳转到文章页面
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  goArticle(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/article/article?id=${id}` });
  },

  /**
   * 移除收藏
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  removeFavorite(e) {
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: '取消收藏',
      content: '确定要取消收藏这篇文章吗？',
      confirmText: '取消收藏',
      confirmColor: '#E5484D',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;

        if (this.data.remoteMode) {
          try {
            await api.unfavoriteArticle(id);
          } catch (error) {
            wx.showToast({ title: (error && error.message) || '取消收藏失败', icon: 'none' });
            return;
          }
        } else {
          const ids = (wx.getStorageSync('articleFavorites') || []).filter(
            (item) => String(item) !== String(id)
          );
          wx.setStorageSync('articleFavorites', ids);
        }

        await this.loadFavorites();
        wx.showToast({ title: '已取消收藏', icon: 'success' });
      },
    });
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
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '我的糖康智护收藏',
      path: '/pages/favorites/favorites',
    };
  },
});
