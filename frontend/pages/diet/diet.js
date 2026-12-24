/**
 * 糖康智护 - 饮食分析页面逻辑
 * 功能：按日期查看/录入饮食、拍照识别（模拟）、升糖分析
 * 数据：按「日期」存放在本地缓存 dietDailyRecords 中，切换日期即切换当天内容
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const member = require('../../utils/member');
const api = require('../../utils/api');

const STORAGE_KEY = 'dietDailyRecords';
const CALORIE_BUDGET = 1800;

const MEALS = [
  { key: 'breakfast', label: '早餐', icon: '/images/diet/breakfast.png' },
  { key: 'lunch', label: '午餐', icon: '/images/diet/nutrition.png' },
  { key: 'dinner', label: '晚餐', icon: '/images/diet/western_food.png' },
  { key: 'snack', label: '加餐', icon: '/images/diet/snack.png' },
];

Page({
  data: {
    // 录入模式: manual | photo
    inputMode: 'manual',
    // 表单数据
    formData: {
      foodName: '',
      amount: '',
      unitIndex: 0,
      mealTime: 'breakfast',
    },
    amountUnits: ['克(g)', '份', '毫升(ml)', '碗'],
    mealTimes: [
      { value: 'breakfast', label: '早餐', icon: '🌅' },
      { value: 'lunch', label: '午餐', icon: '☀️' },
      { value: 'dinner', label: '晚餐', icon: '🌙' },
      { value: 'snack', label: '加餐', icon: '🍪' },
    ],
    // 分析结果
    analysisResult: null,
    // 拍照相关
    photoPath: '',
    photoAnalyzed: false,
    photoReviewing: false,
    recognizing: false,
    recognizedFood: '',
    photoRecognized: false,
    // 历史记录
    dietHistory: [],
    saving: false,
    elderMode: false,

    // 日期相关
    selectedDate: '',
    selectedDateText: '',
    days: [],
    scrollIntoId: '',

    // 当日数据
    meals: MEALS.map((m) => ({ ...m, summary: '' })),
    todayRecords: [],
    totals: {
      sugarLoad: '--',
      purineLoad: '--',
      caloriesLeft: CALORIE_BUDGET,
    },
    // 后端当日营养汇总（/diet/summary）
    remoteSummary: null,
    // 食物库搜索匹配（/diet/foods）
    foodMatches: [],
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad: function () {
    this.pendingMeal = '午餐';
    this.dailyMap = wx.getStorageSync(STORAGE_KEY) || {};

    this.setData({ elderMode: app.globalData.elderMode });
    this.selectDate(util.getCurrentDate());
    this.loadDietHistory();
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow: function () {
    this.setData({ elderMode: app.globalData.elderMode });
    // 从登录页返回后重新拉取（已登录时合并后端记录）
    this.loadDietHistory();
  },

  // ============ 日期相关 ============

  /**
 * 数字补零为两位
   *
   * @param {number} n 待补零的数字
   * @returns {string} 两位补零后的字符串
   */
  pad2: function (n) {
    return n < 10 ? '0' + n : '' + n;
  },

  /**
 * 将 YYYY-MM-DD 格式化为「YYYY年M月D日」
   *
   * @param {string} dateStr 日期字符串
   * @returns {string} 中文日期文本；空值返回空串，格式不符原样返回
   */
  formatDateText: function (dateStr) {
    if (!dateStr) return '';
    const parts = dateStr.split('-');
    if (parts.length !== 3) return dateStr;
    return `${parts[0]}年${parts[1]}月${parts[2]}日`;
  },

  /** 生成某个月的日期条（含周几、今天标记、是否有记录） */
  buildDays: function (dateStr) {
    const d = new Date(dateStr.replace(/-/g, '/'));
    const year = d.getFullYear();
    const month = d.getMonth();
    const total = new Date(year, month + 1, 0).getDate();
    const today = util.getCurrentDate();
    const week = '日一二三四五六';
    const days = [];

    for (let i = 1; i <= total; i++) {
      const key = `${year}-${this.pad2(month + 1)}-${this.pad2(i)}`;
      days.push({
        key,
        day: i,
        weekday: week[new Date(year, month, i).getDay()],
        active: key === dateStr,
        isToday: key === today,
        hasRecord: !!(this.dailyMap[key] && this.dailyMap[key].length),
      });
    }
    return days;
  },

  /** 选中某个日期：刷新日期条、当日记录、指标与餐别摘要 */
  selectDate: function (dateStr) {
    const days = this.buildDays(dateStr);
    const records = (this.dailyMap[dateStr] || []).slice();
    const totals = this.computeTotals(records);
    const meals = this.buildMeals(records);
    const day = parseInt(dateStr.split('-')[2], 10);
    const summary = this.summaryMap && this.summaryMap[dateStr];

    this.setData({
      selectedDate: dateStr,
      selectedDateText: this.formatDateText(dateStr),
      days,
      scrollIntoId: 'day-' + day,
      todayRecords: records,
      totals,
      meals,
      remoteSummary: summary || null,
    });
  },

  /**
   * 处理天数点击事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onDayTap: function (e) {
    const date = e.currentTarget.dataset.date;
    if (date && date !== this.data.selectedDate) {
      this.selectDate(date);
    }
  },

  /**
   * 处理上一个天数事件
   *
   * @returns {void} 无返回值
   */
  onPrevDay: function () {
    this.shiftDay(-1);
  },

  /**
   * 处理下一个天数事件
   *
   * @returns {void} 无返回值
   */
  onNextDay: function () {
    this.shiftDay(1);
  },

  /**
   * 切换天数
   *
   * @param {number} delta 单次调整步长
   * @returns {void} 无返回值
   */
  shiftDay: function (delta) {
    const d = new Date(this.data.selectedDate.replace(/-/g, '/'));
    d.setDate(d.getDate() + delta);
    const key = `${d.getFullYear()}-${this.pad2(d.getMonth() + 1)}-${this.pad2(d.getDate())}`;
    this.selectDate(key);
  },

  /**
   * 处理日期变更事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onDateChange: function (e) {
    this.selectDate(e.detail.value);
  },

  /** 在按日期分组的本地视图中按记录ID查找 */
  findRecordById: function (recordId) {
    const dates = Object.keys(this.dailyMap || {});
    for (let i = 0; i < dates.length; i += 1) {
      const date = dates[i];
      const list = this.dailyMap[date] || [];
      const index = list.findIndex((item) => String(item.id) === String(recordId));
      if (index > -1) {
        return { date, list, index, record: list[index] };
      }
    }
    return null;
  },

  /** 编辑饮食记录（PUT /diet/update/{id}；本地记录直接改缓存） */
  editDietRecord: function (e) {
    const recordId = e.currentTarget.dataset.id;
    const found = this.findRecordById(recordId);
    if (!found) return;
    const { record } = found;

    wx.showModal({
      title: '修改食物名称',
      editable: true,
      content: record.foodName || '',
      placeholderText: '请输入食物名称（1-50字）',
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
        const name = String(res.content || '').trim();
        if (!name) {
          util.showToast('食物名称不能为空', 'none');
          return;
        }
        if (name === record.foodName) return;

        try {
          if (record._remote && api.isLoggedIn() && /^\d+$/.test(String(recordId))) {
            await api.updateDiet(recordId, { food_content: name });
            await this.loadDietHistory();
          } else {
            const giResult = util.evaluateFoodGI(name);
            const nextList = found.list.map((item) =>
              String(item.id) === String(recordId)
                ? { ...item, foodName: name, giLevel: giResult.giLevel, giValue: giResult.giValue, suggestion: giResult.suggestion }
                : item
            );
            this.dailyMap[found.date] = nextList;
            wx.setStorageSync(STORAGE_KEY, this.dailyMap);
            this.selectDate(this.data.selectedDate);
          }
          util.showToast('修改成功', 'success');
        } catch (error) {
          util.showToast((error && error.message) || '修改失败，请重试', 'none');
        }
      },
    });
  },

  /** 删除饮食记录（DELETE /diet/delete/{id}；本地记录直接改缓存） */
  deleteDietRecord: function (e) {
    const recordId = e.currentTarget.dataset.id;
    const found = this.findRecordById(recordId);
    if (!found) return;
    const { record } = found;

    wx.showModal({
      title: '删除饮食记录',
      content: `确定删除「${record.foodName || '该记录'}」吗？`,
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
          if (record._remote && api.isLoggedIn() && /^\d+$/.test(String(recordId))) {
            await api.deleteDiet(recordId);
            await this.loadDietHistory();
          } else {
            this.dailyMap[found.date] = found.list.filter(
              (item) => String(item.id) !== String(recordId)
            );
            wx.setStorageSync(STORAGE_KEY, this.dailyMap);
            this.selectDate(this.data.selectedDate);
          }
          util.showToast('已删除', 'success');
        } catch (error) {
          util.showToast((error && error.message) || '删除失败，请重试', 'none');
        }
      },
    });
  },

  // ============ 当日统计 ============

  /**
   * 计算总数
   *
   * @param {Array} records 记录列表
   * @returns {Object} 当日热量、升糖负荷与剩余额度汇总
   */
  computeTotals: function (records) {
    if (!records.length) {
      return { sugarLoad: '--', purineLoad: '--', caloriesLeft: CALORIE_BUDGET };
    }
    let sugar = 0;
    let purine = 0;
    let kcal = 0;
    records.forEach((r) => {
      sugar += r.sugarLoad || 0;
      purine += r.purineLoad || 0;
      kcal += r.kcal || 0;
    });
    return {
      sugarLoad: sugar.toFixed(1),
      purineLoad: Math.round(purine),
      caloriesLeft: Math.max(0, Math.round(CALORIE_BUDGET - kcal)),
    };
  },

  /**
   * 构建餐次
   *
   * @param {Array} records 记录列表
   * @returns {Array<Object>} 按早餐/午餐/晚餐/加餐分组的记录列表
   */
  buildMeals: function (records) {
    const counts = {};
    records.forEach((r) => {
      counts[r.meal] = (counts[r.meal] || 0) + 1;
    });
    return MEALS.map((m) => ({
      ...m,
      summary: counts[m.label] ? `${counts[m.label]} 项记录` : '',
    }));
  },

  // ============ 拍照 / 识别 ============

  /**
   * 处理照片上传事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onPhotoUpload: function (e) {
    const meal = (e && e.currentTarget && e.currentTarget.dataset.meal) || this.pendingMeal || '午餐';
    this.pendingMeal = meal;

    if (!api.isLoggedIn()) {
      wx.showModal({
        title: '登录后使用拍照识别',
        content: '拍照识别由云端视觉模型完成，登录后才能使用。',
        confirmText: '去登录',
        cancelText: '暂不',
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          if (res.confirm) {
            wx.navigateTo({ url: '/pages/login/login' });
          }
        },
      });
      return;
    }

    const that = this;
    wx.chooseMedia({
      count: 1,
      mediaType: ['image'],
      sourceType: ['camera', 'album'],
      sizeType: ['compressed'],
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        const file = (res.tempFiles && res.tempFiles[0]) || {};
        const photoPath = file.tempFilePath;
        if (!photoPath) return;

        that.setData({
          photoPath,
          recognizing: true,
          photoAnalyzed: false,
          photoReviewing: false,
          photoRecognized: false,
          analysisResult: null,
        });
        that.recognizePhoto(photoPath, meal);
      },
      /**
       * 接口调用失败的回调函数
       *
       * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
       * @returns {void} 无返回值
       */
      fail: (err) => {
        if (err && err.errMsg && err.errMsg.indexOf('cancel') > -1) return;
        console.error('选择图片失败:', err);
      },
    });
  },

  /** 调用后端视觉模型识别图片中的食物 */
  recognizePhoto: async function (photoPath, meal) {
    try {
      const result = await api.recognizeFood(photoPath);
      const foodName = String((result && result.food) || '').trim();
      if (!foodName || foodName === '未知食物' || foodName === '无法识别') {
        this.setData({ recognizing: false });
        util.showToast('未识别出明确食物，请换个角度或手动录入', 'none');
        return;
      }

      const rawGrams = Number(result.grams);
      const grams = rawGrams > 0 && rawGrams <= 5000 ? Math.round(rawGrams) : 100;
      const giResult = util.evaluateFoodGI(foodName);
      const mealConfig = this.data.mealTimes.find((m) => m.label === meal);
      /**
 * 将输入值转为保留 1 位小数的数字，无效值归为 null
       *
       * @param {*} value 待转换的输入值
       * @returns {number|null} 保留 1 位小数的数字；空值或非有限数返回 null
       */
      const toNumberOrNull = (value) => {
        if (value === null || value === undefined || value === '') return null;
        const num = Number(value);
        return Number.isFinite(num) ? Math.round(num * 10) / 10 : null;
      };

      const analysisResult = {
        foodName,
        ingredients: String((result && result.ingredients) || '').trim().slice(0, 200),
        amountValue: String(grams),
        mealTime: meal,
        mealIcon: (mealConfig && mealConfig.icon) || '☀️',
        giLevel: giResult.giLevel,
        giValue: giResult.giValue,
        suggestion: giResult.suggestion,
        calories: result.calories !== null && result.calories !== undefined
          ? Math.round(Number(result.calories))
          : null,
        carbohydrate: toNumberOrNull(result.carbohydrate),
        protein: toNumberOrNull(result.protein),
        fat: toNumberOrNull(result.fat),
        fiber: toNumberOrNull(result.fiber),
        sugar: toNumberOrNull(result.sugar),
      };

      this.setData({
        recognizing: false,
        photoRecognized: true,
        photoReviewing: true,
        recognizedFood: foodName,
        analysisResult,
      });
      util.showToast('识别完成，请核对后保存', 'none');
    } catch (error) {
      console.error('图片识别失败:', error);
      this.setData({ recognizing: false });
      const message = (error && error.message) || '识别失败，请重试';
      util.showToast(message, 'none');
    }
  },

  /** 识别结果：修改食物名称时同步更新升糖评估，并搜索后端食物库（/diet/foods） */
  onRecognitionFoodInput: function (e) {
    const value = e.detail.value;
    const result = this.data.analysisResult;
    if (!result) return;
    const giResult = util.evaluateFoodGI(String(value || '').trim() || ' ');
    this.setData({
      analysisResult: {
        ...result,
        foodName: value,
        giLevel: giResult.giLevel,
        giValue: giResult.giValue,
        suggestion: giResult.suggestion,
      },
    });

    const keyword = String(value || '').trim();
    if (!keyword || !api.isLoggedIn()) {
      if (this.foodSearchTimer) clearTimeout(this.foodSearchTimer);
      this.setData({ foodMatches: [] });
      return;
    }
    if (this.foodSearchTimer) clearTimeout(this.foodSearchTimer);
    this.foodSearchTimer = setTimeout(() => {
      this.searchFoodLibrary(keyword);
    }, 350);
  },

  /** 搜索后端食物库 */
  searchFoodLibrary: async function (keyword) {
    const text = String(keyword || '').trim();
    if (!text || !api.isLoggedIn()) {
      this.setData({ foodMatches: [] });
      return;
    }
    try {
      const res = await api.searchFoods(text);
      const current = String((this.data.analysisResult && this.data.analysisResult.foodName) || '').trim();
      if (current !== text) return;
      this.setData({ foodMatches: (res.items || res.data || []).slice(0, 5) });
    } catch (error) {
      this.setData({ foodMatches: [] });
    }
  },

  /** 选择食物库匹配项：按默认分量回填名称、分量与营养估算 */
  onPickFood: function (e) {
    const index = Number(e.currentTarget.dataset.index);
    const food = this.data.foodMatches[index];
    const result = this.data.analysisResult;
    if (!food || !result) return;

    const grams = Number(food.default_weight) > 0 ? Number(food.default_weight) : 100;
    const factor = grams / 100;
    /**
     * 按份量比例缩放营养值并保留 1 位小数
     *
     * @param {number|string|null} value 每 100g 的营养值
     * @returns {number|null} 缩放后的营养值；空值或非数字返回 null
     */
    const scale = (value) => {
      if (value === null || value === undefined || value === '') return null;
      const num = Number(value);
      return Number.isFinite(num) ? Math.round(num * factor * 10) / 10 : null;
    };
    const giResult = util.evaluateFoodGI(food.food_name);

    this.setData({
      foodMatches: [],
      analysisResult: {
        ...result,
        foodName: food.food_name,
        amountValue: String(Math.round(grams)),
        giLevel: giResult.giLevel,
        giValue: giResult.giValue,
        suggestion: giResult.suggestion,
        calories: food.calorie !== null && food.calorie !== undefined
          ? Math.round(Number(food.calorie) * factor)
          : null,
        carbohydrate: scale(food.carbohydrate),
        protein: scale(food.protein),
        fat: scale(food.fat),
        fiber: scale(food.fiber),
        sugar: null,
      },
    });
  },

  /** 识别结果：修改详细配料（食材明细） */
  onRecognitionIngredientsInput: function (e) {
    const result = this.data.analysisResult;
    if (!result) return;
    this.setData({
      analysisResult: { ...result, ingredients: e.detail.value },
    });
  },

  /** 识别结果：修改估算分量（克） */
  onRecognitionAmountInput: function (e) {
    const result = this.data.analysisResult;
    if (!result) return;
    this.setData({
      analysisResult: { ...result, amountValue: e.detail.value },
    });
  },

  /** 重新拍摄当前餐别 */
  onRetakePhoto: function () {
    this.setData({ foodMatches: [] });
    this.onPhotoUpload({
      currentTarget: { dataset: { meal: this.pendingMeal || (this.data.analysisResult && this.data.analysisResult.mealTime) || '午餐' } },
    });
  },

  /** 确认保存识别结果（允许用户先手动修正名称和分量） */
  confirmRecognition: function () {
    const result = this.data.analysisResult;
    if (!result) return;

    const foodName = String(result.foodName || '').trim();
    if (!foodName) {
      util.showToast('请输入食物名称', 'none');
      return;
    }
    const grams = parseFloat(result.amountValue);
    if (!(grams > 0)) {
      util.showToast('请输入估算分量（克）', 'none');
      return;
    }
    if (grams > 5000) {
      util.showToast('分量过大，请检查输入', 'none');
      return;
    }

    const giResult = util.evaluateFoodGI(foodName);
    const meal = result.mealTime || this.pendingMeal || '午餐';
    const mealInfo = MEALS.find((m) => m.label === meal) || MEALS[1];
    const amount = `${Math.round(grams * 10) / 10}克`;
    const hasNutrition = result.calories !== null && result.calories !== undefined;

    this.setData({
      photoReviewing: false,
      photoAnalyzed: true,
      analysisResult: {
        ...result,
        foodName,
        amount,
        giLevel: giResult.giLevel,
        giValue: giResult.giValue,
        suggestion: giResult.suggestion,
      },
    });
    this.saveDietRecord(foodName, amount, meal, giResult, mealInfo, {
      calories: hasNutrition ? Number(result.calories) : null,
      carbohydrate: result.carbohydrate !== null && result.carbohydrate !== undefined
        ? Number(result.carbohydrate)
        : null,
      ingredients: String(result.ingredients || '').trim(),
    });
  },

  // ============ 手动录入 ============

  /**
   * 切换输入模式
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  switchInputMode: function (e) {
    this.setData({
      inputMode: e.currentTarget.dataset.mode,
      analysisResult: null,
      photoReviewing: false,
    });
  },

  /**
   * 处理字段输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onFieldInput: function (e) {
    this.setData({ [`formData.${e.currentTarget.dataset.field}`]: e.detail.value });
  },

  /**
   * 处理单元变更事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onUnitChange: function (e) {
    this.setData({ 'formData.unitIndex': parseInt(e.detail.value) });
  },

  /**
   * 选择餐次时间
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  selectMealTime: function (e) {
    this.setData({ 'formData.mealTime': e.currentTarget.dataset.value });
  },

  /**
   * 开始分析
   *
   * @returns {void} 无返回值
   */
  startAnalysis: function () {
    const { foodName, amount, unitIndex, mealTime } = this.data.formData;
    if (!foodName.trim()) {
      util.showToast('请输入食物名称');
      return;
    }

    const amountStr = amount || '100';
    const unit = this.data.amountUnits[unitIndex];
    const mealInfo = this.data.mealTimes.find((m) => m.value === mealTime);
    const giResult = util.evaluateFoodGI(foodName);

    const result = {
      foodName,
      amount: `${amountStr}${unit}`,
      mealTime: mealInfo.label,
      mealIcon: mealInfo.icon,
      giLevel: giResult.giLevel,
      giValue: giResult.giValue,
      suggestion: giResult.suggestion,
    };

    this.setData({ analysisResult: result, photoReviewing: false });
    this.saveDietRecord(foodName, `${amountStr}${unit}`, mealInfo.label, giResult);
  },

  // ============ 记录保存 ============

  /**
   * 保存一条饮食记录到当前选中日期
   * 优先使用拍照识别的营养估算值；手动录入时升糖负载、嘌呤负载与热量为示例估算值
   */
  saveDietRecord: async function (foodName, amount, mealLabel, giResult, mealInfo, nutrition) {
    if (this.data.saving) return;
    this.setData({ saving: true });
    const grams = parseFloat(String(amount).replace(/[^\d.]/g, '')) || 100;
    const hasCarbs = nutrition && nutrition.carbohydrate !== null
      && nutrition.carbohydrate !== undefined && Number.isFinite(Number(nutrition.carbohydrate));
    const hasCalories = nutrition && nutrition.calories !== null
      && nutrition.calories !== undefined && Number.isFinite(Number(nutrition.calories));
    const carbs = hasCarbs ? Number(nutrition.carbohydrate) : grams * 0.2;  // 未识别时按 20% 可食部估算
    const sugarLoad = +(giResult.giValue * carbs / 100).toFixed(1);
    const purineLoad = +(grams * 0.075).toFixed(1);  // 估算嘌呤 mg
    const kcal = hasCalories ? Math.round(Number(nutrition.calories)) : Math.round(grams * 1.2);
    const ingredients = String((nutrition && nutrition.ingredients) || '').trim().slice(0, 255);

    const date = this.data.selectedDate;
    const time = util.getCurrentTime();

    let record = {
      id: `${Date.now()}`,
      foodName,
      ingredients,
      amount,
      meal: mealLabel,
      giLevel: giResult.giLevel,
      giValue: giResult.giValue,
      suggestion: giResult.suggestion,
      sugarLoad,
      purineLoad,
      kcal,
      date,
      time,
    };

    let remoteSaved = false;
    let remoteError = null;

    // 已登录：写入后端 /diet/add
    if (api.isLoggedIn()) {
      try {
        const payload = {
          meal_type: api.mealNameToType(mealLabel),
          food_content: foodName,
          amount,
          calories: kcal,
        };
        if (ingredients) payload.remark = ingredients;
        const eatAt = `${date}T${time}:00`;
        const timestamp = new Date(eatAt).getTime();
        if (!Number.isNaN(timestamp) && timestamp <= Date.now()) {
          payload.eat_at = eatAt;
        }
        const res = await api.addDiet(payload);
        remoteSaved = true;
        if (res && res.id !== undefined) {
          record = { ...api.toDietRecord(res), createTime: res.eat_at || eatAt };
        }
      } catch (error) {
        remoteError = error;
        console.warn('保存饮食记录到后端失败:', error);
      }
    }

    // 后端校验失败直接提示，不再写入本地兜底
    if (remoteError && [400, 422].includes(remoteError.statusCode)) {
      this.setData({ saving: false });
      util.showToast(remoteError.message || '饮食记录保存失败，请检查输入', 'none');
      return;
    }

    const list = this.dailyMap[date] || [];
    this.dailyMap[date] = [record, ...list];
    wx.setStorageSync(STORAGE_KEY, this.dailyMap);

    // 本地历史（供其它页面展示）
    const history = [record, ...this.data.dietHistory].slice(0, 20);
    this.setData({ dietHistory: history });
    wx.setStorageSync('dietHistory', history);

    // 刷新当前日期的列表、指标与日期条的记录点
    this.selectDate(date);
    // 同步刷新后端当日营养汇总
    this.loadDietSummary();

    // 未走后端（未登录或网络失败）时写入本地数据库集合兜底
    if (!remoteSaved) {
      try {
        const db = localDb.database();
        db.collection('diet_records')
          .add({ data: { ...record, createTime: db.serverDate() } })
          .catch((error) => console.warn('保存饮食记录失败:', error));
      } catch (error) {
        console.warn('保存饮食记录失败:', error);
      }
    }

    // 记录饮食累积成长值
    member.addGrowth({ title: '记录饮食', points: 10 });

    if (remoteError) {
      util.showToast('未同步后端，已保存到本机', 'none');
    }
    this.setData({ saving: false });
  },

  /**
   * 加载饮食历史
   *
   * @returns {Promise<void>} 无返回值；加载后刷新历史列表
   */
  loadDietHistory: async function () {
    const local = wx.getStorageSync('dietHistory') || [];
    this.setData({ dietHistory: local });

    if (!api.isLoggedIn()) return;

    try {
      // 拉取后端全部饮食记录（分页，最多 20 页）合并到按日期的本地视图
      const remoteItems = [];
      let page = 1;
      while (page <= 20) {
        const res = await api.listDiet({ page, page_size: 100 });
        const items = res.items || res.data || [];
        items.forEach((item) => remoteItems.push(api.toDietRecord(item)));
        if (items.length < 100 || remoteItems.length >= (Number(res.total) || 0)) break;
        page += 1;
      }

      const remoteByDate = {};
      remoteItems.forEach((item) => {
        if (!item.date) return;
        if (!remoteByDate[item.date]) remoteByDate[item.date] = [];
        remoteByDate[item.date].push(item);
      });

      // 先移除各日期下的旧云端记录（仅保留本地兜底记录），避免后端已删除的记录残留在视图中
      Object.keys(this.dailyMap).forEach((date) => {
        const localOnly = (this.dailyMap[date] || []).filter((item) => !item._remote);
        if (localOnly.length > 0) this.dailyMap[date] = localOnly;
        else delete this.dailyMap[date];
      });

      Object.keys(remoteByDate).forEach((date) => {
        const localOnly = (this.dailyMap[date] || []).filter((item) => !item._remote);
        const existingKeys = {};
        remoteByDate[date].forEach((item) => {
          existingKeys[`${item.time}|${item.foodName}|${item.amount}`] = true;
        });
        const pendingLocal = localOnly.filter(
          (item) => !existingKeys[`${item.time}|${item.foodName}|${item.amount}`]
        );
        this.dailyMap[date] = [...remoteByDate[date], ...pendingLocal];
      });

      const combinedHistory = remoteItems
        .concat(local.filter((item) => !item._remote))
        .slice(0, 20);
      this.setData({ dietHistory: combinedHistory });

      if (this.data.selectedDate) {
        this.selectDate(this.data.selectedDate);
      }
      await this.loadDietSummary();
    } catch (error) {
      console.warn('加载后端饮食记录失败，继续使用本地数据:', error);
    }
  },

  /** 加载后端每日营养汇总（/diet/summary） */
  loadDietSummary: async function () {
    if (!api.isLoggedIn()) {
      this.summaryMap = {};
      this.setData({ remoteSummary: null });
      return;
    }
    try {
      const res = await api.dietSummary();
      const map = {};
      (res.items || []).forEach((row) => {
        const date = String(row.stat_date || '').slice(0, 10);
        if (!date) return;
        map[date] = {
          mealCount: Number(row.meal_count) || 0,
          calories: Math.round(Number(row.total_calorie) || 0),
          carbohydrate: Number(row.total_carb) || 0,
          protein: Number(row.total_protein) || 0,
          fat: Number(row.total_fat) || 0,
        };
      });
      this.summaryMap = map;
      this.setData({
        remoteSummary: map[this.data.selectedDate] || null,
      });
    } catch (error) {
      console.warn('加载后端饮食汇总失败:', error);
    }
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 饮食健康分析',
      path: '/pages/diet/diet',
    };
  },
});
