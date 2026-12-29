"""RAG-powered AI Assistant orchestrating structured dataset tools, hybrid retrieval, research, and email generation."""

import re
from typing import Any

from pymongo.database import Database

from app.schemas.rag import (
    DatasetQueryRequest,
    DatasetQueryResponseData,
    EnrichmentRecordItem,
    RagAssistantChatRequest,
    RagAssistantChatResponseData,
    RagAssistantDraftTemplate,
    RetrievedChunkItem,
)
from app.services.context_augmentation_service import ContextAugmentationService
from app.services.dataset_analysis_service import DatasetAnalysisService
from app.services.gemini_service import GeminiService, GeminiServiceError
from app.services.personalization_service import extract_template_placeholders
from app.services.retriever_service import RetrieverService
from app.services.web_research_service import WebResearchService

_ROLE_PATTERN = re.compile(
    r"\b(hr manager|hr managers|recruiter|recruiters|director|directors|ceo|cto|manager|engineer|developer)\b",
    re.IGNORECASE,
)
_LOCATION_PATTERN = re.compile(
    r"\b(?:from|in|located in)\s+([A-Z][a-zA-Z]{2,24})\b",
)


def _classify_intent(message: str, *, has_dataset: bool, generate_flag: bool) -> str:
    lower = message.lower()
    if generate_flag or any(
        kw in lower for kw in ("write an email", "generate email", "create email", "draft email", "introduction email", "template", "prepare a")
    ):
        return "email_generation"
    if any(kw in lower for kw in ("research", "website", "enrich", "publicly available")):
        return "company_research"
    if has_dataset and any(
        kw in lower
        for kw in (
            "how many",
            "missing email",
            "group by",
            "companies",
            "industry",
            "hr manager",
            "director",
            "recruiter",
            "located in",
            "analyze",
            "recipients",
            "from ",
        )
    ):
        return "dataset_analysis"
    return "knowledge_qa"


def _extract_deterministic_dataset_query(message: str) -> DatasetQueryRequest:
    lower = message.lower()
    if "missing email" in lower:
        return DatasetQueryRequest(operation="missing_emails")
    if "group" in lower and "industry" in lower:
        return DatasetQueryRequest(operation="group_by_industry")
    if "group" in lower and ("location" in lower or "city" in lower):
        return DatasetQueryRequest(operation="group_by_location")
    if "how many companies" in lower or "list companies" in lower or "unique companies" in lower:
        return DatasetQueryRequest(operation="unique_companies")

    role_match = _ROLE_PATTERN.search(message)
    loc_match = _LOCATION_PATTERN.search(message)
    industry: str | None = None
    for known_ind in ("it", "finance", "healthcare", "saas", "marketing", "retail", "education"):
        if re.search(rf"\b{known_ind}\b", lower):
            industry = known_ind
            break

    designation: str | None = None
    if role_match:
        tok = role_match.group(1).strip()
        designation = tok[:-1] if tok.lower().endswith("s") else tok

    location = loc_match.group(1).strip() if loc_match else None
    if designation or location or industry:
        return DatasetQueryRequest(
            operation="filter",
            designation=designation,
            location=location,
            industry=industry,
        )
    return DatasetQueryRequest(operation="summary")


def _format_deterministic_answer(query_result: DatasetQueryResponseData) -> str:
    if query_result.operation == "summary":
        s = query_result.summary
        return (
            f"Dataset analysis (exact MongoDB counts): {s.get('total_rows', 0)} total rows, "
            f"{s.get('valid_rows', 0)} valid recipients, {s.get('invalid_rows', 0)} invalid, "
            f"{s.get('duplicate_rows', 0)} duplicates, {s.get('missing_email_rows', 0)} missing emails, "
            f"and {s.get('unique_companies', 0)} unique companies."
        )
    if query_result.operation == "group_by_industry":
        pairs = ", ".join(f"{k}: {v}" for k, v in query_result.groups.items()) or "None found"
        return f"Recipients grouped by industry (exact counts): {pairs}."
    if query_result.operation == "group_by_location":
        pairs = ", ".join(f"{k}: {v}" for k, v in query_result.groups.items()) or "None found"
        return f"Recipients grouped by location (exact counts): {pairs}."
    if query_result.operation == "unique_companies":
        preview = ", ".join(query_result.companies[:15]) or "None found"
        return f"Found {query_result.count} unique companies: {preview}."
    if query_result.operation == "missing_emails":
        return f"Found {query_result.count} row(s) with missing email addresses."
    names = [
        f"{r.name or r.email or 'Unknown'} ({r.company or '—'})"
        for r in query_result.recipients[:10]
    ]
    suffix = f" Examples: {', '.join(names)}." if names else ""
    return f"Found {query_result.count} matching recipient(s) in the dataset.{suffix}"


class RagAssistantService:
    """Central RAG assistant using allowlisted workspace-scoped tools and Gemini generation."""

    def __init__(
        self,
        database: Database | None = None,
        *,
        gemini_service: GeminiService | None = None,
    ) -> None:
        self.dataset_service = DatasetAnalysisService(database)
        self.retriever_service = RetrieverService(database)
        self.context_service = ContextAugmentationService()
        self.research_service = WebResearchService(database)
        self.gemini = gemini_service or GeminiService()

    def handle_chat(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: RagAssistantChatRequest,
    ) -> RagAssistantChatResponseData:
        intent = _classify_intent(
            payload.message,
            has_dataset=bool(payload.dataset_id),
            generate_flag=payload.generate_email_template,
        )
        tools_used: list[str] = []
        dataset_analysis: DatasetQueryResponseData | None = None
        retrieved_sources: list[RetrievedChunkItem] = []
        enrichment_results: list[EnrichmentRecordItem] = []
        email_template: RagAssistantDraftTemplate | None = None
        grounded_chars = 0
        model_name: str | None = None

        # Tool 1: Deterministic spreadsheet / recipient query
        if payload.dataset_id:
            ds_query = _extract_deterministic_dataset_query(payload.message)
            dataset_analysis = self.dataset_service.run_structured_query(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                dataset_id=payload.dataset_id,
                payload=ds_query,
            )
            tools_used.append(
                "filter_recipients" if ds_query.operation == "filter" else "analyze_spreadsheet"
            )

        # Tool 2: Hybrid RAG retrieval from workspace knowledge base
        retrieval = self.retriever_service.retrieve(
            workspace_id=workspace_id,
            query=payload.message,
            mode="hybrid",
            top_k=payload.top_k,
            document_ids=payload.document_ids,
        )
        if retrieval.results:
            retrieved_sources = retrieval.results
            tools_used.append("retrieve_knowledge")

        # Tool 3: Optional public company web research
        if payload.include_web_research and payload.dataset_id:
            enrichment_results = self.research_service.enrich_dataset_companies(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                dataset_id=payload.dataset_id,
                max_companies=5,
            )
            tools_used.append("research_companies")
        elif payload.dataset_id:
            enrichment_results = self.research_service.list_enrichments(
                workspace_id, dataset_id=payload.dataset_id
            )[:5]

        # Tool 4: Answer / Template Generation with Context Augmentation
        if intent == "email_generation":
            tools_used.append("generate_email_template")
            task_instr = (
                f"Generate a reusable personalized campaign email template in {payload.language} "
                f"with a {payload.tone} tone and format={payload.body_format.value}. "
                "Use placeholders like {{name}}, {{company}}, {{designation}}, {{industry}}, {{location}}, "
                "and {{company_summary | default: \"\"}} where supported by the data. "
                "Respond ONLY as a valid JSON object with keys: "
                '{"answer": "brief explanation", "subject_template": "...", "body_template": "..."}.'
            )
            ds_summary = (
                dataset_analysis.summary
                if dataset_analysis and dataset_analysis.summary
                else (
                    {"matching_recipients": dataset_analysis.count, "operation": dataset_analysis.operation}
                    if dataset_analysis
                    else None
                )
            )
            messages, grounded_chars = self.context_service.build_messages(
                user_query=payload.message,
                chunks=retrieved_sources,
                dataset_summary=ds_summary,
                enrichments=enrichment_results,
                task_instructions=task_instr,
            )
            try:
                parsed = self.gemini.invoke_structured_json(messages)
                model_name = self.gemini.get_active_model()
                subj = str(parsed.get("subject_template") or "Introduction for {{company}}").strip()
                body = str(parsed.get("body_template") or "").strip()
                answer_text = str(
                    parsed.get("answer")
                    or "Generated a personalized campaign template. Review recipients and confirm before sending."
                ).strip()
                used = extract_template_placeholders(f"{subj}\n{body}")
                email_template = RagAssistantDraftTemplate(
                    subject_template=subj,
                    body_template=body,
                    body_format=payload.body_format,
                    used_placeholders=used,
                )
            except GeminiServiceError as exc:
                answer_text = f"Unable to generate email template with Gemini right now: {exc}"
            return RagAssistantChatResponseData(
                answer=answer_text,
                intent=intent,
                tools_used=tools_used,
                dataset_analysis=dataset_analysis,
                retrieved_sources=retrieved_sources,
                enrichment_results=enrichment_results,
                email_template=email_template,
                requires_confirmation=True,
                model=model_name,
                grounded_context_chars=grounded_chars,
            )

        # Pure dataset analysis answers use deterministic counts directly
        if dataset_analysis is not None and intent == "dataset_analysis" and not retrieved_sources:
            det_answer = _format_deterministic_answer(dataset_analysis)
            return RagAssistantChatResponseData(
                answer=det_answer,
                intent=intent,
                tools_used=tools_used,
                dataset_analysis=dataset_analysis,
                retrieved_sources=retrieved_sources,
                enrichment_results=enrichment_results,
                requires_confirmation=False,
                model="deterministic_mongodb",
                grounded_context_chars=0,
            )

        ds_summary_obj: dict[str, Any] | None = None
        if dataset_analysis is not None:
            ds_summary_obj = dataset_analysis.summary or {
                "operation": dataset_analysis.operation,
                "count": dataset_analysis.count,
                "groups": dataset_analysis.groups,
            }

        messages, grounded_chars = self.context_service.build_messages(
            user_query=payload.message,
            chunks=retrieved_sources,
            dataset_summary=ds_summary_obj,
            enrichments=enrichment_results,
            task_instructions=(
                "Answer the user's question accurately using only the provided context and dataset summary. "
                "If relevant context is not present, clearly state that it was not found in the uploaded sources."
            ),
        )
        try:
            answer_text = self.gemini.invoke_messages(messages)
            model_name = self.gemini.get_active_model()
        except GeminiServiceError:
            if dataset_analysis is not None:
                answer_text = _format_deterministic_answer(dataset_analysis)
                model_name = "deterministic_mongodb"
            elif retrieved_sources:
                answer_text = (
                    "Found relevant context in your workspace knowledge base:\n\n"
                    + "\n\n".join(
                        f"- [{s.source_filename}] {s.content[:260]}"
                        for s in retrieved_sources[:3]
                    )
                )
                model_name = "retrieval_only"
            else:
                answer_text = (
                    "No matching information was found in your uploaded knowledge base or dataset, "
                    "and Gemini is currently unavailable."
                )

        return RagAssistantChatResponseData(
            answer=answer_text,
            intent=intent,
            tools_used=tools_used,
            dataset_analysis=dataset_analysis,
            retrieved_sources=retrieved_sources,
            enrichment_results=enrichment_results,
            email_template=email_template,
            requires_confirmation=False,
            model=model_name,
            grounded_context_chars=grounded_chars,
        )
