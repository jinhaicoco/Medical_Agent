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
  },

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

  onFieldInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`profile.${field}`]: e.detail.value });
    if (field === 'height' || field === 'weight') {
      this.calculateBmi();
    }
    this.calculateCompleteness();
  },

  onTypeChange(e) {
    this.setData({ 'profile.typeIndex': Number(e.detail.value) });
    this.calculateCompleteness();
  },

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

  calculateCompleteness() {
    const p = this.data.profile;
    const fields = [p.height, p.weight, p.diagnosedYear, p.allergies, p.notes];
    const filled = fields.filter((item) => String(item || '').trim()).length;
    const completeness = Math.round((filled / fields.length) * 100);
    this.setData({ completeness });
  },

  async saveProfile() {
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
        this.setData({ savedAt });
        this.calculateCompleteness();
        return;
      }
    }

    this.setData({ savedAt });
    this.calculateCompleteness();
    wx.showToast({ title: '健康档案已保存', icon: 'success' });
  },

  goReport() {
    wx.navigateTo({ url: '/pages/report/report' });
  },

  goPlan() {
    wx.navigateTo({ url: '/pages/plan/plan' });
  },

  onShareAppMessage() {
    return {
      title: '我的糖康智护健康档案',
      path: '/pages/record/record',
    };
  },
});
