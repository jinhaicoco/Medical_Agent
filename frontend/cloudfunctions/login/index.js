/**
 * 用户登录云函数
 * 功能：获取微信用户 openid，绑定手机号
 * 返回格式：{ code: 0, message: 'success', data: { openid: 'xxx' } }
 */
const cloud = require('wx-server-sdk');

// 初始化云开发环境
cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV,
});

// 获取数据库引用
const db = cloud.database();

/**
 * 云函数入口函数
 * @param {Object} event - 调用参数
 * @param {String} event.action - 操作类型: 'login' | 'bindPhone' | 'getUserInfo'
 * @param {Object} event.data - 附加数据
 * @param {Object} context - 云函数上下文（包含 openid, appid 等）
 */
exports.main = async (event, context) => {
  const { action = 'login', data = {} } = event;

  // 获取用户 openid（微信自动注入到 context 中）
  const { OPENID, APPID, UNIONID } = cloud.getWXContext();

  if (!OPENID) {
    return {
      code: -1,
      message: '获取用户信息失败，请重新授权',
      data: null,
    };
  }

  try {
    switch (action) {
      case 'login':
        // 用户登录：查询或创建用户记录
        return await handleLogin(db, OPENID);

      case 'bindPhone':
        // 绑定手机号
        return await handleBindPhone(db, OPENID, data);

      case 'getUserInfo':
        // 获取用户信息
        return await handleGetUserInfo(db, OPENID);

      default:
        return {
          code: -1,
          message: `未知操作类型: ${action}`,
          data: null,
        };
    }
  } catch (error) {
    console.error('云函数执行错误:', error);
    return {
      code: -1,
      message: error.message || '服务器内部错误',
      data: null,
    };
  }
};

/**
 * 处理用户登录
 * 查询 users 集合中是否存在该用户，不存在则创建
 * @param {Object} db - 数据库引用
 * @param {String} openid - 用户 openid
 * @returns {Object} 统一响应格式
 */
async function handleLogin(db, openid) {
  const usersCollection = db.collection('users');

  // 查询用户是否已存在
  const userResult = await usersCollection.where({ _openid: openid }).get();

  if (userResult.data.length === 0) {
    // 新用户：创建记录
    const newUser = {
      _openid: openid,
      phone: '',
      nickname: '',
      avatarUrl: '',
      gender: 0,
      createTime: db.serverDate(),
      updateTime: db.serverDate(),
      // 健康档案默认值
      healthProfile: {
        age: 0,
        height: 0,
        weight: 0,
        diabetesType: '', // 1型/2型/其他
        diagnosisYear: '', // 确诊年份
      },
    };

    const addResult = await usersCollection.add({ data: newUser });

    return {
      code: 0,
      message: '登录成功，欢迎新用户！',
      data: {
        openid,
        isNewUser: true,
        _id: addResult._id,
      },
    };
  }

  // 老用户：更新最后登录时间
  const existingUser = userResult.data[0];
  await usersCollection.doc(existingUser._id).update({
    data: {
      updateTime: db.serverDate(),
    },
  });

  return {
    code: 0,
    message: '登录成功',
    data: {
      openid,
      isNewUser: false,
      userInfo: {
        _id: existingUser._id,
        phone: existingUser.phone || '',
        nickname: existingUser.nickname || '',
        avatarUrl: existingUser.avatarUrl || '',
        healthProfile: existingUser.healthProfile || {},
      },
    },
  };
}

/**
 * 绑定手机号
 * @param {Object} db - 数据库引用
 * @param {String} openid - 用户 openid
 * @param {Object} data - 手机号数据
 * @returns {Object} 统一响应格式
 */
async function handleBindPhone(db, openid, data) {
  const { phone } = data;

  if (!phone) {
    return { code: -1, message: '手机号不能为空', data: null };
  }

  // 更新用户手机号
  await db
    .collection('users')
    .where({ _openid: openid })
    .update({
      data: {
        phone,
        updateTime: db.serverDate(),
      },
    });

  return {
    code: 0,
    message: '手机号绑定成功',
    data: { phone },
  };
}

/**
 * 获取用户信息
 * @param {Object} db - 数据库引用
 * @param {String} openid - 用户 openid
 * @returns {Object} 统一响应格式
 */
async function handleGetUserInfo(db, openid) {
  const userResult = await db.collection('users').where({ _openid: openid }).get();

  if (userResult.data.length === 0) {
    return {
      code: -1,
      message: '用户不存在',
      data: null,
    };
  }

  const user = userResult.data[0];

  return {
    code: 0,
    message: 'success',
    data: {
      _id: user._id,
      openid: user._openid,
      phone: user.phone || '',
      nickname: user.nickname || '',
      avatarUrl: user.avatarUrl || '',
      healthProfile: user.healthProfile || {},
      createTime: user.createTime,
    },
  };
}
