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

/**
 * 深拷贝对象
 *
 * @param {*} value 数值或取值
 * @returns {string} 处理后的字符串
 */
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

/**
 * 读取集合
 *
 * @param {string} name 名称
 * @returns {string} 处理后的字符串
 */
const readCollection = (name) => {
  try {
    const list = wx.getStorageSync(PREFIX + name);
    return Array.isArray(list) ? list : [];
  } catch (error) {
    return [];
  }
};

/**
 * 写入集合数据
 *
 * @param {string} name 名称
 * @param {Array} list 数据列表
 * @returns {string} 处理后的字符串
 */
const writeCollection = (name, list) => {
  try {
    wx.setStorageSync(PREFIX + name, list);
  } catch (error) {
    console.warn(`[local-db] 写入集合 ${name} 失败:`, error);
  }
};

/**
 * 创建ID
 *
 * @param {string} name 名称
 * @returns {string} 处理后的字符串
 */
const createId = (name) => {
  return `${name}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
};

/**
 * 查询操作符
 */
const COMMAND = '__tk_cmd__';

/**
 * 生成命令
 *
 * @param {*} op 传入的 op
 * @param {*} value 数值或取值
 * @returns {*} 函数处理结果
 */
const makeCommand = (op, value) => ({
  [COMMAND]: true,
  op,
  value,
  /**
   * and
   *
   * @param {*} other 其他
   * @returns {*} 函数处理结果
   */
  and(other) {
    return makeCommand('and', [this, other]);
  },
});

const command = {
  /**
   * eq
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  eq: (value) => makeCommand('eq', value),
  /**
   * neq
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  neq: (value) => makeCommand('neq', value),
  /**
   * gt
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  gt: (value) => makeCommand('gt', value),
  /**
   * gte
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  gte: (value) => makeCommand('gte', value),
  /**
   * lt
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  lt: (value) => makeCommand('lt', value),
  /**
   * lte
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  lte: (value) => makeCommand('lte', value),
  /**
   * in
   *
   * @param {*} value 数值或取值
   * @returns {boolean} 判断结果（true / false）
   */
  in: (value) => makeCommand('in', value),
};

/**
 * 判断是否命令
 *
 * @param {*} value 数值或取值
 * @returns {boolean} 判断结果（true / false）
 */
const isCommand = (value) => !!(value && value[COMMAND]);

/**
 * 匹配条件
 *
 * @param {number} recordValue 记录数值
 * @param {*} condition 条件
 * @returns {boolean} 判断结果（true / false）
 */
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

/**
 * 匹配Where
 *
 * @param {Object} record 单条记录
 * @param {*} where 传入的 where
 * @returns {*} 函数处理结果
 */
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

/**
 * 比较数值
 *
 * @param {*} a 传入的 a
 * @param {*} b 传入的 b
 * @returns {Object} 封装后的结果对象
 */
const compareValues = (a, b) => {
  if (a === b) return 0;
  if (a === undefined || a === null) return -1;
  if (b === undefined || b === null) return 1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b));
};

class Query {
  /**
   * 构造函数
   *
   * @param {string} name 名称
   * @param {*} where 传入的 where
   * @param {*} orders 订单
   * @param {number} limitCount 限制统计
   * @returns {Object} 封装后的结果对象
   */
  constructor(name, where, orders, limitCount) {
    this.name = name;
    this.whereCondition = where || null;
    this.orders = orders || [];
    this.limitCount = limitCount || null;
  }

  /**
   * where
   *
   * @param {*} condition 条件
   * @returns {Object} 封装后的结果对象
   */
  where(condition) {
    return new Query(this.name, condition, this.orders, this.limitCount);
  }

  /**
   * 订单按
   *
   * @param {*} field 字段
   * @param {*} direction 传入的 direction
   * @returns {Object} 封装后的结果对象
   */
  orderBy(field, direction) {
    return new Query(
      this.name,
      this.whereCondition,
      [...this.orders, { field, direction: direction === 'desc' ? 'desc' : 'asc' }],
      this.limitCount
    );
  }

  /**
   * 限制
   *
   * @param {*} count 数量
   * @returns {Object} 封装后的结果对象
   */
  limit(count) {
    return new Query(this.name, this.whereCondition, this.orders, count);
  }

  /**
   * 获取
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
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
  /**
   * 构造函数
   *
   * @param {string} name 名称
   * @param {*} id 记录 ID
   * @returns {Object} 封装后的结果对象
   */
  constructor(name, id) {
    this.name = name;
    this.id = id;
  }

  /**
   * 获取
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async get() {
    const record = readCollection(this.name).find((item) => item._id === this.id);
    if (!record) {
      throw new Error(`[local-db] ${this.name} 中不存在文档 ${this.id}`);
    }
    return { data: clone(record) };
  }

  /**
   * 更新
   *
   * @param {*} { data } 数据
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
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

  /**
   * 移除
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async remove() {
    const list = readCollection(this.name);
    const next = list.filter((item) => item._id !== this.id);
    writeCollection(this.name, next);
    return { stats: { removed: list.length - next.length } };
  }
}

class Collection extends Query {
  /**
   * 构造函数
   *
   * @param {string} name 名称
   * @returns {Object} 封装后的结果对象
   */
  constructor(name) {
    super(name, null, [], null);
  }

  /**
   * 文档
   *
   * @param {*} id 记录 ID
   * @returns {Object} 封装后的结果对象
   */
  doc(id) {
    return new Document(this.name, id);
  }

  /**
   * 新增
   *
   * @param {*} { data } 数据
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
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

/**
 * 数据库
 *
 * @returns {void} 无返回值
 */
const database = () => ({
  command,
  /**
   * 服务端日期
   *
   * @returns {*} 函数处理结果
   */
  serverDate: () => Date.now(),
  /**
   * 集合
   *
   * @param {string} name 名称
   * @returns {*} 函数处理结果
   */
  collection: (name) => new Collection(name),
});

module.exports = {
  database,
  readCollection,
  writeCollection,
};