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

  onShow() {
    this.loadFavorites();
  },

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

  switchTab(e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ activeTab: tab });
    this.applyFilter(this.allItems || [], tab);
  },

  applyFilter(all, tab) {
    const list = tab === '全部' ? all : all.filter((item) => item.category === tab);
    this.setData({ list });
  },

  goArticle(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/article/article?id=${id}` });
  },

  removeFavorite(e) {
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: '取消收藏',
      content: '确定要取消收藏这篇文章吗？',
      confirmText: '取消收藏',
      confirmColor: '#E5484D',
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

  goScience() {
    wx.navigateTo({ url: '/pages/science/science' });
  },

  onShareAppMessage() {
    return {
      title: '我的糖康智护收藏',
      path: '/pages/favorites/favorites',
    };
  },
});
