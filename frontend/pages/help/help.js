/**
 * 「帮助中心」页面逻辑（JS）。
 */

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

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad() {
    this.loadHotQuestions();
  },

  /**
   * 加载热门常见问题
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async loadHotQuestions() {
    if (!api.isLoggedIn()) return;
    try {
      const res = await api.aiFaq();
      this.setData({ hotQuestions: (res.items || []).slice(0, 6) });
    } catch (error) {
      console.warn('加载热门问题失败:', error);
    }
  },

  /**
   * 提问热门问题
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  askHot(e) {
    const question = e.currentTarget.dataset.question;
    if (!question) return;
    wx.navigateTo({ url: `/pages/ai/ai?question=${encodeURIComponent(question)}` });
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
   * 切换分类
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  switchCategory(e) {
    const category = e.currentTarget.dataset.category;
    this.setData({ activeCategory: category });
    this.applyFilter(category, this.data.keyword);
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
    this.applyFilter(this.data.activeCategory, keyword);
  },

  /**
   * 清空搜索
   *
   * @returns {Object} 封装后的结果对象
   */
  clearSearch() {
    this.setData({ keyword: '' });
    this.applyFilter(this.data.activeCategory, '');
  },

  /**
   * 应用筛选
   *
   * @param {*} category 分类
   * @param {string} keyword 搜索关键词
   * @returns {Object} 封装后的结果对象
   */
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

  /**
   * 切换常见问题
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  toggleFaq(e) {
    const id = e.currentTarget.dataset.id;
    this.setData({ openId: this.data.openId === id ? '' : id });
  },

  /**
   * 跳转到在线客服页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goService() {
    wx.navigateTo({ url: '/pages/service/service' });
  },

  /**
   * 跳转到反馈页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goFeedback() {
    wx.navigateTo({ url: '/pages/feedback/feedback' });
  },

  /**
   * 跳转到使用指南页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goGuide() {
    wx.navigateTo({ url: '/pages/guide/guide' });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护帮助中心',
      path: '/pages/help/help',
    };
  },
});
