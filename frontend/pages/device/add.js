/**
 * 「设备管理」页面逻辑（JS）。
 */

const api = require('../../utils/api');

const DEVICE_TYPES = [
  { id: 1, name: '血糖仪', icon: '🩸' },
  { id: 2, name: '动态血糖仪', icon: '📈' },
  { id: 3, name: '体脂秤', icon: '⚖️' },
  { id: 4, name: '血压计', icon: '💓' },
  { id: 5, name: '手环', icon: '⌚' },
];

const ICON_BY_TYPE = {
  1: '🩸',
  2: '📈',
  3: '⚖️',
  4: '💓',
  5: '⌚',
};

/**
 * 补零
 *
 * @param {number} n 待补零的数字
 * @returns {string} 两位补零后的字符串
 */
const pad = (n) => String(n).padStart(2, '0');

/**
 * 将后端时间文本裁剪为 YYYY-MM-DD HH:mm
 *
 * @param {string} value 后端返回的时间文本
 * @returns {string} YYYY-MM-DD HH:mm 时间文本；空值返回 "--"
 */
const formatTime = (value) => {
  const text = String(value || '').replace('T', ' ').trim();
  return text ? text.slice(0, 16) : '--';
};

/**
 * 转换设备
 *
 * @param {Object} item 单条数据对象
 * @returns {Object} 页面展示用的设备对象（含类型文案与时间）
 */
const mapDevice = (item) => {
  const typeCode = Number(item.device_type);
  return {
    id: item.id,
    name: item.device_name || '未命名设备',
    sn: item.device_sn || '',
    type: item.device_type_name || '设备',
    icon: ICON_BY_TYPE[typeCode] || '📟',
    status: item.status_name || '正常',
    battery: item.battery === null || item.battery === undefined ? 100 : item.battery,
    lastSync: formatTime(item.last_sync_at || item.bind_at),
    boundAt: formatTime(item.bind_at),
  };
};

Page({
  data: {
    deviceTypes: DEVICE_TYPES,
    typeIndex: 0,
    deviceName: '',
    deviceSn: '',
    devices: [],
    remoteMode: false,
    submitting: false,
  },

  /**
   * 页面生命周期：加载页面时触发，读取并初始化页面参数
   *
   * @param {Object} options 配置选项或页面参数
   * @returns {void} 无返回值
   */
  onLoad(options) {
    if (options && options.sn) {
      this.setData({ deviceSn: decodeURIComponent(options.sn) });
    }
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.loadDevices();
  },

  /**
   * 加载设备
   *
   * @returns {Promise<void>} 无返回值；加载后刷新设备列表
   */
  async loadDevices() {
    if (api.isLoggedIn()) {
      try {
        const res = await api.listDevices({ page: 1, page_size: 50 });
        const devices = (res.items || []).map(mapDevice);
        this.setData({ devices, remoteMode: true });
        wx.setStorageSync('boundDevices', devices);
        return;
      } catch (error) {
        console.warn('加载后端设备失败，回退本地设备:', error);
      }
    }
    const devices = wx.getStorageSync('boundDevices') || [];
    this.setData({ devices, remoteMode: false });
  },

  /**
   * 处理类型变更事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onTypeChange(e) {
    this.setData({ typeIndex: Number(e.detail.value) });
  },

  /**
   * 处理名称输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onNameInput(e) {
    this.setData({ deviceName: e.detail.value });
  },

  /**
   * 处理序列号输入事件
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  onSnInput(e) {
    this.setData({ deviceSn: e.detail.value.trim() });
  },

  /**
   * 扫描设备
   *
   * @returns {void} 无返回值
   */
  scanDevice() {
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
        if (!sn) {
          wx.showToast({ title: '未识别到设备编号', icon: 'none' });
          return;
        }
        this.setData({ deviceSn: sn });
        wx.showToast({ title: '已识别设备编号', icon: 'success' });
      },
      /**
       * 接口调用失败的回调函数
       *
       * @param {Error|Object} err 请求失败时返回的错误对象（含 errMsg）
       * @returns {void} 无返回值
       */
      fail: (err) => {
        if (err && err.errMsg && err.errMsg.indexOf('cancel') > -1) return;
        wx.showToast({ title: '扫码失败，请手动输入', icon: 'none' });
      },
    });
  },

  /**
   * 新增设备
   *
   * @returns {Promise<void>} 无返回值；提交成功后返回设备列表
   */
  async addDevice() {
    if (this.data.submitting) return;
    const { deviceName, deviceSn, typeIndex, devices } = this.data;
    const type = DEVICE_TYPES[typeIndex];
    const name = deviceName.trim();

    if (!name) {
      wx.showToast({ title: '请填写设备名称', icon: 'none' });
      return;
    }
    if (!deviceSn) {
      wx.showToast({ title: '请填写或扫描设备编号', icon: 'none' });
      return;
    }
    if (!/^[A-Za-z0-9._:-]+$/.test(deviceSn)) {
      wx.showToast({ title: '设备编号仅支持字母、数字和 . _ : -', icon: 'none' });
      return;
    }
    if (devices.some((item) => item.sn === deviceSn)) {
      wx.showToast({ title: '该设备已绑定', icon: 'none' });
      return;
    }

    if (api.isLoggedIn()) {
      this.setData({ submitting: true });
      try {
        await api.addDevice({
          device_sn: deviceSn,
          device_name: name,
          device_type: type.id,
        });
        this.setData({ deviceName: '', deviceSn: '', typeIndex: 0, submitting: false });
        await this.loadDevices();
        wx.showToast({ title: '设备绑定成功', icon: 'success' });
        return;
      } catch (error) {
        this.setData({ submitting: false });
        wx.showToast({ title: (error && error.message) || '绑定失败，请稍后重试', icon: 'none' });
        return;
      }
    }

    const now = new Date();
    const time = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;

    const newDevice = {
      id: `dev_${Date.now()}`,
      name,
      sn: deviceSn,
      type: type.name,
      icon: type.icon,
      status: '已连接',
      battery: 100,
      lastSync: '刚刚',
      boundAt: time,
    };

    const nextDevices = [newDevice, ...devices];
    wx.setStorageSync('boundDevices', nextDevices);
    this.setData({
      devices: nextDevices,
      deviceName: '',
      deviceSn: '',
      typeIndex: 0,
    });

    wx.showToast({ title: '设备绑定成功', icon: 'success' });
  },

  /** 重命名设备（PUT /devices/{id}），本地模式仅修改缓存 */
  renameDevice(e) {
    const id = e.currentTarget.dataset.id;
    const device = this.data.devices.find((item) => String(item.id) === String(id));
    if (!device) return;
    wx.showModal({
      title: '重命名设备',
      editable: true,
      placeholderText: '请输入设备名称（1-50字）',
      content: device.name || '',
      confirmText: '保存',
      confirmColor: '#3A7BFF',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        const name = String(res.content || '').trim();
        if (!name) {
          wx.showToast({ title: '设备名称不能为空', icon: 'none' });
          return;
        }
        if (name.length > 50) {
          wx.showToast({ title: '设备名称不能超过50字', icon: 'none' });
          return;
        }
        if (name === device.name) return;

        if (this.data.remoteMode) {
          try {
            await api.updateDevice(id, { device_name: name });
          } catch (error) {
            wx.showToast({ title: (error && error.message) || '重命名失败，请稍后重试', icon: 'none' });
            return;
          }
          await this.loadDevices();
        } else {
          const nextDevices = this.data.devices.map((item) =>
            String(item.id) === String(id) ? { ...item, name } : item
          );
          wx.setStorageSync('boundDevices', nextDevices);
          this.setData({ devices: nextDevices });
        }
        wx.showToast({ title: '已重命名', icon: 'success' });
      },
    });
  },

  /**
   * 解绑设备
   *
   * @param {Object} e 事件对象
   * @returns {void} 无返回值
   */
  unbindDevice(e) {
    const id = e.currentTarget.dataset.id;
    const device = this.data.devices.find((item) => String(item.id) === String(id));
    if (!device) return;

    wx.showModal({
      title: '解绑设备',
      content: `确定要解绑“${device.name}”吗？解绑后将停止同步该设备的数据。`,
      confirmText: '解绑',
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
            await api.deleteDevice(id);
          } catch (error) {
            wx.showToast({ title: (error && error.message) || '解绑失败，请稍后重试', icon: 'none' });
            return;
          }
          await this.loadDevices();
        } else {
          const nextDevices = this.data.devices.filter(
            (item) => String(item.id) !== String(id)
          );
          wx.setStorageSync('boundDevices', nextDevices);
          this.setData({ devices: nextDevices });
        }
        wx.showToast({ title: '已解绑', icon: 'success' });
      },
    });
  },

  /**
   * 跳转到使用指南页面
   *
   * @returns {void} 无返回值
   */
  goGuide() {
    wx.navigateTo({ url: '/pages/guide/guide' });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 绑定健康设备',
      path: '/pages/device/add',
    };
  },
});
