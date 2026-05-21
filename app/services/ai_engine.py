"""AI 引擎 - DeepSeek API 病历生成核心"""

import json
import time
import logging
import re
from typing import Any

from openai import AsyncOpenAI

from app.config import settings
from app.services.cache import ai_cache_get, ai_cache_set

logger = logging.getLogger(__name__)


class AIEngine:
    """通过 DeepSeek API 驱动病历生成、诊断分析和病情预警"""

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self.model = settings.deepseek_model

    async def _call_ai(
        self, system_prompt: str, user_prompt: str,
        cache_type: str = "", cache_kwargs: dict | None = None,
    ) -> dict[str, Any]:
        """通用 AI 调用，强制返回 JSON，附带用量元数据。支持 Redis 缓存"""
        # 1. 命中缓存
        if cache_type:
            try:
                cached = await ai_cache_get(cache_type, **(cache_kwargs or {}))
                if cached:
                    cached["_meta"] = {"cached": True, "model": self.model}
                    return cached
            except Exception:
                pass

        t0 = time.time()
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=4096,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content
            duration_ms = int((time.time() - t0) * 1000)
            usage = response.usage
            logger.info(
                f"AI call success: model={self.model}, "
                f"tokens={usage.total_tokens if usage else '?'}, "
                f"duration={duration_ms}ms"
            )
            # 清理 AI 响应中可能的非法控制字符
            clean = content or "{}"
            clean = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', clean)
            result = json.loads(clean)

            # 2. 缓存结果（排除 _meta）
            if cache_type:
                try:
                    await ai_cache_set(cache_type, result, **(cache_kwargs or {}))
                except Exception:
                    pass

            # 附加用量元数据供 API 层写入 AILog
            result["_meta"] = {
                "model": self.model,
                "prompt": user_prompt,
                "system_prompt": system_prompt,
                "prompt_tokens": usage.prompt_tokens if usage else None,
                "completion_tokens": usage.completion_tokens if usage else None,
                "total_tokens": usage.total_tokens if usage else None,
                "duration_ms": duration_ms,
                "success": True,
            }
            return result
        except Exception as e:
            duration_ms = int((time.time() - t0) * 1000)
            logger.error(f"AI call failed: {e}", exc_info=True)
            return {
                "_meta": {
                    "model": self.model,
                    "prompt": user_prompt,
                    "system_prompt": system_prompt,
                    "duration_ms": duration_ms,
                    "success": False,
                    "error_message": str(e),
                }
            }


    # ─── 门急诊病历 ─────────────────────────────

    async def generate_emergency_record(
        self,
        chief_complaint: str,
        present_illness: str,
        past_history: str,
        physical_exam: str,
        exams: str | None = None,
        labs: str | None = None,
        patient_info: str = "",
    ) -> dict:
        """根据主诉、病史、查体自动生成门急诊病历"""

        system_prompt = """你是一位经验丰富的急诊科主任医师，擅长快速、精准地书写急诊病历。

任务：根据医生提供的主诉、病史、查体信息，生成一份完整的门急诊病历。

要求：
1. 主诉规范化：提炼为 "症状+时长" 的简洁格式
2. 现病史：按时间顺序整理，补充发病诱因、症状演变、诊治经过
3. 既往史：结构化呈现
4. 查体：格式化整理
5. 诊断：给出主要诊断 + 鉴别诊断（2-3个），每个诊断附 ICD-10 编码
6. 处置方案：用药建议 + 检查建议 + 医嘱
7. 收治建议：离院 / 留观 / 住院，说明理由
8. AI 预警：列出 24-72小时内可能的病情进展风险和应对措施
9. 全文 Markdown：将上述所有内容整合为一份规范的病历正文

以 JSON 格式返回，字段如下：
{
  "diagnosis": {
    "main": {"name": "主要诊断", "code": "ICD-10编码", "confidence": 0.0-1.0},
    "differential": [{"name": "鉴别诊断", "code": "编码", "reasoning": "鉴别依据"}]
  },
  "treatment": {
    "medications": ["药物1 用法", "药物2 用法"],
    "procedures": ["检查1", "操作1"],
    "advice": "医嘱建议全文"
  },
  "admission_status": "离院/留观/住院",
  "admission_reason": "收治理由",
  "content": "完整的 Markdown 病历正文（含所有章节）",
  "confidence": 0.0-1.0,
  "disease_analysis": "病情综合分析（2-3句）",
  "progression_risk": "病情进展风险评估",
  "warnings": [
    {"risk": "风险描述", "probability": "低/中/高", "timeframe": "24h/72h/1周", "suggestion": "应对建议"}
  ]
}
"""

        user_prompt = f"""患者信息：{patient_info}

【主诉】
{chief_complaint}

【现病史】
{present_illness}

【既往史】
{past_history}

【查体】
{physical_exam}"""

        if exams:
            user_prompt += f"""

【检查结果】
{exams}"""
        if labs:
            user_prompt += f"""

【检验结果】
{labs}"""

        user_prompt += """

请生成完整的门急诊病历。"""

        return await self._call_ai(
            system_prompt, user_prompt,
            cache_type="emergency",
            cache_kwargs={"patient_info": patient_info, "chief_complaint": chief_complaint},
        )


    # ─── 住院病历 + 首次病程 ───────────────────

    async def generate_inpatient_record(
        self,
        chief_complaint: str,
        present_illness: str,
        past_history: str,
        physical_exam: str,
        patient_info: str = "",
    ) -> dict:
        """生成住院病历和首次病程记录"""

        system_prompt = """你是一位资深住院医师，擅长书写规范的住院病历。

任务：根据入院信息，生成完整的住院病历（入院记录）和首次病程记录。

要求：
1. 住院病历含：一般项目、主诉、现病史、既往史、个人史、家族史、体格检查、辅助检查、初步诊断、诊疗计划
2. 首次病程记录：病例特点、拟诊讨论（诊断依据 + 鉴别诊断）、诊疗计划
3. 诊断含 ICD-10 编码
4. 对住院期间可能的病情进展做预警分析

以 JSON 返回：
{
  "diagnosis": {"main": {...}, "differential": [{...}]},
  "treatment": {"medications": [...], "procedures": [...], "advice": "..."},
  "content": "完整的 Markdown 正文（含住院病历 + 首次病程记录）",
  "confidence": 0.0-1.0,
  "disease_analysis": "...",
  "progression_risk": "...",
  "warnings": [{"risk": "...", "probability": "...", "timeframe": "...", "suggestion": "..."}],
  "first_course_content": "首次病程记录单独正文"
}
"""

        user_prompt = f"""患者：{patient_info}

【主诉】
{chief_complaint}

【现病史】
{present_illness}

【既往史】
{past_history}

【查体】
{physical_exam}

请生成住院病历和首次病程记录。"""

        return await self._call_ai(
            system_prompt, user_prompt,
            cache_type="inpatient",
            cache_kwargs={"patient_info": patient_info, "chief_complaint": chief_complaint},
        )


    # ─── 每日病程记录 ─────────────────────────

    async def generate_daily_progress(
        self,
        condition_change: str,
        inpatient_content: str,
        exams: str | None = None,
        labs: str | None = None,
        doctor_note: str = "",
        patient_info: str = "",
    ) -> dict:
        """生成每日病程记录"""

        system_prompt = """你是住院医师，负责书写规范的每日病程记录。

根据患者病情变化和新检查/检验结果，生成当日的病程记录。

格式要求：
1. 记录日期和时间
2. 患者一般情况（神志、精神、饮食、睡眠、大小便等）
3. 生命体征和重点查体
4. 病情变化及分析
5. 新检查/检验结果及临床意义
6. 目前诊断
7. 今日诊疗措施和明日计划
8. AI 病情预警（如有变化）

JSON 返回：
{
  "content": "完整的每日病程记录 Markdown",
  "diagnosis": {"main": {...}, "differential": [{...}]},
  "condition_assessment": "病情评估（好转/稳定/恶化）",
  "confidence": 0.0-1.0,
  "warnings": [{"risk": "...", "probability": "...", "timeframe": "...", "suggestion": "..."}]
}
"""

        user_prompt = f"""患者：{patient_info}

【入院记录摘要】
{inpatient_content[:2000]}

【今日病情变化】
{condition_change}

【医生补充说明】
{doctor_note}"""

        if exams:
            user_prompt += f"""

【新检查结果】
{exams}"""
        if labs:
            user_prompt += f"""

【新检验结果】
{labs}"""

        user_prompt += """

请生成今日病程记录。"""

        return await self._call_ai(
            system_prompt, user_prompt,
            cache_type="daily_progress",
            cache_kwargs={"patient_info": patient_info, "condition_change": condition_change},
        )


    # ─── 抢救记录 ─────────────────────────────

    async def generate_rescue_record(
        self,
        condition: str,
        measures: str,
        result_text: str,
        rescue_start: str,
        rescue_end: str | None,
        patient_info: str = "",
    ) -> dict:
        """生成抢救记录"""

        system_prompt = """你是急诊/ICU 医师，负责书写抢救记录。

要求：
1. 抢救开始和结束时间精确到分钟
2. 抢救前病情和生命体征
3. 抢救措施按时间顺序排列
4. 用药（药名、剂量、途径、时间）
5. 抢救结果和患者转归
6. 参与抢救人员（留空由医生补充）

JSON 返回：
{
  "content": "完整的抢救记录 Markdown",
  "confidence": 0.0-1.0
}
"""

        end_info = f"结束时间：{rescue_end}" if rescue_end else "结束时间：（请补充）"

        user_prompt = f"""患者：{patient_info}

抢救开始时间：{rescue_start}
{end_info}

【抢救前病情】
{condition}

【抢救措施】
{measures}

【抢救结果】
{result_text}

请生成抢救记录。"""

        return await self._call_ai(
            system_prompt, user_prompt,
            cache_type="rescue",
            cache_kwargs={"patient_info": patient_info, "condition": condition},
        )


    # ─── 出院小结 ──────────────────────────────

    async def generate_discharge_summary(
        self,
        inpatient_content: str,
        daily_progresses: str = "",
        condition: str = "",
        patient_info: str = "",
    ) -> dict:
        """生成出院小结"""

        system_prompt = """你是住院医师，负责书写规范的出院小结。

任务：根据住院记录和病程记录，生成完整的出院小结。

要求：
1. 入院日期和出院日期
2. 入院情况（主诉、现病史、既往史摘要）
3. 入院诊断
4. 诊疗经过（按时间线总结关键治疗措施和病情变化）
5. 出院诊断（主要诊断 + 其他诊断，附 ICD-10 编码）
6. 出院情况（出院时一般情况、查体、生命体征）
7. 出院医嘱（用药、复诊、康复指导、饮食建议）
8. 治疗结果：治愈/好转/未愈/死亡/其他

JSON 返回：
{
  "content": "完整的出院小结 Markdown",
  "diagnosis": {
    "admission": {"main": {...}, "others": [{...}]},
    "discharge": {"main": {...}, "others": [{...}]}
  },
  "treatment_summary": "诊疗经过摘要",
  "discharge_instructions": {
    "medications": ["用药1", "用药2"],
    "follow_up": "复诊建议",
    "rehabilitation": "康复指导",
    "diet": "饮食建议"
  },
  "treatment_result": "治愈/好转/未愈/死亡/其他",
  "confidence": 0.0-1.0
}
"""

        user_prompt = f"""患者：{patient_info}

【住院病历摘要】
{inpatient_content[:3000]}

【病程记录摘要】
{daily_progresses[:3000]}

【出院时情况】
{condition}

请生成出院小结。"""

        return await self._call_ai(
            system_prompt, user_prompt,
            cache_type="discharge_summary",
            cache_kwargs={"patient_info": patient_info, "condition": condition},
        )


    # ─── AI 诊断分析（独立调用） ─────────────

    async def analyze_diagnosis(
        self,
        chief_complaint: str,
        present_illness: str,
        physical_exam: str,
        exams: str = "",
        labs: str = "",
        patient_info: str = "",
    ) -> dict:
        """独立诊断分析，帮助医生精准诊断"""

        system_prompt = """你是资深临床诊断专家，专精于疑难杂症的诊断分析。

根据患者信息，给出：
1. 最可能的诊断（按概率排序TOP3）
2. 必须排除的危重病
3. 诊断依据分析
4. 确诊所需的进一步检查
5. 当前应警惕的病情恶化信号

JSON 格式返回：
{
  "top_diagnoses": [
    {"name": "诊断名", "code": "ICD-10", "probability": 0.0-1.0, "evidence": ["依据1", "依据2"]}
  ],
  "must_exclude": [{"name": "危重病名", "reason": "排除理由", "urgency": "紧急/常规"}],
  "diagnostic_reasoning": "综合诊断推理过程",
  "recommended_exams": ["建议检查1", "建议检查2"],
  "warning_signs": ["恶化信号1", "恶化信号2"],
  "confidence": 0.0-1.0
}
"""

        user_prompt = f"""患者：{patient_info}

主诉：{chief_complaint}
现病史：{present_illness}
查体：{physical_exam}
检查：{exams}
检验：{labs}

请进行诊断分析。"""

        return await self._call_ai(
            system_prompt, user_prompt,
            cache_type="diagnosis",
            cache_kwargs={"patient_info": patient_info, "chief_complaint": chief_complaint},
        )


# ─── 依赖注入 ─────────────────────────────────

_ai_engine: AIEngine | None = None


def get_ai_engine() -> AIEngine:
    global _ai_engine
    if _ai_engine is None:
        _ai_engine = AIEngine()
    return _ai_engine
