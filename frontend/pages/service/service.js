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

  callService() {
    wx.makePhoneCall({
      phoneNumber: SERVICE_PHONE,
      fail: (err) => {
        if (err && err.errMsg && err.errMsg.indexOf('cancel') > -1) return;
        wx.showToast({ title: '拨号失败，请稍后重试', icon: 'none' });
      },
    });
  },

  copyPhone() {
    wx.setClipboardData({
      data: SERVICE_PHONE,
      success: () => {
        wx.showToast({ title: '客服电话已复制', icon: 'success' });
      },
    });
  },

  goLink(e) {
    const url = e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
  },

  goAI() {
    wx.navigateTo({ url: '/pages/ai/ai' });
  },

  askQuestion(e) {
    const question = e.currentTarget.dataset.question;
    wx.navigateTo({ url: `/pages/ai/ai?question=${encodeURIComponent(question)}` });
  },

  onShareAppMessage() {
    return {
      title: '糖康智护 - 客服中心',
      path: '/pages/service/service',
    };
  },
});
