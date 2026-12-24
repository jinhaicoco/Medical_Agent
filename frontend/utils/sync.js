/**
 * 糖康智护 - 本地数据同步
 *
 * 登录后把本地演示模式产生的血糖记录上传到后端：
 *   - 来源：本地数据库集合 blood_sugar + 本地兜底缓存 recentBloodRecords
 *   - 去重：按 日期|时间|血糖值|时段 与后端已有记录比对，已存在则只清理本地副本
 *   - 未来时间的记录跳过（后端只接受不晚于当前时间的测量时间），保留在本机
 *   - 上传成功后从本地队列移除，避免重复上传
 */
const api = require('./api');
const localDb = require('./local-db');
const bloodRecords = require('./blood-records');

/**
 * 构建键
 *
 * @param {Object} record 单条记录
 * @returns {Promise<*>} 异步处理结果
 */
const buildKey = (record) =>
  [
    record.date,
    record.time,
    Number(record.value).toFixed(1),
    api.normalizePeriod(record.period),
  ].join('|');

/**
 * 规范化候选
 *
 * @param {Object} record 单条记录
 * @returns {Promise<*>} 异步处理结果
 */
const normalizeCandidate = (record) => {
  if (!record || typeof record !== 'object') return null;
  const value = Number(record.value);
  if (!Number.isFinite(value) || value <= 0) return null;
  const date = record.date || '';
  const time = record.time || '00:00';
  if (!date) return null;
  return {
    ...record,
    value,
    date,
    time,
    period: api.normalizePeriod(record.period),
  };
};

/**
 * 移除已同步
 *
 * @param {*} source 来源
 * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
 */
const removeSynced = async (source) => {
  if (!source || !source.id) return;
  try {
    if (source.type === 'fallback') {
      bloodRecords.removeLocalRecord(source.id);
    } else if (source.type === 'collection') {
      await localDb.database().collection('blood_sugar').doc(source.id).remove();
    }
  } catch (error) {
    console.warn('[sync] 清理本地血糖记录失败:', error);
  }
};

/**
 * 同步本机血糖记录到后端
 * @returns {Promise<{uploaded:number, skipped:number, failed:number}>}
 */
const syncLocalBloodRecords = async () => {
  const result = { uploaded: 0, skipped: 0, failed: 0 };
  if (!api.isLoggedIn()) return result;

  const candidates = [];
  const seen = {};

  /**
   * 推送
   *
   * @param {Object} record 单条记录
   * @param {*} source 来源
   * @returns {Promise<*>} 异步处理结果
   */
  const push = (record, source) => {
    const normalized = normalizeCandidate(record);
    if (!normalized) return;
    const key = buildKey(normalized);
    if (seen[key]) return;
    seen[key] = true;
    candidates.push({ record: normalized, source });
  };

  try {
    const collection = localDb.readCollection('blood_sugar') || [];
    collection.forEach((item) => push(item, { type: 'collection', id: item._id }));
  } catch (error) {
    console.warn('[sync] 读取本地 blood_sugar 集合失败:', error);
  }
  try {
    const fallback = bloodRecords.readLocalRecords() || [];
    fallback.forEach((item) => push(item, { type: 'fallback', id: item._id }));
  } catch (error) {
    console.warn('[sync] 读取本地兜底记录失败:', error);
  }

  if (!candidates.length) return result;

  const dates = Array.from(new Set(candidates.map((item) => item.record.date))).sort();
  const existing = {};
  try {
    const remote = await api.fetchGlucoseRecords(dates[0], dates[dates.length - 1]);
    remote.forEach((record) => {
      existing[buildKey(record)] = true;
    });
  } catch (error) {
    console.warn('[sync] 拉取后端血糖记录失败，稍后再试:', error);
    result.failed = candidates.length;
    return result;
  }

  const now = Date.now();
  for (let i = 0; i < candidates.length; i += 1) {
    const { record, source } = candidates[i];
    const key = buildKey(record);
    // 首次启动写入的演示血糖仅用于未登录本地展示，不上传到真实账号
    if (record.remark === '示例记录') {
      result.skipped += 1;
      await removeSynced(source);
      continue;
    }
    if (existing[key]) {
      result.skipped += 1;
      await removeSynced(source);
      continue;
    }

    const timestamp = new Date(`${record.date}T${record.time}:00`).getTime();
    if (!Number.isNaN(timestamp) && timestamp > now) {
      // 未来时间记录保留在本地，等时间到了再同步
      result.skipped += 1;
      continue;
    }

    try {
      await api.addGlucose(record);
      existing[key] = true;
      result.uploaded += 1;
      await removeSynced(source);
    } catch (error) {
      console.warn('[sync] 上传本机血糖记录失败:', error);
      result.failed += 1;
    }
  }

  return result;
};

module.exports = {
  syncLocalBloodRecords,
};
