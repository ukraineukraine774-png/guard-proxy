FROM python:3.12-alpine

WORKDIR /app
COPY guard_proxy.py .

# Koyeb 会把 PORT 环境变量注入进来
ENV LISTEN_HOST=0.0.0.0
ENV WATCH_HOST=jiazhang.qq.com
ENV WATCH_PATH=guide.html
ENV INJECT_KEY=oldMan
ENV INJECT_VAL=1
ENV ALLOW_SUFFIX=.qq.com

# 默认端口，Koyeb 用 PORT 覆盖
ENV LISTEN_PORT=8080
ENV PYTHONUNBUFFERED=1

EXPOSE 8080
CMD ["sh", "-c", "LISTEN_PORT=${PORT:-8080} python3 guard_proxy.py"]
