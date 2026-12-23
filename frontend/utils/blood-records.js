/**
 * 糖康智护 - 血糖记录本地缓存工具
 * 云端写入失败时把记录保存到本地，读取时与云端数据合并
 */
const util = require('./util');

const LOCAL_RECORDS_KEY = 'recentBloodRecords';
const MAX_LOCAL_RECORDS = 50;

/**
 * 读取本地兜底血糖记录
 * @returns {Array}
 */
const readLocalRecords = () => {
  try {
    const list = wx.getStorageSync(LOCAL_RECORDS_KEY);
    return Array.isArray(list) ? list : [];
  } catch (error) {
    return [];
  }
};

/**
 * 写入本地兜底血糖记录
 * @param {Array} list
 */
const writeLocalRecords = (list) => {
  try {
    wx.setStorageSync(LOCAL_RECORDS_KEY, list.slice(0, MAX_LOCAL_RECORDS));
  } catch (error) {
    console.warn('写入本地血糖记录失败:', error);
  }
};

/**
 * 新增一条本地记录
 * @param {Object} record
 */
const addLocalRecord = (record) => {
  writeLocalRecords([record, ...readLocalRecords()]);
};

/**
 * 删除一条本地记录
 * @param {String} id
 */
const removeLocalRecord = (id) => {
  writeLocalRecords(readLocalRecords().filter((record) => record._id !== id));
};

/**
 * 判断是否为本地兜底记录
 * @param {String} id
 * @returns {Boolean}
 */
const isLocalRecordId = (id) => String(id).indexOf('local_') === 0;

/**
 * 合并云端记录与本地记录时用于去重
 * @param {Object} record
 * @returns {String}
 */
const buildRecordKey = (record) => {
  return [record.date, record.time, record.value, record.period].join('|');
};

/**
 * 按测量日期时间升序
 */
const compareRecordsAsc = (a, b) => {
  return `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`);
};

/**
 * 按测量日期时间降序
 */
const compareRecordsDesc = (a, b) => compareRecordsAsc(b, a);

/**
 * 为记录附加血糖水平评估
 * @param {Object} record
 * @returns {Object}
 */
const attachEvaluation = (record) => {
  const evaluation = util.evaluateBloodSugar(record.value, record.period);
  return {
    ...record,
    level: evaluation.level,
    label: evaluation.label,
  };
};

/**
 * 合并云端记录与本地记录（按日期时间去重，升序返回）
 * @param {Array} cloudRecords
 * @param {Array} localRecords
 * @returns {Array}
 */
const mergeRecords = (cloudRecords = [], localRecords = []) => {
  const existingKeys = {};
  cloudRecords.forEach((record) => {
    existingKeys[buildRecordKey(record)] = true;
  });

  const pendingLocal = localRecords.filter(
    (record) => !existingKeys[buildRecordKey(record)]
  );

  return [...cloudRecords, ...pendingLocal].sort(compareRecordsAsc);
};

module.exports = {
  LOCAL_RECORDS_KEY,
  MAX_LOCAL_RECORDS,
  readLocalRecords,
  writeLocalRecords,
  addLocalRecord,
  removeLocalRecord,
  isLocalRecordId,
  buildRecordKey,
  compareRecordsAsc,
  compareRecordsDesc,
  attachEvaluation,
  mergeRecords,
};
