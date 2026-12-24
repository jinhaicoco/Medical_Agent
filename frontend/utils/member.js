/**
 * 糖康智护 - 会员成长体系
 * 通过健康行为累积成长值，自动升级会员等级并解锁权益。
 * 数据全部保存在本地 Storage，保证离线可用。
 */
const LEVELS = [
  { name: '普通会员', need: 0, desc: '完成基础健康管理', color: '#7A8BA8' },
  { name: '银卡会员', need: 1000, desc: '连续记录与活跃使用', color: '#8FA6C4' },
  { name: '金卡会员', need: 3000, desc: '长期稳定管理健康', color: '#D9A441' },
  { name: '钻石会员', need: 8000, desc: '年度健康达人和家庭守护者', color: '#7C6CF0' },
];

const GROWTH_KEY = 'growthValue';
const HISTORY_KEY = 'growthHistory';
const CHECKIN_KEY = 'memberCheckin';
const ONCE_KEYS_KEY = 'growthOnceKeys';

/**
 * 读取当前成长值
 *
 * @returns {number} 成长值；缓存为空或非数字时返回 0
 */
const getGrowth = () => Number(wx.getStorageSync(GROWTH_KEY)) || 0;

/**
 * 按成长值计算当前等级、下一等级与升级进度
 *
 * @param {number} growth 当前成长值
 * @returns {{current: Object, currentIndex: number, next: Object|null, progress: number, levelName: string}}
 *   progress 为当前等级内的完成百分比（0~100，已满级固定 100）
 */
const getLevelInfo = (growth) => {
  let currentIndex = 0;
  LEVELS.forEach((level, index) => {
    if (growth >= level.need) currentIndex = index;
  });
  const current = LEVELS[currentIndex];
  const next = LEVELS[currentIndex + 1] || null;
  let progress = 100;
  if (next) {
    const span = next.need - current.need;
    progress = Math.min(100, Math.max(0, Math.round(((growth - current.need) / span) * 100)));
  }
  return {
    current,
    currentIndex,
    next,
    progress,
    levelName: current.name,
  };
};

/**
 * 读取成长值变动历史
 *
 * @returns {Array<{id: string, title: string, points: number, time: string}>} 历史记录；缓存非法时返回空数组
 */
const readHistory = () => {
  const list = wx.getStorageSync(HISTORY_KEY);
  return Array.isArray(list) ? list : [];
};

/**
 * 将当前时间格式化为 YYYY-MM-DD HH:mm
 *
 * @returns {string} 本地时间字符串（用于历史记录展示）
 */
const formatNow = () => {
  const d = new Date();
  /**
   * 两位补零
   *
   * @param {number} n 待格式化数字
   * @returns {string} 不足两位时前置补 0 的字符串
   */
  const pad = (n) => (n < 10 ? '0' + n : '' + n);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

/**
 * 获取今日日期字符串（YYYY-MM-DD）
 *
 * @returns {string} 本地时区的今日日期
 */
const getToday = () => {
  const d = new Date();
  /**
   * 两位补零
   *
   * @param {number} n 待格式化数字
   * @returns {string} 不足两位时前置补 0 的字符串
   */
  const pad = (n) => (n < 10 ? '0' + n : '' + n);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

/**
 * 获取昨日日期字符串（YYYY-MM-DD，用于判断连续签到）
 *
 * @returns {string} 本地时区的昨日日期
 */
const getYesterday = () => {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  /**
   * 两位补零
   *
   * @param {number} n 待格式化数字
   * @returns {string} 不足两位时前置补 0 的字符串
   */
  const pad = (n) => (n < 10 ? '0' + n : '' + n);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

/**
 * 增加成长值
 * @param {Object} options { title, points, onceKey }
 * @returns {Object} { added, growth, levelUp, level }
 */
const addGrowth = ({ title, points, onceKey }) => {
  const growth = getGrowth();

  if (onceKey) {
    const keys = wx.getStorageSync(ONCE_KEYS_KEY) || [];
    if (keys.indexOf(onceKey) > -1) {
      return { added: false, growth, levelUp: false, level: getLevelInfo(growth).levelName };
    }
    keys.push(onceKey);
    // 只保留最近 500 个去重键，避免缓存无限增长
    wx.setStorageSync(ONCE_KEYS_KEY, keys.slice(-500));
  }

  const beforeLevel = getLevelInfo(growth).levelName;
  const nextGrowth = growth + (Number(points) || 0);
  wx.setStorageSync(GROWTH_KEY, nextGrowth);

  const history = readHistory();
  history.unshift({
    id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
    title: title || '健康行为奖励',
    points: Number(points) || 0,
    time: formatNow(),
  });
  wx.setStorageSync(HISTORY_KEY, history.slice(0, 50));

  const afterLevel = getLevelInfo(nextGrowth).levelName;
  return {
    added: true,
    growth: nextGrowth,
    levelUp: afterLevel !== beforeLevel,
    level: afterLevel,
  };
};

/**
 * 每日签到
 */
const checkin = () => {
  const today = getToday();
  const record = wx.getStorageSync(CHECKIN_KEY) || { lastDate: '', streak: 0 };
  if (record.lastDate === today) {
    return { ok: false, message: '今天已经签到过了', streak: record.streak };
  }
  const streak = record.lastDate === getYesterday() ? (record.streak || 0) + 1 : 1;
  wx.setStorageSync(CHECKIN_KEY, { lastDate: today, streak });

  // 连续第 7 天额外奖励 10 成长值
  const bonus = streak % 7 === 0 ? 10 : 0;
  const result = addGrowth({
    title: `每日签到（连续 ${streak} 天）`,
    points: 5 + bonus,
  });
  return {
    ok: true,
    streak,
    points: 5 + bonus,
    growth: result.growth,
    levelUp: result.levelUp,
    level: result.level,
  };
};

/**
 * 获取当日签到状态与当前有效连续天数（断签后连续天数按 0 展示）
 *
 * @returns {{checkedToday: boolean, streak: number}} 签到信息
 */
const getCheckinInfo = () => {
  const today = getToday();
  const record = wx.getStorageSync(CHECKIN_KEY) || { lastDate: '', streak: 0 };
  const checkedToday = record.lastDate === today;
  // 断签后展示的连续天数归零
  const activeStreak = checkedToday || record.lastDate === getYesterday() ? record.streak || 0 : 0;
  return {
    checkedToday,
    streak: activeStreak,
  };
};

/**
 * 汇总会员中心展示所需的全部数据
 *
 * @returns {Object} 成长值、等级信息、签到信息与最近 50 条历史记录的组合对象
 */
const getSummary = () => {
  const growth = getGrowth();
  const levelInfo = getLevelInfo(growth);
  const checkinInfo = getCheckinInfo();
  return {
    growth,
    ...levelInfo,
    ...checkinInfo,
    history: readHistory(),
  };
};

module.exports = {
  LEVELS,
  getGrowth,
  getLevelInfo,
  addGrowth,
  checkin,
  getCheckinInfo,
  getSummary,
  getToday,
};