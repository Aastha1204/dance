"""The single WhatsApp template used for every event message (new event, reminders, demo).

Create it once in Meta Business Manager, language English, with exactly this body, then set WHATSAPP_EVENT_TEMPLATE
to its name. Until then the same text is shown in the simulator / WhatsApp outbox.
"""
from app.core.config import settings

TEMPLATE_BODY = "Piyush Academy reminder: {{1}} on {{2}} at {{3}}. Please be on time."


def event_whatsapp(title: str, when: str, place: str) -> dict:
    """Keyword arguments for notify()."""
    params = [" ".join(v.split()) or "-" for v in (title, when, place)]  # template parameters may not contain newlines
    text = TEMPLATE_BODY
    for i, v in enumerate(params, 1):
        text = text.replace("{{%d}}" % i, v)
    return {"whatsapp_text": text, "whatsapp_template": settings.WHATSAPP_EVENT_TEMPLATE, "whatsapp_params": params}
