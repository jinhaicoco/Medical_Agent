/**
 * 糖康智护 - 后端请求封装
 *
 * 基于 wx.request 的 Promise 封装：
 *   1. 统一拼接 BASE_URL（后端默认 http://127.0.0.1:8000）
 *   2. 自动注入 Authorization: Bearer <access_token>
 *   3. access token 过期（401）时用 refresh token 自动续期并重放原请求
 *   4. 统一解析 FastAPI 错误信息并 toast 提示
 *   5. 提供 upload 文件上传封装
 *
 * 后端地址说明：
 *   - 开发者工具本机调试保持 http://127.0.0.1:8000 即可；
 *   - 真机调试改成电脑的局域网 IP，或启动后端时加参数自动同步：
 *       python backend/run.py --request-file frontend/utils/request.js
 */

// 后端服务地址（run.py --request-file 会按正则匹配并更新本行）
const BASE_URL = 'http://127.0.0.1:8000';

const TOKEN_KEY = 'token';
const REFRESH_TOKEN_KEY = 'refreshToken';
const TOKEN_EXPIRES_KEY = 'tokenExpiresAt';

const DEFAULT_TIMEOUT = 20000;

// 访问令牌提前续期的缓冲时间：临近过期时先刷新再发请求，避免先产生一次 401
const REFRESH_AHEAD_MS = 60 * 1000;

// 刷新令牌的单飞 Promise，避免并发 401 触发多次 refresh
let refreshPromise = null;
// 防止重复触发「登录已过期」跳转
let lastAuthRedirectAt = 0;

/**
 * 读取本地缓存（读取异常时按空值处理）
 *
 * @param {string} key 缓存键名
 * @returns {*} 缓存值；不存在或读取异常时返回空串
 */
const getStorage = (key) => {
  try {
    return wx.getStorageSync(key);
  } catch (error) {
    return '';
  }
};

/**
 * 写入本地缓存（失败只告警，不阻断业务）
 *
 * @param {string} key 键名
 * @param {*} value 待写入的值
 * @returns {void}
 */
const setStorage = (key, value) => {
  try {
    wx.setStorageSync(key, value);
  } catch (error) {
    console.warn(`[request] 写入缓存失败: ${key}`, error);
  }
};

/**
 * 移除本地缓存项（失败只告警）
 *
 * @param {string} key 键名
 * @returns {void}
 */
const removeStorage = (key) => {
  try {
    wx.removeStorageSync(key);
  } catch (error) {
    console.warn(`[request] 移除缓存失败: ${key}`, error);
  }
};

/**
 * 获取访问令牌
 *
 * @returns {string} access_token；未登录时返回空串
 */
const getToken = () => getStorage(TOKEN_KEY) || '';
/**
 * 获取刷新令牌
 *
 * @returns {string} refresh_token；未登录时返回空串
 */
const getRefreshToken = () => getStorage(REFRESH_TOKEN_KEY) || '';
/**
 * 判断是否已登录（以本地是否存在访问令牌为准）
 *
 * @returns {boolean} 存在 access_token 时返回 true
 */
const isLoggedIn = () => !!getToken();

/**
 * 从 JWT 中解析过期时间（毫秒），仅用于提前续期；解析失败返回 0
 * 小程序环境没有 atob，这里手写 base64url 解码，只用于提取 ASCII 的 exp 字段
 */
const decodeJwtExpiresAt = (token) => {
  try {
    const parts = String(token).split('.');
    if (parts.length < 2) return 0;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
    let output = '';
    let buffer = 0;
    let bits = 0;
    for (let i = 0; i < padded.length; i += 1) {
      const ch = padded.charAt(i);
      if (ch === '=') break;
      const value = chars.indexOf(ch);
      if (value === -1) continue;
      buffer = (buffer << 6) | value;
      bits += 6;
      if (bits >= 8) {
        bits -= 8;
        output += String.fromCharCode((buffer >> bits) & 0xff);
      }
    }
    const match = output.match(/"exp"\s*:\s*(\d+)/);
    return match ? Number(match[1]) * 1000 : 0;
  } catch (error) {
    return 0;
  }
};

/** 令牌过期时间戳（毫秒）：优先用登录/刷新响应写入的 expires_in，缺失时回退解析 JWT exp */
const getTokenExpiresAt = () => {
  const stored = Number(getStorage(TOKEN_EXPIRES_KEY));
  if (stored > 0) return stored;
  return decodeJwtExpiresAt(getToken());
};

/** 令牌是否已过期或即将过期 */
const isTokenExpiringSoon = () => {
  if (!getToken()) return false;
  const expiresAt = getTokenExpiresAt();
  if (!expiresAt) return false;
  return Date.now() + REFRESH_AHEAD_MS >= expiresAt;
};

/**
 * 保存登录接口返回的令牌
 * @param {Object} tokens 至少包含 access_token；可含 refresh_token、expires_in
 */
const setTokens = (tokens = {}) => {
  if (tokens.access_token) {
    setStorage(TOKEN_KEY, tokens.access_token);
  }
  if (tokens.refresh_token) {
    setStorage(REFRESH_TOKEN_KEY, tokens.refresh_token);
  }
  if (tokens.expires_in) {
    setStorage(TOKEN_EXPIRES_KEY, Date.now() + Number(tokens.expires_in) * 1000);
  }
  if (tokens.session_id) {
    setStorage('sessionId', tokens.session_id);
  }
};

/**
 * 清理本地登录态（令牌 + 用户信息 + 全局登录标记）
 */
const clearAuth = () => {
  [TOKEN_KEY, REFRESH_TOKEN_KEY, TOKEN_EXPIRES_KEY, 'userInfo', 'openid', 'sessionId'].forEach(
    removeStorage
  );
  try {
    const app = getApp();
    if (app) {
      if (typeof app.clearUserInfo === 'function') {
        app.clearUserInfo();
      }
      if (app.globalData) {
        app.globalData.userInfo = null;
        app.globalData.isLoggedIn = false;
        app.globalData.openid = '';
      }
    }
  } catch (error) {
    // App 尚未初始化时忽略
  }
};

/**
 * 拼接完整请求地址：绝对地址原样返回，相对路径补齐 BASE_URL 与斜杠
 *
 * @param {string} url 接口路径或完整 URL
 * @returns {string} 可直接传给 wx.request 的地址
 */
const buildUrl = (url) => {
  if (!url) return BASE_URL;
  if (/^https?:\/\//i.test(url)) return url;
  return `${BASE_URL}${url.charAt(0) === '/' ? '' : '/'}${url}`;
};

/**
 * 从 FastAPI 响应中提取可读错误信息
 * 支持 detail 为字符串、{message} 对象或 422 校验错误数组
 */
const extractErrorMessage = (data, statusCode) => {
  const detail = data && data.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => (item && item.msg ? String(item.msg) : ''))
      .filter(Boolean);
    if (messages.length > 0) return messages.join('；');
  }
  if (detail && typeof detail === 'object') {
    if (detail.message) return String(detail.message);
  }
  if (data && data.msg) return String(data.msg);
  if (statusCode === 401) return '登录已过期，请重新登录';
  if (statusCode === 403) return '没有权限执行该操作';
  if (statusCode === 404) return '接口不存在或资源已删除';
  if (statusCode === 429) return '操作过于频繁，请稍后再试';
  if (statusCode >= 500) return '服务器繁忙，请稍后再试';
  return `请求失败（${statusCode}）`;
};

/**
 * 安全弹出轻提示（标题为空时忽略）
 *
 * @param {string} title 标题
 * @returns {void} 无返回值
 */
const showToastSafe = (title) => {
  if (!title) return;
  try {
    wx.showToast({ title: String(title).slice(0, 30), icon: 'none' });
  } catch (error) {
    // 忽略 toast 异常
  }
};

/**
 * 创建带状态码与响应体的错误对象
 *
 * @param {string} message 消息内容
 * @param {Object} extra 配置或数据对象
 * @returns {Error} 附带 status/body 及自定义字段的错误对象
 */
const createError = (message, extra = {}) => {
  const error = new Error(message);
  Object.assign(error, extra);
  return error;
};

/**
 * 判断刷新令牌失败是否意味着登录态确实失效（4xx 才清理登录态，
 * 网络中断/超时等临时错误保留令牌，避免断网时被误登出）
 */
const isAuthRejected = (error) => {
  const status = error && error.statusCode;
  return typeof status === 'number' && status >= 400 && status < 500;
};

/**
 * 清理 GET 查询参数中的空值（undefined / null / 空字符串），
 * 避免被序列化成 "undefined" 传给后端
 */
const sanitizeParams = (data) => {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return data;
  const cleaned = {};
  Object.keys(data).forEach((key) => {
    const value = data[key];
    if (value === undefined || value === null || value === '') return;
    cleaned[key] = value;
  });
  return cleaned;
};

/**
 * 跳转到登录页面
 *
 * @returns {void} 无返回值（2 秒内重复触发只跳转一次）
 */
const redirectToLogin = () => {
  const now = Date.now();
  if (now - lastAuthRedirectAt < 2000) return;
  lastAuthRedirectAt = now;

  let currentRoute = '';
  try {
    const pages = getCurrentPages();
    if (pages && pages.length > 0) {
      currentRoute = pages[pages.length - 1].route || '';
    }
  } catch (error) {
    // 忽略
  }
  if (currentRoute === 'pages/login/login') return;

  showToastSafe('登录已过期，请重新登录');
  setTimeout(() => {
    wx.navigateTo({
      url: '/pages/login/login',
      /**
       * 接口调用失败的回调函数
       *
       * @returns {void} 无返回值
       */
      fail: () => {
        wx.switchTab({ url: '/pages/index/index' });
      },
    });
  }, 800);
};

/**
 * 低层 wx.request Promise 封装（不处理业务错误提示）
 */
const rawRequest = (options) => {
  return new Promise((resolve, reject) => {
    const {
      url,
      method = 'GET',
      data,
      header = {},
      timeout = DEFAULT_TIMEOUT,
    } = options;

    wx.request({
      url: buildUrl(url),
      method: String(method).toUpperCase(),
      data,
      header: {
        'Content-Type': 'application/json',
        ...header,
      },
      timeout,
      success: resolve,
      fail: reject,
    });
  });
};

/**
 * 用 refresh token 换取新令牌（单飞）
 */
const refreshAccessToken = () => {
  if (refreshPromise) return refreshPromise;

  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    return Promise.reject(createError('缺少刷新令牌', { statusCode: 401 }));
  }

  refreshPromise = rawRequest({
    url: '/auth/refresh',
    method: 'POST',
    data: { refresh_token: refreshToken },
  })
    .then((res) => {
      if (res.statusCode >= 200 && res.statusCode < 300 && res.data) {
        const tokens = res.data;
        if (!tokens.access_token) {
          throw createError('刷新令牌响应缺少 access_token', { statusCode: 401 });
        }
        setTokens(tokens);
        return tokens;
      }
      throw createError(extractErrorMessage(res.data, res.statusCode), {
        statusCode: res.statusCode,
        data: res.data,
      });
    })
    .finally(() => {
      refreshPromise = null;
    });

  return refreshPromise;
};

/**
 * 发起请求
 * @param {Object} options
 * @param {String} options.url 接口路径，如 /glucose/list
 * @param {String} [options.method='GET']
 * @param {Object|String} [options.data]
 * @param {Object} [options.header] 额外请求头
 * @param {Boolean} [options.auth=true] 是否携带/刷新令牌
 * @param {Boolean} [options.silent=false] 是否静默失败（不弹 toast）
 * @param {Number} [options.timeout=20000]
 * @param {Boolean} [options.notifyAuthError=true] 401 且刷新失败时是否提示并跳转登录
 * @returns {Promise<any>} 响应体
 */
const request = async (options = {}) => {
  const {
    url,
    method = 'GET',
    data,
    header = {},
    auth = true,
    silent = false,
    timeout = DEFAULT_TIMEOUT,
    notifyAuthError = true,
    _retried = false,
  } = options;

  // 访问令牌已过期或临近过期：先续期（单飞）再发请求，避免控制台出现 401
  if (auth && isTokenExpiringSoon()) {
    if (getRefreshToken()) {
      try {
        await refreshAccessToken();
      } catch (refreshError) {
        if (isAuthRejected(refreshError)) {
          if (notifyAuthError) {
            clearAuth();
            redirectToLogin();
          }
          throw createError(
            extractErrorMessage(refreshError && refreshError.data, refreshError.statusCode || 401),
            {
              statusCode: refreshError.statusCode || 401,
              authExpired: true,
            }
          );
        }
        // 网络异常等临时错误：保留登录态，提示稍后重试
        const message = '网络异常，请稍后重试';
        if (!silent) showToastSafe(message);
        throw createError(message, { cause: refreshError, isNetworkError: true });
      }
    } else if (Date.now() >= getTokenExpiresAt()) {
      // 令牌已过期且没有 refresh token，不再发送必然 401 的请求
      if (notifyAuthError) {
        clearAuth();
        redirectToLogin();
      }
      throw createError('登录已过期，请重新登录', { statusCode: 401, authExpired: true });
    }
  }

  const finalHeader = { ...header };
  if (auth) {
    const token = getToken();
    if (token) {
      finalHeader.Authorization = `Bearer ${token}`;
    }
  }

  let res;
  try {
    res = await rawRequest({ url, method, data, header: finalHeader, timeout });
  } catch (err) {
    const errMsg = (err && err.errMsg) || '';
    const isTimeout = /timeout|超时/i.test(errMsg);
    const message = isTimeout
      ? '请求超时，请稍后重试'
      : '网络异常，请检查网络连接后重试';
    if (!silent) showToastSafe(message);
    throw createError(message, {
      cause: err,
      isNetworkError: true,
      isTimeout,
      baseUrl: BASE_URL,
    });
  }

  const statusCode = res.statusCode;

  if (statusCode >= 200 && statusCode < 300) {
    let body = res.data;
    if (typeof body === 'string') {
      try {
        body = body ? JSON.parse(body) : {};
      } catch (error) {
        // 非 JSON 响应直接返回原文
      }
    }
    return body;
  }

  if (statusCode === 401 && auth) {
    if (!_retried && getRefreshToken()) {
      try {
        await refreshAccessToken();
        return request({ ...options, _retried: true });
      } catch (refreshError) {
        if (!isAuthRejected(refreshError)) {
          // 刷新失败源于网络等临时错误，不清除登录态
          const message = '网络异常，请稍后重试';
          if (!silent) showToastSafe(message);
          throw createError(message, { cause: refreshError, isNetworkError: true });
        }
        // 令牌确实失效，走登录失效流程
      }
    }
    if (notifyAuthError) {
      clearAuth();
      redirectToLogin();
    }
    throw createError(extractErrorMessage(res.data, statusCode), {
      statusCode,
      data: res.data,
      authExpired: true,
    });
  }

  const message = extractErrorMessage(res.data, statusCode);
  if (!silent) showToastSafe(message);
  throw createError(message, { statusCode, data: res.data });
};

/**
 * 获取
 *
 * @param {string} url 地址
 * @param {Object} data 业务数据
 * @param {Object} options 配置选项或页面参数
 * @returns {Promise<*>} 后端响应的 data 字段
 */
const get = (url, data, options = {}) =>
  request({ ...options, url, method: 'GET', data: sanitizeParams(data) });

/**
 * 帖子
 *
 * @param {string} url 地址
 * @param {Object} data 业务数据
 * @param {Object} options 配置选项或页面参数
 * @returns {Promise<*>} 后端响应的 data 字段
 */
const post = (url, data, options = {}) =>
  request({ ...options, url, method: 'POST', data });

/**
 * put
 *
 * @param {string} url 地址
 * @param {Object} data 业务数据
 * @param {Object} options 配置选项或页面参数
 * @returns {Promise<*>} 后端响应的 data 字段
 */
const put = (url, data, options = {}) =>
  request({ ...options, url, method: 'PUT', data });

/**
 * 删除
 *
 * @param {string} url 地址
 * @param {Object} data 业务数据
 * @param {Object} options 配置选项或页面参数
 * @returns {Promise<*>} 后端响应的 data 字段
 */
const del = (url, data, options = {}) =>
  request({ ...options, url, method: 'DELETE', data });

/**
 * 上传文件（multipart/form-data）
 * @param {String} url 接口路径
 * @param {String} filePath 本地临时文件路径
 * @param {Object} [options] { name='file', formData, auth=true, silent=false, timeout=180000 }
 * 说明：视觉模型识别图片耗时较长（实测约 1 分钟），默认超时放宽到 180 秒；
 *      同样支持临近过期提前续期与 401 刷新重试。
 */
const upload = async (url, filePath, options = {}) => {
  const {
    name = 'file',
    formData = {},
    auth = true,
    silent = false,
    timeout = 180000,
    notifyAuthError = true,
  } = options;

  // 与普通请求保持一致：令牌已过期或临近过期时先续期
  if (auth && isTokenExpiringSoon()) {
    if (getRefreshToken()) {
      try {
        await refreshAccessToken();
      } catch (refreshError) {
        if (isAuthRejected(refreshError)) {
          if (notifyAuthError) {
            clearAuth();
            redirectToLogin();
          }
          throw createError(
            extractErrorMessage(refreshError && refreshError.data, refreshError.statusCode || 401),
            { statusCode: refreshError.statusCode || 401, authExpired: true }
          );
        }
        const message = '网络异常，请稍后重试';
        if (!silent) showToastSafe(message);
        throw createError(message, { cause: refreshError, isNetworkError: true });
      }
    } else if (Date.now() >= getTokenExpiresAt()) {
      if (notifyAuthError) {
        clearAuth();
        redirectToLogin();
      }
      throw createError('登录已过期，请重新登录', { statusCode: 401, authExpired: true });
    }
  }

  /**
   * 发送上传
   *
   * @returns {Promise<Object>} 解析后的上传响应体
   */
  const sendUpload = () => {
    return new Promise((resolve, reject) => {
      const header = {};
      if (auth) {
        const token = getToken();
        if (token) header.Authorization = `Bearer ${token}`;
      }
      wx.uploadFile({
        url: buildUrl(url),
        filePath,
        name,
        formData,
        header,
        timeout,
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success(res) {
          let body = res.data;
          try {
            body = typeof body === 'string' ? JSON.parse(body) : body;
          } catch (error) {
            // 保留原字符串
          }
          resolve({ statusCode: res.statusCode, body });
        },
        /**
         * 接口调用失败的回调函数
         *
         * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
         * @returns {void} 无返回值
         */
        fail(err) {
          const errMsg = (err && err.errMsg) || '';
          const isTimeout = /timeout|超时/i.test(errMsg);
          const message = isTimeout ? '请求超时，请稍后重试' : '上传失败，请检查网络连接';
          reject(createError(message, { cause: err, isTimeout }));
        },
      });
    });
  };

  /**
   * 执行
   *
   * @param {boolean} retried 布尔标志
   * @returns {Promise<Object>} 请求成功返回响应体；401 时刷新令牌并重试一次
   */
  const run = async (retried = false) => {
    const res = await sendUpload();
    if (res.statusCode >= 200 && res.statusCode < 300) return res.body;

    if (res.statusCode === 401 && auth) {
      if (!retried && getRefreshToken()) {
        try {
          await refreshAccessToken();
          return run(true);
        } catch (refreshError) {
          if (!isAuthRejected(refreshError)) {
            const message = '网络异常，请稍后重试';
            if (!silent) showToastSafe(message);
            throw createError(message, { cause: refreshError, isNetworkError: true });
          }
          // 令牌确实失效，走登录失效流程
        }
      }
      if (notifyAuthError) {
        clearAuth();
        redirectToLogin();
      }
      throw createError(extractErrorMessage(res.body, 401), {
        statusCode: 401,
        data: res.body,
        authExpired: true,
      });
    }

    const message = extractErrorMessage(res.body, res.statusCode);
    if (!silent) showToastSafe(message);
    throw createError(message, { statusCode: res.statusCode, data: res.body });
  };

  return run();
};

/**
 * 创建 UTF-8 流式解码器：把分块到达的 ArrayBuffer 转成字符串。
 * 优先使用运行时自带的 TextDecoder（自动处理跨分片的多字节汉字），
 * 不可用时退回到手工解码并缓存未完整的字节。
 *
 * @returns {(chunk: ArrayBuffer|Uint8Array|string) => string} 增量解码函数
 */
const createUtf8Decoder = () => {
  if (typeof TextDecoder !== 'undefined') {
    const decoder = new TextDecoder('utf-8');
    return (chunk) => {
      if (typeof chunk === 'string') return chunk;
      const bytes = chunk instanceof Uint8Array ? chunk : new Uint8Array(chunk);
      return decoder.decode(bytes, { stream: true });
    };
  }
  let pending = [];
  return (chunk) => {
    if (typeof chunk === 'string') return chunk;
    const bytes = chunk instanceof Uint8Array ? chunk : new Uint8Array(chunk);
    for (let i = 0; i < bytes.length; i += 1) pending.push(bytes[i]);
    let result = '';
    let index = 0;
    while (index < pending.length) {
      const first = pending[index];
      let codePoint = 0;
      let extra = 0;
      if (first < 0x80) {
        codePoint = first;
      } else if ((first & 0xe0) === 0xc0) {
        codePoint = first & 0x1f;
        extra = 1;
      } else if ((first & 0xf0) === 0xe0) {
        codePoint = first & 0x0f;
        extra = 2;
      } else if ((first & 0xf8) === 0xf0) {
        codePoint = first & 0x07;
        extra = 3;
      } else {
        index += 1;
        continue;
      }
      if (pending.length < index + extra + 1) break;
      for (let j = 1; j <= extra; j += 1) {
        codePoint = (codePoint << 6) | (pending[index + j] & 0x3f);
      }
      result += String.fromCodePoint(codePoint);
      index += extra + 1;
    }
    pending = pending.slice(index);
    return result;
  };
};

/**
 * 创建 SSE 解析器：按空行切分事件帧并解析 event/data 字段。
 *
 * @param {(event: string, payload: Object) => void} onEvent 事件回调
 * @returns {{push: (text: string) => void}} 解析器对象
 */
const createSseParser = (onEvent) => {
  let buffer = '';
  const parseBlock = (block) => {
    let event = 'message';
    const dataLines = [];
    block.split('\n').forEach((line) => {
      if (!line || line.startsWith(':')) return;
      if (line.startsWith('event:')) {
        event = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    });
    if (!dataLines.length) return;
    try {
      const payload = JSON.parse(dataLines.join('\n'));
      onEvent(event, payload);
    } catch (error) {
      console.warn('[request] SSE 数据解析失败', error);
    }
  };
  return {
    push(text) {
      if (!text) return;
      buffer += String(text).replace(/\r\n/g, '\n');
      let index = buffer.indexOf('\n\n');
      while (index >= 0) {
        const block = buffer.slice(0, index);
        buffer = buffer.slice(index + 2);
        if (block.trim()) parseBlock(block);
        index = buffer.indexOf('\n\n');
      }
    },
  };
};

/**
 * 发起 SSE 流式 POST 请求（用于 AI 逐字输出）。
 * 通过 wx.request 的 enableChunked 分块接收响应，并使用 onChunkReceived 增量解析。
 *
 * @param {string} url 接口路径，如 /chat/stream
 * @param {Object} data 请求体
 * @param {Object} [handlers] 事件回调 { onMeta, onDelta, onDone, onError }
 * @param {Object} [options] 配置 { auth=true, header={}, timeout=150000, silent=true }
 * @returns {Promise<Object>} 收到 done 事件后 resolve，值为 done 事件负载
 */
const streamPost = async (url, data, handlers = {}, options = {}) => {
  const {
    auth = true,
    header = {},
    timeout = 150000,
    silent = true,
  } = options;

  // 与普通请求一致：访问令牌临近过期时先续期，避免流式请求一开始就 401。
  if (auth && isTokenExpiringSoon()) {
    if (getRefreshToken()) {
      try {
        await refreshAccessToken();
      } catch (refreshError) {
        if (isAuthRejected(refreshError)) {
          clearAuth();
          redirectToLogin();
          throw createError('登录已过期，请重新登录', { statusCode: 401, authExpired: true });
        }
        throw createError('网络异常，请稍后重试', {
          cause: refreshError,
          isNetworkError: true,
        });
      }
    } else if (Date.now() >= getTokenExpiresAt()) {
      clearAuth();
      redirectToLogin();
      throw createError('登录已过期，请重新登录', { statusCode: 401, authExpired: true });
    }
  }

  const finalHeader = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
    ...header,
  };
  if (auth && getToken()) finalHeader.Authorization = `Bearer ${getToken()}`;

  const runOnce = () =>
    new Promise((resolve, reject) => {
      let settled = false;
      let gotDone = false;
      let pendingText = '';
      let rawText = '';
      const decoder = createUtf8Decoder();
      const finishResolve = (payload) => {
        if (settled) return;
        settled = true;
        resolve(payload);
      };
      const finishReject = (error) => {
        if (settled) return;
        settled = true;
        reject(error);
      };
      const parser = createSseParser((event, payload) => {
        if (event === 'meta') {
          if (handlers.onMeta) handlers.onMeta(payload || {});
        } else if (event === 'delta') {
          const text = payload && typeof payload.content === 'string' ? payload.content : '';
          if (text && handlers.onDelta) handlers.onDelta(text);
        } else if (event === 'done') {
          gotDone = true;
          if (handlers.onDone) handlers.onDone(payload || {});
          finishResolve(payload || {});
        } else if (event === 'error') {
          const error = createError((payload && payload.message) || 'AI 服务暂时不可用，请稍后重试', {
            statusCode: (payload && payload.status) || 502,
            data: payload,
            streamError: true,
          });
          if (handlers.onError) handlers.onError(error);
          finishReject(error);
        }
      });

      const task = wx.request({
        url: buildUrl(url),
        method: 'POST',
        data,
        header: finalHeader,
        timeout,
        enableChunked: true,
        success(res) {
          if (settled || gotDone) return;
          const statusCode = res.statusCode || 0;
          let body = res.data;
          const fromChunks = !!rawText;
          if ((body === undefined || body === null || body === '') && rawText) {
            body = rawText;
          }
          if (typeof body === 'string') {
            if (!fromChunks) {
              pendingText += body;
              parser.push(body);
              if (gotDone || settled) return;
            }
            try {
              body = body ? JSON.parse(body) : {};
            } catch (error) {
              // 保留原始字符串，便于后续判错
            }
          }
          if (statusCode >= 200 && statusCode < 300 && body && typeof body === 'object' && body.reply) {
            finishResolve(body);
            return;
          }
          if (statusCode === 401) {
            finishReject(createError('登录已过期，请重新登录', { statusCode: 401, authExpired: true }));
            return;
          }
          const message = extractErrorMessage(body || pendingText, statusCode);
          if (!silent) showToastSafe(message);
          finishReject(createError(message, { statusCode, data: body }));
        },
        fail(err) {
          if (settled || gotDone) return;
          const errMsg = (err && err.errMsg) || '';
          const isTimeout = /timeout|超时/i.test(errMsg);
          const message = isTimeout ? '请求超时，请稍后重试' : '网络异常，请检查网络连接后重试';
          if (!silent) showToastSafe(message);
          finishReject(
            createError(message, {
              cause: err,
              isNetworkError: true,
              isTimeout,
              baseUrl: BASE_URL,
            })
          );
        },
      });

      if (!task || typeof task.onChunkReceived !== 'function') {
        try {
          if (task && task.abort) task.abort();
        } catch (error) {
          // 忽略中止异常
        }
        finishReject(createError('当前客户端不支持流式输出，请升级微信后重试', { streamUnsupported: true }));
        return;
      }
      task.onChunkReceived((res) => {
        if (settled || gotDone) return;
        try {
          const text = decoder(res && res.data);
          if (text) {
            rawText += text;
            parser.push(text);
          }
        } catch (error) {
          console.warn('[request] 解码流式分片失败', error);
        }
      });
    });

  return runOnce();
};

module.exports = {
  BASE_URL,
  TOKEN_KEY,
  REFRESH_TOKEN_KEY,
  request,
  get,
  post,
  put,
  del,
  upload,
  streamPost,
  getToken,
  getRefreshToken,
  setTokens,
  clearAuth,
  isLoggedIn,
  buildUrl,
  refreshAccessToken,
};
