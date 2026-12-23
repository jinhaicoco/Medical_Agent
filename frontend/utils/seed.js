/**
 * 糖康智护 - 首次启动示例数据
 * 仅在本地数据库为空时写入一组演示用血糖记录，方便直接查看首页、趋势图与报告效果。
 * 用户自己新增记录后，首页会优先展示最新一条真实记录。
 */
const localDb = require('./local-db');
const util = require('./util');

const SEED_FLAG = 'tk_demo_seeded_v1';

const seedDemoData = () => {
  try {
    if (wx.getStorageSync(SEED_FLAG)) return;
    const db = localDb.database();
    const existing = localDb.readCollection('blood_sugar');
    if (existing.length > 0) {
      wx.setStorageSync(SEED_FLAG, true);
      return;
    }

    // 以今天为最后一天，生成近 7 天血糖示例
    const samples = [
      { offset: 6, time: '07:20', period: '空腹', value: 6.8 },
      { offset: 5, time: '07:15', period: '空腹', value: 7.1 },
      { offset: 4, time: '07:30', period: '空腹', value: 6.5 },
      { offset: 3, time: '07:10', period: '空腹', value: 6.3 },
      { offset: 2, time: '07:25', period: '空腹', value: 6.9 },
      { offset: 1, time: '07:18', period: '空腹', value: 6.4 },
      { offset: 0, time: '07:20', period: '空腹', value: 6.1 },
    ];

    const now = new Date();
    samples.forEach((item) => {
      const d = new Date(now);
      d.setDate(now.getDate() - item.offset);
      const date = util.formatDate(d);
      db.collection('blood_sugar').add({
        data: {
          value: item.value,
          date,
          time: item.time,
          period: item.period,
          remark: '示例记录',
          createTime: d.getTime(),
        },
      });
    });

    // 最新一条同步缓存给首页兜底使用
    wx.setStorageSync('latestBloodSugar', {
      value: 6.1,
      period: '空腹',
      time: '07:20',
      level: 'normal',
      label: '正常',
    });
    wx.setStorageSync(SEED_FLAG, true);
  } catch (error) {
    console.warn('写入示例数据失败:', error);
  }
};

module.exports = { seedDemoData };