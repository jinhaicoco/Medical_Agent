/**
 * 「健康记录」页面逻辑（JS）。
 */

const api = require('../../utils/api');

const DIABETES_TYPES = ['1 型糖尿病', '2 型糖尿病', '妊娠糖尿病', '其他类型', '暂未确诊'];

const DEFAULT_PROFILE = {
  height: '',
  weight: '',
  typeIndex: 1,
  diagnosedYear: '',
  targetFasting: '4.4-7.0',
  allergies: '',
  notes: '',
};

Page({
  data: {
    profile: { ...DEFAULT_PROFILE },
    types: DIABETES_TYPES,
    bmi: '--',
    bmiText: '填写身高体重后自动计算',
    bmiLevel: '',
    completeness: 0,
    savedAt: '',
    saving: false,
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad() {
    const saved = wx.getStorageSync('healthProfile');
    if (saved) {
      this.setData({
        profile: { ...DEFAULT_PROFILE, ...saved.profile },
        savedAt: saved.savedAt || '',
      });
      this.calculateBmi();
      this.calculateCompleteness();
    }
    this.loadDictionary();
    this.loadRemoteProfile();
  },

  /** 从后端字典加载糖尿病类型选项（/dictionary/diabetes_type），失败沿用内置选项 */
  async loadDictionary() {
    if (!api.isLoggedIn()) return;
    try {
      const res = await api.getDictionary('diabetes_type');
      const items = (res.items || [])
        .map((row) => ({ key: Number(row.dict_key), label: row.dict_value }))
        .filter((row) => row.key >= 1 && row.key <= 5 && row.label)
        .sort((a, b) => a.key - b.key);
      if (items.length > 0) {
        this.setData({ types: items.map((row) => row.label) });
      }
    } catch (error) {
      console.warn('加载糖尿病类型字典失败，使用内置选项:', error);
    }
  },

  /**
   * 加载远程个人资料
   *
   * @returns {Promise<void>} 无返回值；加载后刷新页面资料
   */
  async loadRemoteProfile() {
    if (!api.isLoggedIn()) return;
    try {
      const remote = await api.getProfile();
      const min = remote.target_glucose_min;
      const max =
        remote.fasting_target_max !== null && remote.fasting_target_max !== undefined
          ? remote.fasting_target_max
          : remote.target_glucose_max;
      let targetFasting = '';
      if (min !== null && min !== undefined && max !== null && max !== undefined) {
        targetFasting = `${min}-${max}`;
      } else if (max !== null && max !== undefined) {
        targetFasting = `4.4-${max}`;
      }

      const profile = {
        ...this.data.profile,
        height: remote.height === null || remote.height === undefined ? '' : String(remote.height),
        weight: remote.weight === null || remote.weight === undefined ? '' : String(remote.weight),
        typeIndex:
          remote.diabetes_type >= 1 && remote.diabetes_type <= 5
            ? Number(remote.diabetes_type) - 1
            : this.data.profile.typeIndex,
        diagnosedYear: remote.diagnosed_at
          ? String(remote.diagnosed_at).slice(0, 4)
          : this.data.profile.diagnosedYear,
        targetFasting: targetFasting || this.data.profile.targetFasting,
        allergies:
          remote.allergy_history === null || remote.allergy_history === undefined
            ? ''
            : String(remote.allergy_history),
        notes:
          remote.medical_history === null || remote.medical_history === undefined
            ? ''
            : String(remote.medical_history),
      };

      this.setData({ profile });
      this.calculateBmi();
      this.calculateCompleteness();
    } catch (error) {
      console.warn('加载后端健康档案失败，继续使用本地缓存:', error);
    }
  },

  /**
   * 处理字段输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onFieldInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`profile.${field}`]: e.detail.value });
    if (field === 'height' || field === 'weight') {
      this.calculateBmi();
    }
    this.calculateCompleteness();
  },

  /**
   * 处理类型变更事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onTypeChange(e) {
    this.setData({ 'profile.typeIndex': Number(e.detail.value) });
    this.calculateCompleteness();
  },

  /**
   * 计算BMI
   *
   * @returns {void} 无返回值
   */
  calculateBmi() {
    const height = parseFloat(this.data.profile.height);
    const weight = parseFloat(this.data.profile.weight);

    if (!height || !weight || height < 80 || height > 250) {
      this.setData({
        bmi: '--',
        bmiText: '填写身高体重后自动计算',
        bmiLevel: '',
      });
      return;
    }

    const meters = height / 100;
    const bmi = (weight / (meters * meters)).toFixed(1);
    let bmiText = '正常范围';
    let bmiLevel = 'normal';

    if (bmi < 18.5) {
      bmiText = '偏瘦';
      bmiLevel = 'low';
    } else if (bmi >= 24 && bmi < 28) {
      bmiText = '超重';
      bmiLevel = 'high';
    } else if (bmi >= 28) {
      bmiText = '肥胖';
      bmiLevel = 'danger';
    }

    this.setData({ bmi, bmiText, bmiLevel });
  },

  /**
   * 计算完整度
   *
   * @returns {void} 无返回值；计算后写入 data.completeness
   */
  calculateCompleteness() {
    const p = this.data.profile;
    const fields = [p.height, p.weight, p.diagnosedYear, p.allergies, p.notes];
    const filled = fields.filter((item) => String(item || '').trim()).length;
    const completeness = Math.round((filled / fields.length) * 100);
    this.setData({ completeness });
  },

  /**
   * 保存个人资料
   *
   * @returns {Promise<void>} 无返回值；保存成功后更新本地缓存与提示
   */
  async saveProfile() {
    if (this.data.saving) return;
    const p = this.data.profile;
    if (!p.height || !p.weight) {
      wx.showToast({ title: '请填写身高和体重', icon: 'none' });
      return;
    }

    const height = Number(p.height);
    const weight = Number(p.weight);
    if (height < 80 || height > 250) {
      wx.showToast({ title: '请输入有效身高（80-250cm）', icon: 'none' });
      return;
    }
    if (weight < 20 || weight > 300) {
      wx.showToast({ title: '请输入有效体重（20-300kg）', icon: 'none' });
      return;
    }

    const yearText = String(p.diagnosedYear || '').trim();
    if (yearText && !/^(19|20)\d{2}$/.test(yearText)) {
      wx.showToast({ title: '请输入有效的确诊年份', icon: 'none' });
      return;
    }

    const rangeMatch = String(p.targetFasting || '').match(/(\d+(?:\.\d+)?)\s*[-~～]\s*(\d+(?:\.\d+)?)/);
    if (!rangeMatch) {
      wx.showToast({ title: '目标空腹血糖格式应为 4.4-7.0', icon: 'none' });
      return;
    }
    const targetMin = Number(rangeMatch[1]);
    const targetMax = Number(rangeMatch[2]);
    if (targetMin >= targetMax || targetMin < 0.5 || targetMax > 40) {
      wx.showToast({ title: '请输入有效的目标空腹血糖范围', icon: 'none' });
      return;
    }

    this.setData({ saving: true });
    const now = new Date();
    const savedAt = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;

    const localProfile = { profile: p, savedAt };
    wx.setStorageSync('healthProfile', localProfile);

    if (api.isLoggedIn()) {
      const payload = {
        height_cm: height,
        weight_kg: weight,
        diabetes_type: Number(p.typeIndex) + 1,
        target_glucose_min: targetMin,
        fasting_target_max: targetMax,
        allergy_history: String(p.allergies || '').trim(),
        medical_history: String(p.notes || '').trim(),
      };
      if (yearText) {
        payload.diagnosed_at = `${yearText}-01-01`;
      }
      try {
        await api.updateProfile(payload);
      } catch (error) {
        wx.showToast({ title: (error && error.message) || '同步失败，已保存到本机', icon: 'none' });
        this.setData({ savedAt, saving: false });
        this.calculateCompleteness();
        return;
      }
    }

    this.setData({ savedAt, saving: false });
    this.calculateCompleteness();
    wx.showToast({ title: '健康档案已保存', icon: 'success' });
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
   * 跳转到计划页面
   *
   * @returns {void} 无返回值
   */
  goPlan() {
    wx.navigateTo({ url: '/pages/plan/plan' });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '我的糖康智护健康档案',
      path: '/pages/record/record',
    };
  },
});
