/**
 * 「用户中心」页面逻辑（JS）。
 */

const fontData = require('./font-data');
const { notices: defaultNotices } = require('../../utils/content');
const api = require('../../utils/api');

const MEMBER_LEVELS = [
  { name: '普通会员', need: 0 },
  { name: '银卡会员', need: 1000 },
  { name: '金卡会员', need: 3000 },
  { name: '钻石会员', need: 8000 },
];

Page({
  data: {
    isLoggedIn: false, // 登录状态
    elderMode: false,
    userInfo: {},
    fontLoaded: false,
    memberLevel: '普通会员',
    unreadCount: 0,
    devices: [],
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad() {
    this.loadCustomFont();
  },

  // 加载“我的”页面专属字体
  loadCustomFont() {
    if (!wx.loadFontFace || !fontData) return;

    wx.loadFontFace({
      family: 'SourceHanSansSC-Medium',
      source: `url("${fontData}")`,
      global: false,
      scopes: ['webview'],
      /**
       * 接口调用成功的回调函数
       *
       * @returns {void} 无返回值
       */
      success: () => {
        this.setData({ fontLoaded: true });
      },
      /**
       * 接口调用失败的回调函数
       *
       * @param {*} error 错误
       * @returns {void} 无返回值
       */
      fail: (error) => {
        console.error('自定义字体加载失败:', error);
      },
    });
  },

  // 每次页面显示（包括从登录页返回）时触发
  onShow() {
    // 同步自定义底部导航栏选中状态
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 2 });
    }
    this.setData({ elderMode: !!getApp().globalData.elderMode });
    this.checkLoginStatus();
    this.loadMemberInfo();
    this.loadUnreadCount();
    this.loadDevices();
  },

  // 1. 检查本地缓存中的登录状态
  checkLoginStatus() {
    const userInfo = wx.getStorageSync('userInfo');
    // 必须同时有后端令牌和用户信息才算已登录，避免旧版本地缓存误显示为已登录
    if (userInfo && api.isLoggedIn()) {
      this.setData({
        isLoggedIn: true,
        userInfo,
      });
    } else {
      this.setData({
        isLoggedIn: false,
        userInfo: {},
      });
    }
  },

  // 会员等级与成长值（优先读取后端会员概览）
  async loadMemberInfo() {
    if (api.isLoggedIn()) {
      try {
        const overview = await api.memberOverview();
        if (overview && overview.level_name) {
          this.setData({ memberLevel: overview.level_name });
          return;
        }
      } catch (error) {
        console.warn('加载后端会员信息失败，回退本地计算:', error);
      }
    }

    const growth = Number(wx.getStorageSync('growthValue')) || 0;
    let memberLevel = MEMBER_LEVELS[0].name;
    MEMBER_LEVELS.forEach((level) => {
      if (growth >= level.need) memberLevel = level.name;
    });
    this.setData({ memberLevel });
  },

  // 未读消息数量（优先读取后端）
  async loadUnreadCount() {
    if (api.isLoggedIn()) {
      try {
        const res = await api.unreadNotificationCount();
        this.setData({ unreadCount: Number(res.unread_count) || 0 });
        return;
      } catch (error) {
        console.warn('加载后端未读消息失败，回退本地消息:', error);
      }
    }
    const notices = wx.getStorageSync('notices') || defaultNotices;
    this.setData({
      unreadCount: notices.filter((item) => !item.read).length,
    });
  },

  // 已绑定设备（优先读取后端）
  async loadDevices() {
    if (api.isLoggedIn()) {
      try {
        const res = await api.listDevices({ page: 1, page_size: 20 });
        const iconMap = { 1: '🩸', 2: '📈', 3: '⚖️', 4: '💓', 5: '⌚' };
        const devices = (res.items || []).map((item) => ({
          id: item.id,
          name: item.device_name || '未命名设备',
          sn: item.device_sn,
          type: item.device_type_name || '设备',
          icon: iconMap[Number(item.device_type)] || '📟',
          status: item.status_name || '正常',
        }));
        this.setData({ devices });
        wx.setStorageSync('boundDevices', devices);
        return;
      } catch (error) {
        console.warn('加载后端设备失败，回退本地设备:', error);
      }
    }
    const devices = wx.getStorageSync('boundDevices') || [];
    this.setData({ devices });
  },

  // 2. 点击头像/个人区域跳转登录
  handleLogin() {
    wx.navigateTo({
      url: '/pages/login/login',
      /**
       * 接口调用失败的回调函数
       *
       * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
       * @returns {void} 无返回值
       */
      fail(err) {
        console.error('跳转登录页失败，请检查 app.json 是否添加了 /pages/login/login', err);
        wx.showToast({
          title: '跳转失败，请检查路径',
          icon: 'none',
        });
      },
    });
  },

  // 进入个人资料
  goProfile() {
    if (!this.data.isLoggedIn) {
      this.handleLogin();
      return;
    }
    wx.navigateTo({ url: '/pages/profile/profile' });
  },

  // 3. 通用页面跳转逻辑
  goToPage(e) {
    const page = e.currentTarget.dataset.page;

    // 未登录校验（老年关怀等公开页面可直接访问）
    const publicPages = ['elder', 'guide', 'about', 'help', 'customerService'];
    if (!this.data.isLoggedIn && publicPages.indexOf(page) === -1) {
      wx.showModal({
        title: '提示',
        content: '您尚未登录，是否立即前往登录？',
        confirmText: '去登录',
        confirmColor: '#3A7BFF',
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          if (res.confirm) {
            this.handleLogin();
          }
        },
      });
      return;
    }

    // 完整页面路径映射表
    const pageRoutes = {
      // 资产及权益
      vip: '/pages/vip/vip',

      // 设备与方案
      guide: '/pages/guide/guide',
      addDevice: '/pages/device/add',
      plan: '/pages/plan/plan',

      // 核心健康数据
      blood: '/pages/blood/blood',
      medicine: '/pages/medicine/medicine',
      report: '/pages/report/report',
      curve: '/pages/curve/curve',
      diet: '/pages/diet/diet',
      sport: '/pages/sport/sport',
      record: '/pages/record/record',

      // 社交与设置
      fav: '/pages/favorites/favorites',
      family: '/pages/family/family',
      notice: '/pages/notice/notice',
      settings: '/pages/settings/settings',
      profile: '/pages/profile/profile',

      // 底部服务列表
      customerService: '/pages/service/service',
      help: '/pages/help/help',
      about: '/pages/about/about',
      feedback: '/pages/feedback/feedback',
    };

    const targetUrl = pageRoutes[page];

    if (targetUrl) {
      wx.navigateTo({
        url: targetUrl,
        /**
         * 接口调用失败的回调函数
         *
         * @returns {void} 无返回值
         */
        fail() {
          // 如果目标页面是 TabBar 页面则采用 switchTab 跳转
          wx.switchTab({ url: targetUrl });
        },
      });
    } else {
      wx.showToast({
        title: '功能开发中',
        icon: 'none',
      });
    }
  },

  // 扫一扫：识别设备编号后进入绑定页
  handleScan() {
    if (!this.data.isLoggedIn) {
      wx.showModal({
        title: '提示',
        content: '登录后才能绑定设备，是否立即前往登录？',
        confirmText: '去登录',
        confirmColor: '#3A7BFF',
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          if (res.confirm) this.handleLogin();
        },
      });
      return;
    }

    wx.scanCode({
      onlyFromCamera: true,
      scanType: ['qrCode', 'barCode'],
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        const sn = (res.result || '').trim();
        const url = sn
          ? `/pages/device/add?sn=${encodeURIComponent(sn)}`
          : '/pages/device/add';
        wx.navigateTo({ url });
      },
      /**
       * 接口调用失败的回调函数
       *
       * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
       * @returns {void} 无返回值
       */
      fail: (err) => {
        if (err && err.errMsg && err.errMsg.indexOf('cancel') > -1) return;
        wx.showToast({ title: '扫码失败，可手动添加设备', icon: 'none' });
      },
    });
  },

  // 4. 退出登录（二次确认弹窗与数据清除）
  handleLogoutClick() {
    if (!this.data.isLoggedIn) {
      wx.showToast({
        title: '您尚未登录',
        icon: 'none',
      });
      return;
    }

    wx.showModal({
      title: '提示',
      content: '确定要退出登录吗？',
      confirmText: '确定退出',
      confirmColor: '#FF4D4F',
      cancelText: '取消',
      cancelColor: '#999999',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        if (res.confirm) {
          /**
           * 完成退出登录
           *
           * @returns {void} 无返回值；清理登录态并关闭弹窗
           */
          const finishLogout = () => {
            const app = getApp();
            if (app && app.clearUserInfo) {
              app.clearUserInfo();
            } else if (app && app.globalData) {
              app.globalData.userInfo = null;
              app.globalData.isLoggedIn = false;
            }

            // 更新状态
            this.setData({
              isLoggedIn: false,
              userInfo: {},
              memberLevel: '普通会员',
            });

            wx.showToast({
              title: '已退出登录',
              icon: 'success',
              duration: 1500,
            });
          };

          // 通知后端撤销 refresh 会话并清理 token / refreshToken / userInfo
          api.logout().then(finishLogout).catch(finishLogout);
        }
      },
    });
  },

  // 5. 修改头像 → 个人资料页
  changeAvatar() {
    this.goProfile();
  },

  // 6. 其他辅助功能
  feedback() {
    wx.navigateTo({ url: '/pages/feedback/feedback' });
  },

  /**
   * 清空缓存
   *
   * @returns {void} 无返回值
   */
  clearCache() {
    wx.showLoading({ title: '清理中...' });
    setTimeout(() => {
      wx.hideLoading();
      wx.showToast({ title: '缓存已清除', icon: 'success' });
    }, 500);
  },

  /**
   * 关于
   *
   * @returns {void} 无返回值
   */
  about() {
    wx.navigateTo({ url: '/pages/about/about' });
  },

  /**
   * 隐私
   *
   * @returns {void} 无返回值
   */
  privacy() {
    wx.navigateTo({ url: '/pages/agreement/agreement?type=privacy' });
  },
});
