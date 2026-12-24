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
 * 深拷贝任意可序列化值（原始值直接返回，数组/普通对象递归复制）
 *
 * @param {*} value 待拷贝的值
 * @returns {*} 与输入结构相同但互不引用共享内存的新值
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
 * 读取本地集合的全部记录
 *
 * @param {string} name 集合名（不含 PREFIX）
 * @returns {Array<Object>} 记录数组；缓存为空、非数组或读取异常时返回空数组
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
 * 将集合的全部记录整体写回本地 Storage
 *
 * @param {string} name 集合名（不含 PREFIX）
 * @param {Array} list 待写入的记录数组
 * @returns {void} 无返回值；写入失败仅打印告警，不向调用方抛出
 */
const writeCollection = (name, list) => {
  try {
    wx.setStorageSync(PREFIX + name, list);
  } catch (error) {
    console.warn(`[local-db] 写入集合 ${name} 失败:`, error);
  }
};

/**
 * 生成带集合前缀的唯一记录 ID
 *
 * @param {string} name 集合名
 * @returns {string} 形如 `${name}_${时间戳36进制}${6位随机串}` 的 ID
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
 * @param {string} op 比较操作符（eq/neq/gt/gte/lt/lte/in）
 * @param {*} value 比较目标值
 * @returns {Object} 内部命令对象（带 COMMAND 标记，支持链式 and）
 */
const makeCommand = (op, value) => ({
  [COMMAND]: true,
  op,
  value,
  /**
   * and
   *
   * @param {Object} other 另一个命令对象
   * @returns {Object} 表示两个条件同时成立的组合命令
   */
  and(other) {
    return makeCommand('and', [this, other]);
  },
});

const command = {
  /**
   * 相等条件：字段值 === value
   *
   * @param {*} value 目标值
   * @returns {Object} 内部命令对象
   */
  eq: (value) => makeCommand('eq', value),
  /**
   * 不等条件：字段值 !== value
   *
   * @param {*} value 目标值
   * @returns {Object} 内部命令对象
   */
  neq: (value) => makeCommand('neq', value),
  /**
   * 大于条件：字段值 > value
   *
   * @param {number} value 目标值
   * @returns {Object} 内部命令对象
   */
  gt: (value) => makeCommand('gt', value),
  /**
   * 大于等于条件：字段值 >= value
   *
   * @param {number} value 目标值
   * @returns {Object} 内部命令对象
   */
  gte: (value) => makeCommand('gte', value),
  /**
   * 小于条件：字段值 < value
   *
   * @param {number} value 目标值
   * @returns {Object} 内部命令对象
   */
  lt: (value) => makeCommand('lt', value),
  /**
   * 小于等于条件：字段值 <= value
   *
   * @param {number} value 目标值
   * @returns {Object} 内部命令对象
   */
  lte: (value) => makeCommand('lte', value),
  /**
   * 属于条件：字段值包含在 value 数组中
   *
   * @param {Array} value 候选值数组
   * @returns {Object} 内部命令对象
   */
  in: (value) => makeCommand('in', value),
};

/**
 * 判断一个值是否为内部命令对象（带 COMMAND 标记）
 *
 * @param {*} value 待判断的值
 * @returns {boolean} 是内部命令对象返回 true
 */
const isCommand = (value) => !!(value && value[COMMAND]);

/**
 * 判断单个字段值是否满足条件（支持命令对象与直接等值比较）
 *
 * @param {*} recordValue 记录中取出的字段值
 * @param {*} condition 字段条件：命令对象、数组（in）或普通值（按 === 比较）
 * @returns {boolean} 满足返回 true；未知操作符或 in 取值非数组时返回 false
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
 * @param {Object} where 字段匹配条件（等值、嵌套对象或命令对象）
 * @returns {boolean} 记录是否满足全部条件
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
 * 比较两个值用于排序：数字按大小相减，其他按字符串 localeCompare
 *
 * @param {*} a 前一条记录的字段值
 * @param {*} b 后一条记录的字段值
 * @returns {number} 负数表示 a 在前，0 相等，正数表示 b 在前；空值排在最前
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
   * 构造查询（where/orderBy/limit 均返回新实例，不改动当前实例）
   *
   * @param {string} name 集合名
   * @param {Object|null} where 字段匹配条件（等值、嵌套对象或命令对象）
   * @param {Array<{field: string, direction: string}>} orders 排序规则列表
   * @param {number|null} limitCount 返回条数上限，null 表示不限制
   */
  constructor(name, where, orders, limitCount) {
    this.name = name;
    this.whereCondition = where || null;
    this.orders = orders || [];
    this.limitCount = limitCount || null;
  }

  /**
   * 设置字段匹配条件（覆盖原有条件）
   *
   * @param {Object} condition 字段匹配条件
   * @returns {Query} 携带新条件的查询实例
   */
  where(condition) {
    return new Query(this.name, condition, this.orders, this.limitCount);
  }

  /**
   * 追加排序规则（多字段排序按调用先后依次比较）
   *
   * @param {string} field 排序字段
   * @param {string} direction 排序方向：'desc' 降序，其余一律按升序处理
   * @returns {Query} 追加规则后的新查询实例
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
   * 限制返回条数
   *
   * @param {number} count 最大返回条数
   * @returns {Query} 设置上限后的新查询实例
   */
  limit(count) {
    return new Query(this.name, this.whereCondition, this.orders, count);
  }

  /**
   * 执行查询：过滤 -> 排序 -> 截断，返回克隆后的记录
   *
   * @returns {Promise<{data: Array<Object>}>} 查询结果集（与 wx.cloud 的 res.data 结构一致）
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
   * 构造单文档操作句柄
   *
   * @param {string} name 集合名
   * @param {string} id 文档 _id
   */
  constructor(name, id) {
    this.name = name;
    this.id = id;
  }

  /**
   * 按 _id 读取单个文档
   *
   * @returns {Promise<{data: Object}>} 文档克隆；文档不存在时 reject Error
   */
  async get() {
    const record = readCollection(this.name).find((item) => item._id === this.id);
    if (!record) {
      throw new Error(`[local-db] ${this.name} 中不存在文档 ${this.id}`);
    }
    return { data: clone(record) };
  }

  /**
   * 合并更新文档字段（payload 中的 _id 会被忽略，不允许改主键）
   *
   * @param {Object} options 更新参数，data 为待合并的字段对象
   * @returns {Promise<{stats: {updated: number}}>} 更新统计；文档不存在时 reject Error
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
   * 按 _id 删除文档（不存在时静默成功，removed 为 0）
   *
   * @returns {Promise<{stats: {removed: number}}>} 实际删除的条数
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
   * 构造集合句柄（继承 Query，可直接链式 where/orderBy/limit/get）
   *
   * @param {string} name 集合名
   */
  constructor(name) {
    super(name, null, [], null);
  }

  /**
   * 获取指定文档的操作句柄
   *
   * @param {string} id 文档 _id
   * @returns {Document} 单文档操作对象
   */
  doc(id) {
    return new Document(this.name, id);
  }

  /**
   * 新增记录：自动生成 _id 与本地占位 _openid，并插入到集合最前
   *
   * @param {Object} options 新增参数，data 为记录内容
   * @returns {Promise<{_id: string}>} 新记录的主键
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
 * 创建与 wx.cloud.database() 接口对齐的本地数据库对象
 *
 * @returns {Object} 含 command、serverDate、collection 的数据库入口
 */
const database = () => ({
  command,
  /**
   * 服务端日期（本地模式下直接返回当前毫秒时间戳）
   *
   * @returns {number} 当前时间戳（毫秒）
   */
  serverDate: () => Date.now(),
  /**
   * 集合
   *
   * @param {string} name 集合名
   * @returns {Object} 集合操作入口（支持 where/orderBy/limit/get/add 等）
   */
  collection: (name) => new Collection(name),
});

module.exports = {
  database,
  readCollection,
  writeCollection,
};