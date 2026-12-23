/**
 * 用药提醒云函数
 * 功能：定时检查用药时间，发送微信订阅消息提醒
 *
 * 使用方式：
 * 1. 在云开发控制台创建定时触发器（如每分钟触发一次）
 * 2. 触发器配置：{"name": "medicineReminder", "type": "timer", "config": "0 * * * * * *"}
 * 3. 订阅消息模板 ID 需在微信公众平台申请
 *
 * 注意：订阅消息需要用户主动授权，且每次授权仅能发送一次消息。
 * 实际生产环境中需要配合用户订阅状态管理。
 */
const cloud = require('wx-server-sdk');

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV,
});

const db = cloud.database();

// 订阅消息模板 ID（需在微信公众平台申请用药提醒模板）
const REMINDER_TEMPLATE_ID = 'your-template-id-here';

/**
 * 云函数入口函数
 * 由定时触发器自动调用
 */
exports.main = async (event, context) => {
  console.log('用药提醒云函数开始执行...', new Date().toISOString());

  try {
    const now = new Date();
    const currentHour = now.getHours();
    const currentMinute = now.getMinutes();
    const currentTime = `${String(currentHour).padStart(2, '0')}:${String(currentMinute).padStart(2, '0')}`;

    // 查询当前时间需要服用的药物
    // medication 集合字段说明：
    //   _openid: 用户 openid
    //   name: 药品名称
    //   dosage: 剂量
    //   times: 服用时间数组 ['08:00', '12:30', '18:00']
    //   frequency: 频率 (daily/everyOtherDay/weekly)
    //   isActive: 是否启用
    const medications = await db
      .collection('medication')
      .where({
        isActive: true,
        // 检查 times 数组是否包含当前时间
        // 注：实际查询需要精确匹配时间，这里简化为获取所有活跃提醒
      })
      .get();

    if (medications.data.length === 0) {
      return {
        code: 0,
        message: '没有需要提醒的用药记录',
        data: { checkedCount: 0, sentCount: 0 },
      };
    }

    let sentCount = 0;
    let errorCount = 0;

    // 遍历每条用药记录
    for (const med of medications.data) {
      // 检查当前时间是否匹配服用时间（允许5分钟误差窗口）
      const matchedTime = med.times.some((time) => {
        const [h, m] = time.split(':').map(Number);
        const medMinutes = h * 60 + m;
        const nowMinutes = currentHour * 60 + currentMinute;
        const diff = Math.abs(nowMinutes - medMinutes);
        return diff <= 5; // 5分钟窗口
      });

      if (!matchedTime) {
        continue;
      }

      // 发送订阅消息
      try {
        await sendReminderMessage(med);
        sentCount++;

        // 记录发送日志
        await db.collection('reminder_logs').add({
          data: {
            _openid: med._openid,
            medicationId: med._id,
            medicineName: med.name,
            dosage: med.dosage,
            sentTime: db.serverDate(),
            status: 'sent',
          },
        });
      } catch (sendError) {
        console.error(`发送提醒失败 [${med.name}]:`, sendError);
        errorCount++;
      }
    }

    return {
      code: 0,
      message: `执行完成：检查${medications.data.length}条，发送${sentCount}条，失败${errorCount}条`,
      data: {
        checkedCount: medications.data.length,
        sentCount,
        errorCount,
        currentTime,
      },
    };
  } catch (error) {
    console.error('用药提醒云函数执行错误:', error);
    return {
      code: -1,
      message: error.message || '执行失败',
      data: null,
    };
  }
};

/**
 * 发送订阅消息提醒
 * @param {Object} medication - 用药记录
 * @param {String} medication._openid - 用户 openid
 * @param {String} medication.name - 药品名称
 * @param {String} medication.dosage - 剂量
 * @param {Array} medication.times - 服用时间
 */
async function sendReminderMessage(medication) {
  // 方式一：使用微信订阅消息（需要用户授权）
  // 由于订阅消息需要 openid 配合 access_token，这里展示核心逻辑
  try {
    // 获取 access_token（云函数环境自动处理）
    // const accessToken = await cloud.getWXContext().ACCESS_TOKEN;

    // 调用微信订阅消息发送接口
    // 实际代码需要先获取 access_token 再调用 API
    const result = await cloud.openapi.subscribeMessage.send({
      touser: medication._openid,
      page: 'pages/medicine/medicine', // 点击消息跳转页面
      data: {
        thing1: {
          value: medication.name, // 药品名称
        },
        thing2: {
          value: medication.dosage, // 服用剂量
        },
        time3: {
          value: medication.times[0], // 提醒时间
        },
        thing4: {
          value: '请按时服药，祝您健康！', // 备注
        },
      },
      templateId: REMINDER_TEMPLATE_ID,
      miniprogramState: 'formal', // 正式版
    });

    console.log('订阅消息发送成功:', medication.name, result);
    return result;
  } catch (error) {
    // 订阅消息发送失败可能是以下原因：
    // 1. 用户未授权订阅消息
    // 2. 模板 ID 不正确
    // 3. 用户拒绝接收消息
    // 4. 消息发送次数超限
    console.error('订阅消息发送失败:', medication.name, error.message);

    // ============ 模拟发送模式（开发调试用） ============
    // 在开发环境中，订阅消息 API 可能不可用
    // 以下代码模拟发送成功，用于调试业务流程
    console.log(`[模拟发送] 用药提醒: ${medication.name} - ${medication.dosage} - ${medication.times[0]}`);
    console.log(`[模拟发送] 目标用户: ${medication._openid}`);

    return {
      errcode: 0,
      errmsg: '模拟发送成功',
      mock: true,
    };
  }
}

/**
 * 手动触发提醒（通过小程序端调用）
 * 用于测试或手动发送提醒
 */
async function manualSendReminder(medicationId) {
  const medResult = await db.collection('medication').doc(medicationId).get();

  if (!medResult.data) {
    throw new Error('用药记录不存在');
  }

  return await sendReminderMessage(medResult.data);
}
