/**
 * 糖康智护 - 本地数据库适配层
 * 在未配置云开发集合/云函数时，为小程序提供与 wx.cloud.database() 基本一致的接口，
 * 数据持久化到本地 Storage，保证血糖、用药、饮食、运动、报告等页面可完整离线运行。
 *
 * 支持的接口：
 *   db.collection(name).add({ data })
 *   db.collection(name).doc(id).get() / update({ data }) / remove()
 *   db.collection(name).where(cond).orderBy(field, dir).limit(n).get()
 *   db.collection(name).orderBy(...).limit(n).get()
 *   db.command.gte/lte/gt/lt/eq/neq/in/and
 *   db.serverDate()
 */

const PREFIX = 'tk_db_';

const clone = (value) => {
  if (value === null || value === undefined) return value;
  if (Array.isArray(value)) return value.map(clone);
  if (typeof value === 'object') {
    const result = {};
    Object.keys(value).forEach((key) => {
      result[key] = clone(value[key]);
    });
    return result;
  }
  return value;
};

const readCollection = (name) => {
  try {
    const list = wx.getStorageSync(PREFIX + name);
    return Array.isArray(list) ? list : [];
  } catch (error) {
    return [];
  }
};

const writeCollection = (name, list) => {
  try {
    wx.setStorageSync(PREFIX + name, list);
  } catch (error) {
    console.warn(`[local-db] 写入集合 ${name} 失败:`, error);
  }
};

const createId = (name) => {
  return `${name}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
};

/**
 * 查询操作符
 */
const COMMAND = '__tk_cmd__';

const makeCommand = (op, value) => ({
  [COMMAND]: true,
  op,
  value,
  and(other) {
    return makeCommand('and', [this, other]);
  },
});

const command = {
  eq: (value) => makeCommand('eq', value),
  neq: (value) => makeCommand('neq', value),
  gt: (value) => makeCommand('gt', value),
  gte: (value) => makeCommand('gte', value),
  lt: (value) => makeCommand('lt', value),
  lte: (value) => makeCommand('lte', value),
  in: (value) => makeCommand('in', value),
};

const isCommand = (value) => !!(value && value[COMMAND]);

const matchCondition = (recordValue, condition) => {
  if (isCommand(condition)) {
    switch (condition.op) {
      case 'eq':
        return recordValue === condition.value;
      case 'neq':
        return recordValue !== condition.value;
      case 'gt':
        return recordValue > condition.value;
      case 'gte':
        return recordValue >= condition.value;
      case 'lt':
        return recordValue < condition.value;
      case 'lte':
        return recordValue <= condition.value;
      case 'in':
        return Array.isArray(condition.value) && condition.value.indexOf(recordValue) > -1;
      case 'and':
        return condition.value.every((item) => matchCondition(recordValue, item));
      default:
        return false;
    }
  }
  return recordValue === condition;
};

const matchWhere = (record, where) => {
  if (!where) return true;
  return Object.keys(where).every((key) => {
    const condition = where[key];
    const recordValue = key.split('.').reduce((obj, part) => (obj == null ? undefined : obj[part]), record);
    if (condition && typeof condition === 'object' && !isCommand(condition) && !Array.isArray(condition)) {
      return matchWhere(recordValue || {}, condition);
    }
    return matchCondition(recordValue, condition);
  });
};

const compareValues = (a, b) => {
  if (a === b) return 0;
  if (a === undefined || a === null) return -1;
  if (b === undefined || b === null) return 1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b));
};

class Query {
  constructor(name, where, orders, limitCount) {
    this.name = name;
    this.whereCondition = where || null;
    this.orders = orders || [];
    this.limitCount = limitCount || null;
  }

  where(condition) {
    return new Query(this.name, condition, this.orders, this.limitCount);
  }

  orderBy(field, direction) {
    return new Query(
      this.name,
      this.whereCondition,
      [...this.orders, { field, direction: direction === 'desc' ? 'desc' : 'asc' }],
      this.limitCount
    );
  }

  limit(count) {
    return new Query(this.name, this.whereCondition, this.orders, count);
  }

  async get() {
    let list = readCollection(this.name).filter((record) => matchWhere(record, this.whereCondition));
    if (this.orders.length) {
      list = list.slice().sort((a, b) => {
        for (let i = 0; i < this.orders.length; i++) {
          const { field, direction } = this.orders[i];
          const result = compareValues(a[field], b[field]);
          if (result !== 0) return direction === 'desc' ? -result : result;
        }
        return 0;
      });
    }
    if (typeof this.limitCount === 'number') {
      list = list.slice(0, this.limitCount);
    }
    return { data: clone(list) };
  }
}

class Document {
  constructor(name, id) {
    this.name = name;
    this.id = id;
  }

  async get() {
    const record = readCollection(this.name).find((item) => item._id === this.id);
    if (!record) {
      throw new Error(`[local-db] ${this.name} 中不存在文档 ${this.id}`);
    }
    return { data: clone(record) };
  }

  async update({ data }) {
    const list = readCollection(this.name);
    const index = list.findIndex((item) => item._id === this.id);
    if (index === -1) {
      throw new Error(`[local-db] ${this.name} 中不存在文档 ${this.id}`);
    }
    const { _id, ...rest } = data || {};
    list[index] = { ...list[index], ...clone(rest), _id: this.id };
    writeCollection(this.name, list);
    return { stats: { updated: 1 } };
  }

  async remove() {
    const list = readCollection(this.name);
    const next = list.filter((item) => item._id !== this.id);
    writeCollection(this.name, next);
    return { stats: { removed: list.length - next.length } };
  }
}

class Collection extends Query {
  constructor(name) {
    super(name, null, [], null);
  }

  doc(id) {
    return new Document(this.name, id);
  }

  async add({ data }) {
    const list = readCollection(this.name);
    const record = {
      ...clone(data || {}),
      _id: createId(this.name),
      _openid: 'local_user',
    };
    list.unshift(record);
    writeCollection(this.name, list);
    return { _id: record._id };
  }
}

const database = () => ({
  command,
  serverDate: () => Date.now(),
  collection: (name) => new Collection(name),
});

module.exports = {
  database,
  readCollection,
  writeCollection,
};