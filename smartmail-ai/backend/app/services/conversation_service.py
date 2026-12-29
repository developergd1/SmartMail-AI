"""Workspace-isolated MongoDB persistence for AI Email Assistant conversations."""

from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database

from app.core.activity import record_user_activity_event
from app.models.collections import AI_CONVERSATIONS_COLLECTION
from app.models.enums import EmailBodyType
from app.repositories.base import WorkspaceScopedRepository
from app.schemas.ai_assistant import (
    AiConversationDetail,
    AiConversationSummary,
    AiConversationTurn,
    AiEmailDraftData,
)
from app.utils.datetime import ensure_utc, utc_now

_MAX_TURNS_PER_CONVERSATION = 60


class ConversationService(WorkspaceScopedRepository):
    """Manages workspace- and user-scoped AI Assistant email drafting conversations."""

    collection_name = AI_CONVERSATIONS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    @staticmethod
    def _serialize_turn(raw: dict[str, Any]) -> AiConversationTurn:
        return AiConversationTurn(
            message_id=str(raw["message_id"]),
            role=raw["role"],
            action=raw["action"],
            prompt_text=str(raw["prompt_text"]),
            subject=raw.get("subject"),
            body=raw.get("body"),
            body_type=EmailBodyType(raw["body_type"]) if raw.get("body_type") else None,
            tone=raw.get("tone"),
            language=raw.get("language"),
            created_at=ensure_utc(raw["created_at"]),
        )

    @staticmethod
    def _serialize_summary(doc: dict[str, Any]) -> AiConversationSummary:
        messages = list(doc.get("messages") or [])
        last_body_type_raw = doc.get("last_body_type") or EmailBodyType.HTML.value
        return AiConversationSummary(
            conversation_id=str(doc["_id"]),
            title=str(doc.get("title") or "Untitled Email Draft"),
            last_subject=doc.get("last_subject"),
            last_body_type=EmailBodyType(last_body_type_raw),
            message_count=len(messages),
            created_at=ensure_utc(doc["created_at"]),
            updated_at=ensure_utc(doc["updated_at"]),
        )

    def append_turn(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        conversation_id: str | None,
        action: str,
        prompt_text: str,
        draft: AiEmailDraftData,
    ) -> tuple[str, str]:
        """Persist a user prompt + AI-generated email turn inside the caller's workspace."""
        now = utc_now()
        user_turn = {
            "message_id": str(uuid4()),
            "role": "user",
            "action": action,
            "prompt_text": prompt_text.strip()[:1000],
            "subject": None,
            "body": None,
            "body_type": None,
            "tone": draft.tone.value,
            "language": draft.language,
            "created_at": now,
        }
        assistant_msg_id = str(uuid4())
        assistant_turn = {
            "message_id": assistant_msg_id,
            "role": "assistant",
            "action": action,
            "prompt_text": draft.subject,
            "subject": draft.subject,
            "body": draft.body,
            "body_type": draft.body_type.value,
            "tone": draft.tone.value,
            "language": draft.language,
            "created_at": now,
        }

        existing = None
        if conversation_id:
            existing = self.find_one_in_workspace(
                workspace_id,
                {"_id": conversation_id, "owner_user_id": owner_user_id},
            )

        if existing is None:
            new_conv_id = str(uuid4())
            title = (draft.subject or prompt_text or "Email Draft").strip()[:80]
            self.collection.insert_one(
                self._scope_filter(
                    workspace_id,
                    {
                        "_id": new_conv_id,
                        "owner_user_id": owner_user_id,
                        "title": title,
                        "last_subject": draft.subject,
                        "last_body_type": draft.body_type.value,
                        "messages": [user_turn, assistant_turn],
                        "created_at": now,
                        "updated_at": now,
                    },
                )
            )
            record_user_activity_event(
                user_id=owner_user_id,
                workspace_id=workspace_id,
                activity_type=f"ai_{action}",
                description=f"Used AI Assistant ({action}) for '{title}'.",
                database=self._override_db,
            )
            return new_conv_id, assistant_msg_id

        updated_messages = [
            *list(existing.get("messages") or []),
            user_turn,
            assistant_turn,
        ][-_MAX_TURNS_PER_CONVERSATION:]

        self.update_one_in_workspace(
            workspace_id,
            {"_id": str(existing["_id"]), "owner_user_id": owner_user_id},
            {
                "$set": {
                    "last_subject": draft.subject,
                    "last_body_type": draft.body_type.value,
                    "messages": updated_messages,
                    "updated_at": now,
                }
            },
        )
        record_user_activity_event(
            user_id=owner_user_id,
            workspace_id=workspace_id,
            activity_type=f"ai_{action}",
            description=f"Used AI Assistant ({action}) for '{(draft.subject or 'Email Draft')[:80]}'.",
            database=self._override_db,
        )
        return str(existing["_id"]), assistant_msg_id

    def list_conversations(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        limit: int = 20,
    ) -> list[AiConversationSummary]:
        docs = self.find_many_in_workspace(
            workspace_id,
            {"owner_user_id": owner_user_id},
            sort=[("updated_at", DESCENDING)],
        )[:limit]
        return [self._serialize_summary(doc) for doc in docs]

    def get_conversation(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        conversation_id: str,
    ) -> AiConversationDetail:
        doc = self.find_one_in_workspace(
            workspace_id,
            {"_id": conversation_id, "owner_user_id": owner_user_id},
        )
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="AI Assistant conversation not found.",
            )
        summary = self._serialize_summary(doc)
        return AiConversationDetail(
            **summary.model_dump(),
            messages=[self._serialize_turn(item) for item in (doc.get("messages") or [])],
        )

    def delete_conversation(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        conversation_id: str,
    ) -> None:
        deleted = self.delete_one_in_workspace(
            workspace_id,
            {"_id": conversation_id, "owner_user_id": owner_user_id},
        )
        if deleted == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="AI Assistant conversation not found.",
            )
