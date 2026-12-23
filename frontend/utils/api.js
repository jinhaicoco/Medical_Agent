/**
 * 糖康智护 - 后端接口目录
 *
 * 对应后端 TangKang schema 模式（backend/.env: DATABASE_SCHEMA_MODE=tangkang）下的
 * FastAPI 路由，所有函数返回 Promise。页面优先调用这里的语义化方法，
 * 不要直接拼 URL。
 *
 * 认证说明：
 *   - 登录把手机号/用户名 + 密码提交到 POST /login（表单编码）；
 *   - 登录成功后调用 completeLogin(tokens) 保存令牌并拉取用户资料；
 *   - 其余接口由 utils/request.js 自动附带 Authorization: Bearer。
 */
const request = require('./request');
const util = require('./util');

const {
  get,
  post,
  put,
  del,
  setTokens,
  getToken,
  getRefreshToken,
  clearAuth,
  isLoggedIn,
  upload,
  BASE_URL,
} = request;

// ============ 数据映射（后端字段 <-> 页面字段） ============

// 后端 measure_type：1空腹 2餐前 3餐后2小时 4睡前 5凌晨 6随机
const MEASURE_TYPE_TO_PERIOD = {
  1: '空腹',
  2: '餐前',
  3: '餐后2h',
  4: '睡前',
  5: '随机',
  6: '随机',
};

const PERIOD_ALIASES = {
  餐后两小时: '餐后2h',
  餐后2小时: '餐后2h',
  早餐后2小时: '餐后2h',
  凌晨: '随机',
};

const normalizePeriod = (period) => {
  if (!period) return '随机';
  return PERIOD_ALIASES[period] || period;
};

const maskPhone = (phone) => {
  const text = String(phone || '');
  if (text.length !== 11) return text;
  return `${text.slice(0, 3)}****${text.slice(-4)}`;
};

/** 拆分后端 datetime 字符串为页面使用的 date/time */
const splitDateTime = (value) => {
  const text = String(value || '').replace('T', ' ').trim();
  if (!text) return { date: '', time: '' };
  const [datePart, timePart = '00:00:00'] = text.split(' ');
  return { date: datePart, time: timePart.slice(0, 5) };
};

/**
 * 后端血糖记录转换为页面记录结构（与本地 blood_sugar 集合字段一致）
 */
const toBloodRecord = (item = {}) => {
  const { date, time } = splitDateTime(item.record_time || item.measure_at);
  const value = item.glucose_value !== undefined
    ? item.glucose_value
    : item.measure_value;
  const period =
    MEASURE_TYPE_TO_PERIOD[Number(item.measure_type)] ||
    normalizePeriod(item.measure_period);

  return {
    _id: item.id !== undefined && item.id !== null ? String(item.id) : `remote_${Date.now()}`,
    _remote: true,
    value: Number(value),
    date,
    time,
    period,
    remark: item.remark || '',
    createTime: item.record_time || item.measure_at || '',
    status: item.status,
    status_name: item.status_name,
  };
};

// ============ 饮食 / 运动 / 用药映射（后端字段 -> 页面字段） ============

const MEAL_TYPE_TO_NAME = { 1: '早餐', 2: '午餐', 3: '晚餐', 4: '加餐' };
const NAME_TO_MEAL_TYPE = { 早餐: 1, 午餐: 2, 晚餐: 3, 加餐: 4 };
const INTENSITY_TO_KEY = { 1: 'low', 2: 'medium', 3: 'high' };

/**
 * 后端饮食记录 -> 饮食页面记录
 * 页面字段：foodName / amount / meal / giLevel / giValue / suggestion / sugarLoad / purineLoad / kcal / date / time
 */
const toDietRecord = (item = {}) => {
  const { date, time } = splitDateTime(item.eat_at || item.meal_time);
  const items = Array.isArray(item.items) ? item.items : [];
  const foodName =
    item.food_content ||
    items.map((entry) => entry.food_name).filter(Boolean).join('、') ||
    '饮食记录';
  const meal =
    item.meal_type_name || MEAL_TYPE_TO_NAME[Number(item.meal_type)] || '加餐';
  const first = items[0] || {};
  const weightG = Number(first.weight_g) || 100;
  const rawCalories =
    item.total_calorie !== undefined ? item.total_calorie : item.calories;
  const kcal = Math.round(Number(rawCalories) || 0);

  const giBase = util.evaluateFoodGI(foodName);
  const rawGi = first.gi;
  const giValue =
    rawGi !== null && rawGi !== undefined && rawGi !== ''
      ? Number(rawGi)
      : giBase.giValue;
  const giLevel = giValue <= 55 ? 'low' : giValue <= 70 ? 'mid' : 'high';
  const carbs = Number(first.carbohydrate) || weightG * 0.2;

  return {
    id: item.id !== undefined && item.id !== null ? String(item.id) : `remote_diet_${Date.now()}`,
    _id: item.id !== undefined && item.id !== null ? `remote_diet_${item.id}` : `remote_diet_${Date.now()}`,
    _remote: true,
    foodName,
    ingredients: item.remark || '',
    amount: `${Math.round(weightG)}克`,
    meal,
    giLevel,
    giValue,
    suggestion: giBase.suggestion,
    sugarLoad: +(giValue * carbs / 100).toFixed(1),
    purineLoad: +(weightG * 0.075).toFixed(1),
    kcal,
    date,
    time,
    createTime: item.eat_at || item.meal_time || '',
  };
};

/** 饮食页面餐别 -> 后端 meal_type 数值 */
const mealNameToType = (mealLabel) => NAME_TO_MEAL_TYPE[mealLabel] || 1;

/**
 * 后端运动记录 -> 运动页面记录
 * 页面字段：type / duration / intensity / intensityLabel / calories / date / time
 */
const toExerciseRecord = (item = {}) => {
  const { date, time } = splitDateTime(item.start_at || item.sport_time);
  const intensityValue = Number(item.intensity);
  const label =
    item.intensity_label || item.intensity_name || '中等';
  const duration = Number(
    item.duration_min !== undefined ? item.duration_min : item.duration
  ) || 0;
  const rawCalories =
    item.calories !== undefined ? item.calories : item.calorie;
  return {
    _id: item.id !== undefined && item.id !== null ? `remote_sport_${item.id}` : `remote_sport_${Date.now()}`,
    _remote: true,
    type: item.sport_type || item.exercise_name || '运动',
    duration,
    intensity: INTENSITY_TO_KEY[intensityValue] || 'medium',
    intensityLabel: label,
    calories: Math.round(Number(rawCalories) || 0),
    date,
    time,
    remark: item.remark || '',
    createTime: item.start_at || item.sport_time || '',
  };
};

/**
 * 后端用药方案 + 今日服药日志 -> 用药页面药品结构
 * 页面字段：_id / name / dosage / times / frequencyLabel / taken
 */
const toMedicineRecord = (plan = {}, todayLogs = []) => {
  const plans = Array.isArray(plan.plans) ? plan.plans : [];
  const times = plans
    .map((entry) => entry.remind_time)
    .filter(Boolean)
    .sort();

  const repeatRaw = plans[0] && plans[0].repeat_days;
  const repeatDays = String(repeatRaw || '')
    .split(',')
    .map((day) => Number(day))
    .filter((day) => day >= 1 && day <= 7)
    .sort((a, b) => a - b);

  let frequency = 'daily';
  let frequencyLabel = '每日';
  if (repeatDays.length && repeatDays.length <= 3) {
    frequency = 'weekly';
    frequencyLabel = '每周';
  } else if (repeatDays.length && repeatDays.length < 7) {
    frequency = 'everyOtherDay';
    frequencyLabel = '隔日';
  }

  const myLogs = todayLogs.filter(
    (log) => String(log.medication_id) === String(plan.id)
  );
  const taken =
    myLogs.length > 0 && myLogs.every((log) => Number(log.status) === 1);

  return {
    _id: plan.id !== undefined && plan.id !== null ? String(plan.id) : `remote_med_${Date.now()}`,
    _remote: true,
    name: plan.drug_name || '',
    dosage: `${Number(plan.dosage) || ''}${plan.dosage_unit || 'mg'}`,
    dosageValue: Number(plan.dosage) || 0,
    dosageUnit: plan.dosage_unit || 'mg',
    times,
    repeatDays,
    frequency,
    frequencyLabel,
    isActive: Number(plan.status) === 1,
    taken,
    todayLogs: myLogs,
  };
};

// ============ 认证 ============

/**
 * 账号密码登录（手机号或用户名）
 * 后端 /login 使用 OAuth2PasswordRequestForm，必须提交表单编码
 */
const login = (username, password) =>
  request.request({
    url: '/login',
    method: 'POST',
    data: `username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}`,
    header: { 'Content-Type': 'application/x-www-form-urlencoded' },
    auth: false,
    silent: true,
  });

/** 注册：{ username, phone, password, nickname?, gender? } */
const register = (payload) =>
  post('/register', payload, { auth: false, silent: true });

/** 微信手机号一键登录：code 为 getPhoneNumber 返回的 code */
const wechatPhoneLogin = (code, wechatCode) =>
  post(
    '/login/wechat-phone',
    { code, wechat_code: wechatCode || undefined },
    { auth: false, silent: true }
  );

/** 微信一键登录：code 为 wx.login 返回的 code，首次登录自动创建并绑定账号 */
const wechatLogin = (code) =>
  post('/login/wechat', { code }, { auth: false, silent: true });

const getProfile = () => get('/user/profile');

const updateProfile = (data) => put('/user/profile', data);

const changePassword = (oldPassword, newPassword) =>
  put('/user/change-password', {
    old_password: oldPassword,
    new_password: newPassword,
  });

/**
 * 登录成功后的统一收尾：保存令牌、拉取用户资料、写入全局登录态
 * @param {Object} tokens 登录接口响应（access_token / refresh_token / expires_in）
 */
const completeLogin = async (tokens = {}) => {
  setTokens(tokens);

  let profile = null;
  try {
    profile = await getProfile();
  } catch (error) {
    console.warn('[api] 拉取用户资料失败，使用登录接口返回的账号信息:', error);
  }

  const rawPhone = (profile && profile.phone) || '';
  const userInfo = {
    userId: profile ? profile.id : undefined,
    nickName:
      (profile && (profile.nickname || profile.username)) ||
      tokens.username ||
      '糖友',
    phone: maskPhone(rawPhone) || rawPhone,
    rawPhone,
    avatarUrl: (profile && profile.avatar_url) || '',
  };

  try {
    getApp().setUserInfo(userInfo);
  } catch (error) {
    // App 尚未初始化时直接写缓存
    wx.setStorageSync('userInfo', userInfo);
  }

  return { tokens, profile, userInfo };
};

/** 退出登录：通知后端撤销 refresh 会话，再清理本地登录态 */
const logout = async () => {
  if (getToken()) {
    try {
      await post(
        '/auth/logout',
        { refresh_token: getRefreshToken() || null },
        { silent: true, timeout: 5000, notifyAuthError: false }
      );
    } catch (error) {
      // 后端不可用或令牌已失效时仍要清理本地登录态
    }
  }
  clearAuth();
};

// ============ 血糖 ============

/**
 * 新增血糖记录（页面结构：{ value, period, date, time, remark }）
 */
const addGlucose = (record = {}) => {
  const payload = {
    glucose_value: Number(record.value),
    measure_period: normalizePeriod(record.period),
    source: 1,
    remark: record.remark || undefined,
  };

  // 用户补录过去时间时带上 record_time；若晚于当前时间则交给服务端取当前时间
  if (record.date && record.time) {
    const recordTime = `${record.date}T${record.time}:00`;
    const timestamp = new Date(recordTime).getTime();
    if (!Number.isNaN(timestamp) && timestamp <= Date.now()) {
      payload.record_time = recordTime;
    }
  }

  return post('/glucose/add', payload);
};

/** 分页查询血糖记录（原始后端结构）：{ start, end, page, page_size } */
const listGlucose = (params = {}) => get('/glucose/list', params);

/**
 * 查询指定日期区间内的全部血糖记录，自动翻页并转换为页面结构
 * @param {String} start YYYY-MM-DD
 * @param {String} end YYYY-MM-DD
 */
const fetchGlucoseRecords = async (start, end) => {
  const pageSize = 100;
  const records = [];
  let page = 1;

  while (page <= 100) {
    const res = await listGlucose({
      start: start || undefined,
      end: end || undefined,
      page,
      page_size: pageSize,
    });
    const items = res.items || res.data || [];
    items.forEach((item) => records.push(toBloodRecord(item)));
    const total = Number(res.total) || 0;
    if (items.length < pageSize || records.length >= total) break;
    page += 1;
  }

  return records;
};

const updateGlucose = (recordId, record = {}) => {
  const payload = {};
  if (record.value !== undefined) payload.glucose_value = Number(record.value);
  if (record.period !== undefined) payload.measure_period = normalizePeriod(record.period);
  if (record.remark !== undefined) payload.remark = record.remark;
  if (record.date && record.time) {
    const recordTime = `${record.date}T${record.time}:00`;
    if (new Date(recordTime).getTime() <= Date.now()) {
      payload.record_time = recordTime;
    }
  }
  return put(`/glucose/update/${recordId}`, payload);
};

const deleteGlucose = (recordId) => del(`/glucose/delete/${recordId}`);

const glucoseTrend = () => get('/glucose/trend');

/** 血糖统计：{ start?, end?, days? } */
const glucoseStats = (params = {}) => get('/glucose/stats', params);

// ============ 饮食 ============

/** 新增饮食：{ meal_type: 1-4, eat_at?, food_content?, calories?, amount?, items?: [{food_id, weight_g}] } */
const addDiet = (payload) => post('/diet/add', payload);

/** 拍照识别食物（上传图片，由后端视觉模型识别名称与营养估算；模型较慢，超时放宽到 180 秒） */
const recognizeFood = (filePath) =>
  upload('/diet/recognize', filePath, { name: 'file', timeout: 180000 });

const listDiet = (params = {}) => get('/diet/list', params);

const updateDiet = (recordId, payload) => put(`/diet/update/${recordId}`, payload);

const deleteDiet = (recordId) => del(`/diet/delete/${recordId}`);

const searchFoods = (search) => get('/diet/foods', { search });

const dietSummary = () => get('/diet/summary');

// ============ 运动 ============

/** 新增运动：{ exercise_name, duration_min, intensity: 1-3, start_at?, met?, steps?, remark? } */
const addSport = (payload) => post('/sport/add', payload);

const listSport = (params = {}) => get('/sport/list', params);

const updateSport = (recordId, payload) => put(`/sport/update/${recordId}`, payload);

const deleteSport = (recordId) => del(`/sport/delete/${recordId}`);

const searchExercises = (search) => get('/sport/exercises', { search });

/** 同步微信运动步数汇总（后端返回 today_steps / week_steps） */
const syncWeRun = () => post('/sport/werun', {});

const sportSummary = () => get('/sport/summary');

// ============ 用药 ============

/**
 * 新增用药方案：
 * { drug_name, dosage, dosage_unit='mg', times=['08:00'], repeat_days=[1..7], ... }
 */
const createMedicinePlan = (payload) => post('/medicine/plan', payload);

const listMedicinePlans = (params = {}) => get('/medicine/plan', params);

const updateMedicinePlan = (medicationId, payload) =>
  put(`/medicine/plan/${medicationId}`, payload);

const deleteMedicinePlan = (medicationId) =>
  del(`/medicine/plan/${medicationId}`);

const listMedicationRecords = (params = {}) => get('/medicine/list', params);

const todayMedicine = () => get('/medicine/today');

const generateMedicineLogs = () => post('/medicine/generate-logs', {});

/** 记录服药：status 为 'taken' 或 'skipped' */
const recordMedicineIntake = (logId, status, remark) =>
  post(`/medicine/intake/${logId}`, { status, remark });

const medicineAdherence = () => get('/medicine/adherence');

/** 某个用药方案最近 N 天的服药记录 */
const getMedicinePlanLogs = (medicationId, days = 30) =>
  get(`/medicine/plan/${medicationId}/logs`, { days });

// ============ 首页概览 / 报告 / 通知 ============

const homeOverview = () => get('/home/overview');

/** 生成健康报告：{ report_type: 1(周报) | 2(月报), start_date, end_date } */
const generateReport = (payload) => post('/report/generate', payload);

const latestReport = () => get('/report/latest');

const getReport = (reportId) => get(`/report/${reportId}`);

const listNotifications = (params = {}) => get('/notifications', params);

const unreadNotificationCount = () => get('/notifications/unread-count');

const markNotificationRead = (notificationId) =>
  post(`/notifications/${notificationId}/read`, {});

const markAllNotificationsRead = () => post('/notifications/read-all', {});

// ============ 设备 ============

const listDevices = (params = {}) => get('/devices', params);

const addDevice = (payload) => post('/devices', payload);

const updateDevice = (deviceId, payload) => put(`/devices/${deviceId}`, payload);

const deleteDevice = (deviceId) => del(`/devices/${deviceId}`);

// ============ 内容中心 / 反馈 ============

const listArticles = (params = {}) => get('/articles', params);

const listFavoriteArticles = (params = {}) => get('/articles/favorites', params);

const articleDetail = (articleId) => get(`/articles/${articleId}`);

const favoriteArticle = (articleId) => post(`/articles/${articleId}/favorite`, {});

const unfavoriteArticle = (articleId) =>
  del(`/articles/${articleId}/favorite`);

const todayTips = () => get('/tips/today');

const listBanners = () => get('/banners');

const aiFaq = () => get('/ai/faq');

/** 系统字典（如 measure_type / meal_type / diabetes_type 等） */
const getDictionary = (dictType) => get(`/dictionary/${encodeURIComponent(dictType)}`);

const submitFeedback = (payload) => post('/feedback', payload);

const listFeedback = (params = {}) => get('/feedback', params);

// ============ AI 对话 ============

/** AI 问答（RAG + 工具调用较慢，后端超时 120 秒，前端放宽到 150 秒以便拿到后端错误信息） */
const chat = (payload) => post('/chat', payload, { timeout: 150000, silent: true });

const chatHistory = (params = {}) => get('/chat/history', params);

const deleteChatHistory = (sessionRef) =>
  del(`/chat/history/${encodeURIComponent(sessionRef)}`);

const renameChatHistory = (sessionRef, title) =>
  put(`/chat/history/${encodeURIComponent(sessionRef)}`, { title });

const clearChatHistory = () => del('/chat/history');

const chatFeedback = (messageId, feedback) =>
  post(`/chat/messages/${messageId}/feedback`, { feedback }, { silent: true });

// ============ 个人中心 / 会员 / 亲友 ============

const getSettings = () => get('/user/settings');

const updateSettings = (payload) => put('/user/settings', payload);

const listHealthGoals = () => get('/health/goals');

const createHealthGoal = (payload) => post('/health/goals', payload);

const updateHealthGoal = (goalId, payload) => put(`/health/goals/${goalId}`, payload);

const deleteHealthGoal = (goalId) => del(`/health/goals/${goalId}`);

const memberOverview = () => get('/member/overview');

const memberCheckin = () => post('/member/checkin', {});

const memberPoints = () => get('/member/points');

/** 会员钱包：余额、充值选项与流水 */
const memberWallet = () => get('/member/wallet');

/** 钱包充值：{ amount: number } */
const memberRecharge = (amount) => post('/member/wallet/recharge', { amount });

/** 我的优惠券与积分兑换模板 */
const memberCoupons = () => get('/member/coupons');

/** 用积分兑换优惠券：{ key } */
const memberExchangeCoupon = (key) => post('/member/coupons/exchange', { key });

/** 积分商城商品（含会员价） */
const memberProducts = () => get('/member/products');

/** 我的订单列表 */
const memberOrders = () => get('/member/orders');

/** 创建订单：{ product_id, quantity, coupon_id? } */
const memberCreateOrder = (payload) => post('/member/orders', payload);

/** 取消订单并退回钱包余额 */
const memberCancelOrder = (orderId) => post(`/member/orders/${orderId}/cancel`, {});

/** 积分总览与排行榜（/points） */
const pointsOverview = (params = {}) => get('/points', params);

/** 数据库版每日签到（POST /points/checkin） */
const pointsCheckin = () => post('/points/checkin', {});

/** 数据库版券包：我的优惠券（/coupons）与领券中心（/coupons/templates） */
const couponCenter = (params = {}) => get('/coupons', params);

const couponTemplates = () => get('/coupons/templates');

const receiveCoupon = (templateId) => post(`/coupons/receive/${templateId}`, {});

/** 数据库版钱包与流水（/wallet） */
const cloudWallet = (params = {}) => get('/wallet', params);

/** 数据库版订单只读列表与详情（/orders、/orders/{id}） */
const cloudOrders = (params = {}) => get('/orders', params);

const cloudOrderDetail = (orderId) => get(`/orders/${orderId}`);

/** 登录设备（refresh 会话）列表与下线 */
const listAuthSessions = () => get('/auth/sessions');

const revokeAuthSession = (sessionId) => del(`/auth/sessions/${sessionId}`);

/** 亲友绑定（新）：生成/接受邀请码、绑定列表、权限、解除、共享摘要 */
const createFamilyInvite = () => post('/family/bind/create', {});

const acceptFamilyInvite = (inviteCode) =>
  post('/family/bind/accept', { invite_code: inviteCode });

const acceptFamilyBinding = (relationId) =>
  put(`/family/bind/${relationId}/accept`, {});

const updateFamilyPermission = (relationId, permission) =>
  put(`/family/bind/${relationId}/permission`, { permission });

const deleteFamilyBinding = (relationId) =>
  del(`/family/bind/${relationId}`);

const familySharedSummary = (ownerId, days = 7) =>
  get(`/family/shared/${ownerId}/summary`, { days });

const listFamilyBindings = () => get('/family/bindings');

/** 旧版亲友绑定：按手机号直接绑定（POST /family/bind）、列表与解除 */
const bindFamilyByPhone = (relativePhone, relation) =>
  post('/family/bind', { relative_phone: relativePhone, relation });

const listLegacyFamilyBindings = () => get('/family/bind/list');

const deleteLegacyFamilyBinding = (relationId) =>
  del(`/family/bind/delete/${relationId}`);

const createFamilyBind = (payload) => post('/family/bind/create', payload);

const listFamilyContacts = () => get('/family/contact/list');

const addFamilyContact = (payload) => post('/family/contact/add', payload);

const updateFamilyContact = (contactId, payload) =>
  put(`/family/contact/update/${contactId}`, payload);

const deleteFamilyContact = (contactId) =>
  del(`/family/contact/delete/${contactId}`);

module.exports = {
  BASE_URL,
  // 底层
  request: request.request,
  get,
  post,
  put,
  del,
  upload,
  isLoggedIn,
  // 认证
  login,
  register,
  wechatPhoneLogin,
  wechatLogin,
  getProfile,
  updateProfile,
  changePassword,
  completeLogin,
  logout,
  // 血糖
  addGlucose,
  listGlucose,
  fetchGlucoseRecords,
  updateGlucose,
  deleteGlucose,
  glucoseTrend,
  glucoseStats,
  toBloodRecord,
  normalizePeriod,
  toDietRecord,
  mealNameToType,
  toExerciseRecord,
  toMedicineRecord,
  // 饮食
  addDiet,
  recognizeFood,
  listDiet,
  updateDiet,
  deleteDiet,
  searchFoods,
  dietSummary,
  // 运动
  addSport,
  listSport,
  updateSport,
  deleteSport,
  searchExercises,
  syncWeRun,
  sportSummary,
  // 用药
  createMedicinePlan,
  listMedicinePlans,
  updateMedicinePlan,
  deleteMedicinePlan,
  listMedicationRecords,
  todayMedicine,
  generateMedicineLogs,
  recordMedicineIntake,
  medicineAdherence,
  getMedicinePlanLogs,
  // 概览 / 报告 / 通知
  homeOverview,
  generateReport,
  latestReport,
  getReport,
  listNotifications,
  unreadNotificationCount,
  markNotificationRead,
  markAllNotificationsRead,
  // 设备
  listDevices,
  addDevice,
  updateDevice,
  deleteDevice,
  // 内容 / 反馈
  listArticles,
  listFavoriteArticles,
  articleDetail,
  favoriteArticle,
  unfavoriteArticle,
  todayTips,
  listBanners,
  aiFaq,
  getDictionary,
  submitFeedback,
  listFeedback,
  // AI
  chat,
  chatHistory,
  deleteChatHistory,
  renameChatHistory,
  clearChatHistory,
  chatFeedback,
  // 设置 / 会员 / 亲友
  getSettings,
  updateSettings,
  listHealthGoals,
  createHealthGoal,
  updateHealthGoal,
  deleteHealthGoal,
  memberOverview,
  memberCheckin,
  memberPoints,
  memberWallet,
  memberRecharge,
  memberCoupons,
  memberExchangeCoupon,
  memberProducts,
  memberOrders,
  memberCreateOrder,
  memberCancelOrder,
  pointsOverview,
  pointsCheckin,
  couponCenter,
  couponTemplates,
  receiveCoupon,
  cloudWallet,
  cloudOrders,
  cloudOrderDetail,
  listAuthSessions,
  revokeAuthSession,
  listFamilyBindings,
  createFamilyInvite,
  acceptFamilyInvite,
  acceptFamilyBinding,
  updateFamilyPermission,
  deleteFamilyBinding,
  familySharedSummary,
  createFamilyBind,
  bindFamilyByPhone,
  listLegacyFamilyBindings,
  deleteLegacyFamilyBinding,
  listFamilyContacts,
  addFamilyContact,
  updateFamilyContact,
  deleteFamilyContact,
};
