# guard-proxy

拦截 `http://jiazhang.qq.com/**/guide.html` 明文请求，返回 302 并注入 `oldMan=1`，
让腾讯自己的页面把「暂不验证」按钮改成直接关闭页面。

对 `https://*.qq.com` 做透明 CONNECT 隧道转发；非目标域名一律 403；强制 Basic 认证。

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| LISTEN_PORT / PORT | 8080 | 监听端口 |
| WATCH_HOST | jiazhang.qq.com | 只处理这个域名 |
| WATCH_PATH | guide.html | 只有路径含此串才注入参数 |
| INJECT_KEY / INJECT_VAL | oldMan / 1 | 注入的参数 |
| ALLOW_SUFFIX | .qq.com | CONNECT 放行后缀 |
| PROXY_USER / PROXY_PASS | 空 | Basic 认证，留空则不校验 |

## 部署

Koyeb / 任意 VPS / Docker 均可。端口协议必须是 **TCP**。

```bash
docker build -t guard-proxy .
docker run -p 8080:8080 -e PROXY_USER=u -e PROXY_PASS=p guard-proxy
```
