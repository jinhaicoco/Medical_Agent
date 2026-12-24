/**
 * 「个人资料」页面逻辑（JS）。
 */

const app = getApp();
const api = require('../../utils/api');
const GENDERS = ['未设置', '男', '女'];

Page({
  data: {
    isLoggedIn: false,
    avatarUrl: '',
    nickName: '',
    phone: '',
    genderIndex: 0,
    age: '',
    genders: GENDERS,
    saving: false,
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad() {
    this.loadProfile();
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    // 从登录页返回后同步登录状态
    if (!this.data.isLoggedIn) {
      this.loadProfile();
    }
  },

  /**
   * 加载个人资料
   *
   * @returns {Promise<void>} 无返回值；加载后刷新页面资料
   */
  async loadProfile() {
    const userInfo = wx.getStorageSync('userInfo');
    if (!userInfo || !api.isLoggedIn()) {
      this.setData({ isLoggedIn: false });
      return;
    }

    this.setData({
      isLoggedIn: true,
      avatarUrl: userInfo.avatarUrl || '',
      nickName: userInfo.nickName || '',
      phone: userInfo.rawPhone || userInfo.phone || '',
      genderIndex: typeof userInfo.genderIndex === 'number' ? userInfo.genderIndex : 0,
      age: userInfo.age || '',
    });

    try {
      const profile = await api.getProfile();
      // 后端 gender：null 未设置、1 男、0 女
      let genderIndex = 0;
      if (profile.gender === 1) genderIndex = 1;
      else if (profile.gender === 0) genderIndex = 2;

      const next = {
        isLoggedIn: true,
        avatarUrl: profile.avatar_url || this.data.avatarUrl,
        nickName: profile.nickname || this.data.nickName,
        phone: profile.phone || this.data.phone,
        genderIndex,
        age: profile.age === null || profile.age === undefined ? '' : String(profile.age),
      };
      this.setData(next);
    } catch (error) {
      console.warn('加载后端资料失败，继续使用本地缓存:', error);
    }
  },

  /**
   * 跳转到登录页面
   *
   * @returns {void} 无返回值
   */
  goLogin() {
    wx.navigateTo({ url: '/pages/login/login' });
  },

  /**
   * 处理选择头像事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onChooseAvatar(e) {
    const tempPath = e.detail.avatarUrl;
    if (!tempPath) return;

    // 将临时头像保存到本地用户目录，避免重启后失效
    try {
      wx.getFileSystemManager().saveFile({
        tempFilePath: tempPath,
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          this.setData({ avatarUrl: res.savedFilePath });
        },
        /**
         * 接口调用失败的回调函数
         *
         * @returns {void} 无返回值
         */
        fail: () => {
          this.setData({ avatarUrl: tempPath });
        },
      });
    } catch (error) {
      this.setData({ avatarUrl: tempPath });
    }
  },

  /**
   * 处理昵称输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onNicknameInput(e) {
    this.setData({ nickName: e.detail.value });
  },

  /**
   * 处理年龄输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onAgeInput(e) {
    this.setData({ age: e.detail.value });
  },

  /**
   * 处理性别变更事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onGenderChange(e) {
    this.setData({ genderIndex: Number(e.detail.value) });
  },

  /**
   * 保存个人资料
   *
   * @returns {Promise<void>} 无返回值；保存成功后更新本地缓存与提示
   */
  async saveProfile() {
    if (this.data.saving) return;
    const { avatarUrl, nickName, genderIndex, age } = this.data;
    const trimmedName = nickName.trim();

    if (!trimmedName) {
      wx.showToast({ title: '请填写昵称', icon: 'none' });
      return;
    }
    if (age && (Number(age) < 1 || Number(age) > 120)) {
      wx.showToast({ title: '请输入有效年龄', icon: 'none' });
      return;
    }
    this.setData({ saving: true });

    const current = wx.getStorageSync('userInfo') || {};
    const rawPhone = current.rawPhone || current.phone || '';
    const gender = genderIndex === 1 ? 1 : genderIndex === 2 ? 2 : 0;

    const nextUser = {
      ...current,
      avatarUrl,
      nickName: trimmedName,
      genderIndex,
      age: age === '' ? '' : String(age),
      rawPhone,
      phone: current.phone || rawPhone,
      userId: current.userId,
    };
    if (!nextUser.userId) {
      try {
        const storedProfile = await api.getProfile();
        nextUser.userId = storedProfile.id;
      } catch (error) {
        // 忽略：后续保存仍会更新本地缓存
      }
    }

    if (api.isLoggedIn()) {
      const payload = { nickname: trimmedName, gender };
      if (age !== '' && age !== null && age !== undefined) {
        payload.age = Number(age);
      }
      // 只把可被后端访问的地址写回服务端，本地临时路径保留在本地缓存
      if (/^(https?:\/\/|\/uploads\/)/.test(avatarUrl || '')) {
        payload.avatar_url = avatarUrl;
      }
      try {
        const profile = await api.updateProfile(payload);
        nextUser.nickName = profile.nickname || trimmedName;
        nextUser.avatarUrl = profile.avatar_url || avatarUrl;
        nextUser.rawPhone = profile.phone || rawPhone;
        nextUser.phone = profile.phone || nextUser.phone;
      } catch (error) {
        wx.showToast({ title: (error && error.message) || '资料同步失败，已保存到本机', icon: 'none' });
        app.setUserInfo(nextUser);
        this.setData({ isLoggedIn: true, saving: false });
        return;
      }
    }

    app.setUserInfo(nextUser);
    this.setData({ isLoggedIn: true, saving: false });
    wx.showToast({ title: '资料已保存', icon: 'success' });

    setTimeout(() => {
      wx.navigateBack({ delta: 1 });
    }, 700);
  },

  /**
   * 变更手机号
   *
   * @returns {void} 无返回值
   */
  changePhone() {
    wx.showModal({
      title: '更换手机号',
      content: '手机号与账号安全相关，请联系客服验证身份后更换。',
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

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 个人资料',
      path: '/pages/profile/profile',
    };
  },
});
