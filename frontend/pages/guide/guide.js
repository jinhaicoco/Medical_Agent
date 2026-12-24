/**
 * 「使用引导」页面逻辑（JS）。
 */

Page({
  data: {
    steps: [
      {
        icon: '🩸',
        title: '记录血糖',
        desc: '选择测量时段，输入血糖值并保存。建议同时记录饮食和用药情况，方便复诊时查看。',
        route: '/pages/blood/blood',
        action: '去记录血糖',
      },
      {
        icon: '💊',
        title: '设置用药提醒',
        desc: '添加药品名称、剂量和服药时间，按时打卡，减少漏服。',
        route: '/pages/medicine/medicine',
        action: '设置用药提醒',
      },
      {
        icon: '🥗',
        title: '分析饮食',
        desc: '手动录入或拍照识别食物，查看热量、碳水与升糖分析，调整每一餐的搭配。',
        route: '/pages/diet/diet',
        action: '开始饮食分析',
      },
      {
        icon: '🏃',
        title: '记录运动',
        desc: '同步微信步数或手动添加运动，查看运动消耗和控糖建议。',
        route: '/pages/sport/sport',
        action: '记录运动',
      },
      {
        icon: '📊',
        title: '查看健康报告',
        desc: '日报、周报、月报汇总血糖、运动、用药和饮食情况，生成综合健康评分。',
        route: '/pages/report/report',
        action: '查看报告',
      },
      {
        icon: '👨‍👩‍👧',
        title: '连接亲友',
        desc: '添加家属并设置共享权限，让家人及时了解您的健康状态，遇到异常时及时提醒。',
        route: '/pages/family/family',
        action: '连接亲友',
      },
    ],
    shortcuts: [
      { icon: '🔔', title: '消息中心', route: '/pages/notice/notice' },
      { icon: '⭐', title: '我的收藏', route: '/pages/favorites/favorites' },
      { icon: '📁', title: '健康档案', route: '/pages/record/record' },
      { icon: '🎯', title: '健康计划', route: '/pages/plan/plan' },
    ],
  },

  /**
   * 跳转到步数页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  goStep(e) {
    const route = e.currentTarget.dataset.route;
    if (!route) return;
    wx.navigateTo({ url: route });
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
   * 跳转到文章页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goArticle() {
    wx.navigateTo({ url: '/pages/science/science' });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护使用指南',
      path: '/pages/guide/guide',
    };
  },
});
