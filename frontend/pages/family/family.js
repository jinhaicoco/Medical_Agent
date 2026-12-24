/**
 * 「家庭管理」页面逻辑（JS）。
 */

const api = require('../../utils/api');

const PERMISSIONS = [
  { key: 'glucose', label: '血糖数据', desc: '查看最近血糖与趋势' },
  { key: 'medication', label: '用药情况', desc: '查看用药提醒与打卡' },
  { key: 'report', label: '健康报告', desc: '查看周报和月报' },
];

const DEFAULT_PERMISSIONS = { glucose: true, medication: true, report: false };

Page({
  data: {
    contacts: [],
    permissions: PERMISSIONS,
    showForm: false,
    remoteMode: false,
    submitting: false,
    form: {
      relation: '',
      name: '',
      phone: '',
    },
    // 亲友绑定（后端 /family/bind/*）
    inviteCode: '',
    bindCode: '',
    bindings: { asElder: [], asRelative: [] },
    // 手机号直接绑定（POST /family/bind）
    phoneBind: { phone: '', relation: '' },
    phoneBinding: false,
    // 共享摘要弹层
    showShared: false,
    sharedSummary: null,
    sharedLoading: false,
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.loadContacts();
    this.loadBindings();
  },

  /**
   * 获取权限
   *
   * @param {string} phone 手机号
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  getPermissions(phone) {
    const saved = wx.getStorageSync('familyContactPermissions') || {};
    const legacy = (wx.getStorageSync('familyContacts') || []).find(
      (item) => item.phone === phone
    );
    return {
      ...DEFAULT_PERMISSIONS,
      ...((legacy && legacy.permissions) || {}),
      ...(saved[phone] || {}),
    };
  },

  /**
   * 装饰
   *
   * @param {*} raw 传入的 raw
   * @returns {Promise<*>} 异步处理结果
   */
  decorate(raw) {
    return raw.map((item) => ({
      ...item,
      initial: (item.name || '家').charAt(0),
      permissions: this.getPermissions(item.phone),
    }));
  },

  /**
   * 加载联系人
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async loadContacts() {
    if (api.isLoggedIn()) {
      try {
        const res = await api.listFamilyContacts();
        const raw = res.data || res.items || [];
        const contacts = this.decorate(raw);
        this.setData({ contacts, remoteMode: true });
        wx.setStorageSync('familyContacts', contacts);
        return;
      } catch (error) {
        console.warn('加载后端亲友列表失败，回退本地数据:', error);
      }
    }

    const raw = wx.getStorageSync('familyContacts') || [];
    this.setData({ contacts: this.decorate(raw), remoteMode: false });
  },

  /**
   * 保存联系人
   *
   * @param {*} contacts 联系人
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  saveContacts(contacts) {
    wx.setStorageSync('familyContacts', contacts);
    this.setData({ contacts });
  },

  /**
   * 切换表单
   *
   * @returns {Promise<*>} 异步处理结果
   */
  toggleForm() {
    this.setData({
      showForm: !this.data.showForm,
      form: { relation: '', name: '', phone: '' },
    });
  },

  /**
   * 处理表单输入事件
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  onFormInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },

  /**
   * 新增联系人
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async addContact() {
    const { relation, name, phone } = this.data.form;
    if (!relation.trim()) {
      wx.showToast({ title: '请填写与您的关系', icon: 'none' });
      return;
    }
    if (!name.trim()) {
      wx.showToast({ title: '请填写家属姓名', icon: 'none' });
      return;
    }
    if (!/^1\d{10}$/.test(phone)) {
      wx.showToast({ title: '请输入有效的 11 位手机号', icon: 'none' });
      return;
    }
    if (this.data.contacts.some((item) => String(item.phone) === String(phone))) {
      wx.showToast({ title: '该手机号已添加', icon: 'none' });
      return;
    }

    if (authAvailable()) {
      this.setData({ submitting: true });
      try {
        await api.addFamilyContact({
          relation: relation.trim(),
          name: name.trim(),
          phone,
        });
        this.setData({
          showForm: false,
          form: { relation: '', name: '', phone: '' },
          submitting: false,
        });
        await this.loadContacts();
        wx.showToast({ title: '家属已添加', icon: 'success' });
        return;
      } catch (error) {
        this.setData({ submitting: false });
        wx.showToast({ title: (error && error.message) || '添加失败，请稍后重试', icon: 'none' });
        return;
      }
    }

    const contacts = [
      ...this.data.contacts,
      {
        id: `fc_${Date.now()}`,
        relation: relation.trim(),
        name: name.trim(),
        phone,
        permissions: { ...DEFAULT_PERMISSIONS },
      },
    ];

    this.saveContacts(contacts);
    this.setData({ showForm: false, form: { relation: '', name: '', phone: '' } });
    wx.showToast({ title: '家属已添加', icon: 'success' });
  },

  /**
   * 切换权限
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  togglePermission(e) {
    const index = Number(e.currentTarget.dataset.index);
    const key = e.currentTarget.dataset.key;
    const contacts = [...this.data.contacts];
    contacts[index] = {
      ...contacts[index],
      permissions: { ...contacts[index].permissions, [key]: e.detail.value },
    };

    const saved = wx.getStorageSync('familyContactPermissions') || {};
    saved[contacts[index].phone] = contacts[index].permissions;
    wx.setStorageSync('familyContactPermissions', saved);
    this.saveContacts(contacts);

    wx.showToast({
      title: `${contacts[index].name}的${key === 'glucose' ? '血糖' : key === 'medication' ? '用药' : '报告'}权限已${e.detail.value ? '开启' : '关闭'}`,
      icon: 'none',
    });
  },

  /**
   * 调用联系人
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  callContact(e) {
    const phone = e.currentTarget.dataset.phone;
    wx.makePhoneCall({
      phoneNumber: phone,
      /**
       * 接口调用失败的回调函数
       *
       * @returns {void} 无返回值
       */
      fail: () => {},
    });
  },

  /**
   * 移除联系人
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  removeContact(e) {
    const index = Number(e.currentTarget.dataset.index);
    const contact = this.data.contacts[index];
    if (!contact) return;

    wx.showModal({
      title: '移除家属',
      content: `确定要移除“${contact.name}”吗？移除后将停止共享健康数据。`,
      confirmText: '移除',
      confirmColor: '#E5484D',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;

        if (this.data.remoteMode) {
          try {
            await api.deleteFamilyContact(contact.id);
          } catch (error) {
            wx.showToast({ title: (error && error.message) || '移除失败，请稍后重试', icon: 'none' });
            return;
          }
          await this.loadContacts();
        } else {
          const contacts = this.data.contacts.filter((item, i) => i !== index);
          this.saveContacts(contacts);
        }
        wx.showToast({ title: '已移除', icon: 'success' });
      },
    });
  },

  /** 加载亲友绑定列表（/family/bindings） */
  async loadBindings() {
    if (!api.isLoggedIn()) {
      this.setData({ bindings: { asElder: [], asRelative: [] } });
      return;
    }
    try {
      const res = await api.listFamilyBindings();
      /**
       * 装饰
       *
       * @param {Object} item 单条数据对象
       * @returns {Promise<*>} 异步处理结果
       */
      const decorate = (item) => {
        const permission = Number(item.permission) || 0;
        return {
          ...item,
          permGlucose: !!(permission & 1),
          permMedication: !!(permission & 2),
          permReport: !!(permission & 4),
          permissionText: (item.permission_names || []).join('、') || '无',
        };
      };
      const asElder = (res.as_elder || []).filter((item) => Number(item.status) !== 2).map(decorate);
      const asRelative = (res.as_relative || []).filter((item) => Number(item.status) !== 2).map(decorate);
      this.setData({ bindings: { asElder, asRelative } });
    } catch (error) {
      console.warn('加载亲友绑定失败，尝试旧版绑定列表:', error);
      // 兜底：旧版绑定列表（/family/bind/list）
      try {
        const legacy = await api.listLegacyFamilyBindings();
        const asElder = (legacy.owners || []).map((item) => ({
          id: item.id,
          relative_name: item.family_username || '亲友',
          relation: '',
          status: item.status === 'accepted' ? 1 : 0,
          status_name: item.status === 'accepted' ? '已绑定' : '待确认',
          permission: 0,
          permGlucose: false,
          permMedication: false,
          permReport: false,
          permissionText: (item.permissions || []).join('、') || '无',
        }));
        const asRelative = (legacy.families || []).map((item) => ({
          id: item.id,
          elder_id: item.owner_id,
          elder_name: item.owner_username || '亲友',
          relation: '',
          status: item.status === 'accepted' ? 1 : 0,
          status_name: item.status === 'accepted' ? '已绑定' : '待确认',
          permission: 0,
          permissionText: (item.permissions || []).join('、') || '无',
        }));
        this.setData({ bindings: { asElder, asRelative } });
      } catch (legacyError) {
        console.warn('加载旧版亲友绑定也失败:', legacyError);
      }
    }
  },

  /** 手机号绑定输入 */
  onPhoneBindInput(e) {
    const field = e.currentTarget.dataset.field;
    if (!field) return;
    this.setData({ [`phoneBind.${field}`]: e.detail.value });
  },

  /** 按手机号直接绑定亲友（POST /family/bind） */
  async bindByPhone() {
    const phone = String(this.data.phoneBind.phone || '').trim();
    const relation = String(this.data.phoneBind.relation || '').trim();
    if (!/^1\d{10}$/.test(phone)) {
      wx.showToast({ title: '请输入有效的 11 位手机号', icon: 'none' });
      return;
    }
    if (!relation) {
      wx.showToast({ title: '请填写与您的关系', icon: 'none' });
      return;
    }
    if (this.data.phoneBinding) return;
    this.setData({ phoneBinding: true });
    try {
      await api.bindFamilyByPhone(phone, relation);
      this.setData({ phoneBind: { phone: '', relation: '' }, phoneBinding: false });
      wx.showToast({ title: '绑定请求已发送', icon: 'success' });
      await this.loadBindings();
    } catch (error) {
      this.setData({ phoneBinding: false });
      wx.showToast({ title: (error && error.message) || '绑定失败', icon: 'none' });
    }
  },

  /** 生成我的邀请码（/family/bind/create） */
  async generateInvite() {
    try {
      const res = await api.createFamilyInvite();
      if (res && res.invite_code) {
        this.setData({ inviteCode: res.invite_code });
        wx.showToast({ title: '邀请码已生成', icon: 'success' });
      }
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '生成邀请码失败', icon: 'none' });
    }
  },

  /** 复制邀请码 */
  copyInvite() {
    const code = this.data.inviteCode;
    if (!code) return;
    wx.setClipboardData({
      data: code,
      /**
       * 接口调用成功的回调函数
       *
       * @returns {void} 无返回值
       */
      success: () => wx.showToast({ title: '邀请码已复制', icon: 'none' }),
    });
  },

  /**
   * 处理绑定编码输入事件
   *
   * @param {Object} e 事件对象
   * @returns {Promise<*>} 异步处理结果
   */
  onBindCodeInput(e) {
    this.setData({ bindCode: e.detail.value });
  },

  /** 输入邀请码接受亲友绑定（/family/bind/accept） */
  async acceptInvite() {
    const code = String(this.data.bindCode || '').trim().toUpperCase();
    if (!code) {
      wx.showToast({ title: '请输入邀请码', icon: 'none' });
      return;
    }
    if (this.data.submitting) return;
    this.setData({ submitting: true });
    try {
      await api.acceptFamilyInvite(code);
      this.setData({ bindCode: '', submitting: false });
      wx.showToast({ title: '亲友绑定成功', icon: 'success' });
      await this.loadBindings();
    } catch (error) {
      this.setData({ submitting: false });
      wx.showToast({ title: (error && error.message) || '绑定失败', icon: 'none' });
    }
  },

  /** 确认待接受的亲友绑定（PUT /family/bind/{id}/accept） */
  async acceptBinding(e) {
    const relationId = e.currentTarget.dataset.id;
    if (!relationId) return;
    try {
      await api.acceptFamilyBinding(relationId);
      wx.showToast({ title: '已确认绑定', icon: 'success' });
      await this.loadBindings();
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '确认失败', icon: 'none' });
    }
  },

  /** 设置亲友共享权限（PUT /family/bind/{id}/permission，位掩码 1血糖 2用药 4报告） */
  async toggleBindingPermission(e) {
    const relationId = e.currentTarget.dataset.id;
    const bit = Number(e.currentTarget.dataset.bit);
    const checked = !!e.detail.value;
    const target = (this.data.bindings.asElder || []).find(
      (item) => String(item.id) === String(relationId)
    );
    if (!target || !bit) return;

    const current = Number(target.permission) || 0;
    const nextPermission = checked ? current | bit : current & ~bit;
    try {
      await api.updateFamilyPermission(relationId, nextPermission);
      wx.showToast({ title: '共享权限已更新', icon: 'none' });
      await this.loadBindings();
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '权限更新失败', icon: 'none' });
      await this.loadBindings();
    }
  },

  /** 解除亲友绑定（DELETE /family/bind/{id}） */
  removeBinding(e) {
    const relationId = e.currentTarget.dataset.id;
    if (!relationId) return;
    wx.showModal({
      title: '解除绑定',
      content: '解除后将不再共享健康数据，确认解除吗？',
      confirmText: '解除',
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
          try {
            await api.deleteFamilyBinding(relationId);
          } catch (primaryError) {
            // 兜底：旧版解除接口（DELETE /family/bind/delete/{id}）
            await api.deleteLegacyFamilyBinding(relationId);
          }
          wx.showToast({ title: '已解除绑定', icon: 'success' });
          await this.loadBindings();
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '解除失败', icon: 'none' });
        }
      },
    });
  },

  /** 查看亲友共享摘要（GET /family/shared/{ownerId}/summary） */
  async viewShared(e) {
    const ownerId = e.currentTarget.dataset.id;
    if (!ownerId) return;
    this.setData({ sharedLoading: true, showShared: true, sharedSummary: null });
    try {
      const res = await api.familySharedSummary(ownerId, 7);
      const latest = res.latest_glucose || {};
      const reports = res.reports || [];
      this.setData({
        sharedLoading: false,
        sharedSummary: {
          ownerName: res.owner_name || '亲友',
          age: res.age || '--',
          gender: res.gender_name || '--',
          diabetesType: res.diabetes_type_name || '--',
          permissionText: (res.permission_names || []).join('、') || '未授权',
          latestGlucose: latest.value !== null && latest.value !== undefined ? `${latest.value} mmol/L` : '--',
          latestTime: latest.time ? String(latest.time).replace('T', ' ').slice(0, 16) : '',
          avgGlucose: res.avg_glucose !== null && res.avg_glucose !== undefined ? `${res.avg_glucose} mmol/L` : '--',
          glucoseCount: Number(res.glucose_count) || 0,
          totalCalories: Number(res.total_calories) || 0,
          adherence: res.medicine_adherence !== null && res.medicine_adherence !== undefined ? `${res.medicine_adherence}%` : '--',
          todayPending: res.medication ? res.medication.today_pending : null,
          reportCount: reports.length,
          reportScore: reports.length > 0 ? reports[0].health_score : null,
          disclaimer: res.disclaimer || '',
        },
      });
    } catch (error) {
      this.setData({ sharedLoading: false, showShared: false });
      wx.showToast({ title: (error && error.message) || '暂无权限查看共享数据', icon: 'none' });
    }
  },

  /**
   * 关闭共享
   *
   * @returns {Promise<*>} 异步处理结果
   */
  closeShared() {
    this.setData({ showShared: false });
  },

  preventBubble() {},

  /**
   * 跳转到长辈页面
   *
   * @returns {Promise<*>} 异步处理结果
   */
  goElder() {
    wx.navigateTo({ url: '/pages/elder/elder' });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '邀请您关注我的健康状况',
      path: '/pages/family/family',
    };
  },
});

/**
 * 认证可用的
 *
 * @returns {Promise<*>} 异步处理结果
 */
function authAvailable() {
  return api.isLoggedIn();
}
