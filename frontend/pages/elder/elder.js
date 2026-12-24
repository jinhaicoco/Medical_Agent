/**
 * 糖康智护 - 老年关怀模式页面逻辑
 * 功能：老年模式开关（全局生效）、家属联系人管理、一键呼叫
 */
const app = getApp();
const util = require('../../utils/util');

Page({
  data: {
    // 老年模式状态
    elderMode: false,
    // 家属联系人列表
    familyContacts: [],
    // 弹窗
    showDialog: false,
    editingIndex: -1,
    contactForm: {
      relation: '',
      name: '',
      phone: '',
    },
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @returns {void} 无返回值
   */
  onLoad: function () {
    this.loadData();
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow: function () {
    this.loadData();
  },

  /**
   * 加载数据
   */
  loadData: function () {
    const elderMode = app.globalData.elderMode;
    const familyContacts = wx.getStorageSync('familyContacts') || [];

    this.setData({
      elderMode,
      familyContacts,
    });
  },

  /**
   * 切换老年关怀模式（全局生效）
   */
  toggleElderMode: function (e) {
    const enable = e.detail.value;
    app.setElderMode(enable);
    this.setData({ elderMode: enable });

    // 提示用户
    if (enable) {
      util.showToast('老年关怀模式已开启，字体和按钮将放大', 'success');
    } else {
      util.showToast('已切换回常规模式');
    }
  },

  // ============ 家属联系人管理 ============

  /**
   * 一键呼叫子女
   * 优先拨打第一个联系人，如果未设置则提示
   */
  callFamily: function () {
    if (this.data.familyContacts.length === 0) {
      wx.showModal({
        title: '未设置联系人',
        content: '请先添加家属联系方式',
        showCancel: false,
        confirmText: '去添加',
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          if (res.confirm) {
            this.showAddDialog();
          }
        },
      });
      return;
    }

    // 如果有多个联系人，让用户选择
    const contacts = this.data.familyContacts;
    if (contacts.length === 1) {
      this.makePhoneCall(contacts[0].phone);
    } else {
      const names = contacts.map((c) => `${c.relation}（${c.name}）`);
      wx.showActionSheet({
        itemList: names,
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          this.makePhoneCall(contacts[res.tapIndex].phone);
        },
      });
    }
  },

  /**
   * 拨打电话
   * @param {String} phoneNumber - 手机号码
   */
  makePhoneCall: function (phoneNumber) {
    if (!phoneNumber || phoneNumber.length < 11) {
      util.showToast('电话号码无效');
      return;
    }

    wx.makePhoneCall({
      phoneNumber: phoneNumber,
      /**
       * 接口调用失败的回调函数
       *
       * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
       * @returns {void} 无返回值
       */
      fail: (err) => {
        console.error('拨号失败:', err);
        util.showToast('拨号失败，请检查号码');
      },
    });
  },

  /**
   * 显示添加弹窗
   */
  showAddDialog: function () {
    this.setData({
      showDialog: true,
      editingIndex: -1,
      contactForm: { relation: '', name: '', phone: '' },
    });
  },

  /**
   * 编辑联系人
   */
  editContact: function (e) {
    const index = e.currentTarget.dataset.index;
    const contact = this.data.familyContacts[index];

    this.setData({
      showDialog: true,
      editingIndex: index,
      contactForm: { ...contact },
    });
  },

  /**
   * 关闭弹窗
   */
  hideDialog: function () {
    this.setData({ showDialog: false });
  },

  preventBubble: function () {},

  /**
   * 表单输入
   */
  onContactInput: function (e) {
    const field = e.currentTarget.dataset.field;
    this.setData({
      [`contactForm.${field}`]: e.detail.value,
    });
  },

  /**
   * 保存联系人
   */
  saveContact: function () {
    const { relation, name, phone } = this.data.contactForm;

    if (!relation.trim()) {
      util.showToast('请输入关系（如：子女）');
      return;
    }
    if (!name.trim()) {
      util.showToast('请输入姓名');
      return;
    }
    if (!phone || phone.length < 11) {
      util.showToast('请输入有效的11位手机号');
      return;
    }

    let contacts = [...this.data.familyContacts];

    if (this.data.editingIndex >= 0) {
      // 编辑模式
      contacts[this.data.editingIndex] = { relation, name, phone };
    } else {
      // 新增模式
      contacts.push({ relation, name, phone });
    }

    // 保存到本地存储
    wx.setStorageSync('familyContacts', contacts);
    this.setData({
      familyContacts: contacts,
      showDialog: false,
    });

    util.showToast('保存成功', 'success');
  },

  /**
   * 添加联系人（弹窗入口）
   */
  addContact: function () {
    this.showAddDialog();
  },

  // ============ 页面跳转 ============

  /**
   * 跳转到各功能页面
   */
  goToPage: function (e) {
    const page = e.currentTarget.dataset.page;
    const pageMap = {
      blood: '/pages/blood/blood',
      diet: '/pages/diet/diet',
      curve: '/pages/curve/curve',
      medicine: '/pages/medicine/medicine',
    };

    const url = pageMap[page];
    if (url) {
      // 血糖曲线是 TabBar 页面，需使用 switchTab；其余页面使用 navigateTo
      if (page === 'curve') {
        wx.switchTab({ url });
      } else {
        wx.navigateTo({ url });
      }
    }
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 老年关怀模式',
      path: '/pages/elder/elder',
    };
  },
});
