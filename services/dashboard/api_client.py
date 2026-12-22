from __future__ import annotations
import os
import httpx
from typing import Any, Dict, List, Optional
from shared.logging import get_logger

logger = get_logger("dashboard.api_client")

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000/api/v1")


def get_base_url() -> str:
    return API_BASE_URL


def check_health() -> bool:
    base = API_BASE_URL.rstrip('/')
    # Get origin (e.g. http://localhost:8000)
    parts = base.split('/')
    origin = "/".join(parts[:3]) if len(parts) >= 3 else base
    
    endpoints = [
        f"{origin}/health",
        f"{base}/health",
        f"{base}/healthz"
    ]
    for url in endpoints:
        try:
            res = httpx.get(url, timeout=2.0)
            if res.status_code == 200:
                return True
        except Exception as e:
            logger.warning("health_check.failed_endpoint", url=url, error=str(e))
    return False


async def upload_paper(filename: str, content: bytes) -> Dict[str, Any]:
    # Upload single PDF file using multipart form data
    url = f"{API_BASE_URL}/papers/upload"
    async with httpx.AsyncClient(timeout=30.0) as client:
        files = {"file": (filename, content, "application/pdf")}
        res = await client.post(url, files=files)
        res.raise_for_status()
        return res.json()



async def get_job_status(job_id: str) -> Dict[str, Any]:
    url = f"{API_BASE_URL}/jobs/{job_id}"
    async with httpx.AsyncClient(timeout=5.0) as client:
        res = await client.get(url)
        res.raise_for_status()
        return res.json()


async def fetch_openalex(query: str, max_results: int = 10) -> Dict[str, Any]:
    url = f"{API_BASE_URL}/papers/fetch/openalex"
    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.post(url, json={"query": query, "limit": max_results})
        res.raise_for_status()
        return res.json()


async def fetch_arxiv(query: str, max_results: int = 10) -> Dict[str, Any]:
    url = f"{API_BASE_URL}/papers/fetch/arxiv"
    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.post(url, json={"query": query, "limit": max_results})
        res.raise_for_status()
        return res.json()


async def list_papers() -> List[Dict[str, Any]]:
    url = f"{API_BASE_URL}/papers"
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        # The list paper route returns {"data": [...]} usually
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data


async def delete_paper(paper_id: str) -> bool:
    url = f"{API_BASE_URL}/papers/{paper_id}"
    async with httpx.AsyncClient(timeout=5.0) as client:
        res = await client.delete(url)
        return res.status_code in (200, 204)


async def search(search_type: str, query: str, alpha: float = 0.5, limit: int = 10) -> Dict[str, Any]:
    # search_type is: Semantic, Keyword, or Hybrid
    t = search_type.lower()
    url = f"{API_BASE_URL}/search/{t}"
    
    payload: Dict[str, Any] = {
        "query": query,
        "limit": limit,
        "top_k": limit
    }
    if t == "hybrid":
        payload["alpha"] = alpha
        
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.post(url, json=payload)
        res.raise_for_status()
        return res.json()



async def get_citations() -> Dict[str, Any]:
    url = f"{API_BASE_URL}/analysis/citations"
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.get(url)
        res.raise_for_status()
        return res.json()


async def get_themes(refit: bool = False) -> Dict[str, Any]:
    url = f"{API_BASE_URL}/analysis/themes"
    params = {"refit": str(refit).lower()}
    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.get(url, params=params)
        res.raise_for_status()
        return res.json()


async def get_trends() -> Dict[str, Any]:
    url = f"{API_BASE_URL}/analysis/trends"
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.get(url)
        res.raise_for_status()
        return res.json()


async def get_gaps() -> Dict[str, Any]:
    url = f"{API_BASE_URL}/analysis/gaps"
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.get(url)
        res.raise_for_status()
        return res.json()


async def generate_review(query: str, sections: list[str], limit: int = 50, title: str = "") -> Dict[str, Any]:
    url = f"{API_BASE_URL}/reviews/generate"
    payload = {
        "query": query,
        "sections": sections,
        "limit": limit,
        "title": title or None
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.post(url, json=payload)
        res.raise_for_status()
        return res.json()


async def list_reviews() -> List[Dict[str, Any]]:
    url = f"{API_BASE_URL}/reviews"
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data
