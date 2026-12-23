/**
 * AI智能问答云函数（糖宝AI）
 * 功能：接收用户消息，调用外部大模型API并返回回答
 *
 * 当前使用 MOCK 数据模拟 AI 回复。
 * 替换为真实 API 的步骤：
 * 1. 在云函数环境变量中配置 API_KEY 和 API_URL
 * 2. 取消注释下面的 callRealAPI 函数
 * 3. 在 main 函数中将 callMockAPI 替换为 callRealAPI
 */
const cloud = require('wx-server-sdk');

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV,
});

// ============ 配置区 ============
// 真实 API 配置（使用云函数环境变量存储，确保安全）
// 请在云函数配置中设置以下环境变量：
//   AI_API_KEY: 你的 API 密钥
//   AI_API_URL: API 端点地址
//   AI_MODEL: 模型名称（可选）

// ============ Mock 回复数据 ============
// 用于演示的预设回复，涵盖常见糖尿病相关问题
const MOCK_REPLIES = {
  default: '感谢您的提问！我是糖宝AI，您的糖尿病健康管理助手。您的问题我已经记录，我会根据最新的糖尿病管理指南为您提供建议。\n\n请注意：我的建议仅供参考，具体治疗方案请遵医嘱。',

  血糖: '关于血糖管理，我给您以下建议：\n\n1️⃣ **监测频率**：建议每天测量4-7次血糖（空腹、三餐前后、睡前）\n2️⃣ **控制目标**：空腹血糖建议控制在3.9-7.0 mmol/L，餐后2小时血糖<10.0 mmol/L\n3️⃣ **记录习惯**：每次测量后请及时在小程序中记录，方便生成健康报告\n4️⃣ **低血糖应对**：如果血糖<3.9 mmol/L，立即补充15g快速碳水（如半杯果汁）',

  饮食: '关于糖尿病饮食，请注意以下几点：\n\n🍚 **主食选择**：建议选择低GI食物，如糙米、燕麦、全麦面包\n🥦 **蔬菜摄入**：每天至少500g蔬菜，特别是绿叶蔬菜\n🍗 **蛋白质**：选择鱼、鸡胸肉、豆腐等优质蛋白\n🚫 **避免食物**：含糖饮料、甜点、油炸食品\n⏰ **进食规律**：定时定量，少食多餐，每餐间隔4-5小时',

  运动: '关于运动建议：\n\n🏃 **推荐运动**：快走、慢跑、游泳、太极拳、瑜伽\n⏱️ **运动时长**：每次30-45分钟，每周至少150分钟\n⚠️ **注意事项**：\n• 避免空腹运动\n• 运动前后监测血糖\n• 随身携带糖果预防低血糖\n• 血糖>13.9 mmol/L时不宜剧烈运动',

  用药: '关于用药管理：\n\n💊 **按时服药**：请严格遵医嘱，不要自行调整药量\n⏰ **定时提醒**：在小程序中设置用药提醒，避免漏服\n📝 **用药记录**：每次服药后及时标记，形成用药记录\n⚠️ **注意事项**：\n• 如出现低血糖症状请立即补充糖分\n• 定期复查，根据医生建议调整用药方案\n• 不要随意停药或更换药物',

  饮食分析: '您的食物分析结果：\n\n📊 **升糖指数评估**：中等\n🍽️ **建议搭配**：\n• 增加蔬菜比例，建议占餐盘的一半\n• 选择优质蛋白质来源\n• 控制主食量，建议使用小碗盛饭\n💡 **温馨提示**：餐后1小时适当散步15-20分钟，有助于控制餐后血糖峰值。',

  运动分析: '根据您的运动记录分析：\n\n✅ **本周运动达标**：已完成3次运动\n📈 **步数趋势**：日均步数6,800步，接近目标8,000步\n🎯 **下周建议**：\n• 增加1-2次有氧运动\n• 尝试将每日步数提升至8,000步\n• 加入力量训练，每周2次',

  报告: '您的健康报告摘要：\n\n📋 **血糖达标率**：72%\n📊 **本周平均血糖**：6.8 mmol/L\n🏃 **运动完成率**：85%\n💊 **用药依从率**：95%\n\n综合评价：您的血糖控制情况良好，继续保持规律运动和健康饮食！',
};

/**
 * 云函数入口函数
 * @param {Object} event
 * @param {String} event.message - 用户输入的消息
 * @param {Array} event.history - 历史对话记录 [{role: 'user'|'assistant', content: '...'}]
 * @returns {Object} { code, message, data: { reply, timestamp } }
 */
exports.main = async (event, context) => {
  const { message = '', history = [] } = event;

  // 参数校验
  if (!message || !message.trim()) {
    return {
      code: -1,
      message: '消息不能为空',
      data: null,
    };
  }

  try {
    // 获取用户 openid（用于个性化回复和日志记录）
    const { OPENID } = cloud.getWXContext();

    // ============ 调用 Mock API（演示用） ============
    // 替换真实 API 时，将下面这行改为：
    // const reply = await callRealAPI(message, history);
    const reply = await callMockAPI(message, history);

    // 记录对话日志（可选，用于后续分析）
    await logConversation(OPENID, message, reply);

    return {
      code: 0,
      message: 'success',
      data: {
        reply,
        timestamp: Date.now(),
      },
    };
  } catch (error) {
    console.error('AI对话错误:', error);
    return {
      code: -1,
      message: 'AI服务暂时不可用，请稍后重试',
      data: null,
    };
  }
};

/**
 * Mock API 调用（模拟大模型回复）
 * 根据关键词匹配预设回复，模拟真实 AI 对话效果
 * @param {String} message - 用户消息
 * @param {Array} history - 历史对话记录
 * @returns {Promise<String>} AI 回复内容
 */
async function callMockAPI(message, history) {
  // 模拟网络延迟（300-1500ms）
  const delay = 300 + Math.random() * 1200;
  await new Promise((resolve) => setTimeout(resolve, delay));

  // 关键词匹配规则
  const keywords = {
    血糖: ['血糖', '测血糖', '血糖值', '高血糖', '低血糖', '血糖高', '血糖低'],
    饮食: ['饮食', '吃什么', '食物', '吃饭', '食谱', '营养', '用餐'],
    运动: ['运动', '锻炼', '跑步', '走路', '散步', '健身', '步数'],
    用药: ['用药', '吃药', '药物', '服药', '胰岛素', '降糖药', '药'],
    饮食分析: ['饮食分析', '分析食物', '升糖', 'GI'],
    运动分析: ['运动分析', '运动记录', '运动数据'],
    报告: ['报告', '健康报告', '汇总', '总结', '统计'],
  };

  // 查找匹配的关键词类别
  let matchedCategory = 'default';
  let maxMatches = 0;

  for (const [category, words] of Object.entries(keywords)) {
    const matchCount = words.filter((word) => message.includes(word)).length;
    if (matchCount > maxMatches) {
      maxMatches = matchCount;
      matchedCategory = category;
    }
  }

  // 如果有历史对话，基于上下文做简单处理
  if (history.length > 0) {
    const lastAssistantMsg = [...history].reverse().find((h) => h.role === 'assistant');
    if (lastAssistantMsg && message.includes('谢谢')) {
      return '不客气！😊 祝您身体健康，血糖稳定！如有其他问题，随时问我哦～';
    }
  }

  return MOCK_REPLIES[matchedCategory] || MOCK_REPLIES.default;
}

/**
 * 真实 API 调用（供替换使用）
 * 示例：调用文心一言/通义千问等大模型 API
 *
 * @param {String} message - 用户消息
 * @param {Array} history - 历史对话记录
 * @returns {Promise<String>} AI 回复内容
 */
/*
async function callRealAPI(message, history) {
  // 从环境变量获取 API 配置
  const API_KEY = process.env.AI_API_KEY;
  const API_URL = process.env.AI_API_URL || 'https://api.example.com/v1/chat';

  if (!API_KEY) {
    throw new Error('AI API Key 未配置');
  }

  // 构建系统提示词（定义 AI 角色）
  const systemPrompt = {
    role: 'system',
    content: `你是"糖宝AI"，一位专业的糖尿病健康管理助手。你的特点：
1. 用温和、耐心的语气与用户交流（用户多为老年人）
2. 提供基于科学指南的糖尿病管理建议
3. 所有建议都附上"仅供参考，请遵医嘱"的提示
4. 使用简洁易懂的语言，避免过于专业的术语
5. 适当使用emoji让回复更亲切`,
  };

  // 构建消息列表
  const messages = [
    systemPrompt,
    ...history.map((h) => ({
      role: h.role,
      content: h.content,
    })),
    { role: 'user', content: message },
  ];

  // 发起 HTTP 请求到 AI API
  const response = await cloud.extend.AI
    ? cloud.extend.AI.createChatCompletion({
        model: process.env.AI_MODEL || 'default',
        messages,
      })
    : // 使用通用 HTTP 请求（需在云函数设置中启用 HTTP 调用）
      (await (() => {
        // 注意：小程序云函数默认不支持直接 HTTP 请求
        // 需要在云函数配置中开启"允许HTTP调用"
        // 或使用 cloud.openapi 等方式
        throw new Error('请在云函数中配置 HTTP 调用能力');
      })());

  // 根据实际 API 响应格式提取回复内容
  // 此处为示例结构，需根据实际 API 调整
  if (response.choices && response.choices.length > 0) {
    return response.choices[0].message.content;
  }

  return '抱歉，AI服务返回为空，请稍后再试。';
}
*/

/**
 * 记录对话日志到数据库
 * @param {String} openid - 用户 openid
 * @param {String} userMessage - 用户消息
 * @param {String} aiReply - AI 回复
 */
async function logConversation(openid, userMessage, aiReply) {
  try {
    const db = cloud.database();
    await db.collection('ai_conversations').add({
      data: {
        _openid: openid,
        userMessage,
        aiReply,
        createTime: db.serverDate(),
      },
    });
  } catch (error) {
    // 日志记录失败不影响主流程
    console.error('记录对话日志失败:', error);
  }
}
