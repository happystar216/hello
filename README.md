# 美团问卷留言监控

定时检查美团问卷中的新留言，发现新留言时通过控制台 / Webhook 通知你。

## 快速开始

```bash
pip install -r requirements.txt
```

## 配置

编辑 `config.json`：

```jsonc
{
  "meituan_cookie": "登录美团问卷后，从浏览器开发者工具复制 Cookie",
  "survey_id": "问卷 ID（从问卷 URL 中获取）",
  "check_interval_seconds": 300, // 检查间隔（秒），默认 5 分钟
  "notify": {
    "type": "console",          // "console" 或 "webhook"
    "webhook_url": ""           // 钉钉/飞书/企业微信 Webhook 地址
  }
}
```

### 获取 Cookie

1. 浏览器打开美团问卷管理页面并登录
2. 按 `F12` 打开开发者工具 → Network 标签
3. 刷新页面，找到任意请求，复制 `Cookie` 请求头的值

### 获取问卷 ID

问卷管理页面 URL 中通常包含 `surveyId=xxx`，将 `xxx` 填入配置。

## 运行

```bash
python monitor.py
```

脚本会持续运行，按 `Ctrl+C` 停止。

## 通知方式

| 方式 | 配置 |
|------|------|
| 控制台输出 | `"type": "console"`（默认） |
| 钉钉机器人 | `"type": "webhook"`, 填入钉钉 Webhook URL |
| 飞书机器人 | `"type": "webhook"`, 填入飞书 Webhook URL |
| 企业微信 | `"type": "webhook"`, 填入企微 Webhook URL |

## 注意事项

- Cookie 有效期有限，过期后需要重新获取
- 接口返回格式可能因版本不同有差异，如解析失败请根据实际抓包结果修改 `fetch_survey_answers` 中的字段映射
- 建议检查间隔不要太短，避免触发频率限制
