const { notices: defaultNotices } = require('../../utils/content');
const api = require('../../utils/api');

const FILTERS = ['全部', '健康提醒', '用药提醒', '系统消息'];

const NOTIFY_TYPE_UI = {
  1: '健康提醒',
  2: '用药提醒',
  3: '系统消息',
  4: '系统消息',
  5: '系统消息',
  6: '系统消息',
  7: '系统消息',
};

const TARGET_BY_TYPE = {
  1: '/pages/blood/blood',
  2: '/pages/medicine/medicine',
  3: '/pages/report/report',
  4: '/pages/guide/guide',
};

const formatTime = (value) => {
  const text = String(value || '').replace('T', ' ').trim();
  if (!text) return '';
  const date = new Date(text.replace(/-/g, '/'));
  if (Number.isNaN(date.getTime())) return text.slice(0, 16);
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const time = `${pad(date.getHours())}:${pad(date.getMinutes())}`;
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();
  if (sameDay) return `今天 ${time}`;
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  const isYesterday =
    date.getFullYear() === yesterday.getFullYear() &&
    date.getMonth() === yesterday.getMonth() &&
    date.getDate() === yesterday.getDate();
  if (isYesterday) return `昨天 ${time}`;
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${time}`;
};

const mapNotification = (item) => {
  const typeCode = Number(item.notify_type);
  return {
    id: item.id,
    notifyType: typeCode,
    type: NOTIFY_TYPE_UI[typeCode] || '系统消息',
    typeName: item.notify_type_name || NOTIFY_TYPE_UI[typeCode] || '系统消息',
    title: item.title || '健康提醒',
    content: item.content || '',
    time: formatTime(item.created_at),
    read: !!item.is_read,
    target: TARGET_BY_TYPE[typeCode] || '',
  };
};

Page({
  data: {
    filters: FILTERS,
    activeFilter: '全部',
    notices: [],
    filtered: [],
    unread: 0,
    remoteMode: false,
    loading: false,
  },

  onShow() {
    this.loadNotices();
  },

  async loadNotices() {
    if (api.isLoggedIn()) {
      this.setData({ loading: true });
      try {
        const res = await api.listNotifications({ page: 1, page_size: 50 });
        const notices = (res.items || []).map(mapNotification);
        this.setData({ remoteMode: true, loading: false });
        this.save(notices, true);
        return;
      } catch (error) {
        console.warn('加载后端消息失败，回退本地消息:', error);
        this.setData({ loading: false });
      }
    }

    this.setData({ remoteMode: false });
    let notices = wx.getStorageSync('notices');
    if (!notices) {
      notices = defaultNotices;
    }
    this.save(notices, false);
  },

  save(notices, remoteMode) {
    const useRemote = remoteMode === undefined ? this.data.remoteMode : remoteMode;
    const unread = notices.filter((item) => !item.read).length;
    this.setData({ notices, unread });
    this.applyFilter(notices, this.data.activeFilter);
    if (!useRemote) {
      wx.setStorageSync('notices', notices);
    }
  },

  switchFilter(e) {
    const filter = e.currentTarget.dataset.filter;
    this.setData({ activeFilter: filter });
    this.applyFilter(this.data.notices, filter);
  },

  applyFilter(notices, filter) {
    const filtered = filter === '全部' ? notices : notices.filter((item) => item.type === filter);
    this.setData({ filtered });
  },

  async markRead(e) {
    const id = e.currentTarget.dataset.id;
    const notice = this.data.notices.find((item) => String(item.id) === String(id));
    if (!notice || notice.read) return;

    if (this.data.remoteMode) {
      try {
        await api.markNotificationRead(id);
      } catch (error) {
        wx.showToast({ title: (error && error.message) || '标记已读失败', icon: 'none' });
        return;
      }
    }

    const notices = this.data.notices.map((item) =>
      String(item.id) === String(id) ? { ...item, read: true } : item
    );
    this.save(notices);
  },

  async goTarget(e) {
    const id = e.currentTarget.dataset.id;
    const notice = this.data.notices.find((item) => String(item.id) === String(id));
    if (!notice) return;

    await this.markRead(e);

    if (notice.target) {
      wx.navigateTo({ url: notice.target });
    }
  },

  async markAllRead() {
    if (this.data.unread === 0) {
      wx.showToast({ title: '没有未读消息', icon: 'none' });
      return;
    }

    if (this.data.remoteMode) {
      try {
        await api.markAllNotificationsRead();
      } catch (error) {
        wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' });
        return;
      }
    }

    const notices = this.data.notices.map((item) => ({ ...item, read: true }));
    this.save(notices);
    wx.showToast({ title: '已全部标记为已读', icon: 'success' });
  },

  clearAll() {
    if (this.data.remoteMode) {
      wx.showToast({ title: '服务端消息暂不支持清空', icon: 'none' });
      return;
    }
    wx.showModal({
      title: '清空消息',
      content: '确定要清空全部消息吗？此操作不可恢复。',
      confirmText: '清空',
      confirmColor: '#E5484D',
      success: (res) => {
        if (!res.confirm) return;
        this.save([]);
        wx.showToast({ title: '消息已清空', icon: 'success' });
      },
    });
  },

  iconOf(type) {
    return type === '健康提醒' ? '🩸' : type === '用药提醒' ? '💊' : '🔔';
  },

  onShareAppMessage() {
    return {
      title: '糖康智护 - 消息中心',
      path: '/pages/notice/notice',
    };
  },
});
