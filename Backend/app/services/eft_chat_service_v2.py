"""Guided EFT chatbot (work step 12) — the 7-question format.

Design:
  - The BACKEND owns progress and pacing (which question is active, what's
    collected, WHEN the next question is asked). The LLM's only job each
    turn is: (1) judge if the answer is vivid enough, (2) extract a clean
    version of the answer, (3) write a short, warm one-line acknowledgment.
    The backend ALWAYS appends the next question deterministically right
    after — this guarantees the flow never stalls waiting on the LLM to
    remember to ask it.
  - Vividness probing is capped at ONE follow-up per question so the
    participant never gets tired.
  - After all 7 answers are in, the summary is shown IMMEDIATELY — the only
    thing ever asked at the end is confirm-or-edit. Editing appends the
    participant's addition to the previous answer (no re-asking, no probing)
    and returns straight to confirm.
  - Memory: conversation history + collected answers persist in the existing
    EFTChatState row (fields_json), so a page reload continues the chat.
  - The intro is FIXED text (not LLM output): short, friendly, explains the
    assignment with an example from a different context (a runner imagining
    race morning), because participants arrive confused.
  - Fallback without an OpenAI key: canned questions, accept any non-trivial
    answer — the study never blocks.

API result shape (consumed by the Flutter chat page):
  {
    "bot": str,
    "needs_user": bool,
    "can_start_session": bool,      # true after final confirmation
    "question_index": int,          # 0..6 active question, 7 = confirm stage
    "collected": [bool x 7],        # drives the checklist UI
    "episode_summary": str | None,
  }
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config import CHAT_MODEL, openai_client
from app.database import models

# The 7 EFT questions — single source of truth (order matters; keys match
# image_service._EPISODE_KEYS). Each anchors the participant in the SAME
# imagined future scene so the answers stay coherent enough to build an image.
# Each question uses the FIXED generic anchor («وقتی به هدف انگلیسیت رسیدی»)
# — never the participant's own goal text (that made questions convoluted).
# Each question also carries a light option-guide (general directions, not
# answers) so the participant is never confused about what kind of answer
# fits — mirroring how the time question offers "months? morning/evening?".
QUESTIONS: List[Dict[str, str]] = [
    {"key": "goal",
     "short": "هدف",
     "text": "هدف انگلیسیت چیه؟ می‌تونه هر چیزی باشه —، "
             "مهاجرت، تحصیل یا کار، یا مکالمه‌ی روان. 🎯"},
    {"key": "where",
     "short": "مکان",
     "text": "حالا اون لحظه رو تصور کن که به هدف انگلیسیت رسیدی. دقیقاً کجایی؟ "
             "فضای باز یا بسته؟ مثلاً دانشگاه، محل کار، کافه، خونه، یا یه شهر جدید؟ مثلا اسم شهر و دانشگاهی که تصور می‌کنی و هر جزئیاتی که به ذهنت می‌رسه رو بگو"},
    {"key": "when",
     "short": "زمان",
     "text": "اون لحظه کِی داره اتفاق می‌افته؟ چند ماه یا چند سال دیگه؟ "
             "چه فصلی؟ صبحه یا عصر؟"},
    {"key": "action",
     "short": "کار",
     "text": "توی همون لحظه دقیقاً داری چه کاری می‌کنی؟ مثلاً حرف می‌زنی، "
             "ارائه می‌دی، چیزی می‌خونی یا می‌نویسی؟"},
    {"key": "objects",
     "short": "اطراف",
     "text": "دور و برت چه چیزهایی می‌بینی؟ چند تا چیز رو نام ببر — مثلاً میز، "
             "لپ‌تاپ، پنجره، تابلو، درخت..."},
    {"key": "who",
     "short": "افراد",
     "text": "توی اون لحظه تنهایی یا کسی باهاته؟ مثلاً دوست، همکار، استاد "
             "یا خانواده؟"},
    {"key": "feeling",
     "short": "احساس",
     "text": "و آخرین سوال: چشمات رو ببند و فرض کن در این لحظه به هدفت رسیدی. اون لحظه چه حس خوبی داری؟ مثلاً آرامش، غرور، "
             "اعتماد به نفس یا هیجان؟"},
]


def question_text(qi: int, fields: Dict[str, Any]) -> str:
    # fields kept in the signature so call sites stay unchanged.
    return QUESTIONS[qi]["text"]

CONFIRM_WORDS = ["تایید", "تأیید", "yes", "ok", "باشه", "درسته", "خوبه"]
EDIT_WORDS = ["ویرایش", "اصلاح", "تغییر", "edit"]

INTRO = (
    "سلام 🌿 خوش اومدی.\n\n"
    "قراره با هم تصویرِ یک «لحظه‌ی مشخص در آینده» رو بسازیم، لحظه‌ای که به "
    "هدف انگلیسی‌ات رسیدی. این لحظه می‌تونه خودِ لحظه‌ی رسیدن باشه، یا یه "
    "لحظه‌ی دورتر که نتیجه‌ی اون هدفه، انتخابش با خودته! در تصور این لحظه هم به خودت سخت نگیر، می‌دونم شاید از آیندت مطمئن نیستی ولی تصور لحظه‌ی موفقیتت حتی اگه خیلی دور یا ناممکن به‌نظر بیاد بهت کمک می‌کنه. من هم اینجام تا قدم به قدم با هم پیداش کنیم.\n\n"
    "مثال: یک سال دیگه، اولین روزِ دانشگاه توی ونکوور، داری با هیجان با"
    "هم‌کلاسی‌هات انگلیسی حرف می‌زنی — یا شش ماه دیگه توی یه جلسه‌ی کاری "
    "داری ایده‌ات رو به انگلیسی و با اعتماد به‌نفس ارائه می‌دی.\n\n"
    "آخرِ گفتگو، از روی توضیحات تو یه تصویر واقعی از اون لحظه می‌سازم؛ پس "
    "هر چی دقیق‌تر تعریف کنی، تصویرت شخصی‌تر می‌شه. هر جا هم سوال داشتی، "
    "همینجا ازم بپرس 🙂\n\n"
    "سوال اول: " + QUESTIONS[0]["text"]
)

FALLBACK_PROBE = "میشه یه کم بیشتر برام تعریف کنی؟ هر جزئیاتی که به ذهنت میاد به ساختن تصویرت کمک می‌کنه."

# CHAT_MODEL + the provider base URL live in app/config.py — see there to
# switch model or point the app at an OpenAI-compatible gateway.


class EFTChatServiceV2:
    def __init__(self, db: Session, user_id: int):
        self.db = db
        self.user_id = user_id
        self._client = openai_client()

    # ── state helpers ──────────────────────────────────────────
    def _get_or_create_state(self) -> models.EFTChatState:
        state = (
            self.db.query(models.EFTChatState)
            .filter(models.EFTChatState.user_id == self.user_id)
            .first()
        )
        if state is None:
            state = models.EFTChatState(
                user_id=self.user_id, current_step=0, fields_json="{}")
            self.db.add(state)
            self.db.flush()
        return state

    def reset_state(self) -> models.EFTChatState:
        state = self._get_or_create_state()
        state.current_step = 0
        state.fields_json = "{}"
        state.last_updated = datetime.utcnow()
        self.db.flush()
        return state

    @staticmethod
    def _fields(state: models.EFTChatState) -> Dict[str, Any]:
        try:
            return json.loads(state.fields_json or "{}")
        except Exception:
            return {}

    def _save(self, state: models.EFTChatState, fields: Dict[str, Any],
              question_index: int) -> None:
        state.current_step = question_index
        state.fields_json = json.dumps(fields, ensure_ascii=False)
        state.last_updated = datetime.utcnow()
        self.db.flush()

    # ── result assembly ────────────────────────────────────────
    def _result(self, bot: str, fields: Dict[str, Any], qi: int,
                needs_user: bool = True, can_start: bool = False,
                summary: Optional[str] = None) -> Dict[str, Any]:
        collected = [bool(fields.get(q["key"])) for q in QUESTIONS]
        return {
            "bot": bot,
            "needs_user": needs_user,
            "can_start_session": can_start,
            "question_index": qi,
            "collected": collected,
            "episode_summary": summary,
        }

    # ── main turn handler ──────────────────────────────────────
    def process_message(self, message: Optional[str],
                        reset: bool = False) -> Dict[str, Any]:
        state = self.reset_state() if reset else self._get_or_create_state()
        fields = self._fields(state)
        qi = int(state.current_step)
        msg = (message or "").strip()

        # First contact / empty ping → fixed intro (+ resume support).
        if not msg:
            if qi == 0 and not fields.get(QUESTIONS[0]["key"]):
                return self._result(INTRO, fields, 0)
            # Resume at the first UNANSWERED question (never a done one).
            resume_qi = next(
                (i for i, x in enumerate(QUESTIONS)
                 if not fields.get(x["key"])),
                len(QUESTIONS),
            )
            if resume_qi >= len(QUESTIONS):
                return self._confirm_stage(state, fields, "")
            self._save(state, fields, resume_qi)
            resume = ("خوش برگشتی! از همینجا ادامه بدیم 🌱\n"
                      f"{question_text(resume_qi, fields)}")
            return self._result(resume, fields, resume_qi)

        # Confirm/edit stage.
        if qi >= len(QUESTIONS):
            return self._confirm_stage(state, fields, msg)

        # Normal question turn.
        return self._question_turn(state, fields, qi, msg)

    # ── question collection ────────────────────────────────────
    def _question_turn(self, state, fields, qi, msg) -> Dict[str, Any]:
        q = QUESTIONS[qi]
        probed_key = f"_probed_{q['key']}"
        history: List[Dict[str, str]] = fields.get("_history", [])
        history.append({"role": "user", "content": msg})

        decision = self._llm_turn(fields, qi, history,
                                  already_probed=bool(fields.get(probed_key)))

        reply = (decision.get("reply") or "").strip()
        status = decision.get("question_status") or "collected"
        answer = (decision.get("extracted_answer") or msg).strip()
        print(f"🤖 chat q{qi} status={status} reply={reply[:60]!r}")

        # HARD RULE: a non-collected turn must END WITH A QUESTION, or the
        # participant is left staring at a statement with nothing to answer.
        # The LLM sometimes returns needs_more/off_topic with an ack-style
        # reply and no question — the backend repairs that here.
        def ensure_question(text: str, fallback_q: str) -> str:
            if "؟" in text or "?" in text:
                return text
            return f"{text}\n{fallback_q}".strip()

        # Off-topic: the participant asked a question or said something
        # unrelated to THIS question. Guide them, but do NOT count it as an
        # answer and do NOT consume the probe budget. Soft cap to avoid loops.
        if status == "off_topic":
            offkey = f"_offtopic_{q['key']}"
            fields[offkey] = int(fields.get(offkey, 0)) + 1
            if fields[offkey] < 3:
                if not reply:
                    reply = ("بذار روی همین سوال بمونیم 🙂 " + question_text(qi, fields))
                reply = ensure_question(reply, question_text(qi, fields))
                history.append({"role": "assistant", "content": reply})
                fields["_history"] = history[-16:]
                self._save(state, fields, qi)
                return self._result(reply, fields, qi)
            # Too many off-topic turns → accept what they gave and move on.

        if status == "needs_more" and not fields.get(probed_key):
            # One detail probe max per question. The LLM's reply here IS the
            # follow-up (referencing their own words) — no deterministic
            # question follows, so it must itself ask something.
            fields[probed_key] = True
            if not reply:
                reply = FALLBACK_PROBE
            reply = ensure_question(reply, FALLBACK_PROBE)
            history.append({"role": "assistant", "content": reply})
            fields["_history"] = history[-16:]
            self._save(state, fields, qi)
            return self._result(reply, fields, qi)

        # Collect (either LLM said collected, or probe budget exhausted).
        # The LLM sees the full history, so extracted_answer already merges
        # the first answer with any probe enrichment.
        fields[q["key"]] = answer

        # Jump to the FIRST UNANSWERED question — not blindly qi+1. This is
        # what prevents re-asking already-answered questions after a field
        # was reopened by the review/edit/readiness paths.
        next_qi = next(
            (i for i, x in enumerate(QUESTIONS) if not fields.get(x["key"])),
            len(QUESTIONS),
        )

        # Acknowledgment (LLM, short) + the next step, ALWAYS asked right
        # away by the backend — never dependent on the LLM remembering to.
        ack = f"{reply} " if reply else ""

        if next_qi < len(QUESTIONS):
            bot = f"{ack}{question_text(next_qi, fields)}".strip()
            history.append({"role": "assistant", "content": bot})
            fields["_history"] = history[-16:]
            self._save(state, fields, next_qi)
            return self._result(bot, fields, next_qi)

        # All answered → straight to the review. NO extra questions at the
        # end: the only thing asked after the 7th answer is confirm-or-edit.
        return self._after_last_answer(state, fields, ack, history)

    def _after_last_answer(self, state, fields, ack, history) -> Dict[str, Any]:
        summary = self._review_text(fields)
        fields["_summary"] = summary
        bot = (f"{ack}این هم خلاصه‌ی چیزهایی که گفتی:\n\n{summary}\n\n"
               "می‌خوای بخشی رو کامل‌تر کنی؟ اگه بخوای چیزی اضافه یا عوض کنی "
               "بنویس «ویرایش». اگه همین خوبه، بنویس «تایید».").strip()
        history.append({"role": "assistant", "content": bot})
        fields["_history"] = history[-16:]
        self._save(state, fields, len(QUESTIONS))
        return self._result(bot, fields, len(QUESTIONS), summary=summary)

    # ── confirm / edit stage ───────────────────────────────────
    def _confirm_stage(self, state, fields, msg) -> Dict[str, Any]:
        summary = fields.get("_summary") or self._review_text(fields)

        if not msg:
            bot = (f"{summary}\n\nمی‌خوای چیزی رو کامل‌تر کنی؟ «تایید» یا «ویرایش»؟")
            return self._result(bot, fields, len(QUESTIONS), summary=summary)

        # Mid-edit: they just told us WHAT to add to the chosen part. Their
        # message IS the content — append it to the previous answer, done.
        # (An exact confirm word still confirms instead of being appended.)
        append_key = fields.get("_append_key")
        if append_key and msg not in CONFIRM_WORDS:
            old = (fields.get(append_key) or "").strip()
            fields[append_key] = f"{old}، {msg}" if old else msg
            fields.pop("_append_key", None)
            summary = self._review_text(fields)
            fields["_summary"] = summary
            self._save(state, fields, len(QUESTIONS))
            bot = (f"اضافه شد ✅ این هم خلاصه‌ی به‌روز شده:\n\n{summary}\n\n"
                   "اگه همین خوبه بنویس «تایید»؛ اگه بازم می‌خوای چیزی اضافه "
                   "کنی بنویس «ویرایش».")
            return self._result(bot, fields, len(QUESTIONS), summary=summary)

        if any(w in msg for w in CONFIRM_WORDS):
            bot = ("عالیه، تصویر آینده‌ات قفل شد ✅\n"
                   "چند لحظه چشم‌هاتو ببند و اون لحظه رو حس کن... "
                   "هر وقت آماده بودی، دکمه‌ی ادامه رو بزن.")
            return self._result(bot, fields, len(QUESTIONS),
                                needs_user=False, can_start=True,
                                summary=summary)

        if any(w in msg for w in EDIT_WORDS):
            bot = ("باشه، مشکلی نیست! کدوم بخش رو عوض کنیم؟ " +
                   "، ".join(f"«{q['short']}»" for q in QUESTIONS))
            fields["_editing"] = True
            self._save(state, fields, len(QUESTIONS))
            return self._result(bot, fields, len(QUESTIONS), summary=summary)

        if fields.get("_editing"):
            # Find which part they want to complete. The question is NOT
            # re-asked from scratch: their next message is simply appended
            # to the previous answer (handled above via _append_key).
            for q in QUESTIONS:
                if q["short"] in msg or q["key"] in msg.lower():
                    fields["_editing"] = False
                    fields["_append_key"] = q["key"]
                    self._save(state, fields, len(QUESTIONS))
                    return self._result(
                        f"باشه — چی می‌خوای به «{q['short']}» اضافه بشه؟ "
                        "همینو بنویس، به جواب قبلیت اضافه‌ش می‌کنم.",
                        fields, len(QUESTIONS), summary=summary)
            return self._result(
                "متوجه نشدم کدوم بخش — یکی از این‌ها رو بنویس: " +
                "، ".join(q["short"] for q in QUESTIONS),
                fields, len(QUESTIONS), summary=summary)

        return self._result(
            "برای ادامه فقط «تایید» یا «ویرایش» رو بنویس 🙂",
            fields, len(QUESTIONS), summary=summary)

    # ── LLM turn (structured) ──────────────────────────────────
    def _llm_turn(self, fields, qi, history,
                  already_probed: bool) -> Dict[str, Any]:
        q = QUESTIONS[qi]
        if self._client is None:
            # No key: accept any non-trivial answer, probe once for very
            # short ones.
            last = history[-1]["content"] if history else ""
            if len(last) < 12 and not already_probed:
                return {"reply": FALLBACK_PROBE,
                        "question_status": "needs_more"}
            return {"reply": "", "question_status": "collected",
                    "extracted_answer": last}

        collected_txt = "\n".join(
            f"- {x['short']}: {fields.get(x['key'])}"
            for x in QUESTIONS if fields.get(x["key"])) or "(هنوز هیچ)"

        probe_rule = (
            "You have ALREADY asked one follow-up for this question, so now "
            "you MUST return 'collected' and work with whatever they gave — "
            "do not ask for more."
            if already_probed else
            "If the answer is on-topic but thin/short/vague (e.g. one or two "
            "generic words, no concrete detail), return 'needs_more' and in "
            "'reply' ask ONE short, CONCRETE narrowing question about "
            f"'{q['key']}' ONLY, built from THEIR OWN words (e.g. goal "
            "'مهاجرت' → «مهاجرت برای چی؟ تحصیل، کار یا زندگی؟»; place 'در "
            "جلسه' → «جلسه کجاست؟ چه شکلیه؟»). NEVER ask them to 'describe "
            "the moment/scene' in general — the scene is covered by later "
            "questions, and vague invitations confuse people. Only one such "
            "follow-up is allowed."
        )

        system = f"""You are an excited, warm, encouraging Persian-speaking
friend helping a participant vividly imagine ONE future moment where they've
succeeded at English (Episodic Future Thinking). At the end, an AI will turn
their description into an IMAGE, so answers must be concrete and visual.

You are collecting question {qi + 1} of 7:
"{question_text(qi, fields)}" (key: {q['key']}).

Everything collected so far about this ONE future scene:
{collected_txt}

Classify the participant's LAST message into exactly one status:
- "off_topic": they asked YOU a question, are confused, chit-chatting, or
  said something unrelated to the current question. → Do NOT treat it as an
  answer. In 'reply', GENUINELY answer their question first (briefly, at
  their level — never dodge it), then gently steer back. Set
  extracted_answer to null.
- "needs_more": on-topic but not detailed/vivid enough for an image. {probe_rule}
- "collected": a clear, on-topic, sufficiently concrete answer.

SPECIAL CASES (get these right):
- STEP LOCK: any follow-up you write must target ONLY the '{q['key']}'
  dimension. Never mix in other dimensions (e.g. while collecting the goal,
  never ask about feelings, place or time — those have their own questions
  coming later).
- If they ask for help or don't know what to say (e.g. «چی بگم؟»,
  «نمی‌دونم») → status='off_topic', and in 'reply' give 1-2 tiny concrete
  example answers for THIS question only (simple, tailored to what they've
  said so far), then invite their own version. Keep it to 2 short sentences.
- If they say they ALREADY answered (e.g. «الان نگفتم؟», «قبلاً گفتم») —
  do NOT store that remark. Look back through the conversation: if the
  information for '{q['key']}' really is in one of their earlier messages,
  return status='collected' with extracted_answer taken from THAT earlier
  message, and in 'reply' confirm what you understood (e.g. «درسته، گفتی
  ... — همینو ثبت کردم»). If it is NOT actually there, apologize lightly
  and re-ask, status='off_topic'.
- extracted_answer must NEVER be a question, an objection, or a remark about
  the conversation itself — only real scene content in their own words. If
  you cannot point to real content, the status cannot be 'collected'.
- NEVER invent or guess an answer the participant did not say.
- If their answer describes the PRESENT (their current life) instead of the
  imagined FUTURE moment, treat it as needs_more/off_topic and warmly remind
  them: we're talking about that future moment where they have ALREADY
  reached their English goal.
- When re-anchoring, use the GENERIC phrase «وقتی به هدف انگلیسیت رسیدی» —
  do not restate their goal text verbatim.
- FEELING question only: collect POSITIVE emotions (آرامش، غرور، اعتماد به
  نفس، هیجان...). If they only mention negative ones (استرس، ترس), accept
  it kindly but ask once what GOOD feeling sits alongside it — naturally,
  not cheesy. If they insist, collect what they gave.

Tone & wording rules:
- Persian, warm and calm — genuinely interested but relaxed and cool, NOT
  over-excited. Do NOT use exclamation-heavy hype (avoid things like «واااای»
  or «فوق‌العاده!»). At most one small emoji occasionally, often none.
- MAXIMUM 1-2 short sentences.
- When 'collected', 'reply' is ONE short declarative sentence acknowledging
  what they said (mirror a word or two). It must contain NO question of any
  kind — no question mark at all — because the app appends the next question
  right after your reply.
- Never make them feel tested or judged.
- Avoid any awkward/too-personal phrasing (e.g. do NOT ask about their body).
  For feelings, ask about emotions only.
- If they answer in English, that's totally fine — accept it.

Return STRICT JSON:
{{"reply": "<your short Persian reply>",
  "question_status": "off_topic" | "needs_more" | "collected",
  "extracted_answer": "<cleaned answer for '{q['key']}' in their own words,
   or null if off_topic/needs_more>"}}"""

        try:
            messages = [{"role": "system", "content": system}] + history[-10:]
            if CHAT_MODEL.startswith(("gpt-5", "o")):
                # GPT-5 family are reasoning models: no temperature control,
                # max_completion_tokens instead of max_tokens, and a
                # reasoning_effort knob (minimal = fast chat turns).
                res = self._client.chat.completions.create(
                    model=CHAT_MODEL,
                    messages=messages,
                    max_completion_tokens=600,
                    reasoning_effort="minimal",
                    response_format={"type": "json_object"},
                )
            else:
                res = self._client.chat.completions.create(
                    model=CHAT_MODEL,
                    messages=messages,
                    max_tokens=250,
                    # Low temperature: probe questions must be consistently
                    # concrete run-to-run, not creatively rephrased.
                    temperature=0.3,
                    response_format={"type": "json_object"},
                )
            out = json.loads(res.choices[0].message.content or "{}")
            if isinstance(out, dict):
                return out
        except Exception as e:
            print(f"⚠️ chat LLM turn failed: {e}")
        # Failure → accept the raw answer and move on (never block).
        return {"reply": "", "question_status": "collected",
                "extracted_answer": history[-1]["content"] if history else ""}

    # ── final review (plain Q&A listing) ───────────────────────
    def _review_text(self, fields) -> str:
        parts = []
        for q in QUESTIONS:
            v = fields.get(q["key"])
            if v:
                parts.append(f"• {q['short']}: {v}")
        return "\n".join(parts)
