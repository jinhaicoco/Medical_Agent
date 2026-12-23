/**
 * 糖康智护 - 首页逻辑
 * 功能：用户欢迎信息、今日血糖状态、AI入口、应用中心、健康贴士
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const api = require('../../utils/api');

Page({
  /**
   * 页面初始数据
   */
  data: {
    // 用户信息
    userInfo: null,
    // 老年关怀模式状态
    elderMode: false,
    // 问候语（根据时间动态变化）
    greeting: '早上好，',
    // 当前日期
    currentDate: '',
    // 最近一次血糖记录
    latestBloodSugar: null,
    // 血糖状态面板文案
    glucoseStatusText: '今日尚未记录',
    glucoseStatusLevel: 'empty',
    // 糖尿病科普轮播图
    scienceBanners: [
      { id: 'banner-1', image: '/images/index/science-banner-1.jpg', tag: '饮食', title: '一日三餐怎么吃' },
      { id: 'banner-2', image: '/images/index/science-banner-2.jpg', tag: '监测', title: '在家测血糖要点' },
      { id: 'banner-3', image: '/images/index/science-banner-3.jpg', tag: '科普', title: '糖尿病日特辑' },
      { id: 'banner-4', image: '/images/index/science-banner-4.jpg', tag: '生活', title: '理想血糖的一天' },
      { id: 'banner-5', image: '/images/index/science-banner-5.jpg', tag: '专题', title: '控糖饮食与监测' },
    ],
    currentBanner: 0,
    // 今日贴士（后端 /tips/today）
    todayTip: null,
    // 今日记录/待服药摘要（后端 /home/overview）
    todaySummaryText: '',
    // 是否已登录
    isLoggedIn: false,
    // 顶部安全高度（状态栏 + 胶囊按钮区域）
    topSafeHeight: 87,
    // 状态栏高度（主视觉内容从这里下方开始）
    statusBarHeight: 47,
    // 顶部科普卡片高度（图片区高度，按 350rpx 换算）
    heroHeight: 175,
  },

  /**
   * 页面加载时执行
   */
  onLoad: function () {
    this.initTopSafeHeight();
    this.initPage();
  },

  /**
   * 自定义导航栏下状态栏文字：顶部蓝色主视觉上用白色
   */
  setStatusBarStyle: function () {
    this._statusBarDark = false;
    wx.setNavigationBarColor({
      frontColor: '#ffffff',
      backgroundColor: '#2F7BC4',
    });
  },

  /**
   * 滚动离开主视觉后把状态栏文字切回深色，保证可读
   */
  onPageScroll: function (e) {
    const shouldDark = e.scrollTop > 40;
    if (shouldDark !== this._statusBarDark) {
      this._statusBarDark = shouldDark;
      wx.setNavigationBarColor({
        frontColor: shouldDark ? '#000000' : '#ffffff',
        backgroundColor: shouldDark ? '#F4F7FC' : '#2F7BC4',
      });
    }
  },

  /**
   * 计算顶部安全高度，避免内容被状态栏和右上角胶囊遮挡
   */
  initTopSafeHeight: function () {
    const windowInfo = wx.getWindowInfo
      ? wx.getWindowInfo()
      : wx.getSystemInfoSync();
    const statusBarHeight = windowInfo.statusBarHeight || 20;
    let topSafeHeight = statusBarHeight + 44;

    try {
      const menuButton = wx.getMenuButtonBoundingClientRect();
      if (menuButton && menuButton.bottom) {
        topSafeHeight = menuButton.bottom + 10;
      }
    } catch (error) {
      console.warn('获取胶囊按钮位置失败:', error);
    }

    // 顶部主视觉铺满到状态栏，内容避开胶囊区域
    const windowWidth = windowInfo.windowWidth || 375;
    const heroHeight = Math.round((windowWidth * 350) / 750);

    this.setData({ topSafeHeight, statusBarHeight, heroHeight });
  },

  /**
   * 页面显示时执行（每次返回此页面都会触发）
   */
  onShow: function () {
    this.setStatusBarStyle();
    // 同步自定义底部导航栏选中状态
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 0 });
    }
    // 刷新页面数据（用户可能从其他页面返回）
    this.loadUserInfo();
    this.loadLatestBloodSugar();
    this.loadHomeExtras();
    this.loadElderMode();
  },

  /**
   * 下拉刷新
   */
  onPullDownRefresh: function () {
    Promise.all([this.loadLatestBloodSugar(), this.loadHomeExtras()]).then(() => {
      wx.stopPullDownRefresh();
    });
  },

  /**
   * 初始化页面
   */
  initPage: function () {
    this.setData({
      currentDate: this.getFormattedDate(),
      greeting: this.getGreeting(),
    });
    this.loadUserInfo();
    this.loadLatestBloodSugar();
    this.loadElderMode();
  },

  /**
   * 科普轮播切换
   */
  onBannerChange: function (e) {
    this.setData({ currentBanner: e.detail.current });
  },

  /**
   * 加载用户信息
   */
  loadUserInfo: function () {
    const userInfo = app.globalData.userInfo;
    const isLoggedIn = app.globalData.isLoggedIn;

    this.setData({
      userInfo: userInfo || wx.getStorageSync('userInfo') || {},
      isLoggedIn,
    });
  },

  /**
   * 加载老年关怀模式状态
   */
  loadElderMode: function () {
    const elderMode = app.globalData.elderMode;
    this.setData({ elderMode });
  },

  /**
   * 获取最新的血糖记录用于首页展示
   * 从云数据库查询今日最新记录
   */
  loadLatestBloodSugar: async function () {
    const that = this;
    const today = util.getCurrentDate();

    // 展示一条血糖记录（后端与本地字段结构一致）
    const applyRecord = (record) => {
      const evaluation = util.evaluateBloodSugar(record.value, record.period);
      const glucoseStatus = that.getGlucoseStatus(evaluation.level);
      that.setData({
        latestBloodSugar: {
          value: record.value,
          period: record.period,
          time: record.time,
          date: record.date,
          level: evaluation.level,
          label: evaluation.label,
        },
        glucoseStatusText: record.date === today
          ? glucoseStatus.text
          : `最近测量 · ${String(record.date || '').slice(5)}`,
        glucoseStatusLevel: glucoseStatus.level,
      });
    };

    // 无记录时回退到本地缓存
    const applyCached = () => {
      const cached = wx.getStorageSync('latestBloodSugar');
      if (cached && cached.value) {
        const glucoseStatus = that.getGlucoseStatus(cached.level);
        that.setData({
          latestBloodSugar: cached,
          glucoseStatusText: glucoseStatus.text,
          glucoseStatusLevel: glucoseStatus.level,
        });
        return true;
      }
      return false;
    };

    try {
      if (api.isLoggedIn()) {
        // 已登录：读取后端最新一条血糖记录
        const res = await api.listGlucose({ page: 1, page_size: 1 });
        const items = (res.items || res.data || []).map(api.toBloodRecord);
        if (items.length > 0) {
          applyRecord(items[0]);
          return;
        }
      } else {
        // 未登录：使用本地示例数据
        const db = localDb.database();
        // 先查询今日最新记录
        let result = await db
          .collection('blood_sugar')
          .where({
            date: today,
          })
          .orderBy('createTime', 'desc')
          .limit(1)
          .get();

        // 今日尚未记录时，展示最近一次测量值，避免首页一直是“--”
        if (!result.data || result.data.length === 0) {
          result = await db
            .collection('blood_sugar')
            .orderBy('createTime', 'desc')
            .limit(1)
            .get();
        }

        if (result.data && result.data.length > 0) {
          applyRecord(result.data[0]);
          return;
        }
      }

      // 没有任何记录时再尝试本地缓存
      if (!applyCached()) {
        that.setData({
          latestBloodSugar: null,
          glucoseStatusText: '今日尚未记录',
          glucoseStatusLevel: 'empty',
        });
      }
    } catch (error) {
      console.error('加载血糖数据失败:', error);
      // 网络错误时，尝试从本地缓存读取
      if (!applyCached()) {
        that.setData({
          latestBloodSugar: null,
          glucoseStatusText: '今日尚未记录',
          glucoseStatusLevel: 'empty',
        });
      }
    }
  },

  /**
   * 加载首页后端扩展数据：今日贴士、今日概览、科普轮播
   */
  loadHomeExtras: async function () {
    if (!api.isLoggedIn()) {
      this.setData({ todayTip: null, todaySummaryText: '' });
      return;
    }

    // 今日贴士
    try {
      const tipRes = await api.todayTips();
      const item = tipRes && tipRes.item;
      if (item && item.tip_content) {
        this.setData({ todayTip: item });
      }
    } catch (error) {
      console.warn('加载今日贴士失败:', error);
    }

    // 首页概览：今日记录次数、待服药次数、最新血糖兜底
    try {
      const overview = await api.homeOverview();
      const parts = [];
      if (overview.today_record_count !== undefined && overview.today_record_count !== null) {
        parts.push(`今日记录 ${Number(overview.today_record_count) || 0} 次`);
      }
      if (overview.today_pending_medication !== undefined && overview.today_pending_medication !== null) {
        parts.push(`待服药 ${Number(overview.today_pending_medication) || 0} 次`);
      }
      this.setData({ todaySummaryText: parts.join(' · ') });

      if (
        (overview.latest_glucose !== undefined && overview.latest_glucose !== null) &&
        !this.data.latestBloodSugar
      ) {
        const at = String(overview.latest_glucose_at || '').replace('T', ' ');
        const date = at.slice(0, 10);
        const time = at.slice(11, 16);
        const value = Number(overview.latest_glucose);
        const evaluation = util.evaluateBloodSugar(value, '随机');
        const glucoseStatus = this.getGlucoseStatus(evaluation.level);
        this.setData({
          latestBloodSugar: {
            value,
            period: '随机',
            time,
            date,
            level: evaluation.level,
            label: evaluation.label,
          },
          glucoseStatusText: date === util.getCurrentDate()
            ? glucoseStatus.text
            : `最近测量 · ${date.slice(5)}`,
          glucoseStatusLevel: glucoseStatus.level,
        });
      }
    } catch (error) {
      console.warn('加载首页概览失败:', error);
    }

    // 科普轮播（后端 /banners），图片加载失败时回退本地图
    try {
      const bannerRes = await api.listBanners();
      const items = (bannerRes.items || []).filter((item) => item && item.image_url);
      if (items.length > 0) {
        const localFallbacks = [
          '/images/index/science-banner-1.jpg',
          '/images/index/science-banner-2.jpg',
          '/images/index/science-banner-3.jpg',
          '/images/index/science-banner-4.jpg',
          '/images/index/science-banner-5.jpg',
        ];
        const banners = items.map((item, index) => {
          const url = String(item.image_url);
          return {
            id: item.id || `banner-${index}`,
            image: /^https?:\/\//i.test(url) ? url : `${api.BASE_URL}${url}`,
            fallback: localFallbacks[index % localFallbacks.length],
            tag: Number(item.link_type) === 2 ? '科普' : '推荐',
            title: item.title || '健康科普',
            linkType: item.link_type,
            linkValue: item.link_value || '',
          };
        });
        this.setData({ scienceBanners: banners, currentBanner: 0 });
      }
    } catch (error) {
      console.warn('加载首页轮播失败，使用本地默认图:', error);
    }
  },

  /** 轮播图片加载失败时回退本地图片 */
  onBannerImageError: function (e) {
    const index = Number(e.currentTarget.dataset.index);
    const banners = this.data.scienceBanners.slice();
    if (banners[index] && banners[index].fallback && banners[index].image !== banners[index].fallback) {
      banners[index].image = banners[index].fallback;
      this.setData({ scienceBanners: banners });
    }
  },

  /** 点击轮播图：按 link_value 跳转文章详情，否则进入科普列表 */
  onBannerTap: function (e) {
    const linkValue = String(e.currentTarget.dataset.linkValue || '');
    const match = linkValue.match(/\/article\/(\d+)/);
    if (match) {
      wx.navigateTo({ url: `/pages/article/article?id=${match[1]}` });
      return;
    }
    this.goToScience();
  },

  /**
   * 根据血糖等级生成状态面板文案
   */
  getGlucoseStatus: function (level) {
    if (level === 'high') {
      return { text: '今日血糖偏高', level: 'high' };
    }
    if (level === 'low') {
      return { text: '今日血糖偏低', level: 'low' };
    }
    if (level === 'normal') {
      return { text: '今日状态平稳', level: 'normal' };
    }
    return { text: '今日尚未记录', level: 'empty' };
  },

  /**
   * 获取格式化后的当前日期（去掉了年份）
   * @returns {String} 如 "8月30日 星期日"
   */
  getFormattedDate: function () {
    const now = new Date();
    const weekDays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
    const month = now.getMonth() + 1;
    const day = now.getDate();
    const weekDay = weekDays[now.getDay()];

    return `${month}月${day}日 ${weekDay}`;
  },

  /**
   * 根据当前时间生成问候语（去掉了末尾的逗号）
   * @returns {String} 问候语
   */
  getGreeting: function () {
    const hour = new Date().getHours();
    if (hour < 6) return '夜深了';
    if (hour < 9) return '早上好';
    if (hour < 12) return '上午好';
    if (hour < 14) return '中午好';
    if (hour < 18) return '下午好';
    return '晚上好';
  },

  // ============ 页面跳转方法 ============

  /**
   * 跳转到 AI 智能问答页面
   */
  goToAI: function () {
    wx.navigateTo({
      url: '/pages/ai/ai',
    });
  },

  /**
   * 跳转到血糖记录页
   */
  goToBlood: function () {
    wx.navigateTo({
      url: '/pages/blood/blood',
    });
  },

  /**
   * 跳转到用药提醒页
   */
  goToMedicine: function () {
    wx.navigateTo({
      url: '/pages/medicine/medicine',
    });
  },

  /**
   * 跳转到饮食分析页
   */
  goToDiet: function () {
    wx.navigateTo({
      url: '/pages/diet/diet',
    });
  },

  /**
   * 跳转到运动管理页
   */
  goToSport: function () {
    wx.navigateTo({
      url: '/pages/sport/sport',
    });
  },

  /**
   * 跳转到健康报告页
   */
  goToReport: function () {
    wx.navigateTo({
      url: '/pages/report/report',
    });
  },

  /**
   * 跳转到糖康科普页
   */
  goToScience: function () {
    wx.navigateTo({
      url: '/pages/science/science',
    });
  },

  /**
   * 跳转到老年关怀模式页
   */
  goToElder: function () {
    wx.navigateTo({
      url: '/pages/elder/elder',
    });
  },

  /**
   * 跳转到个人中心页
   */
  goToUser: function () {
    wx.switchTab({
      url: '/pages/user/user',
    });
  },

  /**
   * 快捷提问 - 携带问题跳转到 AI 页面
   * @param {Object} e - 事件对象
   */
  quickAsk: function (e) {
    const question = e.currentTarget.dataset.question;
    // 跳转到 AI 页面并携带初始问题
    wx.navigateTo({
      url: `/pages/ai/ai?question=${encodeURIComponent(question)}`,
    });
  },

  /**
   * 分享给朋友
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 您的糖尿病健康管理助手',
      path: '/pages/index/index',
    };
  },
});
