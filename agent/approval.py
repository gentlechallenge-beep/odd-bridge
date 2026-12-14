# -*- coding: utf-8 -*-
"""Approval gate.  /  승인 게이트.

The agent only marks rows awaiting_approval. This module sends them to the person and
records what they decide. Telegram buttons and the command line use the same decide().

  python agent/approval.py pending [--ledger L]                 # rows waiting for a decision
  python agent/approval.py send    [--ledger L] [--profile P]   # send unsent alerts (console if no Telegram)
  python agent/approval.py decide EVENT_ID approve|hold|reject [--ledger L] [--profile P]
  python agent/approval.py listen  [--ledger L] [--profile P]   # Telegram button handler (long polling)

Decisions are appended to the ledger as kind="action" rows:
  sent      alert delivered, waiting for the person
  approved  [승인]  the research note is published to runs/notes/
  held      [보류]  kept, nothing published
  rejected  [이 건 제외] before approval: nothing published; event and ticker go to profile.rejected,
            so later alerts for the same company are suppressed
  revoked   [이 건 제외] after approval: the published note is marked withdrawn

Telegram: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID from the environment or the git-ignored .env.
The token is never printed or written anywhere.
"""
import argparse
import asyncio
import html
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _stream in (sys.stdout, sys.stderr):   # Windows cp949 consoles/pipes: never crash on an emoji
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT / "agent"))
import ledger  # noqa: E402
import profile as prof  # noqa: E402

NOTES = ROOT / "runs" / "notes"
LABEL = {"approve": "approved", "hold": "held", "reject": "rejected"}
HEAD = {"buy_signal": "🚨 매수 신호 — 국내 기사·DART 공시 없음",
        "candidate": "🟡 매수 신호 후보 — DART 확인 필요"}


def latest_actions(ledger_path):
    acts = {}
    for r in ledger.read(ledger_path):
        if r.get("kind") == "action":
            acts[r["event_id"]] = r
    return acts


def pending(ledger_path):
    """Verdict rows awaiting approval, with their latest action (None = not sent yet)."""
    acts = latest_actions(ledger_path)
    out = []
    for r in ledger.verdict_rows(ledger_path):
        if r["action"] != "awaiting_approval":
            continue
        a = acts.get(r["event_id"])
        if a is None or a["action"] == "sent":
            out.append((r, a))
    return out


def alert_text(r):
    e, ln, ev = r["input"], r["link"], r["evidence"]
    news, dart = ev.get("news") or {}, ev.get("dart") or {}
    win = news.get("window") or ["", ""]
    lines = [html.escape(HEAD.get(r["verdict"], r["verdict"]))]
    if r.get("watch"):
        lines.append("⭐ 관심 적응증")
    elif r.get("delivery") == "folded":
        lines.append("· 관심 목록 밖")
    lines.append(f"<b>{html.escape(ln.get('name', ''))} ({ln.get('ticker', '')})</b>"
                 + (" — 에이전트 연결" if ln.get("source") == "agent" else ""))
    lines.append(f"지정 {e['designated']} · {html.escape(e.get('designation', ''))}")
    lines.append(f"물질 {html.escape(e.get('generic_name', ''))} · 지정권자 {html.escape(e.get('sponsor', ''))}")
    n_news = len(news.get("articles", [])) if news.get("status") == "ok" else None
    d_txt = ("확인 실패" if dart.get("status") == "error" else
             f"{len(dart.get('items', []))}건" if dart.get("status") == "ok" else "미확인")
    lines.append(f"근거: 구글뉴스 {win[0][5:]}~{win[1][5:]} 기사 {n_news if n_news is not None else '미확인'}"
                 f"{'건' if n_news is not None else ''}"
                 + (f"(묶음 기사 {len(news['roundups'])}건 별도)" if news.get("roundups") else "") + f" · DART {d_txt}")
    if r.get("agent_reason") and not r["agent_reason"].startswith("오프라인"):
        lines.append("판단: " + html.escape(r["agent_reason"]))
    if "market_cap_unknown" in r.get("profile_notes", []):
        lines.append("※ 시가총액 자료 없음 — 시총 필터 미적용")
    lines.append(f"<code>{r['event_id']}</code>")
    return "\n".join(lines)


def _telegram():
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    return (token, chat) if token and chat else (None, None)


def _keyboard(event_id):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup([[InlineKeyboardButton("승인", callback_data=f"approve|{event_id}"),
                                  InlineKeyboardButton("보류", callback_data=f"hold|{event_id}"),
                                  InlineKeyboardButton("이 건 제외", callback_data=f"reject|{event_id}")]])


def notify_pending(ledger_path, profile):
    """Send every unsent awaiting_approval row: watched first, then the rest."""
    rows = [r for r, a in pending(ledger_path) if a is None]
    rows.sort(key=lambda r: (not r.get("watch"), r.get("delivery") == "folded", r["input"]["designated"]))
    if not rows:
        return 0
    token, chat = _telegram()
    channel = "telegram" if profile.get("channel") == "telegram" and token else "console"
    if channel == "telegram":
        from telegram import Bot

        async def go():
            bot = Bot(token)
            for r in rows:
                await bot.send_message(chat_id=chat, text=alert_text(r), parse_mode="HTML",
                                       reply_markup=_keyboard(r["event_id"]))
        asyncio.run(go())
    else:
        for r in rows:
            print("\n" + alert_text(r).replace("<b>", "").replace("</b>", "").replace("<code>", "")
                  .replace("</code>", "") + f"\n  [승인] [보류] [이 건 제외] -> python agent/approval.py decide "
                  f"{r['event_id']} approve|hold|reject")
    for r in rows:
        ledger.append({"kind": "action", "event_id": r["event_id"], "action": "sent", "channel": channel,
                       "by": "system"}, ledger_path)
        if r["event_id"] not in profile.get("seen", []):
            profile.setdefault("seen", []).append(r["event_id"])
    if profile.get("_path"):
        prof.save(profile)
    return len(rows)


def publish_note(row):
    NOTES.mkdir(parents=True, exist_ok=True)
    p = NOTES / f"{row['event_id'].replace(':', '_')}.md"
    p.write_text(alert_text(row).replace("<b>", "**").replace("</b>", "**").replace("<code>", "`")
                 .replace("</code>", "`") + "\n\n승인: " + ledger.now_iso() + "\n", encoding="utf-8")
    return p


def decide(event_id, decision, ledger_path=ledger.DEFAULT, profile_path=prof.DEFAULT, by="cli"):
    """Record a person's decision. Returns the action row written."""
    if decision not in LABEL:
        raise ValueError(f"decision must be one of {sorted(LABEL)}")
    verdict, last = ledger.find(event_id, ledger_path)
    if verdict is None:
        raise KeyError(f"{event_id} is not in {ledger_path}")
    if verdict["action"] != "awaiting_approval":
        raise ValueError(f"{event_id} was not sent for approval (action {verdict['action']})")
    action = LABEL[decision]
    extra = {}
    if decision == "reject" and last and last["action"] == "approved":
        action = "revoked"
    if action == "approved":
        note = publish_note(verdict)
        extra["note"] = str(note.relative_to(ROOT)) if note.is_relative_to(ROOT) else str(note)
    if action == "revoked":
        p = NOTES / f"{event_id.replace(':', '_')}.md"
        if p.exists():
            p.write_text("> 철회됨 / withdrawn " + ledger.now_iso() + "\n\n" + p.read_text(encoding="utf-8"),
                         encoding="utf-8")
    if action in ("rejected", "revoked"):
        profile = prof.load(profile_path)
        entry = {"event_id": event_id, "ticker": verdict["link"].get("ticker", ""), "at": ledger.now_iso()}
        if not any(r.get("event_id") == event_id for r in profile["rejected"]):
            profile["rejected"].append(entry)
            prof.save(profile)
        extra["profile_rejected"] = entry
    return ledger.append({"kind": "action", "event_id": event_id, "action": action, "by": by,
                          "previous": last["action"] if last else None, **extra}, ledger_path)


def listen(ledger_path, profile_path):
    from telegram import Update
    from telegram.ext import Application, CallbackQueryHandler
    token, chat = _telegram()
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set")

    async def on_button(update: Update, context):
        q = update.callback_query
        if str(q.message.chat_id) != str(chat):
            await q.answer("not allowed")
            return
        decision, event_id = q.data.split("|", 1)
        try:
            row = decide(event_id, decision, ledger_path, profile_path, by="telegram")
            mark = {"approved": "✅ 승인됨", "held": "⏸ 보류", "rejected": "🚫 제외됨 (이후 알림 안 함)",
                    "revoked": "↩️ 승인 철회"}[row["action"]]
            await q.answer(mark)
            await q.edit_message_text(q.message.text_html + f"\n\n<b>{mark}</b>", parse_mode="HTML",
                                      reply_markup=_keyboard(event_id) if row["action"] == "approved" else None)
        except (KeyError, ValueError) as err:
            await q.answer(str(err)[:150])

    app = Application.builder().token(token).build()
    app.add_handler(CallbackQueryHandler(on_button))
    print("listening for button presses (Ctrl+C to stop)")
    app.run_polling(allowed_updates=["callback_query"])


def main(argv=None):
    sys.path.insert(0, str(ROOT / "agent"))
    from run import load_env
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["pending", "send", "decide", "listen"])
    ap.add_argument("event_id", nargs="?")
    ap.add_argument("decision", nargs="?", choices=sorted(LABEL))
    ap.add_argument("--ledger", default=str(ledger.DEFAULT))
    ap.add_argument("--profile", default=str(prof.DEFAULT))
    a = ap.parse_args(argv)
    if a.cmd == "pending":
        for r, last in pending(a.ledger):
            print(f"{r['event_id']:16} {r['verdict']:11} {r['link'].get('ticker', ''):7} {r['link'].get('name', ''):12} "
                  f"{'sent' if last else 'not sent'}")
    elif a.cmd == "send":
        print(f"sent {notify_pending(a.ledger, prof.load(a.profile))}")
    elif a.cmd == "decide":
        if not a.event_id or not a.decision:
            ap.error("decide needs EVENT_ID and approve|hold|reject")
        row = decide(a.event_id, a.decision, a.ledger, a.profile)
        print(f"{a.event_id}: {row['action']}" + (f" (note {row['note']})" if row.get("note") else ""))
    else:
        listen(a.ledger, a.profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
