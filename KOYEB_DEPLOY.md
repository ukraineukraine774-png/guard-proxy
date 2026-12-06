# Koyeb 免费部署（0 元，不用开机）

## 原理

Koyeb 提供一个容器跑 `guard_proxy.py`，并给你一个「TCP 地址 + 端口」。
Clash 直接连这个地址，不需要任何隧道或中转。

## 步骤

### 1. 建个 GitHub 仓库

新建一个公开仓库（比如 `guard-proxy`），把这三个文件传上去：
- `guard_proxy.py`
- `Dockerfile`

### 2. 注册 Koyeb

https://app.koyeb.com 用 GitHub 登录，免费，不要信用卡。

### 3. 创建服务

- **Create Service** → **Docker**（或 GitHub）
- 选你的仓库
- **Instance type**：`Nano`（免费）
- **Region**：`Singapore (sin)` 或 `Washington (was)`
- **Ports**：添加一个
  - Port: `8080`
  - Protocol: **TCP**  ← 必须是 TCP，不是 HTTP
- **Environment variables**：
  ```
  PROXY_USER = p2user
  PROXY_PASS = 你自己的强密码
  ```

### 4. 拿到地址

部署完，Koyeb 给你类似：

```
proxy-yourname.koyeb.app:4433
```

**注意端口不是 8080**，是 Koyeb 分配的对外 TCP 端口。

### 5. 自检

手机浏览器打开 `http://proxy-yourname.koyeb.app:4433/`
看到 `403 Forbidden` = 服务活着且认证生效。

## 然后把这四个值给我

- host: `proxy-yourname.koyeb.app`
- port: `4433`
- user: `p2user`
- pass: 你设的

我改 worker 重新部署，客户端就能连上了。

## 免费额度

- 1 个 nano 实例（0.1 vCPU / 512MB）
- 你的代理一天转发几十个请求，完全用不完
- 实例 30 分钟无流量会休眠？—— **TCP 端口不受影响，但冷启动会慢几秒**

如果冷启动影响体验，把 `min_scale` 设为 1（免费层允许 1 个常驻）。
