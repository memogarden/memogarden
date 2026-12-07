#!/usr/bin/env python3
"""Classification strategy v2 — scope-assignment as sensitivity/work-context
partition, not topic categorization.

Decision procedure (ordered):
  1. NOISE      -> unclassified (scopes=[]). Notifications without substance,
                   newsletters, shipping, spam, routine subscription cycle.
  2. NS         -> sensitive; surface only in NS work.
  3. PERSONAL   -> sensitive personal arrangements (will, legal, family matters).
  4. FINANCES   -> financial SUBSTANCE (statements, balances, policy docs,
                   institution alerts carrying amounts). Routine utility-cycle
                   notices are NOT finances — they are noise (rule 1).
  5. HOUSEHOLD  -> irregular home/family business (flat, renovation, concerts,
                   gatherings, helper admin, tenancy).
  6. else       -> ? (human)

Sensitivity order: Personal > NS > Finances > Household — more-sensitive wins
on mixed content, EXCEPT household-transaction bundles where context wins
(HDB-thread bank docs stay Household per operator's own assignments).
"""
import re

NOISE_SUBJECT = [
    r"e-?bill is ready", r"statement is ready", r"e-?statement",
    r"payment (was )?successful", r"payment received", r"your invoice (for|is)",
    r"invoice for (the )?(order|subscription)", r"receipt for your",
    r"your order (has|with|is)", r"order confirmation", r"has shipped",
    r"shipped", r"out for delivery", r"was delivered", r"tracking",
    r"welcome to", r"verify your", r"password reset", r"reset your password",
    r"newsletter", r"weekly digest", r"daily digest", r"%\s?off", r"coupon",
    r"sale (is )?on", r"flash sale", r"unsubscribe", r"you'?re invited to join",
    r"new login", r"login attempt", r"\[github\]", r"run (failed|succeeded):",
]
NOISE_SENDER = [
    "newsletter@", "news@", "promo@", "offers@", "bounce@", "mailer@", "updates@",
]
NS_SENDER = ["defence.gov.sg", "mindef", "ns.gov.sg"]
# item itself is NS-work material: unit identifiers, duty rosters, NS activity
# acronyms (ICT = in-camp training, ICM, NS courses)
NS_TEXT = [r"61[ -]?cssb", r"\b\d{1,3}[ -]?cssb\b", r"parade[- ]state",
           r"\bict\b", r"\bicm\b", r"\bnsmen\b", r"reservist",
           r"nominal roll", r"ns (quarterly|report)", r"\bcmpb\b"]
# existence-only gov notifications carry no specifics -> unclassified even
# from NS senders; embedded date/time/location/reason makes it NS
NS_SPECIFICS = [
    r"\b\d{1,2}:\d{2}\b",                                    # 09:00
    r"\b\d{1,2} (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,? \d{4}\b",
    r"(mon|tue|wed|thu|fri|sat|sun), \d{1,2}\b",             # Mon, 19 Oct
    r"\bcall[- ]?up\b.*\b(report|at|on)\b",
]
PERSONAL_TEXT = [r"\bwill\b.*(testament|executor)", r"last testament",
                 r"baptism", r"inactive account manager", r"chee kiah niah",
                 r"pro bono clinic", r"matrimony"]
# substance-bearing finance: amounts, statements, balances, policies
FIN_SENDER = ["dbs.com", "uobgroup.com", "cpf.gov.sg", "aia.com.sg",
              "ocbc.com", "paylah", "digibank", "paynow"]
FIN_TEXT = [r"\bsgd?\s?[\d,]+(\.\d{2})?", r"\bstatement of account\b",
            r"credit card statement", r"medisave deduction", r"account balance",
            r"policy document", r"internet banking", r"maturity", r"premium due"]
# routine-cycle finance notifications = noise, NOT finances
FIN_CYCLE = [r"e-?bill is ready", r"payment (was )?successful",
             r"your bill", r"autopay", r"recurring payment"]
HH_STRONG = [r"\bhdb\b", r"purchase of block", r"sale of block",
             r"\b(?:blk|block) \d{3}\b", r"home loan", r"mortgage",
             r"\bmy flat\b", r"resale", r"tenancy", r"vehicle registration",
             r"renovat", r"concert", r"school (trip|concert|event)",
             r"family gathering"]
HH_WEAK = [r"senoko", r"sp group", r"transfer to sp", r"\bmcst\b",
           r"waiver of early termination", r"termination of services",
           r"move[- ]in", r"work permit", r"6me|six[- ]monthly medical",
           r"domestic helper|helper for her", r"movers|helping hand",
           r"warranty registration", r"flat details",
           r"#\d{2}-\d{2,3}\b"]
# operator flagged helper sensitive docs as needing a PRIVATE scope
SENSITIVE_DOC = [r"work permit", r"6me|six[- ]monthly medical", r"\bnric\b",
                 r"passport"]


def _m(pats, t):
    for p in pats:
        m = re.search(p, t, re.I)
        if m:
            return m.group(0)
    return None


def classify(subject="", body="", sender=""):
    """-> (decision, rule_tag). decision in {unclassified, NS, Personal,
    Finances, Household, None}; None = escalate to human."""
    t = f"{subject}\n{body}".lower()
    s = (sender or "").lower()

    # 1. noise gate (NS-work tokens outrank generic CI/notification noise)
    m = None if _m(NS_TEXT, t) else _m(NOISE_SUBJECT, t)
    if m or any(k in s for k in NOISE_SENDER):
        return "unclassified", f"noise:{m or 'sender'}"
    # 2. NS (sensitive) — classified by embedded-information granularity
    m = _m(NS_TEXT, t)
    if m:
        return "NS", f"ns:unit-material:{m}"
    # NS senders: existence-only notifications ("you have a callup",
    # "Mindef Notification") carry no specifics -> unclassified;
    # embedded date/time/location/reason -> NS
    if any(k in s for k in NS_SENDER):
        m = _m(NS_SPECIFICS, t)
        if m:
            return "NS", f"ns:specifics:{m}"
        return "unclassified", "ns-existence"
    # 3. Personal (most sensitive)
    m = _m(PERSONAL_TEXT, t)
    if m:
        return "Personal", f"pers:{m}"
    # 3.5 Household context beats financial substance (HDB-thread bank docs)
    m = _m(HH_STRONG, t)
    if m:
        flag = " +sensitive" if _m(SENSITIVE_DOC, t) else ""
        return "Household", f"hh-strong:{m}{flag}"
    # 4. Finances — substance only; routine cycle already caught by noise
    if any(k in s for k in FIN_SENDER):
        m = _m(FIN_CYCLE, t)
        if m:
            return "unclassified", f"fin-cycle:{m}"
        return "Finances", "fin:sender"
    m = _m(FIN_TEXT, t)
    if m:
        return "Finances", f"fin:{m}"
    # 5. Household — irregular business only; sensitive docs flagged, not re-routed
    m = _m(HH_WEAK, t)
    if m:
        flag = " +sensitive" if _m(SENSITIVE_DOC, t) else ""
        return "Household", f"hh:{m}{flag}"
    return None, None
