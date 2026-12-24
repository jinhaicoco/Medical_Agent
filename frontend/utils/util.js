/**
 * 糖康智护 - 公共工具函数
 * 包含日期格式化、数据校验、血糖评估等通用方法
 */

/**
 * 格式化日期为 YYYY-MM-DD
 * @param {Date} date - 日期对象
 * @returns {String} 格式化后的日期字符串
 */
const formatDate = (date) => {
  const year = date.getFullYear();
  const month = date.getMonth() + 1;
  const day = date.getDate();
  return [year, month, day].map(formatNumber).join('-');
};

/**
 * 格式化时间为 HH:MM
 * @param {Date} date - 日期对象
 * @returns {String} 格式化后的时间字符串
 */
const formatTime = (date) => {
  const hour = date.getHours();
  const minute = date.getMinutes();
  return [hour, minute].map(formatNumber).join(':');
};

/**
 * 格式化日期时间为 YYYY-MM-DD HH:MM:SS
 * @param {Date} date - 日期对象
 * @returns {String} 完整日期时间字符串
 */
const formatDateTime = (date) => {
  return formatDate(date) + ' ' + formatTime(date) + ':' + formatNumber(date.getSeconds());
};

/**
 * 数字补零（小于10时前面补0）
 * @param {Number} n - 数字
 * @returns {String} 补零后的字符串
 */
const formatNumber = (n) => {
  n = n.toString();
  return n[1] ? n : '0' + n;
};

/**
 * 获取当前日期字符串 YYYY-MM-DD
 * @returns {String}
 */
const getCurrentDate = () => {
  return formatDate(new Date());
};

/**
 * 获取当前时间字符串 HH:MM
 * @returns {String}
 */
const getCurrentTime = () => {
  return formatTime(new Date());
};

/**
 * 获取本周的日期范围
 * @returns {Object} { start: 'YYYY-MM-DD', end: 'YYYY-MM-DD' }
 */
const getCurrentWeekRange = () => {
  const now = new Date();
  const dayOfWeek = now.getDay() || 7; // 周日为7
  const monday = new Date(now);
  monday.setDate(now.getDate() - dayOfWeek + 1);
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  return {
    start: formatDate(monday),
    end: formatDate(sunday),
  };
};

/**
 * 获取本月的日期范围
 * @returns {Object} { start: 'YYYY-MM-DD', end: 'YYYY-MM-DD' }
 */
const getCurrentMonthRange = () => {
  const now = new Date();
  const firstDay = new Date(now.getFullYear(), now.getMonth(), 1);
  const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  return {
    start: formatDate(firstDay),
    end: formatDate(lastDay),
  };
};

/**
 * 获取过去 N 天的日期数组
 * @param {Number} days - 天数
 * @returns {Array<String>} 日期字符串数组
 */
const getRecentDates = (days) => {
  const dates = [];
  const now = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(d.getDate() - i);
    dates.push(formatDate(d));
  }
  return dates;
};

/**
 * 血糖值评估
 * 根据中国2型糖尿病防治指南标准
 * @param {Number} value - 血糖值 (mmol/L)
 * @param {String} period - 测量时段 (空腹/餐前/餐后2h/睡前/随机)
 * @returns {Object} { level: 'low'|'normal'|'high', label: '偏低'|'正常'|'偏高', color: String }
 */
const evaluateBloodSugar = (value, period) => {
  // 空腹血糖标准：3.9-6.1 mmol/L
  // 餐后2h血糖标准：<7.8 mmol/L
  let low, normal, high;

  if (period === '空腹' || period === '餐前') {
    low = 3.9;
    normal = 6.1;
    high = 7.0;
  } else if (period === '餐后2h') {
    low = 4.4;
    normal = 7.8;
    high = 10.0;
  } else {
    // 睡前/随机
    low = 3.9;
    normal = 7.8;
    high = 11.1;
  }

  if (value < low) {
    return { level: 'low', label: '偏低', color: '#FAAD14' };
  } else if (value <= normal) {
    return { level: 'normal', label: '正常', color: '#52C41A' };
  } else if (value <= high) {
    return { level: 'high', label: '偏高', color: '#FF7A45' };
  } else {
    return { level: 'danger', label: '过高', color: '#FF4D4F' };
  }
};

/**
 * 计算血糖达标率
 * 达标标准：空腹 3.9-7.0，餐后 <10.0
 * @param {Array} records - 血糖记录数组
 * @returns {Number} 达标率 (0-100)
 */
const calculateComplianceRate = (records) => {
  if (!records || records.length === 0) return 0;

  let compliant = 0;
  records.forEach((record) => {
    const { value, period } = record;
    let isCompliant = false;
    if (period === '空腹' || period === '餐前') {
      isCompliant = value >= 3.9 && value <= 7.0;
    } else if (period === '餐后2h') {
      isCompliant = value <= 10.0;
    } else {
      isCompliant = value >= 3.9 && value <= 10.0;
    }
    if (isCompliant) compliant++;
  });

  return Math.round((compliant / records.length) * 100);
};

/**
 * 食物升糖指数粗略评估（模拟数据）
 * @param {String} foodName - 食物名称
 * @returns {Object} { giLevel: '低'|'中'|'高', giValue: Number, suggestion: String }
 */
const evaluateFoodGI = (foodName) => {
  // 内置食物 GI 数据库（简化版）
  // giLevel: 'low'=低, 'mid'=中, 'high'=高
  const giDatabase = {
    '白米饭': { giValue: 83, giLevel: 'high', suggestion: '建议替换为糙米饭或杂粮饭，控制摄入量在150g以内' },
    '馒头': { giValue: 88, giLevel: 'high', suggestion: '建议选择全麦馒头，搭配蔬菜和蛋白质食物一起食用' },
    '面条': { giValue: 81, giLevel: 'high', suggestion: '建议选择荞麦面或全麦面，煮得稍硬一些可降低升糖速度' },
    '苹果': { giValue: 36, giLevel: 'low', suggestion: '苹果升糖指数较低，适合作为加餐水果，建议每次半个' },
    '香蕉': { giValue: 52, giLevel: 'mid', suggestion: '香蕉含糖量较高，建议搭配坚果食用，每次不超过一根' },
    '西兰花': { giValue: 15, giLevel: 'low', suggestion: '西兰花升糖指数极低，富含膳食纤维，适合糖尿病患者日常食用' },
    '鸡蛋': { giValue: 0, giLevel: 'low', suggestion: '鸡蛋不含碳水化合物，是优质蛋白质来源，建议每天1-2个' },
    '牛奶': { giValue: 27, giLevel: 'low', suggestion: '建议选择低脂或脱脂牛奶，每天250ml为宜' },
    '燕麦': { giValue: 55, giLevel: 'low', suggestion: '选择传统燕麦片而非即食燕麦，搭配坚果和少量水果' },
    '红薯': { giValue: 54, giLevel: 'mid', suggestion: '红薯升糖指数中等，建议替代部分主食，每次不超过100g' },
    '土豆': { giValue: 62, giLevel: 'mid', suggestion: '土豆淀粉含量高，建议作为主食食用，避免油炸' },
    '西瓜': { giValue: 72, giLevel: 'high', suggestion: '西瓜升糖速度快，建议少量食用或避免，每次不超过100g' },
    '番茄': { giValue: 30, giLevel: 'low', suggestion: '番茄升糖指数低，富含番茄红素，可放心食用' },
    '豆腐': { giValue: 15, giLevel: 'low', suggestion: '豆腐升糖指数低，是优质植物蛋白，适合日常食用' },
    '鱼肉': { giValue: 0, giLevel: 'low', suggestion: '鱼肉不含碳水，富含Omega-3脂肪酸，建议每周2-3次' },
    '西兰花炒肉': { giValue: 20, giLevel: 'low', suggestion: '荤素搭配均衡，升糖影响小，建议少油烹饪' },
    '鸡胸肉': { giValue: 0, giLevel: 'low', suggestion: '鸡胸肉是优质低脂蛋白，适合糖尿病患者' },
    '面包': { giValue: 75, giLevel: 'high', suggestion: '面包升糖较快，建议选全麦面包并控制分量，搭配蛋白质和蔬菜' },
    '粥': { giValue: 70, giLevel: 'high', suggestion: '粥糊化程度高、升糖快，建议少喝稀粥，搭配鸡蛋、蔬菜一起吃' },
    '糙米饭': { giValue: 55, giLevel: 'mid', suggestion: '糙米饭升糖比白米饭慢，建议替代部分白米饭食用' },
    '杂粮饭': { giValue: 54, giLevel: 'mid', suggestion: '杂粮饭膳食纤维丰富，可替代部分精白主食' },
    '全麦面包': { giValue: 45, giLevel: 'low', suggestion: '全麦面包升糖相对较慢，注意查看配料表并控制分量' },
    '玉米': { giValue: 55, giLevel: 'mid', suggestion: '玉米可作为主食的一部分，注意相应减少米饭摄入量' },
    '豆浆': { giValue: 34, giLevel: 'low', suggestion: '无糖豆浆是较好选择，建议不要额外加糖' },
    '酸奶': { giValue: 36, giLevel: 'low', suggestion: '建议选择无糖酸奶，注意查看营养成分表' },
    '牛肉': { giValue: 0, giLevel: 'low', suggestion: '牛肉富含优质蛋白，建议少油烹调并控制分量' },
    '猪肉': { giValue: 0, giLevel: 'low', suggestion: '猪肉建议选择瘦肉，避免油炸和过多肥肉' },
    '虾': { giValue: 0, giLevel: 'low', suggestion: '虾是优质低脂蛋白来源，注意清淡烹调' },
  };

  // 模糊匹配食物名称；混合食物（如“牛奶、面包”）取其中升糖指数最高的一项，避免低估
  let matchedKeys = Object.keys(giDatabase).filter((key) => foodName.includes(key));
  if (matchedKeys.length > 0) {
    // 去掉被更长匹配项包含的短名称，如“全麦面包”不应再按“面包”重复评估
    matchedKeys = matchedKeys.filter(
      (key) => !matchedKeys.some((other) => other !== key && other.includes(key))
    );
  } else {
    const key = Object.keys(giDatabase).find((item) => item.includes(foodName));
    if (key) matchedKeys = [key];
  }
  if (matchedKeys.length > 0) {
    return matchedKeys
      .map((key) => giDatabase[key])
      .reduce((highest, item) => (item.giValue > highest.giValue ? item : highest));
  }

  // 默认返回
  return {
    giValue: 50,
    giLevel: 'mid',
    suggestion: '建议记录食物摄入量，注意餐后2小时监测血糖变化',
  };
};

/**
 * 根据血糖水平推荐运动方案（模拟规则）
 * @param {Number} avgBloodSugar - 近期平均血糖
 * @returns {Object} 运动建议
 */
const recommendExercise = (avgBloodSugar) => {
  if (avgBloodSugar > 13.9) {
    return {
      level: 'danger',
      title: '血糖较高，暂不建议剧烈运动',
      suggestion: '建议先就医调整血糖，可选择散步等低强度活动',
      exercises: [
        { name: '散步', duration: 15, intensity: '低' },
        { name: '太极拳', duration: 10, intensity: '低' },
      ],
    };
  } else if (avgBloodSugar > 10.0) {
    return {
      level: 'warning',
      title: '血糖偏高，建议温和运动',
      suggestion: '适量运动有助于降低血糖，但需注意避免低血糖',
      exercises: [
        { name: '快走', duration: 30, intensity: '中' },
        { name: '太极拳', duration: 20, intensity: '中' },
        { name: '瑜伽', duration: 20, intensity: '中' },
      ],
    };
  } else if (avgBloodSugar >= 3.9) {
    return {
      level: 'normal',
      title: '血糖正常，可进行常规运动',
      suggestion: '保持规律运动习惯，每周至少150分钟中等强度运动',
      exercises: [
        { name: '快走', duration: 40, intensity: '中' },
        { name: '慢跑', duration: 30, intensity: '中' },
        { name: '游泳', duration: 30, intensity: '中' },
        { name: '骑车', duration: 40, intensity: '中' },
      ],
    };
  } else {
    return {
      level: 'low',
      title: '血糖偏低，运动前请先补充碳水',
      suggestion: '低血糖时不宜运动，请先吃些糖果或饼干，15分钟后再测',
      exercises: [],
    };
  }
};

/**
 * 生成唯一ID
 * @returns {String}
 */
const generateId = () => {
  return Date.now().toString(36) + Math.random().toString(36).substr(2);
};

/**
 * 防抖函数
 * @param {Function} fn - 要执行的函数
 * @param {Number} delay - 延迟毫秒数
 * @returns {Function}
 */
const debounce = (fn, delay = 300) => {
  let timer = null;
  return function (...args) {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      fn.apply(this, args);
    }, delay);
  };
};

/**
 * 节流函数
 * @param {Function} fn - 要执行的函数
 * @param {Number} interval - 间隔毫秒数
 * @returns {Function}
 */
const throttle = (fn, interval = 300) => {
  let lastTime = 0;
  return function (...args) {
    const now = Date.now();
    if (now - lastTime >= interval) {
      lastTime = now;
      fn.apply(this, args);
    }
  };
};

/**
 * Toast 提示封装
 * @param {String} title - 提示文字
 * @param {String} icon - 图标类型
 */
const showToast = (title, icon = 'none') => {
  wx.showToast({
    title,
    icon,
    duration: 2000,
  });
};

/**
 * 显示加载中
 * @param {String} title - 加载文字
 */
const showLoading = (title = '加载中...') => {
  wx.showLoading({
    title,
    mask: true,
  });
};

/**
 * 隐藏加载中
 */
const hideLoading = () => {
  wx.hideLoading();
};

/**
 * 确认对话框
 * @param {String} content - 内容
 * @returns {Promise<Boolean>}
 */
const showConfirm = (content) => {
  return new Promise((resolve) => {
    wx.showModal({
      title: '提示',
      content,
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        resolve(res.confirm);
      },
    });
  });
};

module.exports = {
  formatDate,
  formatTime,
  formatDateTime,
  formatNumber,
  getCurrentDate,
  getCurrentTime,
  getCurrentWeekRange,
  getCurrentMonthRange,
  getRecentDates,
  evaluateBloodSugar,
  calculateComplianceRate,
  evaluateFoodGI,
  recommendExercise,
  generateId,
  debounce,
  throttle,
  showToast,
  showLoading,
  hideLoading,
  showConfirm,
};
