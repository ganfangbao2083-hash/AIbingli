"""Redis 缓存服务 — AI 结果缓存 + 会话令牌黑名单"""

import json
import hashlib
import logging
from typing import Any

import redis.asyncio as redis

from app.config import settings

logger = logging.getLogger(__name__)

# 全局 Redis 客户端（惰性初始化）
_redis_client: redis.Redis | None = None


async def get_redis() -> redis.Redis:
    """获取 Redis 客户端（惰性连接）"""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
        try:
            await _redis_client.ping()
            logger.info("Redis connected: %s", settings.redis_url)
        except Exception as e:
            logger.warning("Redis unavailable, cache disabled: %s", e)
            _redis_client = None
            raise
    return _redis_client


def _cache_key(prefix: str, **kwargs) -> str:
    """生成缓存键：prefix:md5(sorted_args)"""
    raw = json.dumps(kwargs, sort_keys=True, ensure_ascii=False, default=str)
    h = hashlib.md5(raw.encode()).hexdigest()
    return f"{prefix}:{h}"


async def ai_cache_get(call_type: str, **kwargs) -> dict | None:
    """尝试从缓存获取 AI 结果"""
    try:
        r = await get_redis()
        key = _cache_key(f"ai:{call_type}", **kwargs)
        cached = await r.get(key)
        if cached:
            logger.info("AI cache hit: %s", call_type)
            return json.loads(cached)
    except Exception:
        pass
    return None


async def ai_cache_set(call_type: str, result: dict, ttl: int = 3600, **kwargs) -> None:
    """缓存 AI 结果（默认 1 小时）"""
    try:
        r = await get_redis()
        key = _cache_key(f"ai:{call_type}", **kwargs)
        await r.setex(key, ttl, json.dumps(result, ensure_ascii=False, default=str))
        logger.info("AI cache set: %s, ttl=%ds", call_type, ttl)
    except Exception:
        pass


async def ai_cache_invalidate(patient_id: str | None = None) -> int:
    """清除指定患者的所有 AI 缓存"""
    try:
        r = await get_redis()
        pattern = f"ai:*{patient_id}*" if patient_id else "ai:*"
        keys = []
        async for key in r.scan_iter(match=pattern):
            keys.append(key)
        if keys:
            await r.delete(*keys)
        return len(keys)
    except Exception:
        return 0


# ─── 会话令牌黑名单（登出） ───

async def blacklist_token(token: str, expire_seconds: int) -> None:
    """将令牌加入黑名单（用于登出后失效）"""
    try:
        r = await get_redis()
        await r.setex(f"bl:{token}", expire_seconds, "1")
    except Exception:
        pass


async def is_token_blacklisted(token: str) -> bool:
    """检查令牌是否已被登出"""
    try:
        r = await get_redis()
        return await r.exists(f"bl:{token}") > 0
    except Exception:
        return False


# ─── 短信验证码（模拟） ───

async def sms_send_code(phone: str) -> str:
    """发送短信验证码（模拟：固定 666666），存储到 Redis 5 分钟有效"""
    code = "666666"  # 模拟环境固定验证码
    try:
        r = await get_redis()
        await r.setex(f"sms:{phone}", 300, code)
        logger.info("SMS code sent to %s: %s", phone, code)
    except Exception:
        pass
    return code


async def sms_verify_code(phone: str, code: str) -> bool:
    """验证短信验证码"""
    try:
        r = await get_redis()
        stored = await r.get(f"sms:{phone}")
        if stored and stored == code:
            await r.delete(f"sms:{phone}")
            return True
    except Exception:
        pass
    return False
