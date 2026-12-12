"""Apply announced whole-number splits and cash dividends before a new demo session."""

from datetime import datetime, time

from models import one, rows
from transactions import money

from ..services.market import IST


def apply_actions(db, day):
    actions = rows(db, "select * from actions where day=%s order by ticker", day)
    if not actions:
        return
    # The clock transition and these adjustments commit together.
    db.execute("select user_id from users order by user_id for update")
    for action in actions:
        s = action["ticker"]
        for p in rows(
            db,
            "select * from portfolio where stock_ticker=%s order by user_id for update",
            s,
        ):
            uid = p["user_id"]
            extra = p["quantity"] * (action["split"] - 1)
            dividend = p["quantity"] * action["dividend"]
            if not one(
                db,
                "insert into position_actions values(%s,%s,%s,%s,%s) on conflict do nothing returning user_id",
                uid,
                s,
                day,
                extra,
                dividend,
            ):
                continue
            if extra:
                avg = money(p["cost"] / (p["quantity"] + extra))
                db.execute(
                    "update portfolio set quantity=quantity+%s,avg_price=%s where user_id=%s and stock_ticker=%s",
                    (extra, avg, uid, s),
                )
            if dividend:
                db.execute(
                    "update users set balance=balance+%s where user_id=%s",
                    (dividend, uid),
                )
                db.execute(
                    "insert into cash(user_id,amount,kind,source,at_time) values(%s,%s,'DIVIDEND',%s,%s)",
                    (
                        uid,
                        dividend,
                        s + "@" + day.isoformat(),
                        datetime.combine(day, time(9, 15), IST),
                    ),
                )
        db.execute(
            "update stock set price=greatest(0.01,round((price-%s)/%s,2)) where ticker=%s and source='synthetic'",
            (action["dividend"], action["split"], s),
        )
