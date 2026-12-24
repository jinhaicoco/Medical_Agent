/**
 * 「设置」页面逻辑（JS）。
 */

const app = getApp();
const api = require('../../utils/api');

Page({
  data: {
    elderMode: false,
    notifyEnabled: true,
    autoSync: true,
    cacheSize: '0KB',
    isLoggedIn: false,
    // 登录设备（/auth/sessions）
    sessions: [],
    sessionsLoading: false,
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.loadSettings();
    this.updateCacheSize();
  },

  /**
   * 加载设置
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async loadSettings() {
    const settings = wx.getStorageSync('userSettings') || {};
    const userInfo = wx.getStorageSync('userInfo');
    const loggedIn = !!userInfo && api.isLoggedIn();

    this.setData({
      elderMode: !!app.globalData.elderMode,
      notifyEnabled: settings.notifyEnabled !== false,
      autoSync: settings.autoSync !== false,
      isLoggedIn: loggedIn,
    });

    if (!loggedIn) return;

    try {
      const remote = await api.getSettings();
      const notifyEnabled =
        remote.notify_glucose !== false &&
        remote.notify_medication !== false &&
        remote.notify_report !== false;

      if (!!remote.big_font_mode !== !!app.globalData.elderMode) {
        app.setElderMode(!!remote.big_font_mode);
      }
      this.setData({
        elderMode: !!remote.big_font_mode,
        notifyEnabled,
      });
      this.saveSetting('notifyEnabled', notifyEnabled);
      this.loadSessions();
    } catch (error) {
      console.warn('加载后端设置失败，继续使用本地设置:', error);
    }
  },

  /** 解析 User-Agent 为易读设备名 */
  describeAgent(userAgent) {
    const ua = String(userAgent || '');
    if (!ua) return '未知设备';
    if (/MicroMessenger|miniProgram|wechat/i.test(ua)) return '微信小程序';
    if (/python|httpx|requests/i.test(ua)) return '脚本/接口客户端';
    if (/iPhone|iPad|iOS/i.test(ua)) return 'iPhone / iPad';
    if (/Android/i.test(ua)) return 'Android 设备';
    if (/Windows/i.test(ua)) return 'Windows 浏览器';
    if (/Macintosh|Mac OS/i.test(ua)) return 'Mac 浏览器';
    return ua.slice(0, 24);
  },

  /** 加载登录设备（/auth/sessions） */
  async loadSessions() {
    if (!api.isLoggedIn()) {
      this.setData({ sessions: [] });
      return;
    }
    this.setData({ sessionsLoading: true });
    try {
      const res = await api.listAuthSessions();
      const currentId = wx.getStorageSync('sessionId');
      const sessions = (res.items || [])
        .filter((item) => !item.revoked_at)
        .map((item) => ({
          id: item.id,
          device: this.describeAgent(item.user_agent),
          ip: item.ip || '--',
          createdAt: String(item.created_at || '').replace('T', ' ').slice(0, 16),
          expiresAt: String(item.expires_at || '').replace('T', ' ').slice(0, 16),
          isCurrent: currentId !== '' && String(item.id) === String(currentId),
        }));
      this.setData({ sessions, sessionsLoading: false });
    } catch (error) {
      this.setData({ sessionsLoading: false });
      console.warn('加载登录设备失败:', error);
    }
  },

  /** 下线其他登录设备（DELETE /auth/sessions/{id}） */
  revokeSession(e) {
    const sessionId = e.currentTarget.dataset.id;
    const session = (this.data.sessions || []).find(
      (item) => String(item.id) === String(sessionId)
    );
    if (!session) return;
    if (session.isCurrent) {
      wx.showToast({ title: '当前设备请在退出登录中操作', icon: 'none' });
      return;
    }
    wx.showModal({
      title: '下线设备',
      content: `确定让「${session.device}」下线吗？该设备的刷新令牌将失效。`,
      confirmText: '下线',
      confirmColor: '#E5484D',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        try {
          await api.revokeAuthSession(sessionId);
          wx.showToast({ title: '已下线', icon: 'success' });
          await this.loadSessions();
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '下线失败', icon: 'none' });
        }
      },
    });
  },

  /** 修改密码（PUT /user/change-password），成功后所有会话失效需重新登录 */
  changePassword() {
    if (!api.isLoggedIn()) {
      wx.showToast({ title: '请先登录', icon: 'none' });
      return;
    }
    wx.showModal({
      title: '修改密码',
      editable: true,
      placeholderText: '请输入原密码',
      confirmText: '下一步',
      /**
       * 接口调用成功的回调函数
       *
       * @param {*} res1 传入的 res1
       * @returns {void} 无返回值
       */
      success: (res1) => {
        if (!res1.confirm) return;
        const oldPassword = String(res1.content || '').trim();
        if (!oldPassword) {
          wx.showToast({ title: '请输入原密码', icon: 'none' });
          return;
        }
        wx.showModal({
          title: '设置新密码',
          editable: true,
          placeholderText: '请输入新密码（6-32 位）',
          confirmText: '下一步',
          /**
           * 接口调用成功的回调函数
           *
           * @param {*} res2 传入的 res2
           * @returns {void} 无返回值
           */
          success: (res2) => {
            if (!res2.confirm) return;
            const newPassword = String(res2.content || '').trim();
            if (newPassword.length < 6) {
              wx.showToast({ title: '新密码至少 6 位', icon: 'none' });
              return;
            }
            wx.showModal({
              title: '确认新密码',
              editable: true,
              placeholderText: '请再次输入新密码',
              confirmText: '确认修改',
              /**
               * 接口调用成功的回调函数
               *
               * @param {*} res3 传入的 res3
               * @returns {void} 无返回值
               */
              success: async (res3) => {
                if (!res3.confirm) return;
                if (String(res3.content || '').trim() !== newPassword) {
                  wx.showToast({ title: '两次输入的新密码不一致', icon: 'none' });
                  return;
                }
                try {
                  await api.changePassword(oldPassword, newPassword);
                  wx.showModal({
                    title: '密码已修改',
                    content: '所有登录会话已失效，请使用新密码重新登录。',
                    showCancel: false,
                    confirmText: '去登录',
                    confirmColor: '#3A7BFF',
                    /**
                     * 接口调用成功的回调函数
                     *
                     * @returns {void} 无返回值
                     */
                    success: () => {
                      this.forceLogoutToLogin();
                    },
                  });
                } catch (error) {
                  wx.showToast({ title: (error && error.message) || '修改密码失败', icon: 'none' });
                }
              },
            });
          },
        });
      },
    });
  },

  /** 密码修改后清理本地登录态并跳转登录页 */
  forceLogoutToLogin() {
    app.clearUserInfo();
    wx.removeStorageSync('userInfo');
    wx.removeStorageSync('token');
    wx.removeStorageSync('refreshToken');
    wx.removeStorageSync('tokenExpiresAt');
    wx.removeStorageSync('sessionId');
    this.setData({ isLoggedIn: false, sessions: [] });
    wx.navigateTo({ url: '/pages/login/login' });
  },

  /**
   * 保存设置
   *
   * @param {string} key 键名
   * @param {*} value 数值或取值
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  saveSetting(key, value) {
    const settings = wx.getStorageSync('userSettings') || {};
    settings[key] = value;
    wx.setStorageSync('userSettings', settings);
  },

  /**
   * 同步设置
   *
   * @param {Object} payload 请求/业务数据
   * @param {string} fallbackMessage fallback消息
   * @returns {Promise<*>} 异步处理结果
   */
  async syncSetting(payload, fallbackMessage) {
    if (!api.isLoggedIn()) return;
    try {
      await api.updateSettings(payload);
    } catch (error) {
      wx.showToast({ title: (error && error.message) || fallbackMessage, icon: 'none' });
    }
  },

  /**
   * 切换长辈模式
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  toggleElderMode(e) {
    const enabled = e.detail.value;
    app.setElderMode(enabled);
    this.setData({ elderMode: enabled });
    this.syncSetting({ big_font_mode: enabled }, '老年模式同步失败');
    wx.showToast({
      title: enabled ? '老年关怀模式已开启' : '已切换回常规模式',
      icon: 'none',
    });
  },

  /**
   * 切换通知
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  toggleNotify(e) {
    const enabled = e.detail.value;
    this.saveSetting('notifyEnabled', enabled);
    this.setData({ notifyEnabled: enabled });
    this.syncSetting(
      {
        notify_glucose: enabled,
        notify_medication: enabled,
        notify_report: enabled,
      },
      '通知设置同步失败'
    );
  },

  /**
   * 切换自动同步
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  toggleAutoSync(e) {
    this.saveSetting('autoSync', e.detail.value);
    this.setData({ autoSync: e.detail.value });
  },

  /**
   * 更新缓存大小
   *
   * @returns {void} 无返回值
   */
  updateCacheSize() {
    try {
      const info = wx.getStorageInfoSync();
      const size = info.currentSize || 0;
      this.setData({
        cacheSize: size >= 1024 ? `${(size / 1024).toFixed(1)}MB` : `${size}KB`,
      });
    } catch (error) {
      this.setData({ cacheSize: '0KB' });
    }
  },

  /**
   * 清空缓存
   *
   * @returns {void} 无返回值
   */
  clearCache() {
    wx.showModal({
      title: '清理缓存',
      content: '将清除本地缓存的饮食、运动等临时数据，登录状态和健康档案会保留。',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        if (!res.confirm) return;

        const preserveKeys = [
          'userInfo',
          'openid',
          'elderMode',
          'userSettings',
          'healthProfile',
          'healthPlan',
          'familyContacts',
          'familyContactPermissions',
          'boundDevices',
          'articleFavorites',
          'notices',
        ];
        const preserved = {};
        preserveKeys.forEach((key) => {
          const value = wx.getStorageSync(key);
          if (value !== '' && value !== undefined) preserved[key] = value;
        });

        wx.clearStorageSync();
        Object.keys(preserved).forEach((key) => {
          wx.setStorageSync(key, preserved[key]);
        });

        this.updateCacheSize();
        wx.showToast({ title: '缓存已清理', icon: 'success' });
      },
    });
  },

  /**
   * 跳转到个人资料页面
   *
   * @returns {Promise<*>} 异步处理结果
   */
  goProfile() {
    wx.navigateTo({ url: '/pages/profile/profile' });
  },

  /**
   * 跳转到用户协议页面
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  goAgreement(e) {
    const type = e.currentTarget.dataset.type || 'user';
    wx.navigateTo({ url: `/pages/agreement/agreement?type=${type}` });
  },

  /**
   * 跳转到关于页面
   *
   * @returns {Promise<*>} 异步处理结果
   */
  goAbout() {
    wx.navigateTo({ url: '/pages/about/about' });
  },

  /**
   * 跳转到帮助中心页面
   *
   * @returns {Promise<*>} 异步处理结果
   */
  goHelp() {
    wx.navigateTo({ url: '/pages/help/help' });
  },

  /**
   * 跳转到反馈页面
   *
   * @returns {Promise<*>} 异步处理结果
   */
  goFeedback() {
    wx.navigateTo({ url: '/pages/feedback/feedback' });
  },

  /**
   * 跳转到在线客服页面
   *
   * @returns {Promise<*>} 异步处理结果
   */
  goService() {
    wx.navigateTo({ url: '/pages/service/service' });
  },

  /**
   * 退出登录
   *
   * @returns {Promise<*>} 异步处理结果
   */
  logout() {
    if (!this.data.isLoggedIn) {
      wx.showToast({ title: '您尚未登录', icon: 'none' });
      return;
    }

    wx.showModal({
      title: '退出登录',
      content: '退出后将清除本机登录状态，云端健康数据不会丢失。',
      confirmText: '退出',
      confirmColor: '#E5484D',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;

        // 通知后端撤销 refresh 会话，再清理本地登录态
        try {
          await api.logout();
        } catch (error) {
          // 后端不可用时仍清理本地
        }
        app.clearUserInfo();
        wx.removeStorageSync('userInfo');
        wx.removeStorageSync('token');
        wx.removeStorageSync('refreshToken');
        wx.removeStorageSync('tokenExpiresAt');
        wx.removeStorageSync('sessionId');
        this.setData({ isLoggedIn: false, sessions: [] });
        wx.showToast({ title: '已退出登录', icon: 'success' });

        setTimeout(() => {
          wx.switchTab({ url: '/pages/user/user' });
        }, 800);
      },
    });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 设置',
      path: '/pages/settings/settings',
    };
  },
});
