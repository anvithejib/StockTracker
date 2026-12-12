from backend.app.http import found
from backend.app.services.market import clock
from models import one, rows


def instrument(db, symbol):
    return found(one(db, "select * from stock where symbol=%s and active", symbol))


def prices(db, symbol, start, end):
    s = instrument(db, symbol)
    return rows(
        db,
        """select * from (select day as session,o as open,h as high,l as low,c as close,volume,
    case when count(*) over w=20 then round(avg(c) over w,2) end as sma
    from bars where ticker=%s and day<%s window w as (order by day rows 19 preceding)) b
    where session between %s and %s order by session desc""",
        s["ticker"],
        clock(db).date(),
        start,
        end,
    )
