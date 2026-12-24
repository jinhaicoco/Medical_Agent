/**
 * 糖康智护 - 运动管理页面逻辑
 * 功能：微信运动步数同步、手动添加运动、运动建议推荐
 * 根据血糖数据智能推荐运动方案
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const member = require('../../utils/member');
const api = require('../../utils/api');

Page({
  data: {
    currentDate: '',
    // 今日步数
    todaySteps: 0,
    stepGoal: 8000,
    stepsPercent: 0,
    werunAuthorized: false,
    // 近7天步数
    weekSteps: [],
    // 表单数据
    formData: {
      typeIndex: 0,
      duration: '',
      intensity: 'medium',
    },
    // 运动类型选项
    exerciseTypes: ['快走', '慢跑', '游泳', '太极拳', '瑜伽', '骑车', '散步', '广场舞', '力量训练', '其他'],
    // 运动建议
    exerciseAdvice: null,
    // 运动历史
    exerciseHistory: [],
    // 今日运动汇总（后端 /sport/summary）
    todaySummary: null,
    saving: false,
    elderMode: false,
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad: function () {
    this.setData({
      currentDate: this.getFormattedDate(),
      elderMode: app.globalData.elderMode,
    });
    this.checkWeRunAuth();
    this.loadExerciseTypes();
    this.loadExerciseHistory();
    this.loadExerciseAdvice();
    this.loadExerciseSummary();
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow: function () {
    this.setData({ elderMode: app.globalData.elderMode });
    this.getWeRunData();
    // 从登录页返回后重新加载（已登录时走后端）
    if (api.isLoggedIn()) {
      this.loadExerciseTypes();
      this.loadExerciseHistory();
      this.loadExerciseAdvice();
      this.loadExerciseSummary();
    }
  },

  /** 从后端加载运动项目列表（/sport/exercises） */
  loadExerciseTypes: async function () {
    if (!api.isLoggedIn()) return;
    try {
      const res = await api.searchExercises('');
      const names = [];
      (res.items || []).forEach((item) => {
        const name = String(item.exercise_name || '').trim();
        if (name && names.indexOf(name) === -1) names.push(name);
      });
      if (names.length > 0 && names.indexOf('其他') === -1) names.push('其他');
      if (names.length > 0) {
        this.setData({ exerciseTypes: names });
      }
    } catch (error) {
      console.warn('加载后端运动项目失败，使用默认列表:', error);
    }
  },

  /** 加载今日运动汇总（/sport/summary） */
  loadExerciseSummary: async function () {
    if (!api.isLoggedIn()) {
      this.setData({ todaySummary: null });
      return;
    }
    try {
      const res = await api.sportSummary();
      const today = util.getCurrentDate();
      const row = (res.items || []).find(
        (item) => String(item.stat_date || '').slice(0, 10) === today
      );
      this.setData({
        todaySummary: row
          ? {
              minutes: Number(row.total_min) || 0,
              calories: Math.round(Number(row.total_calorie) || 0),
              count: Number(row.record_count) || 0,
            }
          : null,
      });
    } catch (error) {
      console.warn('加载后端运动汇总失败:', error);
    }
  },

  /**
   * 格式化当前日期
   */
  getFormattedDate: function () {
    const now = new Date();
    const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
    return `${now.getMonth() + 1}月${now.getDate()}日 星期${weekDays[now.getDay()]}`;
  },

  // ============ 微信运动步数 ============

  /**
   * 检查微信运动授权状态
   */
  checkWeRunAuth: function () {
    const that = this;
    wx.getSetting({
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        if (res.authSetting['scope.werun']) {
          that.setData({ werunAuthorized: true });
          that.getWeRunData();
        }
      },
    });
  },

  /**
   * 授权微信运动
   */
  authorizeWeRun: function () {
    const that = this;
    wx.authorize({
      scope: 'scope.werun',
      /**
       * 接口调用成功的回调函数
       *
       * @returns {void} 无返回值
       */
      success: () => {
        that.setData({ werunAuthorized: true });
        that.getWeRunData();
        util.showToast('授权成功', 'success');
      },
      /**
       * 接口调用失败的回调函数
       *
       * @returns {void} 无返回值
       */
      fail: () => {
        // 引导用户去设置页开启
        wx.showModal({
          title: '需要微信运动权限',
          content: '请在设置中开启微信运动权限，以便我们获取您的步数数据',
          confirmText: '去设置',
          /**
           * 接口调用成功的回调函数
           *
           * @param {Object} res 接口返回结果
           * @returns {void} 无返回值
           */
          success: (res) => {
            if (res.confirm) {
              wx.openSetting();
            }
          },
        });
      },
    });
  },

  /**
   * 获取微信运动数据（今日步数和近7天步数）
   */
  getWeRunData: async function () {
    const that = this;
    if (!that.data.werunAuthorized) return;

    // 已登录：先同步后端步数汇总（/sport/werun），有记录则直接展示
    if (api.isLoggedIn()) {
      try {
        const res = await api.syncWeRun();
        const remoteSteps = Number(res.today_steps) || 0;
        const weekList = Array.isArray(res.week_steps) ? res.week_steps : [];
        const hasRemote = remoteSteps > 0 || weekList.some((item) => Number(item.steps) > 0);
        if (hasRemote) {
          that.applyRemoteSteps(res);
          return;
        }
      } catch (error) {
        console.warn('同步后端微信运动步数失败，继续使用本地演示数据:', error);
      }
    }

    wx.getWeRunData({
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        // 微信运动数据是加密的，需要在云函数中解密
        // 此处使用模拟数据演示流程
        // 实际开发需要调用云函数解密 encryptedData
        const mockTodaySteps = Math.floor(Math.random() * 5000) + 3000;
        const percent = Math.min(100, Math.round((mockTodaySteps / that.data.stepGoal) * 100));

        that.setData({
          todaySteps: mockTodaySteps,
          stepsPercent: percent,
        });

        // 生成近7天模拟步数
        that.generateWeekSteps();
      },
      /**
       * 接口调用失败的回调函数
       *
       * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
       * @returns {void} 无返回值
       */
      fail: (err) => {
        console.error('获取微信运动数据失败:', err);
        // 使用本地缓存的步数
        const cachedSteps = wx.getStorageSync('todaySteps') || 0;
        that.setData({
          todaySteps: cachedSteps,
          stepsPercent: Math.min(100, Math.round((cachedSteps / that.data.stepGoal) * 100)),
        });
        that.generateWeekSteps();
      },
    });
  },

  /** 应用后端 /sport/werun 返回的今日与近 7 天步数 */
  applyRemoteSteps: function (res) {
    const todaySteps = Number(res.today_steps) || 0;
    const goal = this.data.stepGoal || 8000;
    const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
    const weekSteps = (res.week_steps || []).map((item) => {
      const d = new Date(Number(item.timestamp) * 1000);
      const steps = Number(item.steps) || 0;
      return {
        date: util.formatDate(d),
        dayOfWeek: weekDays[d.getDay()],
        steps,
        displaySteps: steps >= 1000 ? `${(steps / 1000).toFixed(1)}k` : String(steps),
        percent: Math.min(100, Math.round((steps / goal) * 100)),
      };
    });
    this.setData({
      todaySteps,
      stepsPercent: Math.min(100, Math.round((todaySteps / goal) * 100)),
      weekSteps,
    });
  },

  /**
   * 生成近7天步数柱状图数据
   */
  generateWeekSteps: function () {
    const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
    const today = new Date();
    const weekSteps = [];

    // 从本地缓存加载历史步数
    const cachedWeekSteps = wx.getStorageSync('weekSteps') || {};

    for (let i = 6; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(d.getDate() - i);
      const dateStr = util.formatDate(d);
      const steps = cachedWeekSteps[dateStr] || Math.floor(Math.random() * 8000) + 2000;

      // 步数显示文本（WXML不支持.toFixed()，在此预计算）
      const displaySteps = steps >= 1000
        ? (steps / 1000).toFixed(1) + 'k'
        : String(steps);

      weekSteps.push({
        date: dateStr,
        dayOfWeek: weekDays[d.getDay()],
        steps: steps,
        displaySteps: displaySteps,
        percent: Math.min(100, Math.round((steps / this.data.stepGoal) * 100)),
      });
    }

    this.setData({ weekSteps });
  },

  // ============ 手动记录运动 ============

  /**
   * 选择运动类型
   */
  onTypeChange: function (e) {
    this.setData({
      'formData.typeIndex': parseInt(e.detail.value),
    });
  },

  /**
   * 输入运动时长
   */
  onDurationInput: function (e) {
    this.setData({
      'formData.duration': e.detail.value,
    });
  },

  /**
   * 选择运动强度
   */
  selectIntensity: function (e) {
    this.setData({
      'formData.intensity': e.currentTarget.dataset.value,
    });
  },

  /**
   * 保存运动记录
   */
  saveExercise: async function () {
    const that = this;
    if (this.data.saving) return;
    const { typeIndex, duration, intensity } = this.data.formData;

    // 表单校验
    if (!duration || parseInt(duration) <= 0) {
      util.showToast('请输入有效的运动时长');
      return;
    }
    this.setData({ saving: true });

    // 计算消耗卡路里（粗略估算）
    // 不同强度的MET值：低=3，中=5，高=8
    const metValues = { low: 3, medium: 5, high: 8 };
    const met = metValues[intensity] || 5;
    const weight = 65; // 默认体重65kg
    const calories = Math.round((met * weight * parseInt(duration)) / 60);

    const intensityLabels = { low: '轻度', medium: '中等', high: '剧烈' };
    const record = {
      type: this.data.exerciseTypes[typeIndex],
      duration: parseInt(duration),
      intensity,
      intensityLabel: intensityLabels[intensity],
      calories,
      date: util.getCurrentDate(),
      time: util.getCurrentTime(),
    };

    let remoteSaved = false;
    let remoteError = null;

    // 已登录：写入后端 /sport/add
    if (api.isLoggedIn()) {
      try {
        await api.addSport({
          sport_type: record.type,
          duration_min: record.duration,
          intensity: record.intensity,
        });
        remoteSaved = true;
      } catch (error) {
        remoteError = error;
        console.warn('保存运动记录到后端失败:', error);
      }
    }

    if (remoteError && [400, 422].includes(remoteError.statusCode)) {
      that.setData({ saving: false });
      util.showToast(remoteError.message || '运动记录保存失败，请检查输入', 'none');
      return;
    }

    if (!remoteSaved) {
      try {
        const db = localDb.database();
        await db.collection('exercise_records').add({
          data: {
            ...record,
            createTime: db.serverDate(),
          },
        });
      } catch (error) {
        console.error('保存失败:', error);
      }

      // 更新本地历史（后端已保存时列表以 /sport/list 为准）
      const history = [record, ...this.data.exerciseHistory].slice(0, 20);
      that.setData({ exerciseHistory: history });
      wx.setStorageSync('exerciseHistory', history);
    }

    member.addGrowth({ title: '记录运动', points: 15 });
    if (remoteError) {
      util.showToast('未同步后端，已保存到本机', 'none');
    } else {
      util.showToast('运动记录保存成功', 'success');
    }

    that.setData({ 'formData.duration': '', saving: false });

    if (remoteSaved) {
      that.loadExerciseHistory();
      that.loadExerciseSummary();
    }

    // 更新运动建议
    that.loadExerciseAdvice();
  },

  // ============ 运动建议 ============

  /**
   * 根据血糖水平加载运动建议
   */
  loadExerciseAdvice: async function () {
    const that = this;
    try {
      // 已登录：从后端取最近 10 条血糖；未登录：用本地集合
      let values = [];
      if (api.isLoggedIn()) {
        const res = await api.listGlucose({ page: 1, page_size: 10 });
        values = (res.items || res.data || [])
          .map((item) => Number(api.toBloodRecord(item).value))
          .filter((value) => !isNaN(value));
      } else {
        const db = localDb.database();
        const result = await db
          .collection('blood_sugar')
          .orderBy('createTime', 'desc')
          .limit(10)
          .get();
        values = (result.data || []).map((r) => Number(r.value)).filter((v) => !isNaN(v));
      }

      let avgBloodSugar = 6.5; // 默认值
      if (values.length > 0) {
        avgBloodSugar = values.reduce((a, b) => a + b, 0) / values.length;
      }

      const advice = util.recommendExercise(avgBloodSugar);
      that.setData({ exerciseAdvice: advice });
    } catch (error) {
      // 使用默认建议
      that.setData({
        exerciseAdvice: {
          level: 'normal',
          title: '血糖正常，可进行常规运动',
          suggestion: '保持规律运动习惯，每周至少150分钟中等强度运动',
          exercises: [
            { name: '快走', duration: 40, intensity: '中' },
            { name: '慢跑', duration: 30, intensity: '中' },
            { name: '游泳', duration: 30, intensity: '中' },
          ],
        },
      });
    }
  },

  /** 编辑运动时长（PUT /sport/update/{id}；本地记录修改本地缓存） */
  editExerciseRecord: function (e) {
    const recordId = e.currentTarget.dataset.id;
    const record = (this.data.exerciseHistory || []).find(
      (item) => String(item._id) === String(recordId)
    );
    if (!record) return;

    wx.showModal({
      title: '修改运动时长（分钟）',
      editable: true,
      content: String(record.duration || ''),
      placeholderText: '请输入 1-1440 的整数',
      confirmText: '保存',
      confirmColor: '#3A7BFF',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        const duration = Number(String(res.content || '').trim());
        if (!Number.isInteger(duration) || duration < 1 || duration > 1440) {
          util.showToast('请输入 1~1440 的整数分钟', 'none');
          return;
        }
        if (duration === Number(record.duration)) return;

        try {
          if (record._remote && api.isLoggedIn() && /^remote_sport_\d+$/.test(String(recordId))) {
            const remoteId = String(recordId).replace('remote_sport_', '');
            await api.updateSport(remoteId, { duration_min: duration });
            await this.loadExerciseHistory();
            this.loadExerciseSummary();
          } else {
            const nextHistory = (this.data.exerciseHistory || []).map((item) =>
              String(item._id) === String(recordId) ? { ...item, duration } : item
            );
            this.setData({ exerciseHistory: nextHistory });
            wx.setStorageSync('exerciseHistory', nextHistory);
          }
          util.showToast('修改成功', 'success');
        } catch (error) {
          util.showToast((error && error.message) || '修改失败，请重试', 'none');
        }
      },
    });
  },

  /** 删除运动记录（DELETE /sport/delete/{id}；本地记录修改本地缓存） */
  deleteExerciseRecord: function (e) {
    const recordId = e.currentTarget.dataset.id;
    const record = (this.data.exerciseHistory || []).find(
      (item) => String(item._id) === String(recordId)
    );
    if (!record) return;

    wx.showModal({
      title: '删除运动记录',
      content: `确定删除这条「${record.type || '运动'}」记录吗？`,
      confirmText: '删除',
      confirmColor: '#E5484D',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        try {
          if (record._remote && api.isLoggedIn() && /^remote_sport_\d+$/.test(String(recordId))) {
            const remoteId = String(recordId).replace('remote_sport_', '');
            await api.deleteSport(remoteId);
            await this.loadExerciseHistory();
            this.loadExerciseSummary();
          } else {
            try {
              const db = localDb.database();
              await db.collection('exercise_records').doc(recordId).remove();
            } catch (error) {
              // 本地集合删除失败时继续清理本地缓存
            }
            const nextHistory = (this.data.exerciseHistory || []).filter(
              (item) => String(item._id) !== String(recordId)
            );
            this.setData({ exerciseHistory: nextHistory });
            wx.setStorageSync('exerciseHistory', nextHistory);
          }
          util.showToast('已删除', 'success');
        } catch (error) {
          util.showToast((error && error.message) || '删除失败，请重试', 'none');
        }
      },
    });
  },

  /**
   * 加载运动历史
   */
  loadExerciseHistory: async function () {
    const that = this;

    if (api.isLoggedIn()) {
      try {
        const res = await api.listSport({ page: 1, page_size: 20 });
        const records = (res.items || res.data || []).map(api.toExerciseRecord);
        that.setData({ exerciseHistory: records });
        return;
      } catch (error) {
        console.warn('加载后端运动记录失败，继续使用本地数据:', error);
      }
    }

    try {
      const db = localDb.database();
      const result = await db
        .collection('exercise_records')
        .orderBy('createTime', 'desc')
        .limit(20)
        .get();

      if (result.data && result.data.length > 0) {
        that.setData({ exerciseHistory: result.data });
      } else {
        const local = wx.getStorageSync('exerciseHistory') || [];
        that.setData({ exerciseHistory: local });
      }
    } catch (error) {
      const local = wx.getStorageSync('exerciseHistory') || [];
      that.setData({ exerciseHistory: local });
    }
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 运动健康管理',
      path: '/pages/sport/sport',
    };
  },
});
