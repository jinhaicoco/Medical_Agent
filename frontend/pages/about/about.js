/**
 * 「关于我们」页面逻辑（JS）。
 */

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

  /**
   * 跳转到用户协议页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  goAgreement(e) {
    const type = e.currentTarget.dataset.type;
    wx.navigateTo({ url: `/pages/agreement/agreement?type=${type}` });
  },

  /**
   * 跳转到帮助中心页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goHelp() {
    wx.navigateTo({ url: '/pages/help/help' });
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
   * 校验更新
   *
   * @returns {Object} 封装后的结果对象
   */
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

  /**
   * 复制版权
   *
   * @returns {Object} 封装后的结果对象
   */
  copyCopyright() {
    wx.setClipboardData({
      data: '糖康智护 · 糖尿病健康管理助手',
      /**
       * 接口调用成功的回调函数
       *
       * @returns {void} 无返回值
       */
      success: () => wx.showToast({ title: '已复制', icon: 'success' }),
    });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 您的糖尿病健康管理助手',
      path: '/pages/about/about',
    };
  },
});
