/**
 * 「用药计划」页面逻辑（JS）。
 */

const api = require('../../utils/api');

const DEFAULT_PLAN = {
  fastingMin: '4.4',
  fastingMax: '7.0',
  postMealMax: '10.0',
  stepsGoal: '8000',
  exerciseMinutes: '30',
  waterCups: '8',
};

Page({
  data: {
    plan: { ...DEFAULT_PLAN },
    savedAt: '',
    saving: false,
    actions: [
      { icon: '🩸', title: '记录一次血糖', desc: '空腹、餐后或睡前均可', route: '/pages/blood/blood' },
      { icon: '💊', title: '完成用药打卡', desc: '按计划服药并记录', route: '/pages/medicine/medicine' },
      { icon: '🥗', title: '记录一餐饮食', desc: '看看这一餐的升糖情况', route: '/pages/diet/diet' },
      { icon: '🏃', title: '完成今日运动', desc: '餐后快走 20 分钟也很棒', route: '/pages/sport/sport' },
    ],
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    const saved = wx.getStorageSync('healthPlan');
    if (saved) {
      this.setData({
        plan: { ...DEFAULT_PLAN, ...saved.plan },
        savedAt: saved.savedAt || '',
      });
    }
    this.loadRemotePlan();
  },

  /**
   * 加载远程计划
   *
   * @returns {Promise<void>} 无返回值；加载后写入页面计划数据
   */
  async loadRemotePlan() {
    if (!api.isLoggedIn()) return;
    try {
      const [profile, goalRes] = await Promise.all([
        api.getProfile(),
        api.listHealthGoals().catch(() => ({ items: [] })),
      ]);
      const goal = (goalRes.items || []).find(
        (item) => Number(item.goal_type) === 3 && Number(item.status) === 1
      );

      const plan = { ...this.data.plan };
      if (profile.target_glucose_min !== null && profile.target_glucose_min !== undefined) {
        plan.fastingMin = String(profile.target_glucose_min);
      }
      if (profile.fasting_target_max !== null && profile.fasting_target_max !== undefined) {
        plan.fastingMax = String(profile.fasting_target_max);
      } else if (
        profile.target_glucose_max !== null &&
        profile.target_glucose_max !== undefined
      ) {
        plan.fastingMax = String(profile.target_glucose_max);
      }
      if (
        profile.postprandial_target_max !== null &&
        profile.postprandial_target_max !== undefined
      ) {
        plan.postMealMax = String(profile.postprandial_target_max);
      }
      if (goal && goal.target_value) {
        plan.stepsGoal = String(Math.round(Number(goal.target_value)));
      }

      this.setData({ plan });
      if (goal && goal.updated_at) {
        this.setData({ savedAt: String(goal.updated_at).replace('T', ' ').slice(0, 16) });
      }
    } catch (error) {
      console.warn('加载后端健康计划失败，继续使用本地缓存:', error);
    }
  },

  /**
   * 处理计划输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onPlanInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`plan.${field}`]: e.detail.value });
  },

  /**
   * 持久化计划
   *
   * @param {*} plan 计划
   * @param {number} savedAt 保存时间戳（毫秒）
   * @returns {Promise<void>} 无返回值；远程失败时回退本地缓存
   */
  async persistPlan(plan, savedAt) {
    wx.setStorageSync('healthPlan', { plan, savedAt });

    if (!api.isLoggedIn()) return;

    await api.updateProfile({
      target_glucose_min: Number(plan.fastingMin),
      fasting_target_max: Number(plan.fastingMax),
      postprandial_target_max: Number(plan.postMealMax),
    });

    const goalRes = await api.listHealthGoals();
    const goal = (goalRes.items || []).find(
      (item) => Number(item.goal_type) === 3 && Number(item.status) === 1
    );
    const steps = Number(plan.stepsGoal);
    if (goal) {
      if (Math.round(Number(goal.target_value)) !== Math.round(steps)) {
        await api.updateHealthGoal(goal.id, { target_value: steps });
      }
    } else {
      await api.createHealthGoal({
        goal_type: 3,
        target_value: steps,
        unit: '步',
        remark: '健康计划每日步数目标',
      });
    }
  },

  /**
   * 保存计划
   *
   * @returns {Promise<void>} 无返回值；保存成功后给出提示
   */
  async savePlan() {
    if (this.data.saving) return;
    const plan = this.data.plan;
    const numericFields = ['fastingMin', 'fastingMax', 'postMealMax', 'stepsGoal', 'exerciseMinutes', 'waterCups'];
    const invalid = numericFields.some((field) => !plan[field] || Number(plan[field]) <= 0);

    if (invalid) {
      wx.showToast({ title: '请填写完整的计划目标', icon: 'none' });
      return;
    }
    if (Number(plan.fastingMin) >= Number(plan.fastingMax)) {
      wx.showToast({ title: '空腹血糖下限应小于上限', icon: 'none' });
      return;
    }

    const now = new Date();
    const savedAt = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;

    this.setData({ saving: true });
    try {
      await this.persistPlan(plan, savedAt);
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '同步失败，已保存到本机', icon: 'none' });
      this.setData({ savedAt, saving: false });
      return;
    }
    this.setData({ savedAt, saving: false });
    wx.showToast({ title: '健康计划已保存', icon: 'success' });
  },

  /**
   * 重置计划
   *
   * @returns {void} 无返回值
   */
  resetPlan() {
    wx.showModal({
      title: '恢复默认目标',
      content: '将把各项健康目标恢复为推荐值，已保存的记录不会受到影响。',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        const plan = { ...DEFAULT_PLAN };
        this.setData({ plan });
        try {
          await this.persistPlan(plan, '');
          this.setData({ savedAt: '' });
          wx.showToast({ title: '已恢复默认', icon: 'success' });
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '同步失败，已恢复本机默认值', icon: 'none' });
        }
      },
    });
  },

  /**
   * 跳转到指定页面
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  goPage(e) {
    const route = e.currentTarget.dataset.route;
    if (route) wx.navigateTo({ url: route });
  },

  /**
   * 跳转到报告页面
   *
   * @returns {void} 无返回值
   */
  goReport() {
    wx.navigateTo({ url: '/pages/report/report' });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '我的控糖健康计划',
      path: '/pages/plan/plan',
    };
  },
});
