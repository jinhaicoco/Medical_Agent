Page({
  data: {
    version: '1.0.0',
    buildDate: '2026-12-01',
    features: [
      { icon: '🩸', title: '血糖管理', desc: '记录、趋势图与达标率分析' },
      { icon: '💊', title: '用药提醒', desc: '按时提醒，打卡不漏服' },
      { icon: '🥗', title: '饮食分析', desc: '热量、碳水与升糖评估' },
      { icon: '🏃', title: '运动记录', desc: '步数同步与运动建议' },
      { icon: '🤖', title: '糖宝 AI', desc: '7×24 小时健康问答' },
      { icon: '👨‍👩‍👧', title: '亲友关怀', desc: '远程了解家人健康状态' },
    ],
    milestones: [
      { version: 'v1.0.0', date: '2026-12-01', desc: '健康档案、报告与亲友关怀页面完善' },
      { version: 'v0.9.0', date: '2026-10-18', desc: '新增糖宝 AI 与科普专区' },
      { version: 'v0.8.0', date: '2026-09-06', desc: '血糖、饮食、运动、用药模块上线' },
    ],
  },

  goAgreement(e) {
    const type = e.currentTarget.dataset.type;
    wx.navigateTo({ url: `/pages/agreement/agreement?type=${type}` });
  },

  goHelp() {
    wx.navigateTo({ url: '/pages/help/help' });
  },

  goService() {
    wx.navigateTo({ url: '/pages/service/service' });
  },

  goFeedback() {
    wx.navigateTo({ url: '/pages/feedback/feedback' });
  },

  checkUpdate() {
    wx.showLoading({ title: '检查中...' });
    setTimeout(() => {
      wx.hideLoading();
      wx.showModal({
        title: '检查更新',
        content: `当前已是最新版本 v${this.data.version}`,
        showCancel: false,
        confirmText: '知道了',
        confirmColor: '#3A7BFF',
      });
    }, 600);
  },

  copyCopyright() {
    wx.setClipboardData({
      data: '糖康智护 · 糖尿病健康管理助手',
      success: () => wx.showToast({ title: '已复制', icon: 'success' }),
    });
  },

  onShareAppMessage() {
    return {
      title: '糖康智护 - 您的糖尿病健康管理助手',
      path: '/pages/about/about',
    };
  },
});
