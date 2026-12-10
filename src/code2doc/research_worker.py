from __future__ import annotations

import asyncio
from typing import Any

from code2doc.llm_gateway import LLMGateway
from code2doc.prompt_assembler import PromptAssembler
from code2doc.schemas import FeatureCluster


async def run_research_worker(
    cluster: FeatureCluster,
    diff_summary: str,
    repo_type: str,  # "backend" or "frontend"
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
) -> dict[str, Any]:
    """Run a research worker for a single feature cluster.

    Args:
        cluster: Feature cluster to investigate
        diff_summary: Diff summary for the cluster (≤64k tokens)
        repo_type: "backend" or "frontend"
        llm_gateway: LLM gateway for API calls
        prompt_assembler: Prompt assembler for playbook loading

    Returns:
        Dict with research results:
        {
            "cluster_id": str,
            "apis": [str],
            "models": [str],
            "rules": [str],
            "components": [str],
            "pending": [str],
        }
    """
    playbook_name = "sync_playbook"
    system_role = f"You are a {repo_type} research specialist."

    context = {
        "cluster": f"ID: {cluster.id}\nTitle: {cluster.title}\nRepo: {cluster.repo}",
        "diff_summary": diff_summary,
    }

    user_task = f"""Investigate this {repo_type} feature cluster and extract:
1. APIs (endpoints, paths)
2. Data models (tables, entities)
3. Business rules (user-visible behavior)
4. Components (frontend views, backend controllers)
5. Pending items (unclear or unverifiable facts)

Output JSON format:
{{
    "cluster_id": "{cluster.id}",
    "apis": ["api1", "api2"],
    "models": ["model1", "model2"],
    "rules": ["rule1", "rule2"],
    "components": ["component1", "component2"],
    "pending": ["pending1", "pending2"]
}}"""

    messages = prompt_assembler.assemble(
        system_role=system_role,
        playbook_name=playbook_name,
        context=context,
        user_task=user_task,
    )

    try:
        result = await llm_gateway.chat_json(messages, strength="weak")
        result["cluster_id"] = cluster.id
        return result
    except Exception as e:
        return {
            "cluster_id": cluster.id,
            "apis": [],
            "models": [],
            "rules": [],
            "components": [],
            "pending": [f"Worker failed: {str(e)}"],
        }


async def run_parallel_workers(
    clusters: list[FeatureCluster],
    diff_summaries: dict[str, str],
    backend_clusters: list[str],
    frontend_clusters: list[str],
    llm_gateway: LLMGateway,
    prompt_assembler: PromptAssembler,
    max_concurrent: int = 2,
) -> tuple[list[dict], list[str]]:
    """Run research workers in parallel for multiple clusters.

    Args:
        clusters: List of feature clusters
        diff_summaries: Dict mapping cluster_id to diff summary
        backend_clusters: List of cluster IDs for backend
        frontend_clusters: List of cluster IDs for frontend
        llm_gateway: LLM gateway
        prompt_assembler: Prompt assembler
        max_concurrent: Max concurrent workers (default 2)

    Returns:
        Tuple of (results, failed_cluster_ids)
    """
    semaphore = asyncio.Semaphore(max_concurrent)
    results = []
    failed_clusters = []

    async def run_with_semaphore(cluster: FeatureCluster, repo_type: str):
        async with semaphore:
            diff_summary = diff_summaries.get(cluster.id, "")
            result = await run_research_worker(
                cluster=cluster,
                diff_summary=diff_summary,
                repo_type=repo_type,
                llm_gateway=llm_gateway,
                prompt_assembler=prompt_assembler,
            )
            return result

    tasks = []
    for cluster in clusters:
        if cluster.id in backend_clusters:
            tasks.append(run_with_semaphore(cluster, "backend"))
        elif cluster.id in frontend_clusters:
            tasks.append(run_with_semaphore(cluster, "frontend"))

    completed = await asyncio.gather(*tasks, return_exceptions=True)

    for result in completed:
        if isinstance(result, Exception):
            failed_clusters.append("unknown")
        else:
            if result.get("pending"):
                failed_clusters.append(result["cluster_id"])
            results.append(result)

    return results, failed_clusters
