/**
 * 「意见反馈」页面逻辑（JS）。
 */

const api = require('../../utils/api');

const TYPES = ['功能建议', '数据问题', '页面异常', '内容纠错', '其他'];

const TYPE_TO_CODE = {
  功能建议: 1,
  数据问题: 2,
  页面异常: 2,
  内容纠错: 3,
  其他: 3,
};

const CODE_TO_TYPE = {
  1: '功能建议',
  2: '问题反馈',
  3: '其他',
};

const CODE_TO_STATUS = {
  0: '待处理',
  1: '处理中',
  2: '已回复',
};

/**
 * 格式化时间
 *
 * @param {*} value 数值或取值
 * @returns {Promise<*>} 异步处理结果
 */
const formatTime = (value) => {
  const text = String(value || '').replace('T', ' ').trim();
  return text ? text.slice(0, 16) : '';
};

Page({
  data: {
    types: TYPES,
    activeType: '功能建议',
    content: '',
    contact: '',
    images: [],
    history: [],
    submitting: false,
    remoteMode: false,
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.loadHistory();
  },

  /**
   * 加载历史
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async loadHistory() {
    if (api.isLoggedIn()) {
      try {
        const res = await api.listFeedback({ page: 1, page_size: 3 });
        const history = (res.items || []).map((item) => ({
          id: item.id,
          type: CODE_TO_TYPE[Number(item.feedback_type)] || '其他',
          content: item.content || '',
          contact: item.contact || '',
          status: CODE_TO_STATUS[Number(item.status)] || '已提交',
          time: formatTime(item.created_at),
          reply: item.reply || '',
        }));
        this.setData({ history, remoteMode: true });
        return;
      } catch (error) {
        console.warn('加载后端反馈记录失败，回退本地记录:', error);
      }
    }

    const history = wx.getStorageSync('feedbackRecords') || [];
    this.setData({ history: history.slice(0, 3), remoteMode: false });
  },

  /**
   * 选择类型
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  selectType(e) {
    this.setData({ activeType: e.currentTarget.dataset.type });
  },

  /**
   * 处理内容输入事件
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  onContentInput(e) {
    this.setData({ content: e.detail.value });
  },

  /**
   * 处理联系人输入事件
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  onContactInput(e) {
    this.setData({ contact: e.detail.value });
  },

  /**
   * 选择图片
   *
   * @returns {Promise<*>} 异步处理结果
   */
  chooseImage() {
    const remain = 3 - this.data.images.length;
    if (remain <= 0) {
      wx.showToast({ title: '最多上传 3 张图片', icon: 'none' });
      return;
    }

    wx.chooseMedia({
      count: remain,
      mediaType: ['image'],
      sourceType: ['album', 'camera'],
      sizeType: ['compressed'],
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        const paths = (res.tempFiles || []).map((item) => item.tempFilePath);
        this.setData({ images: [...this.data.images, ...paths].slice(0, 3) });
      },
    });
  },

  /**
   * 预览图片
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  previewImage(e) {
    const index = e.currentTarget.dataset.index;
    wx.previewImage({
      current: this.data.images[index],
      urls: this.data.images,
    });
  },

  /**
   * 移除图片
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  removeImage(e) {
    const index = e.currentTarget.dataset.index;
    const images = this.data.images.filter((item, i) => i !== index);
    this.setData({ images });
  },

  /**
   * 提交反馈
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async submitFeedback() {
    const content = this.data.content.trim();
    if (content.length < 5) {
      wx.showToast({ title: '请至少输入 5 个字，方便我们了解问题', icon: 'none' });
      return;
    }

    this.setData({ submitting: true });

    const activeType = this.data.activeType;
    const contact = this.data.contact.trim();

    if (api.isLoggedIn()) {
      try {
        // 后端只接受可公开访问的图片地址，本地临时图片暂不提交
        const remoteImages = this.data.images.filter((item) =>
          /^(https?:\/\/|\/uploads\/)/.test(item)
        );
        await api.submitFeedback({
          feedback_type: TYPE_TO_CODE[activeType] || 3,
          content,
          contact: contact || null,
          images: remoteImages,
        });
        this.setData({
          content: '',
          contact: '',
          images: [],
          activeType: '功能建议',
          submitting: false,
        });
        await this.loadHistory();
        wx.showToast({ title: '感谢您的反馈', icon: 'success' });
        return;
      } catch (error) {
        this.setData({ submitting: false });
        wx.showToast({ title: (error && error.message) || '提交失败，请稍后重试', icon: 'none' });
        return;
      }
    }

    const now = new Date();
    const time = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;

    const record = {
      id: `fb_${Date.now()}`,
      type: activeType,
      content,
      contact,
      images: this.data.images,
      time,
      status: '已提交',
    };

    const history = wx.getStorageSync('feedbackRecords') || [];
    const nextHistory = [record, ...history].slice(0, 20);
    wx.setStorageSync('feedbackRecords', nextHistory);

    this.setData({
      content: '',
      contact: '',
      images: [],
      activeType: '功能建议',
      submitting: false,
      history: nextHistory.slice(0, 3),
    });
    wx.showToast({ title: '感谢您的反馈', icon: 'success' });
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
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 意见反馈',
      path: '/pages/feedback/feedback',
    };
  },
});
