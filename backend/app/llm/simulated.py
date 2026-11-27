"""Rule-based stand-in for an LLM, used when no API key is configured (development / demo / tests).

It implements the same LLMProvider interface and drives the SAME tools as a real model, so the complete
product flow can be exercised offline. It is deliberately labelled "simulated" everywhere in the UI and
usage records; it is not a language model and only understands the intents coded below."""
import re
import uuid
from datetime import datetime

from ..agent.lang import (find_location, fmt_price, parse_bhk, parse_budget, parse_date, parse_listing_type,
                          parse_ordinal, parse_time, t, T)
from .base import LLMResponse, ToolCall

HUMAN = re.compile(r"\b(human|real person|agent|representative|staff|manager|customer care|call me|callback|call back|"
                   r"aal kitta|yaaravadhu|pesanum|complaint)\b|மனிதர்|பிரதிநிதி|மேலாளர்|புகார்|பேச வேண்டும்", re.I)
YES = re.compile(r"^\W*(yes|yeah|yep|ya|ok|okay|confirm|confirmed|sure|done|aama|aamam|sari|seri|ஆமா|ஆம்|சரி|"
                 r"book pannunga|confirm pannunga|pannunga|pannidunga)\b", re.I)
NO = re.compile(r"^\W*(no|nope|cancel|venam|vendam|venda|illa|வேண்டாம்|இல்லை)\b", re.I)
BOOK = re.compile(r"\b(site visit|visit|appointment|book|schedule|slot|slots|paakanum|pakkanum|paarkanum|pakanum|neril|"
                  r"varalama|vara mudiyuma)\b|நேரில்|பார்க்க|பார்வையிட|வரலாமா", re.I)
PROP = re.compile(r"\b(property|properties|house|home|flat|flats|apartment|apartments|villa|plot|veedu|bhk|listing|listings)\b|"
                  r"வீடு|வீடுகள்|அபார்ட்மென்ட்|சொத்து|மனை", re.I)
WANT = re.compile(r"\b(looking|look|need|want|search|searching|show|find|available|options?|buy|rent|irukka|iruka|venum|vendum|"
                  r"kaatunga|thedren|paakren)\b|வேண்டும்|இருக்கா|உள்ளதா|காட்டுங்கள்|தேடுகிறேன்", re.I)
PHOTO = re.compile(r"\b(photo|photos|image|images|pic|pics|picture|pictures)\b|புகைப்பட|படம்|படங்கள்", re.I)
GREET = re.compile(r"^\W*(hi|hii|hello|hey|vanakkam|vanakam|good (morning|afternoon|evening)|namaste)\b|^\W*வணக்கம்", re.I)
THANKS = re.compile(r"\b(thanks|thank you|thx|nandri|romba nandri)\b|நன்றி", re.I)
CODE = re.compile(r"\b([A-Za-z]{1,4}-\d{2,6})\b")
NAME_PAT = re.compile(r"(?:my name is|i am|i'm|this is|en peru|en per|naan|என் பெயர்|நான்)\s+([^\d,.!?]{2,40})", re.I)


def _call(name: str, **args) -> ToolCall:
    return ToolCall(uuid.uuid4().hex[:12], name, {k: v for k, v in args.items() if v is not None})


def _extract_name(text: str) -> str | None:
    m = NAME_PAT.search(text)
    raw = m.group(1) if m else text
    raw = re.sub(r"\b(sir|madam|anna|akka|here|speaking)\b", "", raw, flags=re.I).strip(" .,!-")
    words = raw.split()
    if 1 <= len(words) <= 4 and all(re.fullmatch(r"[^\W\d_]+\.?", w) for w in words):
        return " ".join(w if re.search(r"[஀-௿]", w) else w.capitalize() for w in words)
    return None


class SimulatedProvider:
    name = "simulated"
    model = "rule-based-v1"
    simulated = True

    def generate(self, system: str, messages: list[dict], tools: list[dict], context: dict) -> LLMResponse:
        names = {x["name"] for x in tools}
        idx = max(i for i, m in enumerate(messages) if m["role"] == "user")
        text = messages[idx]["content"]
        results = [(m["name"], m["content"]) for m in messages[idx + 1:] if m["role"] == "tool"]
        out = self._compose(text, results, context, names) if results else self._decide(text, context, names)
        resp = LLMResponse(text=out, tool_calls=[]) if isinstance(out, str) else LLMResponse(tool_calls=out)
        resp.input_tokens = (len(system) + sum(len(str(m.get("content", ""))) for m in messages)) // 4
        resp.output_tokens = len(resp.text) // 4 + 12 * len(resp.tool_calls)
        return resp

    # ---------------------------------------------------------------- decide
    def _decide(self, text: str, c: dict, names: set) -> str | list[ToolCall]:
        lang, state = c["lang"], c["state"]
        today = c["now"].date()

        if HUMAN.search(text):
            return [_call("escalate_to_human", reason=f"Customer asked for a person: {text[:200]}")] if "escalate_to_human" in names \
                else t("unknown", lang)

        pending = state.get("pending_booking")
        if pending and "book_appointment" in names:
            if YES.search(text):
                return [_call("book_appointment", starts_at=pending["starts_at"], property_code=pending.get("property_code"), confirm=True)]
            if NO.search(text):
                state.pop("pending_booking", None)
                return t("booking_cancelled", lang)

        if state.get("awaiting") == "name" and state.get("pending_slot") and "book_appointment" in names:
            name = _extract_name(text)
            if name:
                return [_call("book_appointment", starts_at=state["pending_slot"], customer_name=name, confirm=False)]

        code_m = CODE.search(text)
        ordinal = parse_ordinal(text)
        last = state.get("last_results") or []
        code = code_m.group(1).upper() if code_m else (last[ordinal - 1] if ordinal and 0 < ordinal <= len(last) else None)
        wants_time, wants_day = parse_time(text), parse_date(text, today)
        booking = bool(BOOK.search(text)) or bool(wants_time and (wants_day or state.get("offered_slots")))
        if code and not booking:
            calls = [_call("get_property_details", property_code=code)] if "get_property_details" in names else []
            if "send_property_images" in names:
                calls.append(_call("send_property_images", property_code=code))
            return calls or t("unknown", lang)
        if ordinal and not last and not booking and re.fullmatch(r"\W*\d\W*", text):
            return t("not_found", lang)
        if PHOTO.search(text) and state.get("focus_property") and "send_property_images" in names:
            return [_call("send_property_images", property_code=state["focus_property"])]

        if booking:
            if "check_availability" not in names or "book_appointment" not in names:
                return t("feature_off", lang)
            if wants_time and not wants_day:
                for iso in state.get("offered_slots") or []:
                    dt = datetime.fromisoformat(iso)
                    if (dt.hour, dt.minute) == wants_time:
                        return [_call("book_appointment", starts_at=iso, property_code=code, confirm=False)]
            day = wants_day.isoformat() if wants_day else (state["offered_slots"][0][:10] if wants_time and state.get("offered_slots") else None)
            return [_call("check_availability", date=day)]

        budget = parse_budget(text)
        new = {"location": find_location(text, c.get("known_locations") or []), "bhk": parse_bhk(text),
               "listing_type": parse_listing_type(text),
               "min_budget": budget[0] if budget else None, "max_budget": budget[1] if budget else None}
        new = {k: v for k, v in new.items() if v is not None}
        has_filter = any(k in new for k in ("location", "bhk", "max_budget"))
        if "search_properties" in names and (has_filter or (PROP.search(text) and WANT.search(text) and not c.get("kb_hits"))):
            merged = {**(state.get("filters") or {}), **new} if has_filter else dict(new)
            if not any(k in merged for k in ("location", "bhk", "max_budget")):
                return t("ask_filters", lang)
            calls = [_call("search_properties", **merged)]
            if "create_lead" in names:
                intent = {"sale": "buy", "rent": "rent"}.get(merged.get("listing_type"))
                calls.append(_call("create_lead", intent=intent, budget_min=merged.get("min_budget"), budget_max=merged.get("max_budget"),
                                   location=merged.get("location"), bhk=merged.get("bhk"), requirements=text[:300]))
            return calls

        if GREET.search(text) and len(text.split()) <= 6:
            return c.get("greeting") or t("ask_filters", lang)
        if THANKS.search(text):
            return t("thanks", lang)
        hits = c.get("kb_hits") or []
        if hits:
            return self._answer_from_kb(text, hits[0], lang)
        if state.get("awaiting") == "name":
            return t("ask_name", lang)
        return t("unknown", lang)

    @staticmethod
    def _answer_from_kb(question: str, hit: dict, lang: str) -> str:
        content = hit["content"]
        m = re.match(r"Q:.*?\nA:\s*(.+)", content, re.S)
        if m:
            answer = m.group(1).strip()
        else:
            qwords = set(re.findall(r"\w{3,}", question.lower()))
            lines = []
            for ln in content.split("\n"):
                lines += [ln] if len(ln) <= 320 else re.split(r"(?<=[.!?])\s+(?=[A-Z\u0B80-\u0BFF])", ln)
            lines = [ln.strip() for ln in lines if len(ln.strip()) > 3]
            scored = sorted(((len(qwords & set(re.findall(r"\w{3,}", ln.lower()))), -i, ln) for i, ln in enumerate(lines)), reverse=True)
            top = scored[0][0] if scored else 0
            best = [s for s in scored if s[0] == top and top > 0][:3] or scored[:2]
            answer = "\n".join(ln for _, _, ln in sorted(best, key=lambda s: -s[1]))
        return f"{answer[:700]}\n\n({T['labels'][lang]['source']}: {hit['title']})"

    # ---------------------------------------------------------------- compose
    def _compose(self, text: str, results: list[tuple[str, dict]], c: dict, names: set) -> str | list[ToolCall]:
        lang, state = c["lang"], c["state"]
        r = {name: content for name, content in results}
        L = T["labels"][lang]
        for content in r.values():
            if content.get("error") == "feature_not_in_plan":
                return t("feature_off", lang)
        primary = [k for k in r if k not in ("create_lead", "update_lead", "notify_business_owner")]
        if any(r[k].get("error") for k in primary):
            return t("error", lang)

        if "escalate_to_human" in r:
            return t("escalated", lang)

        if "book_appointment" in r:
            b = r["book_appointment"]
            st = b.get("status")
            if st == "needs_customer_confirmation":
                prop = f" — {b['property']}" if b.get("property") else ""
                return t("confirm_booking", lang, when=b["when"], prop=prop)
            if st == "name_required":
                return t("ask_name", lang)
            if st in ("confirmed", "pending_approval"):
                return t("anything_else", lang)
            if st == "property_not_found":
                return t("not_found", lang)
            return t("slot_taken", lang)

        if "check_availability" in r:
            a = r["check_availability"]
            slots = a.get("slots") or []
            if not slots:
                return t("no_slots", lang, date=a.get("date_label") or a.get("date"))
            want = parse_time(text)
            if want and "book_appointment" in names:
                for s in slots:
                    dt = datetime.fromisoformat(s["starts_at"])
                    if (dt.hour, dt.minute) == want:
                        return [_call("book_appointment", starts_at=s["starts_at"], confirm=False)]
            lines = [t("slots", lang, date=a["date_label"])] + [f"• {s['label']}" for s in slots[:10]] + [t("slots_footer", lang)]
            return "\n".join(lines)

        if "get_property_details" in r:
            d = r["get_property_details"]
            if not d.get("found"):
                return t("not_found", lang)
            lines = [f"🏠 *{d['name']}* ({d['code']})", f"{L['loc']}: {d['location']}, {d['city']}",
                     f"{L['price']}: {fmt_price(d['price'], d['listing_type'], lang)}",
                     f"{L['size']}: {d['bhk']} BHK" + (f" · {d['sqft']} sqft" if d.get("sqft") else "")]
            if d.get("amenities"):
                lines.append(f"{L['amen']}: {', '.join(map(str, d['amenities'][:8]))}")
            if d.get("description"):
                lines += ["", d["description"][:500]]
            if d.get("contact_name") or d.get("contact_phone"):
                lines.append(f"{L['contact']}: {d.get('contact_name') or ''} {d.get('contact_phone') or ''}".strip())
            if r.get("send_property_images", {}).get("sent") == 0:
                lines += ["", t("no_images", lang)]
            if "book_appointment" in names:
                lines += ["", t("details_footer", lang)]
            return "\n".join(lines)

        if "search_properties" in r:
            s = r["search_properties"]
            if not s.get("count"):
                f = state.get("filters") or {}
                crit = [f"{f['bhk']} BHK" if f.get("bhk") is not None else None, f.get("location"),
                        f"≤ {fmt_price(f['max_budget'], 'sale', lang)}" if f.get("max_budget") else None,
                        f.get("listing_type")]
                return t("no_results", lang, criteria=", ".join(x for x in crit if x) or "-")
            lines = [t("results_header", lang, n=s["count"])]
            for i, p in enumerate(s["properties"], 1):
                size = f" · {p['sqft']} sqft" if p.get("sqft") else ""
                lines.append(f"{i}. *{p['name']}* — {p['location']} · {p['bhk']} BHK{size} · "
                             f"{fmt_price(p['price'], p['listing_type'], lang)} [{p['code']}]")
            lines += ["", t("results_footer", lang)]
            return "\n".join(lines)

        if "send_property_images" in r:
            return t("anything_else", lang) if r["send_property_images"].get("sent") else t("no_images", lang)
        if "get_business_faq" in r and r["get_business_faq"].get("results"):
            h = r["get_business_faq"]["results"][0]
            return self._answer_from_kb(text, {"content": h["content"], "title": h["source"]}, lang)
        return t("anything_else", lang) if r else t("unknown", lang)
