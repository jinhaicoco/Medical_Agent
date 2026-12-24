/**
 * 糖康智护 - 健康报告页面逻辑
 * 功能：汇总血糖/运动/用药数据生成日报、周报、月报
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const api = require('../../utils/api');

Page({
  data: {
    reportType: 'day',
    periodText: '今日',
    reportDate: '',
    healthScore: 0,
    scoreComment: '',
    avgBloodSugar: 0,
    complianceRate: 0,
    measureCount: 0,
    exerciseCount: 0,
    totalDuration: 0,
    totalCalories: 0,
    medComplianceRate: 0,
    totalMedsCount: 0,
    takenMedsCount: 0,
    generateTime: '',
    dietAdvice: '',
    elderMode: false,
    // 云端报告（/report/generate、/report/latest、/report/{id}）
    cloudReport: null,
    cloudReports: [],
    cloudLoading: false,
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad: function () {
    this.setData({ elderMode: app.globalData.elderMode });
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow: function () {
    this.setData({ elderMode: app.globalData.elderMode });
    // 每次进入页面按当前类型重新汇总（登录态变化后也能切换数据源）
    this.generateReport(this.data.reportType || 'day');
  },

  /**
   * 切换日报 / 周报 / 月报
   */
  switchReport: function (e) {
    const type = e.currentTarget.dataset.type;
    if (type === this.data.reportType) return;
    this.generateReport(type);
  },

  /**
   * 生成报告
   */
  generateReport: async function (type) {
    const labels = {
      day: { text: '今日', title: '今日健康报告' },
      week: { text: '本周', title: '本周健康报告' },
      month: { text: '本月', title: '本月健康报告' },
    };
    const label = labels[type] || labels.day;

    let reportDate = util.getCurrentDate();
    if (type === 'week') {
      const range = util.getCurrentWeekRange();
      reportDate = `${range.start} ~ ${range.end}`;
    } else if (type === 'month') {
      const range = util.getCurrentMonthRange();
      reportDate = `${range.start} ~ ${range.end}`;
    }

    const now = new Date();
    const generateTime = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;

    this.setData({
      reportType: type,
      periodText: label.text,
      reportDate,
      generateTime,
    });

    wx.showLoading({ title: '生成报告...' });

    const [blood, exercise, medication] = await Promise.all([
      this.loadBloodSugarData(type),
      this.loadExerciseData(type),
      this.loadMedicationData(),
    ]);

    const bloodScore = Math.min(40, (blood.complianceRate / 100) * 40);
    const exerciseScore = Math.min(30, (Math.min(exercise.count, 7) / 7) * 30);
    const medicationScore = Math.min(30, (medication.adherence / 100) * 30);
    const healthScore = Math.round(bloodScore + exerciseScore + medicationScore);
    const hasData = blood.count > 0 || exercise.count > 0 || medication.totalToday > 0;

    let scoreComment = '';
    if (!hasData) {
      scoreComment = '暂无足够的健康数据，先记录一次血糖吧';
    } else if (healthScore >= 80) {
      scoreComment = '健康状况良好，请继续保持！';
    } else if (healthScore >= 60) {
      scoreComment = '健康状况一般，还有提升空间哦～';
    } else {
      scoreComment = '需要更多关注健康管理，一起加油！';
    }

    let dietAdvice = '';
    if (blood.count === 0) {
      dietAdvice = '暂无血糖数据。建议开始记录血糖，以便为您提供个性化的饮食建议。';
    } else if (blood.avg > 8) {
      dietAdvice = '近期平均血糖偏高，建议减少高 GI 食物，增加蔬菜比例，控制主食分量，并遵循“先菜后肉再主食”的进餐顺序。';
    } else if (blood.avg > 0) {
      dietAdvice = '血糖控制较平稳。建议保持当前饮食习惯，注意营养均衡，适当补充优质蛋白和膳食纤维。';
    } else {
      dietAdvice = '数据暂时不足，继续记录饮食和血糖，报告会越来越准确。';
    }

    // 已登录：周报/月报同步生成云端报告（/report/generate）
    let cloudReport = null;
    if (api.isLoggedIn() && (type === 'week' || type === 'month')) {
      try {
        const range = this.getRange(type);
        cloudReport = await api.generateReport({
          report_type: type === 'week' ? 1 : 2,
          start_date: range.start,
          end_date: range.end,
        });
      } catch (error) {
        console.warn('生成云端报告失败，使用本地汇总:', error);
      }
    }

    // 云端报告字段优先，缺失时回退本地汇总
    const cloud = cloudReport && typeof cloudReport === 'object' ? cloudReport : null;
    const cloudScore = cloud && cloud.health_score !== null && cloud.health_score !== undefined
      ? Number(cloud.health_score)
      : null;
    const finalHealthScore = cloudScore !== null ? cloudScore : (hasData ? healthScore : null);
    const finalAvg = cloud && cloud.glucose_avg !== null && cloud.glucose_avg !== undefined
      ? Number(cloud.glucose_avg)
      : (blood.count > 0 ? blood.avg : '--');
    const finalCompliance = cloud && cloud.normal_rate !== null && cloud.normal_rate !== undefined
      ? Number(cloud.normal_rate)
      : blood.complianceRate;
    const finalMeasureCount = cloud && cloud.record_count !== null && cloud.record_count !== undefined
      ? Number(cloud.record_count)
      : blood.count;
    const finalDuration = cloud && cloud.exercise_total_min !== null && cloud.exercise_total_min !== undefined
      ? Number(cloud.exercise_total_min)
      : exercise.totalDuration;
    const finalCalories = cloud && cloud.exercise_total_calorie !== null && cloud.exercise_total_calorie !== undefined
      ? Number(cloud.exercise_total_calorie)
      : exercise.totalCalories;
    const finalAdherence = cloud && cloud.medication_adherence !== null && cloud.medication_adherence !== undefined
      ? Number(cloud.medication_adherence)
      : medication.adherence;
    const finalDietAdvice = cloud && cloud.suggestion ? String(cloud.suggestion) : dietAdvice;
    let finalScoreComment = scoreComment;
    if (cloudScore !== null) {
      if (cloudScore >= 80) finalScoreComment = '云端评估：健康状况良好，请继续保持！';
      else if (cloudScore >= 60) finalScoreComment = '云端评估：健康状况一般，还有提升空间哦～';
      else finalScoreComment = '云端评估：需要更多关注健康管理，一起加油！';
    }

    this.setData({
      healthScore: finalHealthScore,
      scoreComment: finalScoreComment,
      avgBloodSugar: finalAvg,
      complianceRate: finalCompliance,
      measureCount: finalMeasureCount,
      exerciseCount: exercise.count,
      totalDuration: finalDuration,
      totalCalories: finalCalories,
      medComplianceRate: finalAdherence,
      totalMedsCount: medication.total,
      takenMedsCount: medication.takenToday,
      dietAdvice: finalDietAdvice,
      cloudReport: cloud,
    });

    wx.hideLoading();
    wx.setNavigationBarTitle({ title: label.title });

    // 刷新云端历史报告列表（/report/latest）
    if (api.isLoggedIn()) {
      this.loadCloudReports();
    } else {
      this.setData({ cloudReports: [] });
    }
  },

  /** 归一化云端报告用于列表展示 */
  normalizeCloudReport: function (item) {
    const reportType = Number(item.report_type) === 2 ? '月报' : '周报';
    return {
      id: item.id,
      typeName: reportType,
      period: `${item.period_start || ''} ~ ${item.period_end || ''}`,
      score: item.health_score !== null && item.health_score !== undefined ? Number(item.health_score) : '--',
      normalRate: item.normal_rate !== null && item.normal_rate !== undefined ? Number(item.normal_rate) : 0,
      adherence: item.medication_adherence !== null && item.medication_adherence !== undefined
        ? Number(item.medication_adherence)
        : 0,
      exerciseMin: Number(item.exercise_total_min) || 0,
      generatedAt: String(item.generated_at || '').replace('T', ' ').slice(0, 16),
      suggestion: item.suggestion || '',
      raw: item,
    };
  },

  /** 拉取最近云端报告（/report/latest） */
  loadCloudReports: async function () {
    if (!api.isLoggedIn()) return;
    this.setData({ cloudLoading: true });
    try {
      const res = await api.latestReport();
      const items = (res.items || []).map((item) => this.normalizeCloudReport(item));
      this.setData({ cloudReports: items, cloudLoading: false });
    } catch (error) {
      this.setData({ cloudLoading: false });
      console.warn('加载云端报告失败:', error);
    }
  },

  /** 查看云端报告详情（/report/{id}） */
  onViewCloudReport: async function (e) {
    const reportId = e.currentTarget.dataset.id;
    if (!reportId) return;
    try {
      wx.showLoading({ title: '加载中...' });
      const detail = await api.getReport(reportId);
      wx.hideLoading();
      const item = this.normalizeCloudReport(detail);
      const content = [
        `统计周期：${item.period}`,
        `健康评分：${item.score}`,
        `血糖达标率：${item.normalRate}%`,
        `用药依从率：${item.adherence}%`,
        `运动时长：${item.exerciseMin} 分钟`,
        '',
        item.suggestion || '暂无建议',
      ].join('\n');
      wx.showModal({
        title: `${item.typeName}健康报告`,
        content,
        showCancel: false,
        confirmText: '知道了',
        confirmColor: '#3A7BFF',
      });
    } catch (error) {
      wx.hideLoading();
      wx.showToast({ title: (error && error.message) || '加载报告失败', icon: 'none' });
    }
  },

  /**
   * 时间范围
   */
  getRange: function (type) {
    if (type === 'week') return util.getCurrentWeekRange();
    if (type === 'month') return util.getCurrentMonthRange();
    return { start: util.getCurrentDate(), end: util.getCurrentDate() };
  },

  /**
   * 血糖数据（云端优先，失败时使用本地缓存）
   */
  loadBloodSugarData: async function (type) {
    const range = this.getRange(type);

    try {
      let records = [];
      if (api.isLoggedIn()) {
        records = await api.fetchGlucoseRecords(range.start, range.end);
      } else {
        const db = localDb.database();
        const _ = db.command;
        const result = await db
          .collection('blood_sugar')
          .where({
            date: _.gte(range.start).and(_.lte(range.end)),
          })
          .get();
        records = result.data || [];
      }
      return this.summarizeBlood(records);
    } catch (error) {
      console.error('加载血糖数据失败，使用本地缓存:', error);
      let records = wx.getStorageSync('recentBloodRecords') || [];
      if (!Array.isArray(records)) records = [];
      records = records.filter(
        (item) => item.date >= range.start && item.date <= range.end
      );

      if (records.length === 0) {
        const latest = wx.getStorageSync('latestBloodSugar');
        if (latest && latest.value) {
          records = [{ ...latest, date: util.getCurrentDate() }];
        }
      }
      return this.summarizeBlood(records);
    }
  },

  /**
   * 汇总血液
   *
   * @param {Array} records 记录列表
   * @returns {Object} 血糖统计：平均血糖、达标率与记录条数
   */
  summarizeBlood: function (records) {
    const values = records.map((item) => Number(item.value)).filter((v) => !isNaN(v));
    const avg = values.length
      ? (values.reduce((sum, value) => sum + value, 0) / values.length).toFixed(1)
      : 0;
    return {
      avg,
      complianceRate: util.calculateComplianceRate(records),
      count: records.length,
    };
  },

  /**
   * 运动数据
   */
  loadExerciseData: async function (type) {
    const range = this.getRange(type);

    if (api.isLoggedIn()) {
      try {
        const records = [];
        let page = 1;
        while (page <= 50) {
          const res = await api.listSport({ page, page_size: 100 });
          const items = res.items || res.data || [];
          items.forEach((item) => records.push(api.toExerciseRecord(item)));
          if (items.length < 100 || records.length >= (Number(res.total) || 0)) break;
          page += 1;
        }
        const inRange = records.filter(
          (item) => item.date >= range.start && item.date <= range.end
        );
        return this.summarizeExercise(inRange);
      } catch (error) {
        console.warn('加载后端运动数据失败，使用本地缓存:', error);
      }
    }

    try {
      const db = localDb.database();
      const _ = db.command;
      const result = await db
        .collection('exercise_records')
        .where({
          date: _.gte(range.start).and(_.lte(range.end)),
        })
        .get();
      return this.summarizeExercise(result.data || []);
    } catch (error) {
      console.error('加载运动数据失败，使用本地缓存:', error);
      let records = wx.getStorageSync('exerciseHistory') || [];
      if (!Array.isArray(records)) records = [];
      records = records.filter(
        (item) => item.date >= range.start && item.date <= range.end
      );
      return this.summarizeExercise(records);
    }
  },

  /**
   * 汇总运动
   *
   * @param {Array} records 记录列表
   * @returns {Object} 运动汇总：次数、总时长与总消耗
   */
  summarizeExercise: function (records) {
    return {
      count: records.length,
      totalDuration: records.reduce((sum, item) => sum + (Number(item.duration) || 0), 0),
      totalCalories: records.reduce((sum, item) => sum + (Number(item.calories) || 0), 0),
    };
  },

  /**
   * 用药数据
   */
  loadMedicationData: async function () {
    // 已登录：今日服药任务 + 有效用药方案
    if (api.isLoggedIn()) {
      try {
        try {
          await api.generateMedicineLogs();
        } catch (error) {
          console.warn('生成今日服药任务失败:', error);
        }
        const [planRes, todayRes] = await Promise.all([
          api.listMedicinePlans({ include_stopped: false }),
          api.todayMedicine().catch(() => ({ items: [] })),
        ]);
        const activePlans = (planRes.data || planRes.items || []).filter(
          (plan) => Number(plan.status) === 1
        );
        // 只统计仍在服用的方案，已停药的方案今天残留的任务不计入
        const activeIds = {};
        activePlans.forEach((plan) => {
          activeIds[String(plan.id)] = true;
        });
        const items = (todayRes.items || []).filter(
          (item) => item.medication_id && activeIds[String(item.medication_id)]
        );
        const takenToday = items.filter((item) => Number(item.status) === 1).length;
        const totalToday = items.length;
        return {
          adherence: totalToday > 0 ? Math.round((takenToday / totalToday) * 100) : 0,
          total: activePlans.length,
          takenToday,
          totalToday,
        };
      } catch (error) {
        console.warn('加载后端用药数据失败，使用本地缓存:', error);
      }
    }

    let meds = [];

    try {
      const db = localDb.database();
      const result = await db.collection('medication').get();
      meds = result.data || [];
    } catch (error) {
      console.error('加载用药数据失败，使用本地缓存:', error);
      meds = wx.getStorageSync('medicines') || [];
    }

    const today = util.getCurrentDate();
    const takenRecords = wx.getStorageSync('takenRecords') || {};
    let takenToday = 0;
    let totalToday = 0;

    meds.forEach((med) => {
      const times = med.times || [];
      totalToday += times.length;
      times.forEach((time) => {
        const key = `${med._id}_${today}_${time}`;
        const legacyKey = `${med._id}_${today}`;
        if (takenRecords[key] || takenRecords[legacyKey]) takenToday++;
      });
    });

    return {
      adherence: totalToday > 0 ? Math.round((takenToday / totalToday) * 100) : 0,
      total: meds.length,
      takenToday,
      totalToday,
    };
  },

  /**
   * 分享报告
   *
   * @returns {void} 无返回值
   */
  shareReport: function () {
    wx.showShareMenu({ withShareTicket: true });
    wx.showToast({ title: '请点击右上角“…”分享', icon: 'none' });
  },

  /**
   * 保存图片
   *
   * @returns {void} 无返回值
   */
  saveAsImage: function () {
    wx.showLoading({ title: '正在生成图片...' });
    setTimeout(() => {
      wx.hideLoading();
      wx.showModal({
        title: '保存报告',
        content: '报告图片生成功能需要相册权限，当前版本可先使用右上角分享给家人。',
        showCancel: false,
        confirmText: '知道了',
        confirmColor: '#3A7BFF',
      });
    }, 800);
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage: function () {
    return {
      title: `糖康智护 - ${this.data.periodText}健康报告`,
      path: '/pages/report/report',
    };
  },
});
