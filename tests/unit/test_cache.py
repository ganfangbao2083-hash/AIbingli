"""缓存服务测试（Redis 不可用时 graceful degradation）"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock


class TestCacheKey:
    def test_cache_key_generates_deterministic_hash(self):
        from app.services.cache import _cache_key

        key1 = _cache_key("test", a=1, b=2)
        key2 = _cache_key("test", b=2, a=1)
        assert key1 == key2
        assert key1.startswith("test:")

    def test_cache_key_different_prefixes(self):
        from app.services.cache import _cache_key

        key1 = _cache_key("prefix1", x=1)
        key2 = _cache_key("prefix2", x=1)
        assert key1 != key2


class TestAiCacheGracefulDegradation:
    async def test_ai_cache_get_returns_none_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            result = await cache_module.ai_cache_get("test_call", patient_id="123")
            assert result is None

    async def test_ai_cache_set_swallows_exception_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            # Should not raise
            await cache_module.ai_cache_set("test_call", {"result": "ok"})


class TestSmsCode:
    async def test_sms_send_returns_code_even_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            code = await cache_module.sms_send_code("13900000001")
            assert code == "666666"

    async def test_sms_verify_returns_false_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            result = await cache_module.sms_verify_code("13900000001", "666666")
            assert result is False


class TestTokenBlacklist:
    async def test_blacklist_token_swallows_exception_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            await cache_module.blacklist_token("fake_token", 3600)
            # Should not raise

    async def test_is_token_blacklisted_returns_false_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            result = await cache_module.is_token_blacklisted("fake_token")
            assert result is False

    async def test_ai_cache_invalidate_returns_zero_when_redis_unavailable(self):
        from app.services import cache as cache_module

        with patch.object(cache_module, "get_redis", side_effect=Exception("Redis unavailable")):
            count = await cache_module.ai_cache_invalidate("patient123")
            assert count == 0