/**
 * 「会员中心」页面逻辑（JS）。
 */

const member = require('../../utils/member');
const api = require('../../utils/api');

const BENEFITS = [
  { icon: '📝', title: '健康数据记录', desc: '血糖、饮食、运动、用药记录', need: 0 },
  { icon: '🤖', title: 'AI 健康问答', desc: '随时解答控糖疑问', need: 0 },
  { icon: '📊', title: '专属健康报告', desc: '日报、周报、月报一目了然', need: 1000 },
  { icon: '👨‍👩‍👧', title: '亲友远程关怀', desc: '家人实时了解健康状态', need: 1000 },
  { icon: '📚', title: '专家科普课程', desc: '系统学习控糖知识', need: 3000 },
  { icon: '💎', title: '优先客服支持', desc: '问题响应更快一步', need: 8000 },
];

const TASKS = [
  { icon: '🩸', title: '记录一次血糖', desc: '在血糖记录页录入测量值', points: '+20 成长值', page: '/pages/blood/blood' },
  { icon: '🥗', title: '记录一次饮食', desc: '分析一餐的升糖影响', points: '+10 成长值', page: '/pages/diet/diet' },
  { icon: '🏃', title: '记录一次运动', desc: '记录运动类型和时长', points: '+15 成长值', page: '/pages/sport/sport' },
  { icon: '💊', title: '添加用药并打卡', desc: '按时服药，管理用药计划', points: '+10 / +5', page: '/pages/medicine/medicine' },
];

Page({
  data: {
    userInfo: {},
    memberLevel: '普通会员',
    growth: 0,
    progress: 0,
    nextLevel: '银卡会员',
    nextNeed: 500,
    levels: [],
    benefits: [],
    unlockedCount: 0,
    tasks: TASKS,
    checkedToday: false,
    streak: 0,
    history: [],
    remoteMode: false,
    // 钱包 / 优惠券 / 商城 / 订单 / 积分排行（后端接口）
    wallet: { balance: 0, options: [], records: [] },
    coupons: { items: [], unusedCount: 0, templates: [] },
    products: [],
    orders: [],
    pointsRank: null,
    // 云端福利账户（数据库版：/points/checkin、/coupons*、/wallet、/orders*）
    cloudPoints: { points: 0, logs: [] },
    couponTemplates: [],
    cloudCoupons: [],
    cloudWallet: { balance: 0, transactions: [] },
    cloudOrders: [],
  },

  /**
   * 页面生命周期：页面每次显示时触发，用于刷新数据
   *
   * @returns {void} 无返回值
   */
  onShow() {
    this.loadMemberInfo();
  },

  /**
   * 渲染本地
   *
   * @returns {Promise<*>} 异步处理结果
   */
  renderLocal() {
    const userInfo = wx.getStorageSync('userInfo') || {};
    const summary = member.getSummary();

    const levels = member.LEVELS.map((level, index) => ({
      ...level,
      index: index + 1,
      reached: summary.growth >= level.need,
      isCurrent: level.name === summary.levelName,
    }));

    const benefits = BENEFITS.map((item) => ({
      ...item,
      unlocked: summary.growth >= item.need,
      needText: item.need > 0 ? `${item.need} 成长值解锁` : '已解锁',
    }));

    this.setData({
      userInfo,
      growth: summary.growth,
      memberLevel: summary.levelName,
      nextLevel: summary.next ? summary.next.name : '最高等级',
      nextNeed: summary.next ? summary.next.need : summary.growth,
      progress: summary.progress,
      levels,
      benefits,
      unlockedCount: benefits.filter((item) => item.unlocked).length,
      checkedToday: summary.checkedToday,
      streak: summary.streak,
      history: summary.history.slice(0, 6),
      remoteMode: false,
      wallet: { balance: 0, options: [], records: [] },
      coupons: { items: [], unusedCount: 0, templates: [] },
      products: [],
      orders: [],
      pointsRank: null,
      cloudPoints: { points: 0, logs: [] },
      couponTemplates: [],
      cloudCoupons: [],
      cloudWallet: { balance: 0, transactions: [] },
      cloudOrders: [],
    });
  },

  /**
   * 加载成员信息
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  async loadMemberInfo() {
    const userInfo = wx.getStorageSync('userInfo') || {};

    if (!api.isLoggedIn()) {
      this.renderLocal();
      return;
    }

    try {
      const [overview, pointsRes] = await Promise.all([
        api.memberOverview(),
        api.memberPoints().catch(() => ({ records: [] })),
      ]);

      const growth = Number(overview.growth) || 0;
      const rawLevels = overview.levels || [];
      const descByName = {};
      member.LEVELS.forEach((item) => {
        descByName[item.name] = item.desc;
      });

      const levels = rawLevels.map((level, index) => ({
        name: level.name,
        need: Number(level.threshold) || 0,
        desc:
          descByName[level.name] ||
          (Array.isArray(level.benefits) && level.benefits[0]) ||
          '成长值达到后自动升级',
        index: index + 1,
        reached: growth >= Number(level.threshold || 0),
        isCurrent: Number(level.level) === Number(overview.level),
      }));

      const silver = rawLevels.find((level) => Number(level.level) === 2);
      const gold = rawLevels.find((level) => Number(level.level) === 3);
      const thresholdMap = {
        0: 0,
        1000: silver ? Number(silver.threshold) : 500,
        3000: gold ? Number(gold.threshold) : 1500,
        8000: gold ? Number(gold.threshold) : 1500,
      };

      const benefits = BENEFITS.map((item) => {
        const need = thresholdMap[item.need] !== undefined ? thresholdMap[item.need] : item.need;
        return {
          ...item,
          need,
          unlocked: growth >= need,
          needText: need > 0 ? `${need} 成长值解锁` : '已解锁',
        };
      });

      const next = overview.next_level;
      const checkedToday = !!overview.checked_in_today;
      const localCheckin = member.getCheckinInfo();
      const records = Array.isArray(pointsRes.records) ? pointsRes.records : [];
      const history = records.slice(0, 6).map((item, index) => ({
        id: item.id || `pt_${index}`,
        title: item.title || '成长奖励',
        points: Number(item.delta) || 0,
        time: item.time || '',
      }));

      this.setData({
        userInfo,
        growth,
        memberLevel: overview.level_name || '普通会员',
        nextLevel: next ? next.name : '最高等级',
        nextNeed: next ? Number(next.threshold) || growth + (Number(next.need_growth) || 0) : growth,
        progress: Number(overview.progress) || 0,
        levels,
        benefits,
        unlockedCount: benefits.filter((item) => item.unlocked).length,
        checkedToday,
        streak: localCheckin.checkedToday ? localCheckin.streak : checkedToday ? Math.max(1, localCheckin.streak) : localCheckin.streak,
        history,
        remoteMode: true,
      });
      this.loadMemberExtra();
    } catch (error) {
      console.warn('加载后端会员信息失败，回退本地会员数据:', error);
      this.renderLocal();
    }
  },

  /** 加载钱包、优惠券、积分商城、订单与积分排行（后端接口） */
  async loadMemberExtra() {
    if (!api.isLoggedIn()) return;
    const userInfo = wx.getStorageSync('userInfo') || {};

    const [
      walletRes,
      couponsRes,
      productsRes,
      ordersRes,
      pointsRes,
      templatesRes,
      couponCenterRes,
      cloudWalletRes,
      cloudOrdersRes,
    ] = await Promise.all([
      api.memberWallet().catch(() => null),
      api.memberCoupons().catch(() => null),
      api.memberProducts().catch(() => null),
      api.memberOrders().catch(() => null),
      api.pointsOverview({ page: 1, page_size: 5 }).catch(() => null),
      api.couponTemplates().catch(() => null),
      api.couponCenter({ page: 1, page_size: 10 }).catch(() => null),
      api.cloudWallet({ page: 1, page_size: 5 }).catch(() => null),
      api.cloudOrders({ page: 1, page_size: 5 }).catch(() => null),
    ]);

    const patch = {};

    if (walletRes) {
      patch.wallet = {
        balance: Number(walletRes.balance) || 0,
        options: walletRes.recharge_options || [10, 50, 100, 200],
        records: (walletRes.records || []).slice(0, 5).map((item) => ({
          title: item.title || '钱包变动',
          delta: Number(item.delta) || 0,
          balance: item.balance,
          time: item.time || '',
        })),
      };
    }

    if (couponsRes) {
      patch.coupons = {
        items: (couponsRes.items || []).map((item) => ({
          ...item,
          statusText: item.status === 'unused' ? '可使用' : item.status === 'used' ? '已使用' : '已过期',
          amount: Number(item.amount) || 0,
          min_amount: Number(item.min_amount) || 0,
        })),
        unusedCount: Number(couponsRes.unused_count) || 0,
        templates: (couponsRes.templates || []).map((item) => ({
          key: item.key,
          title: item.title,
          amount: Number(item.amount) || 0,
          min_amount: Number(item.min_amount) || 0,
          points: Number(item.points) || 0,
        })),
      };
    }

    if (productsRes) {
      patch.products = (productsRes.items || []).map((item) => ({
        ...item,
        price: Number(item.price) || 0,
        member_price: Number(item.member_price) || 0,
      }));
    }

    if (ordersRes) {
      patch.orders = (ordersRes.items || []).map((item) => ({
        ...item,
        total: Number(item.total) || 0,
      }));
    }

    if (pointsRes) {
      const rank = pointsRes.rank || null;
      patch.pointsRank = {
        points: Number(pointsRes.points) || 0,
        rankNo: rank ? rank.rank_no : null,
        leaderboard: (pointsRes.leaderboard || []).slice(0, 5).map((item) => ({
          ...item,
          isMe: String(item.user_id) === String(userInfo.userId),
        })),
      };
    }

    // 云端积分（数据库 tk_user.points）与积分明细
    if (pointsRes) {
      const logItems = (pointsRes.logs && pointsRes.logs.items) || [];
      patch.cloudPoints = {
        points: Number(pointsRes.points) || 0,
        logs: logItems.slice(0, 5).map((item) => ({
          id: item.id,
          delta: Number(item.change_amount) || 0,
          balance: item.balance,
          remark: item.remark || '积分变动',
          time: String(item.created_at || '').replace('T', ' ').slice(0, 16),
        })),
      };
    }

    // 领券中心模板（/coupons/templates）
    if (templatesRes) {
      patch.couponTemplates = (templatesRes.items || []).map((item) => {
        const typeText = { 1: '满减券', 2: '折扣券', 3: '立减券' }[Number(item.coupon_type)] || '优惠券';
        const valueText =
          Number(item.coupon_type) === 2 && item.discount_rate
            ? `${(Number(item.discount_rate) * 10).toFixed(1)}折`
            : `减¥${Number(item.discount_amount) || 0}`;
        return {
          id: item.id,
          name: item.coupon_name,
          typeText,
          valueText,
          threshold: Number(item.threshold_amount) || 0,
          validDays: Number(item.valid_days) || 0,
          remaining: Number(item.remaining_qty) || 0,
        };
      });
    }

    // 云端券包（/coupons）
    if (couponCenterRes) {
      const available = (couponCenterRes.available || []).map((item) => ({
        id: item.id,
        name: item.coupon_name || item.couponName || '优惠券',
        couponNo: item.coupon_no || '',
        expireAt: String(item.expire_at || '').slice(0, 10),
      }));
      patch.cloudCoupons = available;
    }

    // 云端钱包（/wallet）
    if (cloudWalletRes) {
      const wallet = cloudWalletRes.wallet || {};
      const tx = (cloudWalletRes.transactions && cloudWalletRes.transactions.items) || [];
      patch.cloudWallet = {
        balance: Number(wallet.balance) || 0,
        transactions: tx.slice(0, 5).map((item) => ({
          id: item.id,
          remark: item.remark || '钱包变动',
          delta: Number(item.direction) === 1 ? Number(item.amount) || 0 : -(Number(item.amount) || 0),
          balance: item.balance_after,
          time: String(item.created_at || '').replace('T', ' ').slice(0, 16),
        })),
      };
    }

    // 云端订单（/orders，只读）
    if (cloudOrdersRes) {
      const statusMap = { 0: '待支付', 1: '已支付', 2: '已完成', 3: '已取消', 4: '退款中', 5: '已退款' };
      patch.cloudOrders = (cloudOrdersRes.items || []).map((item) => ({
        id: item.id,
        orderNo: item.order_no || '',
        amount: Number(item.pay_amount !== undefined ? item.pay_amount : item.total_amount) || 0,
        statusText: statusMap[Number(item.status)] || '未知',
        createdAt: String(item.created_at || '').replace('T', ' ').slice(0, 16),
      }));
    }

    this.setData(patch);
  },

  /** 数据库版每日签到（POST /points/checkin） */
  cloudCheckIn: async function () {
    if (!api.isLoggedIn()) {
      wx.showToast({ title: '请先登录', icon: 'none' });
      return;
    }
    try {
      const res = await api.pointsCheckin();
      wx.showToast({
        title: res.msg ? `${res.msg} +${res.reward_points || 0} 积分` : '签到成功',
        icon: 'success',
      });
      await this.loadMemberInfo();
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '签到失败', icon: 'none' });
    }
  },

  /** 领取优惠券（POST /coupons/receive/{template_id}） */
  receiveCoupon: async function (e) {
    const templateId = e.currentTarget.dataset.id;
    if (!templateId) return;
    try {
      const res = await api.receiveCoupon(templateId);
      wx.showToast({ title: res.msg || '领取成功', icon: 'success' });
      await this.loadMemberInfo();
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '领取失败', icon: 'none' });
    }
  },

  /** 查看云端订单详情（GET /orders/{id}） */
  viewCloudOrder: async function (e) {
    const orderId = e.currentTarget.dataset.id;
    if (!orderId) return;
    try {
      wx.showLoading({ title: '加载中...' });
      const order = await api.cloudOrderDetail(orderId);
      wx.hideLoading();
      const items = (order.items || [])
        .map((item) => `${item.product_name || '商品'} ×${item.quantity || 1}`)
        .join('\n');
      const content = [
        `订单号：${order.order_no || '--'}`,
        `实付金额：¥${Number(order.pay_amount) || 0}`,
        items ? `商品明细：\n${items}` : '',
        order.remark ? `备注：${order.remark}` : '',
      ]
        .filter(Boolean)
        .join('\n');
      wx.showModal({
        title: '订单详情',
        content,
        showCancel: false,
        confirmText: '知道了',
        confirmColor: '#3A7BFF',
      });
    } catch (error) {
      wx.hideLoading();
      wx.showToast({ title: (error && error.message) || '加载订单失败', icon: 'none' });
    }
  },

  /** 钱包充值 */
  recharge(e) {
    const amount = Number(e.currentTarget.dataset.amount);
    if (!amount) return;
    wx.showModal({
      title: '钱包充值',
      content: `确认充值 ¥${amount} 到会员钱包？（演示环境直接到账）`,
      confirmText: '确认充值',
      confirmColor: '#3A7BFF',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        try {
          const result = await api.memberRecharge(amount);
          wx.showToast({ title: result.msg || '充值成功', icon: 'success' });
          await this.loadMemberInfo();
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '充值失败', icon: 'none' });
        }
      },
    });
  },

  /** 积分兑换优惠券 */
  exchangeCoupon(e) {
    const key = e.currentTarget.dataset.key;
    const template = (this.data.coupons.templates || []).find((item) => item.key === key);
    if (!template) return;
    wx.showModal({
      title: '积分兑换',
      content: `使用 ${template.points} 积分兑换「${template.title}」？`,
      confirmText: '兑换',
      confirmColor: '#3A7BFF',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        try {
          await api.memberExchangeCoupon(key);
          wx.showToast({ title: '兑换成功', icon: 'success' });
          await this.loadMemberInfo();
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '兑换失败', icon: 'none' });
        }
      },
    });
  },

  /** 积分商城购买（可选优惠券） */
  buyProduct(e) {
    const productId = e.currentTarget.dataset.id;
    const product = (this.data.products || []).find((item) => String(item.id) === String(productId));
    if (!product) return;

    const eligible = (this.data.coupons.items || []).filter(
      (item) => item.status === 'unused' && product.member_price >= item.min_amount
    );

    /**
     * 地点订单
     *
     * @param {string} couponId 优惠券ID
     * @returns {Promise<*>} 异步处理结果
     */
    const placeOrder = (couponId) => {
      wx.showModal({
        title: '确认下单',
        content: `购买「${product.name}」，会员价 ¥${product.member_price.toFixed(2)}，从钱包余额扣除。`,
        confirmText: '确认购买',
        confirmColor: '#3A7BFF',
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: async (res) => {
          if (!res.confirm) return;
          try {
            const payload = { product_id: product.id, quantity: 1 };
            if (couponId) payload.coupon_id = couponId;
            const result = await api.memberCreateOrder(payload);
            wx.showToast({ title: result.msg || '下单成功', icon: 'success' });
            await this.loadMemberInfo();
          } catch (error) {
            wx.showToast({ title: (error && error.message) || '下单失败', icon: 'none' });
          }
        },
      });
    };

    if (eligible.length === 0) {
      placeOrder(null);
      return;
    }

    const itemList = ['不使用优惠券'].concat(
      eligible.map((item) => `${item.title}（减${item.amount}元）`)
    );
    wx.showActionSheet({
      itemList,
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: (res) => {
        const coupon = res.tapIndex > 0 ? eligible[res.tapIndex - 1] : null;
        placeOrder(coupon ? coupon.id : null);
      },
    });
  },

  /** 取消订单（退回钱包余额） */
  cancelOrder(e) {
    const orderId = e.currentTarget.dataset.id;
    if (!orderId) return;
    wx.showModal({
      title: '取消订单',
      content: '取消后订单金额将退回钱包余额，确认取消吗？',
      confirmText: '取消订单',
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
          await api.memberCancelOrder(orderId);
          wx.showToast({ title: '订单已取消', icon: 'success' });
          await this.loadMemberInfo();
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '取消失败', icon: 'none' });
        }
      },
    });
  },

  /**
   * 校验
   *
   * @returns {Promise<*>} 异步处理结果
   */
  async checkIn() {
    if (this.data.checkedToday) {
      wx.showToast({ title: '今天已经签到啦', icon: 'none' });
      return;
    }

    if (api.isLoggedIn()) {
      const beforeLevel = this.data.memberLevel;
      try {
        const res = await api.memberCheckin();
        await this.loadMemberInfo();
        if (this.data.memberLevel !== beforeLevel) {
          wx.showModal({
            title: '恭喜升级',
            content: `每日签到成功，您已升级为「${this.data.memberLevel}」！`,
            showCancel: false,
            confirmText: '太棒了',
            confirmColor: '#3A7BFF',
          });
        } else {
          wx.showToast({ title: res.msg || '签到成功', icon: 'success' });
        }
      } catch (error) {
        wx.showToast({ title: (error && error.message) || '签到失败，请稍后重试', icon: 'none' });
      }
      return;
    }

    const result = member.checkin();
    if (!result.ok) {
      wx.showToast({ title: result.message || '签到失败', icon: 'none' });
      return;
    }
    this.renderLocal();
    if (result.levelUp) {
      wx.showModal({
        title: '恭喜升级',
        content: `每日签到成功，成长值 +${result.points}，您已升级为「${result.level}」！`,
        showCancel: false,
        confirmText: '太棒了',
        confirmColor: '#3A7BFF',
      });
    } else {
      wx.showToast({ title: `签到成功 +${result.points} 成长值`, icon: 'none' });
    }
  },

  /**
   * 跳转到任务页面
   *
   * @param {Object} e 事件对象
   * @returns {Object} 封装后的结果对象
   */
  goTask(e) {
    const url = e.currentTarget.dataset.url;
    if (!url) return;
    wx.navigateTo({
      url,
      /**
       * 接口调用失败的回调函数
       *
       * @returns {void} 无返回值
       */
      fail: () => wx.switchTab({ url }),
    });
  },

  /**
   * 跳转到在线客服页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goService() {
    wx.navigateTo({ url: '/pages/service/service' });
  },

  /**
   * 跳转到使用指南页面
   *
   * @returns {Object} 封装后的结果对象
   */
  goGuide() {
    wx.navigateTo({ url: '/pages/guide/guide' });
  },

  /**
   * 打开成员公告
   *
   * @returns {Object} 封装后的结果对象
   */
  openMemberNotice() {
    wx.showModal({
      title: '会员规则说明',
      content:
        '会员等级根据健康记录活跃度自动成长，不涉及任何付费。每日签到可增加成长值，成长值达到对应门槛自动升级。',
      showCancel: false,
      confirmText: '知道了',
      confirmColor: '#3A7BFF',
    });
  },

  /**
   * 页面生命周期：用户点击分享时触发，返回分享内容
   *
   * @returns {void} 无返回值
   */
  onShareAppMessage() {
    return {
      title: '糖康智护 - 会员健康权益',
      path: '/pages/vip/vip',
    };
  },
});
