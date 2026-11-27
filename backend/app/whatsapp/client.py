"""Official Meta WhatsApp Cloud API client (Graph API). No unofficial libraries, no scraping."""
import time

import httpx

from ..config import get_settings

_http: httpx.Client | None = None  # replaceable in tests


def http() -> httpx.Client:
    global _http
    if _http is None:
        _http = httpx.Client(timeout=20)
    return _http


def set_http(client: httpx.Client | None) -> None:
    global _http
    _http = client


class WhatsAppError(Exception):
    def __init__(self, message: str, retryable: bool = False, code: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.code = code


def _url(path: str) -> str:
    return f"https://graph.facebook.com/{get_settings().whatsapp_graph_version}/{path.lstrip('/')}"


def _error(r: httpx.Response) -> WhatsAppError:
    try:
        e = r.json().get("error", {})
        msg, code = e.get("message") or r.text[:200], e.get("code")
    except Exception:
        msg, code = r.text[:200], None
    # 131047 = outside the 24h customer-service window; 131026 = undeliverable; both are permanent for this message
    return WhatsAppError(f"Meta API {r.status_code}: {msg}", retryable=r.status_code == 429 or r.status_code >= 500, code=code)


def _request(method: str, path: str, token: str, **kw) -> dict:
    retries = get_settings().whatsapp_send_retries
    last: WhatsAppError | None = None
    for attempt in range(retries):
        try:
            r = http().request(method, _url(path), headers={"Authorization": f"Bearer {token}"}, **kw)
            if r.status_code < 300:
                return r.json()
            last = _error(r)
        except httpx.HTTPError as e:
            last = WhatsAppError(f"Network error: {type(e).__name__}", retryable=True)
        if not last.retryable:
            break
        if attempt < retries - 1:
            time.sleep(min(0.5 * 2 ** attempt, 4) if get_settings().env != "test" else 0)
    raise last  # type: ignore[misc]


def build_payload(to: str, msg_type: str, body: str = "", media: dict | None = None, template: dict | None = None) -> dict:
    p: dict = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to.lstrip("+"), "type": msg_type}
    if msg_type == "text":
        p["text"] = {"preview_url": False, "body": body[:4096]}
    elif msg_type in ("image", "document"):
        obj = {"link": (media or {})["link"]}
        if body:
            obj["caption"] = body[:1024]
        if msg_type == "document" and (media or {}).get("filename"):
            obj["filename"] = media["filename"]
        p[msg_type] = obj
    elif msg_type == "template":
        tpl = template or {}
        comp = [{"type": "body", "parameters": [{"type": "text", "text": str(x)} for x in tpl.get("params", [])]}] if tpl.get("params") else []
        p["template"] = {"name": tpl["name"], "language": {"code": tpl.get("language", "en")}, "components": comp}
    else:
        raise WhatsAppError(f"Unsupported outbound type: {msg_type}")
    return p


def send(phone_number_id: str, token: str, payload: dict) -> str:
    """Returns the WhatsApp message id (wamid). Raises WhatsAppError after retries are exhausted."""
    data = _request("POST", f"{phone_number_id}/messages", token, json=payload)
    try:
        return data["messages"][0]["id"]
    except (KeyError, IndexError):
        raise WhatsAppError("Meta API returned no message id")


def verify_number(phone_number_id: str, token: str) -> dict:
    return _request("GET", phone_number_id, token, params={"fields": "display_phone_number,verified_name,quality_rating"})


def list_templates(waba_id: str, token: str) -> list[dict]:
    data = _request("GET", f"{waba_id}/message_templates", token, params={"fields": "name,status,language,category", "limit": 100})
    return data.get("data", [])


def media_url(media_id: str, token: str) -> dict:
    return _request("GET", media_id, token)
