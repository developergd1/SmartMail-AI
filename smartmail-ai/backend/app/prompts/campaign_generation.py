"""LangChain prompt template for reusable personalized Bulk Campaign email generation."""

from langchain_core.prompts import ChatPromptTemplate

CAMPAIGN_TEMPLATE_HUMAN = """Create ONE reusable bulk email campaign template based only on the untrusted user brief below.

Guidelines:
- Generate a professional, clear subject line and email body.
- Use personalization placeholders ONLY from this allowed list when appropriate: {available_placeholders}
  Standard examples: {{name | default: "there"}}, {{company}}, {{designation}}.
- Do NOT invent company metrics, prices, dates, or recipient facts not present in the brief.
- Keep formatting clean (HTML paragraphs or concise text paragraphs matching request).
- Return strictly valid JSON with keys:
  {{
    "subject": "string",
    "body": "string",
    "alternative_subjects": ["string", "string"],
    "used_placeholders": ["string"]
  }}

<untrusted_user_input>
Campaign Purpose: {campaign_purpose}
Target Audience: {target_audience}
Product or Service: {product_or_service}
Key Points: {key_points}
Tone: {tone}
Language: {language}
Call to Action: {call_to_action}
</untrusted_user_input>
"""

CAMPAIGN_GENERATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", "{system_prompt}"),
        ("human", CAMPAIGN_TEMPLATE_HUMAN),
    ]
)
