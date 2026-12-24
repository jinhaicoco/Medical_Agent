/**
 * 「在线客服」页面逻辑（JS）。
 */

const SERVICE_PHONE = '4008001234';

Page({
  data: {
    servicePhone: SERVICE_PHONE,
    servicePhoneText: '400-800-1234',
    serviceHours: '每天 08:00 - 22:00',
    quickLinks: [
      { icon: '❓', title: '常见问题', desc: '先看看这里，也许马上有答案', url: '/pages/help/help' },
      { icon: '📖', title: '使用指南', desc: '6 步快速上手糖康智护', url: '/pages/guide/guide' },
      { icon: '✍️', title: '意见反馈', desc: '提交问题或建议，我们会尽快处理', url: '/pages/feedback/feedback' },
    ],
    commonQuestions: [
      '如何修改健康档案？',
      '数据为什么没有同步？',
      '如何关闭消息提醒？',
      '会员权益如何使用？',
    ],
  },

  /**
   * 调用在线客服
   *
   * @returns {Object} 封装后的结果对象
   */
  callService() {
    wx.makePhoneCall({
      phoneNumber: SERVICE_PHONE,
      /**
       * 接口调用失败的回调函数
       *
       * @param {*} err 传入的 err
       * @returns {void} 无返回值
       */
      fail: (err) => {
        if (err && err.errMsg && err.errMsg.indexOf('cancel') > -1) return;
        wx.showToast({ title: '拨号失败，请稍后重试', icon: 'none' });
      },
    });
  },

  /**
   * 复制手机号
   *
   * @returns {Object} 封装后的结果对象
   */
  copyPhone() {
    wx.setClipboardData({
      data: SERVICE_PHONE,
      /**
       * 接口调用成功的回调函数
       *
       * @returns {void} 无返回值
       */
      success: () => {
        wx.showToast({ title: '客服电话已复制', icon: 'success' });
      },
    });
  },

  /**
   * 跳转到链接页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  goLink(e) {
    const url = e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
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
   * 提问
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  askQuestion(e) {
    const question = e.currentTarget.dataset.question;
    wx.navigateTo({ url: `/pages/ai/ai?question=${encodeURIComponent(question)}` });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 客服中心',
      path: '/pages/service/service',
    };
  },
});
