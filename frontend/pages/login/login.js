/**
 * 糖康智护 - 登录/注册页
 * 账号密码登录与注册走后端 /login、/register；微信一键登录走 /login/wechat，
 * 微信手机号快捷登录走 /login/wechat-phone
 */
const api = require('../../utils/api');
const authClient = require('../../utils/request');
const sync = require('../../utils/sync');

// 登录成功后将本机演示模式的血糖记录同步到后端
const syncLocalData = async () => {
  try {
    const result = await sync.syncLocalBloodRecords();
    return (result && result.uploaded) || 0;
  } catch (error) {
    console.warn('同步本机血糖记录失败:', error);
    return 0;
  }
};

Page({
  data: {
    isLogin: true,      // true 为登录态，false 为注册态
    isAgreed: false,     // 是否同意隐私协议
    wechatLoading: false, // 微信一键登录请求中
    phone: '',
    password: '',
    confirmPassword: ''
  },

  // 切换登录/注册 Tab
  switchTab(e) {
    const isLogin = e.currentTarget.dataset.isLogin;
    this.setData({ isLogin });
  },

  // 勾选协议
  toggleAgreement() {
    this.setData({ isAgreed: !this.data.isAgreed });
  },

  // 用户服务协议
  openProtocol() {
    wx.navigateTo({ url: '/pages/agreement/agreement?type=user' });
  },

  // 隐私政策
  openPrivacy() {
    wx.navigateTo({ url: '/pages/agreement/agreement?type=privacy' });
  },

  // 忘记密码
  onForgotPwd() {
    wx.showModal({
      title: '找回密码',
      content: '请使用注册手机号联系客服验证身份后重置密码。',
      confirmText: '联系客服',
      confirmColor: '#3A7BFF',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        if (res.confirm) {
          wx.navigateTo({ url: '/pages/service/service' });
        }
      },
    });
  },

  // 输入监听
  onInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({
      [field]: e.detail.value
    });
  },

  // 登录成功后的统一跳转
  finishLogin(title) {
    wx.hideLoading();
    wx.showToast({ title, icon: 'success' });
    setTimeout(() => {
      const pages = typeof getCurrentPages === 'function' ? getCurrentPages() : [];
      if (pages && pages.length > 1) {
        wx.navigateBack({ delta: 1 });
      } else {
        // 直接以登录页作为启动页时没有上一页，返回首页
        wx.switchTab({ url: '/pages/index/index' });
      }
    }, 1200);
  },

  // 1. 账号密码 提交/注册
  async onSubmit() {
    if (!this.data.isAgreed) {
      wx.showToast({ title: '请先勾选并同意服务协议', icon: 'none' });
      return;
    }

    const { phone, password, confirmPassword, isLogin } = this.data;

    // 前置表单校验
    if (!phone || phone.length !== 11) {
      wx.showToast({ title: '请输入正确的11位手机号', icon: 'none' });
      return;
    }

    if (!password) {
      wx.showToast({ title: '请输入密码', icon: 'none' });
      return;
    }

    if (!isLogin && password !== confirmPassword) {
      wx.showToast({ title: '两次输入的密码不一致', icon: 'none' });
      return;
    }

    wx.showLoading({ title: isLogin ? '登录中...' : '注册中...' });

    try {
      if (isLogin) {
        // 手机号 / 用户名 + 密码登录
        const tokens = await api.login(phone, password);
        await api.completeLogin(tokens);
        wx.showLoading({ title: '同步本机记录...' });
        const uploaded = await syncLocalData();
        this.finishLogin(uploaded > 0 ? `已同步${uploaded}条本机记录` : '登录成功');
        return;
      }

      // 注册：用户名直接使用手机号，昵称默认为「糖友_手机尾号」
      await api.register({
        username: phone,
        phone,
        password,
        nickname: `糖友_${phone.slice(-4)}`,
      });
      // 注册成功后自动登录
      const tokens = await api.login(phone, password);
      await api.completeLogin(tokens);
      const uploaded = await syncLocalData();
      this.finishLogin(uploaded > 0 ? `已同步${uploaded}条本机记录` : '注册并登录成功');
    } catch (error) {
      wx.hideLoading();
      wx.showToast({
        title: (error && error.message) || '请求失败，请稍后重试',
        icon: 'none',
      });
    }
  },

  // 2. 微信一键登录：wx.login 换取 openid，未注册的微信自动创建账号
  onWeChatLogin() {
    if (!this.data.isAgreed) {
      wx.showToast({ title: '请先勾选并同意服务协议', icon: 'none' });
      return;
    }
    if (this.data.wechatLoading) return;

    this.setData({ wechatLoading: true });
    wx.showLoading({ title: '登录中...', mask: true });

    /**
     * 失败登录
     *
     * @param {string} message 消息内容
     * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
     */
    const failLogin = (message) => {
      this.setData({ wechatLoading: false });
      wx.hideLoading();
      wx.showToast({
        title: message || '微信登录失败，请改用账号密码登录',
        icon: 'none',
      });
    };

    wx.login({
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.code) {
          failLogin('获取微信登录凭证失败，请重试');
          return;
        }
        try {
          const tokens = await api.wechatLogin(res.code);
          await api.completeLogin(tokens);
          wx.showLoading({ title: '同步本机记录...' });
          const uploaded = await syncLocalData();
          this.setData({ wechatLoading: false });
          this.finishLogin(
            uploaded > 0
              ? `已同步${uploaded}条本机记录`
              : tokens.is_new
                ? '欢迎加入糖康智护'
                : '登录成功'
          );
        } catch (error) {
          failLogin((error && error.message) || '微信登录失败，请改用账号密码登录');
        }
      },
      /**
       * 接口调用失败的回调函数
       *
       * @returns {void} 无返回值
       */
      fail: () => failLogin('微信登录失败，请稍后重试'),
    });
  },

  // 3. 微信手机号快捷登录：用 getPhoneNumber 的 code 换取手机号，
  //    可登录已注册的手机号账号并顺便绑定 openid（需小程序具备手机号能力）
  onWeChatPhoneLogin(e) {
    if (!this.data.isAgreed) {
      wx.showToast({ title: '请先勾选并同意服务协议', icon: 'none' });
      return;
    }

    const detail = e.detail || {};
    const errMsg = detail.errMsg || '';
    if (errMsg !== 'getPhoneNumber:ok' || !detail.code) {
      const cancelled = /deny|cancel/i.test(errMsg);
      wx.showToast({
        title: cancelled
          ? '已取消授权'
          : '当前环境不支持手机号授权，请使用微信一键登录',
        icon: 'none',
      });
      return;
    }

    wx.showLoading({ title: '登录中...', mask: true });

    /**
     * 登录使用手机号编码
     *
     * @param {*} wechatCode 微信编码
     * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
     */
    const loginWithPhoneCode = async (wechatCode) => {
      try {
        const tokens = await api.wechatPhoneLogin(detail.code, wechatCode);
        await api.completeLogin(tokens);
        wx.showLoading({ title: '同步本机记录...' });
        const uploaded = await syncLocalData();
        this.finishLogin(uploaded > 0 ? `已同步${uploaded}条本机记录` : '登录成功');
      } catch (error) {
        wx.hideLoading();
        wx.showToast({
          title: (error && error.message) || '微信登录失败，请改用账号密码登录',
          icon: 'none',
        });
      }
    };

    // 同时获取 wx.login 的 code，用于把 openid 绑定到账号
    wx.login({
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => loginWithPhoneCode(res.code || ''),
      /**
       * 接口调用失败的回调函数
       *
       * @returns {void} 无返回值
       */
      fail: () => loginWithPhoneCode(''),
    });
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    // 若本地已有有效令牌，直接标记为已登录
    if (authClient.isLoggedIn()) {
      const app = getApp();
      if (app && app.globalData) {
        app.globalData.isLoggedIn = true;
      }
    }
  },
});
