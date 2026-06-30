# AI 工单接口调试台

这个目录是一个 Vite + React + TypeScript 前端项目，用来调试后端接口。

## 启动

```bash
npm install
npm run dev
```

Vite 已配置代理：

- 前端请求：`/api/health`
- 实际转发：`http://localhost:8000/health`

因此前端不需要 `.env`。
