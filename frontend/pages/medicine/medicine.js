/**
 * 糖康智护 - 用药提醒页面逻辑
 * 功能：药品CRUD、按时间分组、服用状态切换、订阅消息提醒
 * 数据存储：medication 集合
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const member = require('../../utils/member');
const api = require('../../utils/api');

Page({
  data: {
    // 今日统计
    takenCount: 0,
    pendingCount: 0,
    totalMeds: 0,
    currentDate: '',
    // 按时间分组的药品列表
    groupedMeds: [],
    // 所有药品
    allMeds: [],
    // 弹窗控制
    showDialog: false,
    editingId: null,
    saving: false,
    // 表单数据
    formData: {
      name: '',
      dosage: '',
      times: [],
      frequencyIndex: 0,
    },
    // 时间选项
    timeChips: ['06:00', '07:00', '08:00', '12:00', '17:00', '18:00', '19:00', '20:00', '21:00'],
    customTime: '',
    // 频率选项
    frequencies: [
      { value: 'daily', label: '每日' },
      { value: 'everyOtherDay', label: '隔日' },
      { value: 'weekly', label: '每周' },
    ],
    elderMode: false,
    adherence: null,
    adherenceText: '--',
    history: [],
    remoteHistory: false,
    // 单方案服药记录（/medicine/plan/{id}/logs）
    showLogs: false,
    logsLoading: false,
    logsTitle: '',
    medLogs: [],
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad: function () {
    this.setData({
      currentDate: this.getFormattedToday(),
      elderMode: app.globalData.elderMode,
    });
    this.loadMedicines();
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow: function () {
    this.setData({ elderMode: app.globalData.elderMode });
    this.loadMedicines();
  },

  /**
   * 格式化今日日期
   */
  getFormattedToday: function () {
    const now = new Date();
    const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
    return `${now.getMonth() + 1}月${now.getDate()}日 星期${weekDays[now.getDay()]}`;
  },

  /**
   * 加载药品列表
   */
  loadMedicines: async function () {
    const that = this;

    // 已登录：以后端用药方案 + 今日服药任务为准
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
        const todayLogs = todayRes.items || [];
        const plans = (planRes.data || planRes.items || []).filter(
          (plan) => Number(plan.status) === 1
        );
        const meds = plans.map((plan) => api.toMedicineRecord(plan, todayLogs));
        that.setData({ allMeds: meds });
        that.groupMedicines(meds);
        that.updateStats(meds);
        await that.loadMedicationHistory();
        return;
      } catch (error) {
        console.warn('加载后端用药方案失败，继续使用本地数据:', error);
      }
    }

    // 以上为本地模式：不展示后端用药历史
    this.setData({ adherence: null, adherenceText: '--', history: [], remoteHistory: false });

    try {
      const db = localDb.database();
      const result = await db
        .collection('medication')
        .orderBy('createTime', 'desc')
        .get();

      if (result.data) {
        const meds = result.data.map((med) => ({
          ...med,
          taken: that.isTakenToday(med),
        }));
        that.setData({ allMeds: meds });
        that.groupMedicines(meds);
        that.updateStats(meds);
      }
    } catch (error) {
      console.error('加载药品失败:', error);
      // 使用本地数据降级
      const localMeds = wx.getStorageSync('medicines') || [];
      if (localMeds.length > 0) {
        that.setData({ allMeds: localMeds });
        that.groupMedicines(localMeds);
        that.updateStats(localMeds);
      }
    }
  },

  /**
   * 加载近 30 天用药依从率与最近服药记录
   */
  loadMedicationHistory: async function () {
    if (!api.isLoggedIn()) {
      this.setData({ adherence: null, adherenceText: '--', history: [], remoteHistory: false });
      return;
    }
    try {
      const [listRes, adhRes] = await Promise.all([
        api.listMedicationRecords({ page: 1, page_size: 10 }),
        api.medicineAdherence().catch(() => null),
      ]);
      const items = listRes.items || listRes.data || [];
      const history = items.map((item) => ({
        id: item.id,
        name: item.medicine_name || '药品',
        dosage: item.dosage || '',
        status: Number(item.status),
        statusName: item.status_name || (Number(item.status) === 1 ? '已服用' : '待服用'),
        takeTime: String(item.take_time || '').replace('T', ' ').slice(0, 16),
        remark: item.remark || '',
      }));
      const adherence = adhRes && adhRes.items ? adhRes.items : null;
      const rate = adherence ? adherence.adherence_rate : null;
      const adherenceText =
        rate === null || rate === undefined ? '--' : `${Number(rate).toFixed(1).replace(/\.0$/, '')}%`;
      this.setData({ adherence, adherenceText, history, remoteHistory: true });
    } catch (error) {
      console.warn('加载用药历史失败:', error);
      this.setData({ adherence: null, adherenceText: '--', history: [], remoteHistory: false });
    }
  },

  /**
   * 判断今日是否已服用
   * 通过检查本地存储的今日服药记录
   */
  isTakenToday: function (med) {
    const today = util.getCurrentDate();
    const takenRecords = wx.getStorageSync('takenRecords') || {};
    const key = `${med._id}_${today}`;
    return !!takenRecords[key];
  },

  /**
   * 按时间分组药品
   */
  groupMedicines: function (meds) {
    const groups = {};

    meds.forEach((med) => {
      if (med.times && med.times.length > 0) {
        med.times.forEach((time) => {
          if (!groups[time]) {
            groups[time] = [];
          }
          groups[time].push(med);
        });
      }
    });

    // 转换为数组并排序
    const groupedMeds = Object.keys(groups)
      .sort()
      .map((time) => ({
        time,
        meds: groups[time],
      }));

    this.setData({ groupedMeds });
  },

  /**
   * 更新统计数据
   */
  updateStats: function (meds) {
    const takenCount = meds.filter((m) => m.taken).length;
    const totalMeds = meds.length;
    const pendingCount = totalMeds - takenCount;

    this.setData({ takenCount, pendingCount, totalMeds });
  },

  /**
   * 切换服药状态
   */
  toggleMedStatus: async function (e) {
    const { id, taken } = e.currentTarget.dataset;
    const today = util.getCurrentDate();

    // 已登录且为后端方案：通过今日服药任务打卡
    if (api.isLoggedIn() && /^\d+$/.test(String(id))) {
      if (taken) {
        util.showToast('已服药记录暂不支持撤销');
        return;
      }
      try {
        await api.generateMedicineLogs();
        const todayRes = await api.todayMedicine();
        const pendingLogs = (todayRes.items || []).filter(
          (log) => String(log.medication_id) === String(id) && Number(log.status) === 0
        );
        if (!pendingLogs.length) {
          util.showToast('该药品今日没有待服任务');
          await this.loadMedicines();
          return;
        }
        for (let i = 0; i < pendingLogs.length; i += 1) {
          const log = pendingLogs[i];
          await api.recordMedicineIntake(log.log_id || log.id, 'taken');
        }
        member.addGrowth({
          title: '按时服药打卡',
          points: 5,
          onceKey: `med_taken_${id}_${today}`,
        });
        util.showToast('已标记服用');
        await this.loadMedicines();
      } catch (error) {
        util.showToast((error && error.message) || '操作失败，请重试', 'none');
      }
      return;
    }

    const takenRecords = wx.getStorageSync('takenRecords') || {};

    if (taken) {
      // 取消已服用
      delete takenRecords[`${id}_${today}`];
    } else {
      // 标记已服用
      takenRecords[`${id}_${today}`] = true;
      member.addGrowth({
        title: '按时服药打卡',
        points: 5,
        onceKey: `med_taken_${id}_${today}`,
      });
    }

    wx.setStorageSync('takenRecords', takenRecords);

    // 更新列表
    const updatedMeds = this.data.allMeds.map((med) => ({
      ...med,
      taken: takenRecords[`${med._id}_${today}`] || false,
    }));

    this.setData({ allMeds: updatedMeds });
    this.groupMedicines(updatedMeds);
    this.updateStats(updatedMeds);

    util.showToast(taken ? '已取消' : '已标记服用');
  },

  // ============ 弹窗控制 ============

  /**
   * 显示添加弹窗
   */
  showAddDialog: function () {
    this.setData({
      showDialog: true,
      editingId: null,
      formData: {
        name: '',
        dosage: '',
        times: [],
        frequencyIndex: 0,
      },
    });
  },

  /**
   * 隐藏弹窗
   */
  hideDialog: function () {
    this.setData({ showDialog: false });
  },

  preventBubble: function () {},

  /**
   * 表单输入
   */
  onFormInput: function (e) {
    const field = e.currentTarget.dataset.field;
    const value = e.detail.value;
    this.setData({
      [`formData.${field}`]: value,
    });
  },

  /**
   * 切换时间芯片
   */
  toggleTimeChip: function (e) {
    const time = e.currentTarget.dataset.time;
    let times = [...this.data.formData.times];
    const index = times.indexOf(time);

    if (index > -1) {
      times.splice(index, 1);
    } else {
      times.push(time);
    }

    this.setData({
      'formData.times': times,
    });
  },

  /**
   * 添加自定义时间
   */
  addCustomTime: function (e) {
    const time = e.detail.value;
    if (!time) return;
    let times = [...this.data.formData.times];
    if (!times.includes(time)) {
      times.push(time);
    }
    this.setData({
      'formData.times': times,
      customTime: time,
    });
  },

  /**
   * 选择频率
   */
  onFrequencyChange: function (e) {
    this.setData({
      'formData.frequencyIndex': parseInt(e.detail.value),
    });
  },

  /**
   * 保存药品
   */
  saveMedicine: async function () {
    const that = this;
    if (this.data.saving) return;
    const { name, dosage, times, frequencyIndex } = this.data.formData;

    // 表单校验
    if (!name.trim()) {
      util.showToast('请输入药品名称');
      return;
    }
    if (!dosage.trim()) {
      util.showToast('请输入剂量');
      return;
    }
    if (times.length === 0) {
      util.showToast('请选择服用时间');
      return;
    }

    const frequency = this.data.frequencies[frequencyIndex];
    const sortedTimes = times.slice().sort();
    this.setData({ saving: true });

    // 解析剂量文本（如 "5mg"、"2 片"、"10"）
    const parseDosage = (text) => {
      const match = String(text).trim().match(/^([0-9]+(?:\.[0-9]+)?)\s*(.*)$/);
      if (!match) return { dosage: 1, unit: 'mg' };
      const value = Number(match[1]);
      const unit = (match[2] || '').trim() || 'mg';
      return { dosage: value > 0 ? value : 1, unit: unit.slice(0, 10) };
    };

    // 已登录：写入后端用药方案
    if (api.isLoggedIn()) {
      try {
        const parsed = parseDosage(dosage);
        const repeatDays =
          frequency.value === 'everyOtherDay'
            ? [1, 3, 5, 7]
            : frequency.value === 'weekly'
              ? [1]
              : [1, 2, 3, 4, 5, 6, 7];
        const payload = {
          drug_name: name.trim(),
          dosage: parsed.dosage,
          dosage_unit: parsed.unit,
          times: sortedTimes,
          repeat_days: repeatDays,
        };
        if (this.data.editingId && /^\d+$/.test(String(this.data.editingId))) {
          await api.updateMedicinePlan(this.data.editingId, payload);
          util.showToast('药品信息已更新', 'success');
        } else {
          await api.createMedicinePlan(payload);
          member.addGrowth({ title: '添加用药计划', points: 10 });
          util.showToast('药品添加成功', 'success');
        }
        that.setData({ saving: false });
        that.hideDialog();
        await that.loadMedicines();
        return;
      } catch (error) {
        if ([400, 422, 404].includes(error.statusCode)) {
          that.setData({ saving: false });
          util.showToast((error && error.message) || '保存药品失败，请检查输入', 'none');
          return;
        }
        console.warn('保存药品到后端失败，降级为本地保存:', error);
      }
    }

    try {
      const db = localDb.database();

      const medicineData = {
        name: name.trim(),
        dosage: dosage.trim(),
        times: sortedTimes,
        frequency: frequency.value,
        frequencyLabel: frequency.label,
        isActive: true,
        updateTime: db.serverDate(),
      };

      if (this.data.editingId) {
        // 编辑模式：更新已有药品
        await db.collection('medication').doc(this.data.editingId).update({
          data: medicineData,
        });
        util.showToast('药品信息已更新', 'success');
      } else {
        // 新增模式：添加药品
        medicineData.createTime = db.serverDate();
        await db.collection('medication').add({ data: medicineData });
        member.addGrowth({ title: '添加用药计划', points: 10 });
        util.showToast('药品添加成功', 'success');
      }

      that.setData({ saving: false });
      that.hideDialog();
      that.loadMedicines();
    } catch (error) {
      console.error('保存药品失败:', error);

      // 降级到本地存储
      const localMeds = wx.getStorageSync('medicines') || [];
      const medicineData = {
        _id: util.generateId(),
        name: name.trim(),
        dosage: dosage.trim(),
        times: sortedTimes,
        frequency: frequency.value,
        frequencyLabel: frequency.label,
        createTime: new Date().toISOString(),
      };

      localMeds.push(medicineData);
      wx.setStorageSync('medicines', localMeds);

      that.hideDialog();
      that.setData({ allMeds: localMeds, saving: false });
      that.groupMedicines(localMeds);
      that.updateStats(localMeds);
      util.showToast('已保存（离线模式）', 'success');
    }
  },

  /**
   * 删除药品
   */
  deleteMedicine: async function (e) {
    const that = this;
    const id = e.currentTarget.dataset.id;

    const confirmed = await util.showConfirm('确定要删除这个药品吗？');
    if (!confirmed) return;

    // 已登录且为后端方案：调用停药接口
    if (api.isLoggedIn() && /^\d+$/.test(String(id))) {
      try {
        await api.deleteMedicinePlan(id);
        util.showToast('删除成功', 'success');
        await that.loadMedicines();
      } catch (error) {
        util.showToast((error && error.message) || '删除失败，请检查网络', 'none');
      }
      return;
    }

    try {
      const db = localDb.database();
      await db.collection('medication').doc(id).remove();
      util.showToast('删除成功', 'success');
      that.loadMedicines();
    } catch (error) {
      console.error('删除失败:', error);

      // 降级：从本地删除
      const localMeds = wx.getStorageSync('medicines') || [];
      const updated = localMeds.filter((m) => m._id !== id);
      wx.setStorageSync('medicines', updated);
      that.loadMedicines();
    }
  },

  /** 打开单方案近 30 天服药记录（/medicine/plan/{id}/logs） */
  openMedLogs: async function (e) {
    const id = e.currentTarget.dataset.id;
    if (!api.isLoggedIn() || !/^\d+$/.test(String(id))) {
      util.showToast('仅云端用药方案支持查看服药记录', 'none');
      return;
    }
    const med = (this.data.allMeds || []).find((item) => String(item._id) === String(id));
    this.setData({
      showLogs: true,
      logsLoading: true,
      logsTitle: med ? `${med.name} · 近30天服药记录` : '近30天服药记录',
      medLogs: [],
    });
    try {
      const res = await api.getMedicinePlanLogs(id, 30);
      const logs = (res.items || []).map((item) => ({
        id: item.id,
        date: String(item.plan_date || '').slice(0, 10),
        time: String(item.plan_time || '').slice(0, 5),
        status: Number(item.status) || 0,
        statusName: item.status_name || '未知',
        takenAt: item.taken_at ? String(item.taken_at).replace('T', ' ').slice(0, 16) : '',
        remark: item.remark || '',
      }));
      this.setData({ medLogs: logs, logsLoading: false });
    } catch (error) {
      this.setData({ logsLoading: false });
      util.showToast((error && error.message) || '加载服药记录失败', 'none');
    }
  },

  /**
   * 关闭药品日志
   *
   * @returns {void} 无返回值
   */
  closeMedLogs: function () {
    this.setData({ showLogs: false, medLogs: [] });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 用药管理',
      path: '/pages/medicine/medicine',
    };
  },
});
