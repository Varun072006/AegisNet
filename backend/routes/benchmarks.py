"""Benchmark routes."""

from fastapi import APIRouter, Depends
from auth import require_permission
from benchmarks import benchmark_all

router = APIRouter(prefix="/api/v1/benchmarks", tags=["benchmarks"])

@router.get("/")
async def get_benchmarks(api_key: str = Depends(require_permission("manage_models"))):
    """Run and return model benchmarks."""
    results = await benchmark_all()
    return results
