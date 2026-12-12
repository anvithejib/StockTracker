alter table users add column role text not null default 'USER' check(role in ('USER','ADMIN')),
 add column active boolean not null default true,add column expires timestamptz,
 add column sid text, add column theme text not null default 'SYSTEM',add column benchmark text not null default 'NIFTY50',
 alter balance type numeric(20,2),alter balance set not null,add check(balance>=0);
create unique index login_name on users(lower(trim(name)));
alter table stock add column symbol text unique,add column sector text not null default 'Unknown',
 add column active boolean not null default true, add column asof timestamptz,
 add column source text not null default 'legacy';
update stock set symbol=case when ticker like '%.NS' then 'NSE:'||left(ticker,-3) when ticker like '%.BO' then 'BSE:'||left(ticker,-3) else ticker end;
alter table stock alter symbol set not null;
alter table stock_price_audit alter change_percentage type numeric;
create function audit_price() returns trigger language plpgsql as $$
begin
 if old.price is distinct from new.price then
 insert into stock_price_audit(ticker,old_price,new_price,change_percentage)
 values(new.ticker,old.price,new.price,round((new.price-old.price)*100/nullif(old.price,0),2));
 end if;
 return new;
end $$;
create trigger audit_change after update of price on stock for each row execute function audit_price();
alter table portfolio add column cost numeric(24,8),alter quantity set not null;
update portfolio set cost=quantity*avg_price;
alter table portfolio alter cost set not null,add check(cost>=0);
create table opening_positions as select * from portfolio;
alter table opening_positions add primary key(user_id,stock_ticker);
create table clock(id boolean primary key default true check(id), now_at timestamptz not null);
insert into clock values(true,'2025-01-06 10:00:00+05:30');
create table sessions(day date primary key, is_open boolean not null default true);
create table bars(ticker text references stock,day date references sessions,o numeric not null,h numeric not null,l numeric not null,c numeric not null,volume bigint not null,primary key(ticker,day),check(l>0 and l<=least(o,c) and h>=greatest(o,c) and volume>=0));
create table indices(day date references sessions, benchmark text,price numeric not null check(price>0),primary key(day,benchmark));
create table quotes(id bigserial primary key,ticker text references stock,price numeric not null check(price>0),asof timestamptz not null,source text not null default 'synthetic',ingested timestamptz default now(),unique(ticker,asof));
create table orders(id bigserial primary key,user_id int not null references users,ticker text not null references stock,side text not null check(side in ('BUY','SELL')),kind text not null check(kind in ('LIMIT','MARKET')),quantity int not null check(quantity between 1 and 1000000),lim numeric(20,2),status text not null check(status in ('OPEN','FILLED','REJECTED','EXPIRED','CANCELLED')),reason text,created timestamptz not null,updated timestamptz not null,bps int not null,reserve numeric(20,2) not null default 0 check(reserve>=0),shares int not null default 0 check(shares>=0),check((kind='MARKET' and lim is null) or (kind='LIMIT' and lim>0 and lim is not null)));
create index owner_orders on orders(user_id,status,id);
alter table transactions add column order_id bigint unique references orders,add column quote_id bigint references quotes,add column fees numeric(20,2),add column realised numeric(24,8),add column at_time timestamptz,add column fee_version text;
create index owner_fills on transactions(user_id,at_time,transaction_id);
create table cash(id bigserial primary key,user_id int not null references users,amount numeric(20,2) not null,kind text not null,source text not null,at_time timestamptz not null,interim numeric,unique(user_id,kind,source));
insert into cash(user_id,amount,kind,source,at_time) select user_id,balance,'OPENING','legacy',now() from users;
create index owner_cash on cash(user_id,at_time);
create table requests(user_id int references users,key text,digest text not null,result jsonb not null,primary key(user_id,key));
create table watched(user_id int references users,ticker text references stock,primary key(user_id,ticker));
create table alerts(id bigserial primary key,user_id int references users,ticker text references stock,direction text not null,threshold numeric not null check(threshold>0),armed boolean not null,seen timestamptz,active boolean default true);
create table notices(id bigserial primary key,user_id int references users,alert_id bigint references alerts,price numeric,observed timestamptz,read_at timestamptz,unique(alert_id,observed));
create table jobs(id bigserial primary key,user_id int references users,kind text not null,params jsonb,status text not null default 'QUEUED',result jsonb,created timestamptz default now(),attempts int default 0,lease timestamptz);
create table admin_events(id bigserial primary key,user_id int references users,action text,target text,at_time timestamptz default now());
create table actions(ticker text references stock,day date references sessions,split int default 1 check(split>=1),dividend numeric default 0 check(dividend>=0),primary key(ticker,day));
create table valuations(user_id int references users,day date references sessions,equity numeric,primary key(user_id,day));
alter table yearly_financials add column released date, add column source text default 'legacy';
