const { faqs } = require('../../utils/content');
const api = require('../../utils/api');

const CATEGORIES = ['全部', '血糖记录', '用药提醒', '数据管理', '亲友关怀', '账号与隐私'];

Page({
  data: {
    categories: CATEGORIES,
    activeCategory: '全部',
    keyword: '',
    list: faqs,
    openId: '',
    total: faqs.length,
    hotQuestions: [],
  },

  onLoad() {
    this.loadHotQuestions();
  },

  async loadHotQuestions() {
    if (!api.isLoggedIn()) return;
    try {
      const res = await api.aiFaq();
      this.setData({ hotQuestions: (res.items || []).slice(0, 6) });
    } catch (error) {
      console.warn('加载热门问题失败:', error);
    }
  },

  askHot(e) {
    const question = e.currentTarget.dataset.question;
    if (!question) return;
    wx.navigateTo({ url: `/pages/ai/ai?question=${encodeURIComponent(question)}` });
  },

  goAI() {
    wx.navigateTo({ url: '/pages/ai/ai' });
  },

  switchCategory(e) {
    const category = e.currentTarget.dataset.category;
    this.setData({ activeCategory: category });
    this.applyFilter(category, this.data.keyword);
  },

  onSearchInput(e) {
    const keyword = e.detail.value;
    this.setData({ keyword });
    this.applyFilter(this.data.activeCategory, keyword);
  },

  clearSearch() {
    this.setData({ keyword: '' });
    this.applyFilter(this.data.activeCategory, '');
  },

  applyFilter(category, keyword) {
    const kw = (keyword || '').trim();
    let list = faqs;

    if (category !== '全部') {
      list = list.filter((item) => item.category === category);
    }
    if (kw) {
      list = list.filter(
        (item) => item.question.indexOf(kw) > -1 || item.answer.indexOf(kw) > -1
      );
    }

    this.setData({ list, openId: '' });
  },

  toggleFaq(e) {
    const id = e.currentTarget.dataset.id;
    this.setData({ openId: this.data.openId === id ? '' : id });
  },

  goService() {
    wx.navigateTo({ url: '/pages/service/service' });
  },

  goFeedback() {
    wx.navigateTo({ url: '/pages/feedback/feedback' });
  },

  goGuide() {
    wx.navigateTo({ url: '/pages/guide/guide' });
  },

  onShareAppMessage() {
    return {
      title: '糖康智护帮助中心',
      path: '/pages/help/help',
    };
  },
});
