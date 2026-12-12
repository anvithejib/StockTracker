import secrets

from flask import session

from auth import hash_password, verify
from models import one

from .http import require
from .services.market import clock


def register(db, name, password, broker=None, balance=1000000, demo=False):
    name = name.strip()
    require(
        1 <= len(name) <= 64 and name.isprintable() and 10 <= len(password) <= 128,
        "Enter a name and a password of 10 to 128 characters",
    )
    require(
        1000 <= balance <= 1000000, "Starting funds must be between 1000 and 1000000"
    )
    if broker is None:
        default = one(
            db, "select brokerage_id from brokers order by brokerage_id limit 1"
        )
        require(default, "Seed a broker before registering", 503)
        broker = default["brokerage_id"]
    require(
        str(broker).isdigit()
        and len(str(broker)) < 10
        and one(db, "select 1 from brokers where brokerage_id=%s", broker),
        "Choose a broker",
    )
    user = one(
        db,
        """insert into users(name,password_hash,brokerage_id,balance,expires) values(%s,%s,%s,%s,case when %s then now()+interval '8 hours' end) returning *""",
        name,
        hash_password(password),
        broker,
        balance,
        demo,
    )
    db.execute(
        "update brokers set user_count=user_count+1 where brokerage_id=%s", (broker,)
    )
    db.execute(
        "insert into cash(user_id,amount,kind,source,at_time) values(%s,%s,'OPENING','signup',%s)",
        (user["user_id"], balance, clock(db)),
    )
    return user


def authenticate(db, name, password):
    user = one(
        db,
        "select * from users where lower(trim(name))=lower(%s) and active and expires is null",
        name.strip(),
    )
    require(
        user and verify(user["password_hash"], password),
        "Invalid credentials",
        401,
        "LOGIN_FAILED",
    )
    return user


def enter(db, user):
    leave(db)
    session.permanent = True
    session.update(uid=user["user_id"], sid=secrets.token_urlsafe(32))
    db.execute(
        "update users set sid=%s where user_id=%s", (session["sid"], session["uid"])
    )


def leave(db):
    if "uid" in session:
        db.execute(
            "update users set sid=null where user_id=%s and sid=%s",
            (session["uid"], session.get("sid")),
        )
    session.clear()
