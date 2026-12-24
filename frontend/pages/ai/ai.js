/**
 * 糖康智护 - AI智能问答页面（糖宝AI）逻辑
 * 功能：聊天界面交互、消息管理、后端会话记忆（历史会话 / 续聊 / 删除）
 * 适老化：大字号、高对比度、大点击区域
 */
const app = getApp();
const util = require('../../utils/util');
const api = require('../../utils/api');
const markdown = require('../../utils/markdown');

const WELCOME_MESSAGES = [
  '您好！我是糖宝AI 🤖，您的糖尿病健康管理助手。\n\n我可以帮您解答以下问题：\n• 血糖管理建议\n• 饮食营养指导\n• 运动方案推荐\n• 用药相关咨询\n\n请随时向我提问，我会尽力帮助您！\n\n⚠️ 注意：我的建议仅供参考，具体治疗方案请遵医嘱。',
  '嗨！欢迎来到糖宝AI 🩺\n\n我是您的专属糖尿病管理助手，24小时在线为您服务。\n\n您可以问我任何关于糖尿病管理的问题，比如：\n🍚 "今天血糖偏高怎么办？"\n🥗 "糖尿病患者早餐吃什么好？"\n🏃 "什么时间运动最适合？"\n\n快来试试吧～',
];

// 空对话时的推荐问题，点击直接发送
const QUICK_QUESTIONS = [
  '今天血糖偏高怎么办？',
  '糖尿病患者早餐吃什么好？',
  '什么时间运动最合适？',
  '忘记吃药了需要补服吗？',
  '最近血糖记录有什么变化？',
  '低血糖有哪些症状，怎么处理？',
];

Page({
  data: {
    // 消息列表 [{id, role: 'user'|'assistant', content, time}]
    messages: [],
    // 输入框内容
    inputValue: '',
    // 是否正在等待 AI 回复
    isLoading: false,
    // 滚动到目标消息ID
    scrollToView: '',
    // 老年关怀模式
    elderMode: false,
    // 用户信息（显示头像用）
    userInfo: null,
    // 消息ID计数器
    msgIdCounter: 0,
    // 对话模式：online=后端（带记忆），local=未登录本地体验
    mode: 'local',
    // 当前会话
    threadId: '',
    sessionId: '',
    // 历史会话列表
    sessions: [],
    showSessions: false,
    historyLoading: false,
    // 历史会话搜索与分页
    keyword: '',
    sessionsPage: 1,
    sessionsHasMore: false,
    sessionsLoadingMore: false,
    // 推荐问题
    quickQuestions: QUICK_QUESTIONS,
  },

  /** 页面加载 */
  onLoad: function (options) {
    const userInfo = app.globalData.userInfo || wx.getStorageSync('userInfo') || {};
    this.setData({
      userInfo,
      elderMode: app.globalData.elderMode,
    });

    // 从首页快捷提问进入时暂存问题，等会话初始化完成后再发送
    this.pendingQuestion = options && options.question
      ? decodeURIComponent(options.question)
      : '';

    if (api.isLoggedIn()) {
      this.enterOnlineMode();
    } else {
      this.enterLocalMode();
    }
  },

  /** 页面显示时检查老年模式与登录状态变化 */
  onShow: function () {
    this.setData({
      elderMode: app.globalData.elderMode,
    });
    const loggedIn = api.isLoggedIn();
    if (loggedIn && this.data.mode !== 'online' && !this._switching) {
      // 例如从登录页返回
      this.enterOnlineMode();
    } else if (!loggedIn && this.data.mode === 'online' && !this._switching) {
      this.enterLocalMode();
    }
  },

  /** 进入本地体验模式（未登录） */
  enterLocalMode: function () {
    this._switching = false;
    this.setData({
      mode: 'local',
      threadId: '',
      sessionId: '',
      sessions: [],
      showSessions: false,
    });
    this.resetMessages();
    this.afterInit();
  },

  /** 进入后端记忆模式（已登录） */
  enterOnlineMode: function () {
    this._switching = true;
    this.setData({ mode: 'online', keyword: '' });
    this.loadSessions(1, false)
      .then((sessions) => {
        if (sessions.length > 0) {
          const latest = sessions[0];
          return this.loadSessionMessages(latest.thread_id, latest.id);
        }
        this.newChat(false);
      })
      .catch((error) => {
        console.warn('[ai] 加载历史会话失败', error);
        this.newChat(false);
      })
      .then(() => {
        this._switching = false;
        this.afterInit();
      });
  },

  /** 初始化完成后的快捷提问处理 */
  afterInit: function () {
    if (!this.pendingQuestion) return;
    const question = this.pendingQuestion;
    this.pendingQuestion = '';
    setTimeout(() => {
      this.sendMessageWithText(question);
    }, 300);
  },

  /** 生成欢迎消息对象 */
  buildWelcomeMessage: function () {
    const content = WELCOME_MESSAGES[Math.floor(Math.random() * WELCOME_MESSAGES.length)];
    return {
      id: `welcome-${Date.now()}`,
      role: 'assistant',
      content,
      html: markdown.toHtml(content),
      time: util.getCurrentTime(),
    };
  },

  /** 重置为空白新对话（仅展示欢迎语，不写入后端） */
  resetMessages: function () {
    const welcome = this.buildWelcomeMessage();
    this.setData({
      messages: [welcome],
      scrollToView: `msg-${welcome.id}`,
      msgIdCounter: 0,
    });
  },

  /** 新建对话 */
  onNewChat: function () {
    if (this.data.isLoading) return;
    this.newChat(true);
  },

  /**
   * 新建会话
   *
   * @param {*} showToast 显示提示
   * @returns {Promise<*>} 异步处理结果
   */
  newChat: function (showToast) {
    this.setData({
      threadId: '',
      sessionId: '',
      showSessions: false,
    });
    this.resetMessages();
    if (showToast) {
      wx.showToast({ title: '已开启新对话', icon: 'none' });
    }
  },

  /** 从后端拉取会话列表（支持关键词搜索与分页追加） */
  loadSessions: async function (page = 1, append = false) {
    const keyword = String(this.data.keyword || '').trim();
    const params = { page, page_size: 20 };
    if (keyword) params.keyword = keyword;
    const res = await api.chatHistory(params);
    const items = (res.items || []).map((item) => ({
      ...item,
      timeText: this.formatDateTime(item.last_message_at || item.created_at),
      preview: item.last_message || '',
    }));
    const sessions = append ? [...(this.data.sessions || []), ...items] : items;
    const total = Number(res.total) || 0;
    this.setData({
      sessions,
      sessionsPage: page,
      sessionsHasMore: sessions.length < total,
    });
    return sessions;
  },

  /** 搜索历史会话（输入防抖） */
  onSessionKeywordInput: function (e) {
    const keyword = e.detail.value || '';
    this.setData({ keyword });
    if (this._keywordTimer) clearTimeout(this._keywordTimer);
    this._keywordTimer = setTimeout(() => {
      this.searchSessions();
    }, 350);
  },

  /**
   * 处理会话关键词确认事件
   *
   * @returns {Promise<*>} 异步处理结果
   */
  onSessionKeywordConfirm: function () {
    if (this._keywordTimer) clearTimeout(this._keywordTimer);
    this.searchSessions();
  },

  /**
   * 清空会话关键词
   *
   * @returns {Promise<*>} 异步处理结果
   */
  clearSessionKeyword: function () {
    if (this._keywordTimer) clearTimeout(this._keywordTimer);
    this.setData({ keyword: '' });
    this.searchSessions();
  },

  /**
   * 搜索会话
   *
   * @returns {Promise<*>} 异步请求结果（成功时 resolve 返回数据，失败时 reject 错误）
   */
  searchSessions: function () {
    this.setData({ historyLoading: true });
    this.loadSessions(1, false)
      .catch((error) => {
        console.warn('[ai] 搜索会话失败', error);
      })
      .then(() => {
        this.setData({ historyLoading: false });
      });
  },

  /** 历史会话加载更多 */
  loadMoreSessions: function () {
    if (this.data.sessionsLoadingMore || !this.data.sessionsHasMore) return;
    this.setData({ sessionsLoadingMore: true });
    this.loadSessions((this.data.sessionsPage || 1) + 1, true)
      .catch((error) => {
        console.warn('[ai] 加载更多会话失败', error);
      })
      .then(() => {
        this.setData({ sessionsLoadingMore: false });
      });
  },

  /** 拉取某个会话的全部消息（自动翻页） */
  loadSessionMessages: async function (threadId, sessionId) {
    this.setData({ historyLoading: true });
    try {
      const pageSize = 100;
      let page = 1;
      let total = 0;
      const rawItems = [];
      do {
        const res = await api.chatHistory({
          thread_id: threadId,
          page,
          page_size: pageSize,
        });
        const items = res.items || [];
        total = Number(res.total) || 0;
        rawItems.push(...items);
        page += 1;
        if (items.length < pageSize) break;
      } while (rawItems.length < total);

      const messages = rawItems.map((item) => {
        const role = item.role === 'user' ? 'user' : 'assistant';
        return {
          id: `m-${item.id}`,
          backendId: item.id,
          role,
          content: item.content,
          html: role === 'assistant' ? markdown.toHtml(item.content) : '',
          time: this.formatDateTime(item.created_at, true),
          feedback: item.feedback,
        };
      });

      this.setData({
        messages,
        threadId,
        sessionId: sessionId ? String(sessionId) : '',
        showSessions: false,
        scrollToView: messages.length ? `msg-${messages[messages.length - 1].id}` : '',
      });
    } finally {
      this.setData({ historyLoading: false });
    }
  },

  /** 打开历史会话面板 */
  openSessions: function () {
    if (this.data.mode !== 'online') {
      wx.showModal({
        title: '登录后查看历史会话',
        content: '登录后 AI 会记住您的对话内容，并支持继续之前的对话。',
        confirmText: '去登录',
        cancelText: '暂不',
        /**
         * 接口调用成功的回调函数
         *
         * @param {Object} res 接口返回结果
         * @returns {void} 无返回值
         */
        success: (res) => {
          if (res.confirm) {
            wx.navigateTo({ url: '/pages/login/login' });
          }
        },
      });
      return;
    }
    this.setData({ showSessions: true, historyLoading: true, keyword: '' });
    this.loadSessions(1, false)
      .catch((error) => {
        console.warn('[ai] 刷新会话列表失败', error);
      })
      .then(() => {
        this.setData({ historyLoading: false });
      });
  },

  /**
   * 页面生命周期：页面卸载时触发，用于清理定时器等资源
   *
   * @returns {void} 无返回值
   */
  onUnload: function () {
    if (this._keywordTimer) clearTimeout(this._keywordTimer);
  },

  /**
   * 关闭会话
   *
   * @returns {Promise<*>} 异步处理结果
   */
  closeSessions: function () {
    this.setData({ showSessions: false });
  },

  /** 切换历史会话 */
  onSelectSession: function (e) {
    if (this.data.isLoading) return;
    const { threadId, sessionId } = e.currentTarget.dataset;
    if (!threadId) return;
    if (String(threadId) === String(this.data.threadId)) {
      this.setData({ showSessions: false });
      return;
    }
    this.loadSessionMessages(threadId, sessionId).catch((error) => {
      console.warn('[ai] 加载会话消息失败', error);
    });
  },

  /** 删除历史会话 */
  onDeleteSession: function (e) {
    const { threadId, sessionId } = e.currentTarget.dataset;
    if (!threadId) return;
    wx.showModal({
      title: '删除会话',
      content: '删除后该会话的聊天记录将无法恢复，确认删除吗？',
      confirmText: '删除',
      confirmColor: '#E64340',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        try {
          await api.deleteChatHistory(threadId);
          const sessions = (this.data.sessions || []).filter(
            (item) => String(item.thread_id) !== String(threadId)
          );
          this.setData({ sessions });
          // 删除的是当前正在查看的会话：切到新对话
          if (String(this.data.threadId) === String(threadId)) {
            this.newChat(false);
          }
          wx.showToast({ title: '会话已删除', icon: 'none' });
        } catch (error) {
          console.warn('[ai] 删除会话失败', error);
        }
      },
    });
  },

  /** 重命名历史会话 */
  onRenameSession: function (e) {
    const { threadId } = e.currentTarget.dataset;
    if (!threadId) return;
    const target = (this.data.sessions || []).find(
      (item) => String(item.thread_id) === String(threadId)
    );
    if (!target) return;
    wx.showModal({
      title: '重命名会话',
      editable: true,
      placeholderText: '请输入新的会话标题',
      content: target.session_title || '',
      confirmText: '保存',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        const title = String(res.content || '').trim();
        if (!title) {
          wx.showToast({ title: '标题不能为空', icon: 'none' });
          return;
        }
        if (title === target.session_title) return;
        if (title.length > 30) {
          wx.showToast({ title: '标题最多 30 个字', icon: 'none' });
          return;
        }
        try {
          await api.renameChatHistory(threadId, title);
          const sessions = (this.data.sessions || []).map((item) =>
            String(item.thread_id) === String(threadId)
              ? { ...item, session_title: title }
              : item
          );
          this.setData({ sessions });
          wx.showToast({ title: '已重命名', icon: 'success' });
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '重命名失败', icon: 'none' });
        }
      },
    });
  },

  /** 清空全部历史会话 */
  onClearSessions: function () {
    const count = (this.data.sessions || []).length;
    if (!count) return;
    wx.showModal({
      title: '清空历史会话',
      content: '将删除您的全部历史对话，删除后无法恢复，确认清空吗？',
      confirmText: '清空',
      confirmColor: '#E64340',
      /**
       * 接口调用成功的回调函数
       *
       * @param {Object} res 接口返回结果
       * @returns {void} 无返回值
       */
      success: async (res) => {
        if (!res.confirm) return;
        wx.showLoading({ title: '清空中...' });
        try {
          await api.clearChatHistory();
          this.setData({
            sessions: [],
            sessionsHasMore: false,
            sessionsPage: 1,
            keyword: '',
            showSessions: false,
          });
          this.newChat(false);
          wx.showToast({ title: '已清空历史会话', icon: 'none' });
        } catch (error) {
          wx.showToast({ title: (error && error.message) || '清空失败', icon: 'none' });
        } finally {
          wx.hideLoading();
        }
      },
    });
  },

  /** 点击推荐问题直接提问 */
  onQuickQuestionTap: function (e) {
    if (this.data.isLoading) return;
    const question = e.currentTarget.dataset.question;
    if (!question) return;
    this.sendMessageWithText(question);
  },

  /** 长按消息复制内容 */
  onCopyMessage: function (e) {
    const content = e.currentTarget.dataset.content;
    if (!content) return;
    wx.setClipboardData({
      data: String(content),
      /**
       * 接口调用成功的回调函数
       *
       * @returns {void} 无返回值
       */
      success: () => {
        wx.showToast({ title: '已复制', icon: 'none' });
      },
    });
  },

  /** 未登录横幅点击 */
  onLoginTap: function () {
    wx.navigateTo({ url: '/pages/login/login' });
  },

  /** 输入框内容变化 */
  onInput: function (e) {
    this.setData({ inputValue: e.detail.value });
  },

  /** 发送消息（按钮 / 键盘确认） */
  sendMessage: function () {
    const text = this.data.inputValue.trim();
    if (!text || this.data.isLoading) return;
    this.sendMessageWithText(text);
  },

  /** 发送指定文本消息 */
  sendMessageWithText: function (text) {
    const content = String(text || '').trim();
    if (!content || this.data.isLoading) return;

    this.setData({ inputValue: '' });
    this.addMessage('user', content);
    this.getAIReply(content);
  },

  /** 添加消息到列表 */
  addMessage: function (role, content, extra = {}) {
    const msgId = `t-${Date.now()}-${this.data.msgIdCounter + 1}`;
    const newMessage = {
      id: msgId,
      role,
      content,
      time: util.getCurrentTime(),
      ...extra,
    };
    // 助手回复按 Markdown 渲染；错误提示保持纯文本
    if (role === 'assistant' && !newMessage.isError) {
      newMessage.html = markdown.toHtml(content);
    }
    const messages = [...this.data.messages, newMessage];
    this.setData({
      messages,
      msgIdCounter: this.data.msgIdCounter + 1,
      scrollToView: `msg-${msgId}`,
    });
    return newMessage;
  },

  /** 对助手回复点赞/点踩（POST /chat/messages/{id}/feedback，1 有用 / 2 无用） */
  onMessageFeedback: async function (e) {
    const msgId = e.currentTarget.dataset.msgId;
    const feedback = Number(e.currentTarget.dataset.feedback) || 0;
    if (!msgId || (feedback !== 1 && feedback !== 2)) return;
    if (this.data.mode !== 'online' || !api.isLoggedIn()) {
      wx.showToast({ title: '登录后可评价回复', icon: 'none' });
      return;
    }
    const messages = this.data.messages || [];
    const target = messages.find((item) => String(item.id) === String(msgId));
    if (!target || !target.backendId) return;
    if (Number(target.feedback) === feedback) {
      wx.showToast({ title: feedback === 1 ? '感谢您的认可' : '已记录您的反馈', icon: 'none' });
      return;
    }
    try {
      await api.chatFeedback(target.backendId, feedback);
      const nextMessages = messages.map((item) =>
        String(item.id) === String(msgId) ? { ...item, feedback } : item
      );
      this.setData({ messages: nextMessages });
      wx.showToast({ title: '反馈已记录', icon: 'success' });
    } catch (error) {
      wx.showToast({ title: (error && error.message) || '反馈失败，请稍后重试', icon: 'none' });
    }
  },

  /** 将请求异常转换为用户可读的提示 */
  describeChatError: function (error) {
    if (error && error.authExpired) return '登录已过期，请重新登录后再继续对话。';
    const status = error && error.statusCode;
    if (status === 429) return '提问太频繁了，请稍等片刻再试。';
    if (status === 504) return 'AI 响应超时，请稍后重试。';
    if (status === 502) return 'AI 服务暂时不可用，请稍后重试。';
    if (error && error.isNetworkError) return '网络连接失败，请检查网络后重试。';
    return (error && error.message) || '抱歉，AI 服务暂时不可用，请稍后重试。';
  },

  /** 失败消息点击重试：移除错误提示并重新请求（不重复插入用户消息） */
  onRetryMessage: function (e) {
    if (this.data.isLoading) return;
    const msgId = e.currentTarget.dataset.msgId;
    if (!msgId) return;
    const messages = this.data.messages || [];
    const target = messages.find((item) => String(item.id) === String(msgId));
    if (!target || !target.retryText) return;
    const nextMessages = messages.filter((item) => String(item.id) !== String(msgId));
    this.setData({ messages: nextMessages });
    this.getAIReply(target.retryText);
  },

  /** 获取 AI 回复：已登录走后端（带记忆），未登录走本地兜底 */
  getAIReply: async function (userMessage) {
    this.setData({ isLoading: true });
    try {
      if (this.data.mode === 'online' && api.isLoggedIn()) {
        const payload = { user_query: userMessage };
        if (this.data.threadId) payload.thread_id = this.data.threadId;
        let res;
        try {
          res = await api.chat(payload);
        } catch (chatError) {
          // 会话已失效（如历史会话被删除）：自动开启新会话重试一次
          if (chatError && chatError.statusCode === 404 && payload.thread_id) {
            this.setData({ threadId: '', sessionId: '' });
            res = await api.chat({ user_query: userMessage });
          } else {
            throw chatError;
          }
        }
        this.addMessage('assistant', res.reply, {
          backendId: res.assistant_message_id,
        });
        this.setData({
          threadId: res.thread_id || this.data.threadId,
          sessionId: res.session_id ? String(res.session_id) : this.data.sessionId,
        });
        // 会话标题/时间有变化，后台静默刷新列表
        this.loadSessions(1, false).catch(() => {});
      } else {
        // 本地体验模式：无记忆，仅关键词兜底
        await new Promise((resolve) => setTimeout(resolve, 300));
        this.addMessage('assistant', this.getFallbackReply(userMessage));
      }
    } catch (error) {
      console.warn('[ai] AI 回复失败', error);
      this.addMessage('assistant', this.describeChatError(error), {
        isError: true,
        canRetry: !(error && error.authExpired),
        retryText: userMessage,
      });
    } finally {
      this.setData({ isLoading: false });
    }
  },

  /** 格式化后端时间为 HH:mm 或 MM-DD HH:mm */
  formatDateTime: function (value, timeOnly) {
    const text = String(value || '').replace('T', ' ').trim();
    if (!text) return '';
    const match = text.match(/(\d{4})-(\d{2})-(\d{2})[ ]?(\d{2}:\d{2})?/);
    if (!match) return text;
    const monthDay = `${match[2]}-${match[3]}`;
    const hm = (match[4] || '00:00').slice(0, 5);
    return timeOnly ? hm : `${monthDay} ${hm}`;
  },

  /** 本地降级回复（未登录时的兜底方案） */
  getFallbackReply: function (message) {
    const text = String(message || '');
    if (text.includes('血糖') || text.includes('高') || text.includes('低')) {
      return '🔔 血糖管理建议：\n• 空腹血糖一般控制在 3.9–7.0 mmol/L，餐后 2 小时血糖 < 10.0 mmol/L；\n• 出现心慌、手抖、出冷汗等低血糖症状时，立即补充糖分并复测；\n• 如果血糖持续偏高或波动明显，请及时就医，由医生调整方案。\n\n⚠️ 建议仅供参考，具体治疗请遵医嘱。';
    }
    if (text.includes('饮食') || text.includes('吃') || text.includes('早餐') || text.includes('主食')) {
      return '🥗 饮食建议：\n• 选择低 GI 食物，主食粗细搭配，增加蔬菜摄入；\n• 采用“餐盘法”：1/2 蔬菜、1/4 优质蛋白、1/4 主食；\n• 少喝含糖饮料，烹饪少油少盐，吃饭顺序可先菜后肉再主食。\n\n⚠️ 建议仅供参考，具体治疗请遵医嘱。';
    }
    if (text.includes('运动') || text.includes('锻炼') || text.includes('走')) {
      return '🏃 运动建议：\n• 每周至少 150 分钟中等强度运动，如快走、游泳、太极拳；\n• 避免空腹运动，运动前后监测血糖，随身携带糖果预防低血糖；\n• 血糖过高（>13.9 mmol/L）或偏低时，先不要剧烈运动。\n\n⚠️ 建议仅供参考，具体治疗请遵医嘱。';
    }
    if (text.includes('药') || text.includes('胰岛素')) {
      return '💊 用药提醒：请按医生处方按时按量服药，不要自行停药或调整剂量。可以在「用药提醒」中添加药品并设置服药时间，方便每天打卡。如出现不适或疑似不良反应，请及时联系医生。';
    }
    return '您好！我是糖宝AI，可以帮您解答血糖管理、饮食营养、运动方案、用药提醒等问题。\n您刚才提到：“' + text + '”。建议您尽量具体描述症状或数据，例如“空腹血糖 8.2 怎么办”，我可以给出更有针对性的建议。\n\n⚠️ 建议仅供参考，具体治疗请遵医嘱。';
  },

  /** 分享聊天内容 */
  onShareAppMessage: function () {
    return {
      title: '糖宝AI - 您的糖尿病健康管理助手',
      path: '/pages/ai/ai',
    };
  },
});
