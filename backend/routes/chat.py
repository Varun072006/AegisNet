import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from auth import AuthContext, effective_user_id, require_permission
from redis_utils import redis_client
from database import get_db
from schemas import ChatRequest, ChatResponse, ChatResponseMetadata
from gateway import process_chat, process_chat_stream
from security_engine import security_engine

router = APIRouter(prefix="/api/v1", tags=["chat"])


def _cache_key(request: ChatRequest, user_id: str) -> str:
    """Stable, collision-resistant cache key covering every input that shapes the answer."""
    payload = json.dumps(
        {
            "messages": [m.model_dump() for m in request.messages],
            "model": request.model,
            "strategy": request.routing_strategy,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "user": user_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return "cache:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


@router.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    auth: AuthContext = Depends(require_permission("chat"))
):
    """Streaming AI chat via SSE."""
    # Rate Limiting
    user_id = effective_user_id(auth, request.user_id)
    is_allowed = await redis_client.check_rate_limit(auth.name)
    if not is_allowed:
        raise HTTPException(status_code=429, detail="Too many requests.")

    messages = [{"role": m.role, "content": m.content} for m in request.messages]

    async def event_generator():
        try:
            async for chunk in process_chat_stream(
                messages=messages,
                model_preference=request.model,
                routing_strategy=request.routing_strategy or "auto",
                user_id=user_id,
                max_tokens=request.max_tokens or 1024,
                temperature=request.temperature or 0.7,
                db=db,
            ):
                yield f"data: {chunk}\n\n"
        except Exception as e:
            yield f"data: [ERROR] {str(e)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest, 
    db: AsyncSession = Depends(get_db),
    auth: AuthContext = Depends(require_permission("chat"))
):
    """Send a chat request through AegisNet's AI gateway."""
    # Rate Limiting
    user_id = effective_user_id(auth, request.user_id)
    is_allowed = await redis_client.check_rate_limit(auth.name)
    if not is_allowed:
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")

    # Cache: only serve hits for prompts that pass the security check, so a cached
    # answer can never bypass blocking. Misses and blocked prompts go through the gateway.
    cache_key = _cache_key(request, user_id)
    is_safe, _, _ = security_engine.check_messages(
        [{"role": m.role, "content": m.content} for m in request.messages]
    )
    if is_safe:
        cached_response = await redis_client.get_cache(cache_key)
        if cached_response:
            return ChatResponse(**json.loads(cached_response))

    try:
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        result = await process_chat(
            messages=messages,
            model_preference=request.model,
            routing_strategy=request.routing_strategy or "auto",
            user_id=user_id,
            max_tokens=request.max_tokens or 1024,
            temperature=request.temperature or 0.7,
            db=db,
        )

        response = ChatResponse(
            content=result["content"],
            metadata=ChatResponseMetadata(**result["metadata"]),
        )
        
        # Store in cache (1 hour)
        await redis_client.set_cache(cache_key, response.model_dump_json(), expire=3600)

        return response

    except ValueError as e:
        # Blocked by the security engine
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")
