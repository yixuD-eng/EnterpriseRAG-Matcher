# =====================================================
# EnterpriseRAG-Matcher Backend Dockerfile
# 注意: Ollama / Embedding 模型在容器外运行（GPU 加速）
# 容器只跑 FastAPI 后端 + 静态前端
# =====================================================

# ---------- Stage 1: Frontend Build ----------
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: Backend Runtime ----------
FROM python:3.11-slim

# 系统依赖（minimal）
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libffi-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

# 工作目录
WORKDIR /app

# Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# 后端代码
COPY backend/ ./backend/
COPY data/ ./data/
COPY docs/ ./docs/

# 前端构建产物（如果需要后端直接托管静态文件，可解开）
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# 持久化数据卷
VOLUME ["/app/data"]

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/monitoring/health || exit 1

# 暴露端口
EXPOSE 8000

# 启动
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
