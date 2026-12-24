/**
 * 糖康智护 - 糖尿病健康管理小程序
 * 应用入口文件
 * 功能：初始化云开发、获取用户信息、全局状态管理
 */

const fontData = require('./utils/font-data');
const { seedDemoData } = require('./utils/seed');
const authClient = require('./utils/request');
const sync = require('./utils/sync');

App({
  /**
   * 小程序启动时执行
   */
  onLaunch: function () {
    // 本项目默认使用本地数据库适配层（utils/local-db.js），
    // 未配置云开发集合时也能完整运行全部健康管理功能。
    // 如需启用云同步，可在 utils/local-db.js 中切换为 wx.cloud.database()。

    // 首次启动写入示例血糖记录，保证首页、趋势图、报告有可展示的数据
    seedDemoData();

    // 全局加载思源黑体（子集字体），失败时自动回退系统字体
    if (wx.loadFontFace && fontData) {
      wx.loadFontFace({
        family: 'SourceHanSansSC-Medium',
        source: `url("${fontData}")`,
        global: true,
        scopes: ['webview'],
        /**
         * 接口调用成功的回调函数
         *
         * @returns {void} 无返回值
         */
        success: () => {
          console.log('[font] 思源黑体加载成功');
        },
        /**
         * 接口调用失败的回调函数
         *
         * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
         * @returns {void} 无返回值
         */
        fail: (err) => {
          console.warn('[font] 思源黑体加载失败，已回退系统字体', err);
        },
      });
    }

    // 获取本地存储的老年关怀模式状态
    const elderMode = wx.getStorageSync('elderMode') || false;
    this.globalData.elderMode = elderMode;

    // 获取本地存储的用户信息
    const userInfo = wx.getStorageSync('userInfo') || null;
    this.globalData.userInfo = userInfo;
    // 登录态以后端 access token 为准：只有本地 userInfo、没有 token 时仍是未登录（本地演示模式）
    this.globalData.isLoggedIn = authClient.isLoggedIn();

    // 检查登录状态
    this.checkLoginStatus();

    // 已登录时在后台补传本机遗留的血糖记录（静默执行，失败不影响启动）
    if (this.globalData.isLoggedIn) {
      sync.syncLocalBloodRecords().catch((error) => {
        console.warn('[sync] 启动同步本机记录失败:', error);
      });
    }
  },

  /**
   * 检查用户登录状态
   * 如果已登录，静默更新用户信息
   */
  checkLoginStatus: function () {
    const that = this;
    // 检查是否有缓存的登录态
    const openid = wx.getStorageSync('openid');
    if (openid) {
      that.globalData.openid = openid;
      that.globalData.isLoggedIn = true;
    }
  },

  /**
   * 全局数据
   * elderMode: 老年关怀模式开关
   * userInfo: 用户微信信息
   * isLoggedIn: 登录状态
   * openid: 用户唯一标识
   * systemInfo: 系统信息
   */
  globalData: {
    elderMode: false,       // 老年关怀模式开关
    userInfo: null,          // 用户信息对象
    isLoggedIn: false,       // 是否已登录
    openid: '',              // 用户 openid
    systemInfo: null,        // 系统信息缓存
  },

  /**
   * 获取系统信息（带缓存）
   * @returns {Object} 系统信息对象
   */
  getSystemInfo: function () {
    if (!this.globalData.systemInfo) {
      this.globalData.systemInfo = wx.getSystemInfoSync();
    }
    return this.globalData.systemInfo;
  },

  /**
   * 切换老年关怀模式
   * @param {Boolean} enable - 是否启用
   */
  setElderMode: function (enable) {
    this.globalData.elderMode = enable;
    wx.setStorageSync('elderMode', enable);
  },

  /**
   * 获取当前是否为老年模式
   * @returns {Boolean}
   */
  isElderMode: function () {
    return this.globalData.elderMode;
  },

  /**
   * 设置用户信息
   * @param {Object} userInfo - 用户信息
   */
  setUserInfo: function (userInfo) {
    this.globalData.userInfo = userInfo;
    this.globalData.isLoggedIn = true;
    wx.setStorageSync('userInfo', userInfo);
  },

  /**
   * 清除用户信息（退出登录）
   */
  clearUserInfo: function () {
    this.globalData.userInfo = null;
    this.globalData.isLoggedIn = false;
    this.globalData.openid = '';
    wx.removeStorageSync('userInfo');
    wx.removeStorageSync('openid');
  },
});
