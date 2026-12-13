"""AI Gateway — core orchestrator that ties routing, adapters, metrics, and compliance together."""

import time
from typing import Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from router_engine import select_model, _classify_task, performance_tracker
from adapters import get_adapter
from observability import metrics
from compliance import log_request
from security_engine import security_engine
from quality_evaluator import quality_evaluator
from policy_engine import policy_engine
from config import settings


# Failover order
FAILOVER_CHAIN = ["local"]


async def _prepare_request(
    messages: List[Dict[str, str]],
    model_preference: Optional[str],
    routing_strategy: str,
    user_id: str,
    db: AsyncSession,
):
    """Shared pre-flight for streaming and non-streaming: security, routing, policy.

    Returns (messages, prompt_text, strategy, provider, model). The caller's
    message list is never mutated.
    """
    strategy = routing_strategy or settings.default_routing_strategy
    messages = [dict(m) for m in messages]
    prompt_text = messages[-1]["content"] if messages else ""

    # Check every message, not only the latest one.
    is_safe, reason, risk_score = security_engine.check_messages(messages)

    if not is_safe:
        await log_request(
            db=db,
            user_id=user_id,
            provider="system",
            model="security-engine-v3",
            routing_strategy=strategy,
            prompt=prompt_text,
            response="",
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            cost_usd=0,
            latency_ms=0,
            status="blocked",
            error_message=f"Risk: {risk_score} - {reason}",
        )
        raise ValueError(f"AegisNet v3 Security: {reason}")

    # Medium risk (PII): redact in every message before it reaches a provider or the log
    if risk_score >= 0.5:
        messages = security_engine.sanitize_messages(messages)
        prompt_text = messages[-1]["content"]

    provider, model = select_model(messages, strategy, model_preference)

    # Enterprise governance: policy engine
    policy_result = policy_engine.evaluate_policies(prompt_text)
    if policy_result["triggered"]:
        if policy_result["action"] == "restrict_to_local":
            provider = "local"
            if model_preference and not model_preference.startswith("local/"):
                model = None
        elif policy_result["action"] == "force_high_quality":
            strategy = "quality"
            provider, model = select_model(messages, strategy, model_preference)

    return messages, prompt_text, strategy, provider, model


async def process_chat(
    messages: List[Dict[str, str]],
    model_preference: Optional[str],
    routing_strategy: str,
    user_id: str,
    max_tokens: int,
    temperature: float,
    db: AsyncSession,
) -> Dict:
    """
    Main gateway function:
    1. Security + routing + policy.
    2. Call the adapter, failing over on error.
    3. Evaluate quality; if poor, try the next provider but keep the best
       response seen so a weak answer is returned rather than an error.
    4. Record metrics + compliance log.
    """
    messages, prompt_text, strategy, provider, model = await _prepare_request(
        messages, model_preference, routing_strategy, user_id, db
    )

    sequence = _failover_sequence(provider)
    last_error = None
    fallback = None  # best low-quality response, used if nothing better turns up

    for idx, attempt_provider in enumerate(sequence):
        try:
            adapter = get_adapter(attempt_provider)
            attempt_model = (model if attempt_provider == provider else None) or adapter.default_model

            start = time.perf_counter()
            result = await adapter.chat(
                messages=messages,
                model=attempt_model,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            latency_ms = (time.perf_counter() - start) * 1000

            cost = adapter.estimate_cost(
                result["input_tokens"], result["output_tokens"], result["model"]
            )

            metrics.record(
                provider=attempt_provider,
                model=result["model"],
                input_tokens=result["input_tokens"],
                output_tokens=result["output_tokens"],
                cost_usd=cost,
                latency_ms=latency_ms,
                success=True,
            )
            performance_tracker.record_performance(result["model"], latency_ms, True)

            # Quality evaluation (self-healing)
            task_type = _classify_task(prompt_text)
            quality = quality_evaluator.evaluate(result["content"], task_context=task_type)

            candidate = (attempt_provider, result, cost, latency_ms, quality["score"])
            has_more = idx < len(sequence) - 1
            if quality["should_retry"] and has_more:
                last_error = f"Quality low: {quality['reason']}"
                if fallback is None or candidate[4] > fallback[4]:
                    fallback = candidate
                continue

            # Accept this response unless an earlier one scored better
            if quality["should_retry"] and fallback is not None and fallback[4] > candidate[4]:
                candidate = fallback
            return await _finish(db, user_id, strategy, prompt_text, *candidate[:4])

        except Exception as e:
            last_error = str(e)
            metrics.record(
                provider=attempt_provider,
                model=model or "",
                input_tokens=0,
                output_tokens=0,
                cost_usd=0,
                latency_ms=0,
                success=False,
            )
            performance_tracker.record_performance(model or "", 0, False)
            continue

    if fallback is not None:
        return await _finish(db, user_id, strategy, prompt_text, *fallback[:4])

    await log_request(
        db=db,
        user_id=user_id,
        provider=provider,
        model=model or "",
        routing_strategy=strategy,
        prompt=prompt_text,
        response="",
        input_tokens=0,
        output_tokens=0,
        total_tokens=0,
        cost_usd=0,
        latency_ms=0,
        status="error",
        error_message=f"All providers failed. Last error: {last_error}",
    )

    raise RuntimeError(f"All AI providers failed. Last error: {last_error}")


async def _finish(db, user_id, strategy, prompt_text, provider, result, cost, latency_ms) -> Dict:
    """Write the audit log and build the unified response."""
    await log_request(
        db=db,
        user_id=user_id,
        provider=provider,
        model=result["model"],
        routing_strategy=strategy,
        prompt=prompt_text,
        response=result["content"],
        input_tokens=result["input_tokens"],
        output_tokens=result["output_tokens"],
        total_tokens=result["total_tokens"],
        cost_usd=cost,
        latency_ms=latency_ms,
        status="success",
    )
    return {
        "content": result["content"],
        "metadata": {
            "provider": provider,
            "model": result["model"],
            "routing_strategy": strategy,
            "input_tokens": result["input_tokens"],
            "output_tokens": result["output_tokens"],
            "total_tokens": result["total_tokens"],
            "cost_usd": round(cost, 6),
            "latency_ms": round(latency_ms, 2),
        },
    }


async def process_chat_stream(
    messages: List[Dict[str, str]],
    model_preference: Optional[str],
    routing_strategy: str,
    user_id: str,
    max_tokens: int,
    temperature: float,
    db: AsyncSession,
):
    """Streaming version of process_chat.

    Shares security, routing and policy with the non-streaming path, fails over
    to the next provider if a provider errors before sending any output, and
    writes the audit log when the stream ends.
    """
    messages, prompt_text, strategy, provider, model = await _prepare_request(
        messages, model_preference, routing_strategy, user_id, db
    )

    last_error = None
    for attempt_provider in _failover_sequence(provider):
        adapter = get_adapter(attempt_provider)
        attempt_model = (model if attempt_provider == provider else None) or adapter.default_model
        parts: List[str] = []
        start = time.perf_counter()
        try:
            async for chunk in adapter.chat_stream(
                messages=messages,
                model=attempt_model,
                max_tokens=max_tokens,
                temperature=temperature,
            ):
                parts.append(chunk)
                yield chunk
        except Exception as e:
            last_error = str(e)
            performance_tracker.record_performance(attempt_model, 0, False)
            if parts:
                # Output already sent; cannot switch providers mid-stream.
                await _log_stream(db, user_id, attempt_provider, attempt_model, strategy,
                                  prompt_text, "".join(parts), start, "error", last_error)
                raise
            continue

        latency_ms = (time.perf_counter() - start) * 1000
        performance_tracker.record_performance(attempt_model, latency_ms, True)
        await _log_stream(db, user_id, attempt_provider, attempt_model, strategy,
                          prompt_text, "".join(parts), start, "success", None)
        return

    raise RuntimeError(f"All AI providers failed. Last error: {last_error}")


async def _log_stream(db, user_id, provider, model, strategy, prompt_text, response, start, status, error):
    """Best-effort audit log for streams; token counts are approximate (chars/4)."""
    try:
        in_tok = max(len(prompt_text) // 4, 0)
        out_tok = max(len(response) // 4, 0)
        await log_request(
            db=db,
            user_id=user_id,
            provider=provider,
            model=model,
            routing_strategy=strategy,
            prompt=prompt_text,
            response=response,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=in_tok + out_tok,
            cost_usd=get_adapter(provider).estimate_cost(in_tok, out_tok, model),
            latency_ms=(time.perf_counter() - start) * 1000,
            status=status,
            error_message=error,
        )
    except Exception:
        pass  # never break the stream because logging failed


def _failover_sequence(primary: str) -> List[str]:
    """Return failover order."""
    sequence = [primary]
    for p in FAILOVER_CHAIN:
        if p != primary:
            sequence.append(p)
    return sequence
