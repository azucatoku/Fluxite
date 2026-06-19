"""
이메일 발송 (SMTP) — Phase 3 이상감지 경고.

Gmail SMTP(앱 비밀번호) 등 표준 SMTP. 설정은 .env:
  SMTP_HOST(기본 smtp.gmail.com) / SMTP_PORT(기본 587, STARTTLS) / SMTP_USER / SMTP_PASS / SMTP_FROM
SMTP_USER·SMTP_PASS 가 비어 있으면 **graceful skip**(미설정 환경에서도 안전 — 코드만 완성, 키는 나중에).
발송 실패가 적재/감지 루프를 막지 않도록 예외는 호출자(registry)가 격리한다.
"""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


def smtp_configured() -> bool:
    return bool(os.getenv("SMTP_USER") and os.getenv("SMTP_PASS"))


def send_email(to: str, subject: str, body: str) -> bool:
    """단일 수신자에게 평문 이메일. 미설정/실패 시 False(예외 안 던짐)."""
    if not smtp_configured():
        print("[email] SMTP 미설정 — 발송 스킵")
        return False
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError:
        port = 587  # 잘못된 SMTP_PORT 값이어도 예외 던지지 않음(docstring 보장)
    user = os.getenv("SMTP_USER", "")
    pwd = os.getenv("SMTP_PASS", "")
    sender = os.getenv("SMTP_FROM", user)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, port, timeout=15) as s:
            s.starttls()
            s.login(user, pwd)
            s.send_message(msg)
        return True
    except Exception as e:
        print(f"[email] 발송 실패 ({to}): {e}")
        return False
