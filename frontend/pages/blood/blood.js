/**
 * 糖康智护 - 血糖记录页面逻辑
 * 功能：血糖录入表单、保存记录、查询历史记录
 * 数据存储：已登录时走后端 /glucose/*，未登录或请求失败时落本地兜底
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const member = require('../../utils/member');
const bloodRecords = require('../../utils/blood-records');
const api = require('../../utils/api');

Page({
  /**
   * 页面初始数据
   */
  data: {
    // 表单数据
    formData: {
      value: '',      // 血糖值
      date: '',       // 测量日期
      time: '',       // 测量时间
      period: '空腹', // 测量时段
      remark: '',     // 备注
    },
    // 测量时段选项
    periods: ['空腹', '餐前', '餐后2h', '睡前', '随机'],
    // 快捷血糖值
    quickValues: ['3.9', '5.5', '6.1', '7.0', '7.8', '10.0'],
    // 今日日期（picker 的 end 限制）
    today: util.getCurrentDate(),
    // 是否正在保存
    saving: false,
    // 最近血糖记录
    recentRecords: [],
    // 老年模式
    elderMode: false,
  },

  /**
   * 页面加载
   */
  onLoad: function () {
    // 初始化默认表单值
    this.initFormData();
    // 加载最近记录
    this.loadRecentRecords();
  },

  /**
   * 页面显示时刷新
   */
  onShow: function () {
    this.setData({ elderMode: app.globalData.elderMode });
    this.loadRecentRecords();
  },

  /**
   * 初始化表单默认值
   */
  initFormData: function () {
    const now = new Date();
    const formData = {
      ...this.data.formData,
      date: util.formatDate(now),
      time: util.formatTime(now),
    };
    this.setData({ formData });
  },

  // ============ 表单输入处理 ============

  /**
   * 血糖值输入
   */
  onValueInput: function (e) {
    this.setData({
      'formData.value': e.detail.value,
    });
  },

  /**
   * 设置快捷血糖值
   */
  setQuickValue: function (e) {
    const value = e.currentTarget.dataset.value;
    this.setData({
      'formData.value': value,
    });
  },

  /**
   * 日期选择
   */
  onDateChange: function (e) {
    this.setData({
      'formData.date': e.detail.value,
    });
  },

  /**
   * 时间选择
   */
  onTimeChange: function (e) {
    this.setData({
      'formData.time': e.detail.value,
    });
  },

  /**
   * 选择测量时段
   */
  selectPeriod: function (e) {
    const period = e.currentTarget.dataset.period;
    this.setData({
      'formData.period': period,
    });
  },

  /**
   * 备注输入
   */
  onRemarkInput: function (e) {
    this.setData({
      'formData.remark': e.detail.value,
    });
  },

  // ============ 保存记录 ============

  /**
   * 保存血糖记录到云数据库
   */
  saveRecord: async function () {
    const that = this;
    if (this.data.saving) return;
    const { value, date, time, period, remark } = this.data.formData;

    // ===== 表单校验 =====
    if (!value) {
      util.showToast('请输入血糖值');
      return;
    }

    const numValue = parseFloat(value);
    if (isNaN(numValue) || numValue <= 0 || numValue > 33.3) {
      util.showToast('请输入有效的血糖值（0-33.3 mmol/L）');
      return;
    }

    if (!date) {
      util.showToast('请选择测量日期');
      return;
    }

    if (!time) {
      util.showToast('请选择测量时间');
      return;
    }

    // 显示保存中状态
    that.setData({ saving: true });

    // 构建记录数据（_openid 由云开发写入时自动添加，不依赖本地登录态）
    const record = {
      value: numValue,
      date: date,
      time: time,
      period: period,
      remark: remark,
    };

    let cloudError = null;

    try {
      if (api.isLoggedIn()) {
        // 已登录：写入后端 /glucose/add
        await api.addGlucose(record);
      } else {
        const db = localDb.database();
        await db.collection('blood_sugar').add({
          data: {
            ...record,
            createTime: db.serverDate(),
          },
        });
      }
      const growthResult = member.addGrowth({ title: '记录血糖', points: 20 });
      if (growthResult.levelUp) {
        wx.showToast({ title: `恭喜升级为${growthResult.level}`, icon: 'none' });
      }
    } catch (error) {
      cloudError = error;
      console.error('保存血糖记录失败:', error);
    } finally {
      that.setData({ saving: false });
    }

    // 后端校验失败（如记录时间晚于当前时间）时直接提示，不再写入本地兜底
    if (cloudError && api.isLoggedIn() && [400, 422].includes(cloudError.statusCode)) {
      util.showToast(cloudError.message || '血糖记录保存失败，请检查输入', 'none');
      return;
    }

    // 云端写入失败时保存到本地缓存，保证记录不丢失
    if (cloudError) {
      const localRecord = {
        ...record,
        _id: 'local_' + Date.now() + Math.random().toString(36).slice(2, 8),
        createTime: Date.now(),
        _local: true,
      };
      bloodRecords.addLocalRecord(localRecord);
    }

    // 缓存最新血糖记录到本地（首页会读取该缓存）
    const evaluation = util.evaluateBloodSugar(numValue, period);
    wx.setStorageSync('latestBloodSugar', {
      value: numValue,
      period,
      time,
      level: evaluation.level,
      label: evaluation.label,
    });

    // 重置表单（保留日期时间，清空血糖值）
    that.setData({
      'formData.value': '',
      'formData.remark': '',
    });

    // 刷新记录列表
    that.loadRecentRecords();

    if (cloudError) {
      util.showToast('血糖记录保存失败，请重试', 'none');
    } else if (!api.isLoggedIn()) {
      util.showToast('未登录，已保存到本机（未同步后端）', 'none');
    } else {
      util.showToast('血糖记录保存成功！', 'success');
    }
  },

  /**
   * 加载最近的血糖记录
   */
  loadRecentRecords: async function () {
    const that = this;
    // 本地兜底记录（云端写入失败时保存的记录）
    const localRecords = bloodRecords
      .readLocalRecords()
      .map(bloodRecords.attachEvaluation);

    /**
     * 设置记录
     *
     * @param {Array} records 记录列表
     * @returns {void} 无返回值；写入页面记录并联动刷新统计
     */
    const setRecords = (records) => {
      that.setData({
        recentRecords: records
          .sort(bloodRecords.compareRecordsDesc)
          .slice(0, 10),
      });
    };

    try {
      let remoteRecords = [];
      if (api.isLoggedIn()) {
        // 已登录：从后端拉取最近 10 条
        const res = await api.listGlucose({ page: 1, page_size: 10 });
        remoteRecords = (res.items || res.data || []).map(api.toBloodRecord);
      } else {
        const db = localDb.database();
        const result = await db
          .collection('blood_sugar')
          .orderBy('createTime', 'desc')
          .limit(10)
          .get();
        remoteRecords = result.data || [];
      }

      const cloudRecords = remoteRecords.map(bloodRecords.attachEvaluation);

      // 合并云端记录与本地记录，按日期时间去重
      setRecords(bloodRecords.mergeRecords(cloudRecords, localRecords));
    } catch (error) {
      console.error('加载血糖记录失败:', error);
      // 后端不可用时尝试本地集合，再退化为本地兜底记录
      try {
        const db = localDb.database();
        const result = await db
          .collection('blood_sugar')
          .orderBy('createTime', 'desc')
          .limit(10)
          .get();
        const localCollection = (result.data || []).map(bloodRecords.attachEvaluation);
        setRecords(bloodRecords.mergeRecords(localCollection, localRecords));
      } catch (localError) {
        setRecords(localRecords);
      }
    }
  },

  /**
   * 编辑血糖记录（PUT /glucose/update/{id}；本地兜底记录修改本地缓存）
   */
  editRecord: async function (e) {
    const that = this;
    const recordId = e.currentTarget.dataset.id;
    const record = (this.data.recentRecords || []).find(
      (item) => String(item._id) === String(recordId)
    );
    if (!record) return;

    wx.showModal({
      title: '修改血糖值',
      editable: true,
      content: String(record.value || ''),
      placeholderText: '请输入血糖值（0.5-40.0）',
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
        const value = Number(String(res.content || '').trim());
        if (!value || value < 0.5 || value > 40) {
          util.showToast('请输入 0.5~40.0 之间的血糖值', 'none');
          return;
        }
        if (Math.abs(value - Number(record.value)) < 0.001) return;

        try {
          if (bloodRecords.isLocalRecordId(recordId)) {
            const localRecords = bloodRecords.readLocalRecords().map((item) =>
              String(item._id) === String(recordId)
                ? bloodRecords.attachEvaluation({ ...item, value })
                : item
            );
            bloodRecords.writeLocalRecords(localRecords);
          } else if (api.isLoggedIn() && /^\d+$/.test(String(recordId))) {
            await api.updateGlucose(recordId, { value });
          } else {
            const db = localDb.database();
            await db.collection('blood_sugar').doc(recordId).update({ data: { value } });
          }
          util.showToast('修改成功', 'success');
          await that.loadRecentRecords();
        } catch (error) {
          console.error('修改血糖记录失败:', error);
          util.showToast((error && error.message) || '修改失败，请重试', 'none');
        }
      },
    });
  },

  /**
   * 删除血糖记录
   * 使用 openid 权限校验，仅可删除自己的记录
   */
  deleteRecord: async function (e) {
    const that = this;
    const recordId = e.currentTarget.dataset.id;

    // 确认删除
    const confirmed = await util.showConfirm('确定要删除这条血糖记录吗？此操作不可恢复。');
    if (!confirmed) return;

    // 本地兜底记录直接操作本地缓存
    if (bloodRecords.isLocalRecordId(recordId)) {
      bloodRecords.removeLocalRecord(recordId);
      util.showToast('删除成功', 'success');
      that.loadRecentRecords();
      return;
    }

    try {
      if (api.isLoggedIn() && /^\d+$/.test(String(recordId))) {
        await api.deleteGlucose(recordId);
      } else {
        const db = localDb.database();
        await db.collection('blood_sugar').doc(recordId).remove();
      }

      util.showToast('删除成功', 'success');
      that.loadRecentRecords();
    } catch (error) {
      console.error('删除记录失败:', error);
      util.showToast('删除失败，请重试');
    }
  },

  /**
   * 跳转到血糖曲线页
   */
  goToCurve: function () {
    // 血糖曲线是底部 TabBar 页面，必须使用 switchTab
    wx.switchTab({
      url: '/pages/curve/curve',
    });
  },

  /**
   * 分享页面
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 记录您的血糖',
      path: '/pages/blood/blood',
    };
  },
});
