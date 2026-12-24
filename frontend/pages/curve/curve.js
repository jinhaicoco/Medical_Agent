/**
 * 糖康智护 - 血糖曲线与日历页面逻辑
 * 功能：Canvas绘制折线图、统计计算、日历视图
 * 数据来源：已登录时走后端 /glucose/list，未登录或请求失败时使用本地数据
 */
const app = getApp();
const util = require('../../utils/util');
const localDb = require('../../utils/local-db');
const bloodRecords = require('../../utils/blood-records');
const api = require('../../utils/api');

Page({
  /**
   * 页面初始数据
   */
  data: {
    // 当前激活的标签：week / month / calendar
    activeTab: 'week',
    // 老年模式
    elderMode: false,
    // 统计数据
    stats: {
      avg: 0,
      max: '--',
      min: '--',
      complianceRate: 0,
      count: 0,
      rangeText: '--',
    },
    // 图表原始数据
    chartData: [],
    // 各时段统计
    periodStats: [],
    // 血糖分布
    distribution: {
      total: 0,
      lowPercent: 0,
      normalPercent: 0,
      highPercent: 0,
      dangerPercent: 0,
      items: [],
    },
    // 本周期控糖小结
    insight: {
      level: 'empty',
      icon: '📋',
      title: '暂无控糖数据',
      desc: '记录血糖后，这里会自动生成本周期的控糖小结。',
    },
    // 最近记录
    recentRecords: [],

    // ===== 日历相关 =====
    calendarYear: 2024,
    calendarMonth: 1,
    calendarDays: [],
    weekDays: ['日', '一', '二', '三', '四', '五', '六'],
    selectedDate: '',
    selectedDayRecords: [],
  },

  /**
   * 页面加载
   */
  onLoad: function () {
    const now = new Date();
    this.setData({
      calendarYear: now.getFullYear(),
      calendarMonth: now.getMonth() + 1,
      elderMode: app.globalData.elderMode,
    });
  },

  /**
   * 首次渲染完成，此时 Canvas 节点才可用
   */
  onReady: function () {
    this.canvasReady = true;
    if (this.data.activeTab !== 'calendar') {
      this.loadBloodSugarData(this.data.activeTab);
    }
  },

  /**
   * 页面显示
   */
  onShow: function () {
    // 同步自定义底部导航栏选中状态
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 1 });
    }
    this.setData({ elderMode: app.globalData.elderMode });

    // 首次显示由 onReady 负责；日历视图下没有 Canvas，不重复查询
    if (this.canvasReady && this.data.activeTab !== 'calendar') {
      this.loadBloodSugarData(this.data.activeTab);
    }
  },

  // ============ 标签切换 ============

  /**
   * 切换周期标签
   * @param {Object} e - 事件对象
   */
  switchTab: function (e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ activeTab: tab });

    if (tab === 'calendar') {
      // 切换到日历视图，生成日历数据
      this.generateCalendar();
    } else {
      // 加载对应周期的血糖数据
      this.loadBloodSugarData(tab);
    }
  },

  // ============ 血糖数据加载 ============

  /**
   * 从云数据库加载血糖数据
   * @param {String} period - 周期类型 'week' 或 'month'
   */
  loadBloodSugarData: async function (period) {
    const that = this;

    let dateRange;
    if (period === 'week') {
      dateRange = util.getCurrentWeekRange();
    } else {
      dateRange = util.getCurrentMonthRange();
    }

    // 远端记录（已登录走后端 /glucose/list，未登录用本地集合）
    let cloudRecords = [];
    let remoteStats = null;
    let trendRecords = [];
    try {
      if (api.isLoggedIn()) {
        cloudRecords = await api.fetchGlucoseRecords(dateRange.start, dateRange.end);

        // 后端日统计（/glucose/stats）：用于顶部统计卡片
        try {
          const statsRes = await api.glucoseStats({
            start: dateRange.start,
            end: dateRange.end,
          });
          remoteStats = that.summarizeRemoteStats(statsRes.items || []);
        } catch (statsError) {
          console.warn('加载后端血糖统计失败，使用前端计算:', statsError);
        }

        // 近 7 天趋势（/glucose/trend）：本周列表为空时作为图表兜底数据
        if (period === 'week' && cloudRecords.length === 0) {
          try {
            const trendRes = await api.glucoseTrend();
            trendRecords = (trendRes.items || [])
              .map((item, index) => {
                const label = String(item.measure_time_label || '');
                const date = String(item.stat_date || '').slice(0, 10);
                const timeMatch = label.match(/\d{2}:\d{2}/);
                return {
                  id: `trend_${index}`,
                  value: Number(item.measure_value),
                  date,
                  time: timeMatch ? timeMatch[0] : '00:00',
                  period: item.measure_type_name || '随机',
                  remark: '',
                };
              })
              .filter((item) => item.date && Number.isFinite(item.value));
          } catch (trendError) {
            console.warn('加载后端血糖趋势失败:', trendError);
          }
        }
      } else {
        const db = localDb.database();
        const result = await db
          .collection('blood_sugar')
          .where({
            date: db.command.gte(dateRange.start).and(db.command.lte(dateRange.end)),
          })
          .orderBy('date', 'asc')
          .orderBy('time', 'asc')
          .get();
        cloudRecords = result.data || [];
      }
    } catch (error) {
      console.error('加载血糖数据失败:', error);
    }

    // 本地兜底记录（云端写入失败时保存的记录），只取当前周期
    const localRecords = bloodRecords
      .readLocalRecords()
      .filter((record) => record.date >= dateRange.start && record.date <= dateRange.end);

    // 合并云端与本地记录，云端不可用时也能正常显示趋势
    const baseRecords = cloudRecords.length > 0 ? cloudRecords : trendRecords;
    const records = bloodRecords.mergeRecords(baseRecords, localRecords);

    const stats = remoteStats || that.calculateStats(records);
    const periodStats = that.calculatePeriodStats(records);

    that.setData({
      chartData: records,
      stats,
      periodStats,
      distribution: that.calculateDistribution(records),
      insight: that.buildInsight(records, stats, periodStats),
      recentRecords: records
        .slice(-5)
        .reverse()
        .map(bloodRecords.attachEvaluation),
    });

    // 等待 Canvas 渲染完成后再绘制
    const draw = () => {
      if (records.length > 0) {
        that.drawChart(records, period);
      } else {
        that.drawEmptyChart(period);
      }
    };
    if (typeof wx.nextTick === 'function') {
      wx.nextTick(draw);
    } else {
      setTimeout(draw, 50);
    }
  },

  /**
   * 计算统计数据
   * @param {Array} records - 血糖记录数组
   * @returns {Object} 统计结果
   */
  calculateStats: function (records) {
    if (!records || records.length === 0) {
      return {
        avg: 0,
        max: '--',
        min: '--',
        complianceRate: 0,
        count: 0,
        rangeText: '--',
      };
    }

    const values = records.map((r) => r.value);
    /**
     * 平均值
     *
     * @param {*} values.reduce((a, b) 数值reduceb
     * @returns {Object} 封装后的结果对象
     */
    const avg = (values.reduce((a, b) => a + b, 0) / values.length).toFixed(1);
    const maxValue = Math.max(...values);
    const minValue = Math.min(...values);
    const complianceRate = util.calculateComplianceRate(records);

    return {
      avg,
      max: maxValue.toFixed(1),
      min: minValue.toFixed(1),
      complianceRate,
      count: records.length,
      rangeText: (maxValue - minValue).toFixed(1),
    };
  },

  /**
   * 将后端 /glucose/stats 的按日统计汇总为周期统计
   * @param {Array} rows - 每日统计行（record_count / avg_value / max_value / min_value / normal_rate）
   */
  summarizeRemoteStats: function (rows) {
    const valid = (rows || []).filter(
      (row) => Number(row.record_count) > 0 && Number.isFinite(Number(row.avg_value))
    );
    if (valid.length === 0) return null;

    let count = 0;
    let weightedSum = 0;
    let normalCount = 0;
    let maxValue = null;
    let minValue = null;

    valid.forEach((row) => {
      const rowCount = Number(row.record_count) || 0;
      count += rowCount;
      weightedSum += (Number(row.avg_value) || 0) * rowCount;
      normalCount += ((Number(row.normal_rate) || 0) / 100) * rowCount;
      const rowMax = Number(row.max_value);
      const rowMin = Number(row.min_value);
      if (Number.isFinite(rowMax)) {
        maxValue = maxValue === null ? rowMax : Math.max(maxValue, rowMax);
      }
      if (Number.isFinite(rowMin)) {
        minValue = minValue === null ? rowMin : Math.min(minValue, rowMin);
      }
    });

    if (count === 0) return null;
    const maxText = maxValue === null ? '--' : maxValue.toFixed(1);
    const minText = minValue === null ? '--' : minValue.toFixed(1);

    return {
      avg: (weightedSum / count).toFixed(1),
      max: maxText,
      min: minText,
      complianceRate: Math.round((normalCount / count) * 100),
      count,
      rangeText: maxValue === null || minValue === null ? '--' : (maxValue - minValue).toFixed(1),
      fromRemote: true,
    };
  },

  /**
   * 按测量时段统计平均值
   * @param {Array} records
   * @returns {Array} 时段统计列表
   */
  calculatePeriodStats: function (records) {
    const periods = ['空腹', '餐前', '餐后2h', '睡前', '随机'];
    const groups = {};

    records.forEach((record) => {
      if (!groups[record.period]) {
        groups[record.period] = [];
      }
      groups[record.period].push(record.value);
    });

    const list = periods.map((period) => {
      const values = groups[period] || [];
      if (values.length === 0) {
        return {
          period,
          count: 0,
          avg: 0,
          avgText: '—',
          level: 'empty',
          percent: 0,
        };
      }

      const avg = values.reduce((a, b) => a + b, 0) / values.length;
      const evaluation = util.evaluateBloodSugar(avg, period);

      return {
        period,
        count: values.length,
        avg,
        avgText: avg.toFixed(1),
        level: evaluation.level,
        percent: 0,
      };
    });

    // 以最高平均值作为进度条满格，便于横向对比
    const maxAvg = Math.max(...list.map((item) => item.avg), 1);

    return list.map((item) => ({
      ...item,
      percent: item.count
        ? Math.max(8, Math.round((item.avg / maxAvg) * 100))
        : 0,
    }));
  },

  /**
   * 统计血糖水平分布
   * @param {Array} records
   * @returns {Object} 分布数据
   */
  calculateDistribution: function (records) {
    const counts = { low: 0, normal: 0, high: 0, danger: 0 };

    records.forEach((record) => {
      const level = util.evaluateBloodSugar(record.value, record.period).level;
      if (counts[level] === undefined) {
        counts[level] = 0;
      }
      counts[level] += 1;
    });

    const total = records.length;
    const base = total || 1;
    /**
     * 百分比
     *
     * @param {*} count 数量
     * @returns {Object} 封装后的结果对象
     */
    const percent = (count) => Math.round((count / base) * 100);

    return {
      total,
      lowPercent: percent(counts.low),
      normalPercent: percent(counts.normal),
      highPercent: percent(counts.high),
      dangerPercent: percent(counts.danger),
      items: [
        { level: 'low', label: '偏低', count: counts.low },
        { level: 'normal', label: '正常', count: counts.normal },
        { level: 'high', label: '偏高', count: counts.high },
        { level: 'danger', label: '过高', count: counts.danger },
      ],
    };
  },

  /**
   * 生成本周期控糖小结
   * @param {Array} records
   * @param {Object} stats
   * @param {Array} periodStats
   * @returns {Object} 小结内容
   */
  buildInsight: function (records, stats, periodStats) {
    if (!records || records.length === 0) {
      return {
        level: 'empty',
        icon: '📋',
        title: '暂无控糖数据',
        desc: '记录血糖后，这里会自动生成本周期的控糖小结。',
      };
    }

    const highest = periodStats
      .filter((item) => item.count > 0)
      .sort((a, b) => b.avg - a.avg)[0];

    let advice = '';
    let level = 'good';
    if (stats.complianceRate >= 80) {
      advice = '整体控制较好，继续保持规律监测。';
    } else if (stats.complianceRate >= 50) {
      advice = '部分时段仍有波动，建议重点关注偏高时段。';
      level = 'warning';
    } else {
      advice = '达标率偏低，建议尽快咨询医生调整方案。';
      level = 'danger';
    }

    const highestText = highest
      ? `${highest.period}平均值最高（${highest.avgText} mmol/L）；`
      : '';

    return {
      level,
      icon: '💡',
      title: '本周期控糖小结',
      desc: `共 ${stats.count} 次测量，达标率 ${stats.complianceRate}%，波动 ${stats.rangeText} mmol/L。${highestText}${advice}`,
    };
  },

  // ============ Canvas 折线图绘制 ============

  /**
   * 绘制血糖折线图（使用 Canvas 2D API）
   * @param {Array} records - 血糖记录数组
   * @param {String} period - 周期类型
   *
   * 如需替换为 ECharts：
   * 1. 在项目根目录执行: npm install echarts
   * 2. 构建 npm 包
   * 3. 在 JSON 中引入组件并替换以下 Canvas 绘制代码
   */
  drawChart: function (records, period, retry) {
    const that = this;
    const query = wx.createSelectorQuery();
    query
      .select('#bloodSugarChart')
      .fields({ node: true, size: true })
      .exec((res) => {
        if (!res[0] || !res[0].node) {
          // 页面切换时 Canvas 可能尚未渲染完成，稍后重试
          if ((retry || 0) < 5) {
            setTimeout(() => {
              that.drawChart(records, period, (retry || 0) + 1);
            }, 120);
          } else {
            console.error('Canvas 节点未找到，无法绘制趋势图');
          }
          return;
        }

        const canvas = res[0].node;
        const ctx = canvas.getContext('2d');
        const dpr = wx.getSystemInfoSync().pixelRatio;

        // 设置 Canvas 实际大小
        const width = res[0].width;
        const height = res[0].height;
        canvas.width = width * dpr;
        canvas.height = height * dpr;
        ctx.scale(dpr, dpr);

        // 清空画布
        ctx.clearRect(0, 0, width, height);

        // 绘制背景
        ctx.fillStyle = '#FAFBFC';
        ctx.fillRect(0, 0, width, height);

        // 图表边距
        const padding = { top: 30, right: 30, bottom: 50, left: 50 };
        const chartWidth = width - padding.left - padding.right;
        const chartHeight = height - padding.top - padding.bottom;

        // 血糖值范围（Y轴）
        const values = records.map((r) => r.value);
        const minVal = Math.max(0, Math.min(...values) - 1);
        const maxVal = Math.max(...values) + 1;
        const yRange = maxVal - minVal;

        // 绘制 Y 轴刻度线和标签
        const ySteps = 5;
        ctx.fillStyle = '#999999';
        ctx.font = '10px sans-serif';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';

        for (let i = 0; i <= ySteps; i++) {
          const y = padding.top + (chartHeight / ySteps) * (ySteps - i);
          const val = (minVal + (yRange / ySteps) * i).toFixed(1);

          // 刻度线
          ctx.strokeStyle = '#E8E8E8';
          ctx.lineWidth = 0.5;
          ctx.beginPath();
          ctx.moveTo(padding.left, y);
          ctx.lineTo(width - padding.right, y);
          ctx.stroke();

          // 正常范围标注（3.9-7.0 浅绿色区域）
          if (i < ySteps) {
            const nextY = padding.top + (chartHeight / ySteps) * (ySteps - i - 1);
            const normTop =
              padding.top + ((maxVal - 7.0) / yRange) * chartHeight;
            const normBottom =
              padding.top + ((maxVal - 3.9) / yRange) * chartHeight;
            ctx.fillStyle = 'rgba(82, 196, 26, 0.06)';
            ctx.fillRect(
              padding.left,
              Math.max(padding.top, normTop),
              chartWidth,
              Math.min(chartHeight, normBottom - normTop)
            );
            break; // 只绘制一次
          }

          // 标签
          ctx.fillText(val, padding.left - 10, y);
        }

        // 绘制 X 轴标签
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        const xStep = chartWidth / Math.max(records.length - 1, 1);

        records.forEach((record, index) => {
          const x = padding.left + xStep * index;
          const label = period === 'week'
            ? `${record.date.slice(5)}`
            : `${record.date.slice(8)}日`;
          ctx.fillText(label, x, height - padding.bottom + 10);
        });

        // 绘制网格线
        ctx.strokeStyle = '#F0F0F0';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(padding.left, padding.top);
        ctx.lineTo(padding.left, height - padding.bottom);
        ctx.lineTo(width - padding.right, height - padding.bottom);
        ctx.stroke();

        // 绘制折线
        ctx.strokeStyle = '#3A7BFF';
        ctx.lineWidth = 2.5;
        ctx.lineJoin = 'round';
        ctx.lineCap = 'round';
        ctx.beginPath();

        // 绘制渐变填充区域
        const gradient = ctx.createLinearGradient(0, padding.top, 0, height - padding.bottom);
        gradient.addColorStop(0, 'rgba(58, 123, 255, 0.25)');
        gradient.addColorStop(1, 'rgba(58, 123, 255, 0.02)');

        const points = records.map((record, index) => ({
          x: padding.left + xStep * index,
          y: padding.top + ((maxVal - record.value) / yRange) * chartHeight,
        }));

        // 绘制填充
        ctx.beginPath();
        ctx.moveTo(points[0].x, height - padding.bottom);
        points.forEach((p) => ctx.lineTo(p.x, p.y));
        ctx.lineTo(points[points.length - 1].x, height - padding.bottom);
        ctx.closePath();
        ctx.fillStyle = gradient;
        ctx.fill();

        // 绘制线条
        ctx.beginPath();
        points.forEach((p, i) => {
          if (i === 0) ctx.moveTo(p.x, p.y);
          else ctx.lineTo(p.x, p.y);
        });
        ctx.strokeStyle = '#3A7BFF';
        ctx.lineWidth = 2.5;
        ctx.stroke();

        // 绘制数据点
        points.forEach((p, i) => {
          const record = records[i];
          const evaluation = util.evaluateBloodSugar(record.value, record.period);

          // 外圈（白色）
          ctx.beginPath();
          ctx.arc(p.x, p.y, 7, 0, Math.PI * 2);
          ctx.fillStyle = '#FFFFFF';
          ctx.fill();
          ctx.strokeStyle = evaluation.level === 'normal' ? '#52C41A' :
            evaluation.level === 'low' ? '#FAAD14' : '#FF4D4F';
          ctx.lineWidth = 2.5;
          ctx.stroke();

          // 内圈
          ctx.beginPath();
          ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
          ctx.fillStyle = '#3A7BFF';
          ctx.fill();

          // 显示数值
          ctx.fillStyle = '#333333';
          ctx.font = '9px sans-serif';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'bottom';
          ctx.fillText(record.value, p.x, p.y - 10);
        });
      });
  },

  /**
   * 绘制空状态图表
   */
  drawEmptyChart: function (period, retry) {
    const that = this;
    const query = wx.createSelectorQuery();
    query
      .select('#bloodSugarChart')
      .fields({ node: true, size: true })
      .exec((res) => {
        if (!res[0] || !res[0].node) {
          // 页面切换时 Canvas 可能尚未渲染完成，稍后重试
          if ((retry || 0) < 5) {
            setTimeout(() => {
              that.drawEmptyChart(period, (retry || 0) + 1);
            }, 120);
          }
          return;
        }

        const canvas = res[0].node;
        const ctx = canvas.getContext('2d');
        const dpr = wx.getSystemInfoSync().pixelRatio;

        canvas.width = res[0].width * dpr;
        canvas.height = res[0].height * dpr;
        ctx.scale(dpr, dpr);

        const width = res[0].width;
        const height = res[0].height;

        // 清空并绘制背景
        ctx.fillStyle = '#FAFBFC';
        ctx.fillRect(0, 0, width, height);

        // 无数据提示
        ctx.fillStyle = '#BBBBBB';
        ctx.font = '15px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('暂无血糖数据', width / 2, height / 2 - 10);
        ctx.font = '12px sans-serif';
        ctx.fillText('请先记录血糖', width / 2, height / 2 + 20);
      });
  },

  // ============ 日历视图 ============

  /**
   * 生成日历数据
   * 计算当月每一天的日期、是否当月、是否有血糖记录
   */
  generateCalendar: async function () {
    const { calendarYear, calendarMonth } = this.data;
    const today = util.getCurrentDate();

    // 当月第一天
    const firstDay = new Date(calendarYear, calendarMonth - 1, 1);
    // 当月最后一天
    const lastDay = new Date(calendarYear, calendarMonth, 0);
    const daysInMonth = lastDay.getDate();

    // 第一天是星期几（0=周日）
    const startWeekDay = firstDay.getDay();

    // 构建日历数组（含上月末尾和下月开头补齐）
    const calendarDays = [];

    // 上月末尾填充
    const prevMonthLastDay = new Date(calendarYear, calendarMonth - 1, 0).getDate();
    for (let i = startWeekDay - 1; i >= 0; i--) {
      calendarDays.push({
        day: prevMonthLastDay - i,
        dateStr: `${calendarYear}-${String(calendarMonth - 1 || 12).padStart(2, '0')}-${String(prevMonthLastDay - i).padStart(2, '0')}`,
        isCurrentMonth: false,
        hasRecord: false,
        records: [],
        isToday: false,
        todayValue: '',
      });
    }

    // 当月日期
    for (let i = 1; i <= daysInMonth; i++) {
      const dateStr = `${calendarYear}-${String(calendarMonth).padStart(2, '0')}-${String(i).padStart(2, '0')}`;
      calendarDays.push({
        day: i,
        dateStr,
        isCurrentMonth: true,
        hasRecord: false,
        records: [],
        isToday: dateStr === today,
        todayValue: '',
      });
    }

    // 下月开头填充（补齐到7的倍数）
    const remainingDays = 7 - (calendarDays.length % 7);
    if (remainingDays < 7) {
      for (let i = 1; i <= remainingDays; i++) {
        const nextMonth = calendarMonth === 12 ? 1 : calendarMonth + 1;
        const nextYear = calendarMonth === 12 ? calendarYear + 1 : calendarYear;
        calendarDays.push({
          day: i,
          dateStr: `${nextYear}-${String(nextMonth).padStart(2, '0')}-${String(i).padStart(2, '0')}`,
          isCurrentMonth: false,
          hasRecord: false,
          records: [],
          isToday: false,
          todayValue: '',
        });
      }
    }

    this.setData({ calendarDays });

    // 加载当月血糖记录并标记日历
    await this.loadCalendarRecords(calendarYear, calendarMonth, calendarDays);
  },

  /**
   * 加载当月血糖记录并标记日历格子
   */
  loadCalendarRecords: async function (year, month, calendarDays) {
    const monthStr = String(month).padStart(2, '0');
    const startDate = `${year}-${monthStr}-01`;
    const lastDay = new Date(year, month, 0).getDate();
    const endDate = `${year}-${monthStr}-${String(lastDay).padStart(2, '0')}`;

    // 远端记录（已登录走后端，未登录用本地集合）
    let cloudRecords = [];
    try {
      if (api.isLoggedIn()) {
        cloudRecords = await api.fetchGlucoseRecords(startDate, endDate);
      } else {
        const db = localDb.database();
        const result = await db
          .collection('blood_sugar')
          .where({
            date: db.command.gte(startDate).and(db.command.lte(endDate)),
          })
          .orderBy('time', 'asc')
          .get();
        cloudRecords = result.data || [];
      }
    } catch (error) {
      console.error('加载日历血糖记录失败:', error);
    }

    // 本地兜底记录
    const localRecords = bloodRecords
      .readLocalRecords()
      .filter((record) => record.date >= startDate && record.date <= endDate);

    const records = bloodRecords.mergeRecords(cloudRecords, localRecords);

    if (records.length === 0) {
      return;
    }

    // 按日期分组
    const recordsByDate = {};
    records.forEach((record) => {
      if (!recordsByDate[record.date]) {
        recordsByDate[record.date] = [];
      }
      recordsByDate[record.date].push(record);
    });

    // 更新日历格子
    const updatedDays = calendarDays.map((day) => {
      if (recordsByDate[day.dateStr]) {
        const dayRecords = recordsByDate[day.dateStr];
        const values = dayRecords.map((r) => r.value);
        /**
         * 平均值
         *
         * @param {*} values.reduce((a, b) 数值reduceb
         * @returns {Object} 封装后的结果对象
         */
        const avgVal = (values.reduce((a, b) => a + b, 0) / values.length).toFixed(1);
        return {
          ...day,
          hasRecord: true,
          records: dayRecords,
          todayValue: avgVal,
        };
      }
      return day;
    });

    this.setData({ calendarDays: updatedDays });
  },

  /**
   * 切换上一个月
   */
  prevMonth: function () {
    let { calendarYear, calendarMonth } = this.data;
    if (calendarMonth === 1) {
      calendarMonth = 12;
      calendarYear--;
    } else {
      calendarMonth--;
    }
    this.setData({ calendarYear, calendarMonth });
    this.generateCalendar();
  },

  /**
   * 切换下一个月
   */
  nextMonth: function () {
    let { calendarYear, calendarMonth } = this.data;
    if (calendarMonth === 12) {
      calendarMonth = 1;
      calendarYear++;
    } else {
      calendarMonth++;
    }
    this.setData({ calendarYear, calendarMonth });
    this.generateCalendar();
  },

  /**
   * 选择日历中的某一天，显示当天记录详情
   */
  selectCalendarDay: function (e) {
    const { date, records } = e.currentTarget.dataset;

    if (!records || records.length === 0) {
      util.showToast('该日无血糖记录');
      return;
    }

    const recordsWithLevel = records.map((r) => {
      const evaluation = util.evaluateBloodSugar(r.value, r.period);
      return { ...r, level: evaluation.level, label: evaluation.label };
    });

    this.setData({
      selectedDate: date,
      selectedDayRecords: recordsWithLevel,
    });
  },

  /**
   * 跳转到血糖记录页
   */
  goToAddRecord: function () {
    wx.navigateTo({ url: '/pages/blood/blood' });
  },

  /**
   * 分享
   */
  onShareAppMessage: function () {
    return {
      title: '糖康智护 - 血糖数据趋势',
      path: '/pages/curve/curve',
    };
  },
});
