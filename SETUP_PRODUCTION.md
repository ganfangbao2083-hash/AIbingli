# 生产环境设置指南

## 启动 PostgreSQL 和 Redis

推荐使用 Docker Compose 一键启动：

```bash
cd F:/AIbingli/backend
docker compose up -d
```

验证服务是否启动成功：

```bash
# 检查 PostgreSQL
docker exec aibingli-postgres pg_isready -U aibingli -d aibingli

# 检查 Redis
docker exec aibingli-redis redis-cli ping
```

## 数据库迁移

使用 Alembic 初始化数据库表：

```bash
# 初始化迁移（首次）
alembic upgrade head
```

## 生产环境变量

生产部署时，请创建 `.env` 文件（参考 `.env.example`）：

```bash
# 数据库（默认使用 Docker Compose 配置）
DATABASE_URL=postgresql+asyncpg://aibingli:aibingli_secret@localhost:5432/aibingli

# JWT - 生产环境必须修改为随机值（至少 32 字符）
JWT_SECRET=<使用 openssl rand -hex 32 生成>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# DeepSeek API
DEEPSEEK_API_KEY=<你的API密钥>
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

# 服务配置
DEBUG=false          # 生产必须为 false
APP_HOST=0.0.0.0
APP_PORT=8000

# Redis（默认使用 Docker Compose 配置）
REDIS_URL=redis://localhost:6379/0
```

## 启动服务

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 健康检查

```bash
curl http://localhost:8000/health
# 应返回: {"status": "ok"}
```