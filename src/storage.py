"""Транзакционные снимки. БД — однопользовательское учебное хранилище."""
import sqlite3
import sys
from pathlib import Path
from trade import check_invariants, new_state, receive, reserve_order, ship_order

SCHEMA = Path(__file__).resolve().parents[1] / 'sql' / 'schema.sql'


def connect(path=':memory:'):
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    return db


def initialize(db):
    db.executescript(SCHEMA.read_text(encoding='utf-8'))


def save(db, state):
    check_invariants(state)
    with db:
        for table in ['movement', 'allocation', 'order_line', 'sale_order', 'lot', 'product', 'customer', 'supplier']:
            db.execute(f'DELETE FROM {table}')  # Имена из фиксированного списка.
        db.executemany('INSERT INTO supplier VALUES(?)', [(s,) for s in state['suppliers']])
        db.executemany('INSERT INTO customer VALUES(?)', [(s,) for s in state['customers']])
        db.executemany('INSERT INTO product VALUES(?,?,?,?)', [(p, v['name'], v['pack'], v['price']) for p, v in state['products'].items()])
        db.executemany('INSERT INTO lot VALUES(?,?,?,?,?,?,?)', [(lid, l['supplier'], l['product'], l['quantity'], l['expires'], l['passport'], int(l['blocked'])) for lid, l in state['lots'].items()])
        for oid, o in state['orders'].items():
            db.execute('INSERT INTO sale_order VALUES(?,?,?,?,?)', (oid, o['customer'], o['delivery'], o['status'], o['total']))
            for i, (p, q) in enumerate(o['items'].items()):
                db.execute('INSERT INTO order_line VALUES(?,?,?,?,?)', (oid, p, q, o['prices'][p], i))
            for i, (lid, q) in enumerate(o['plan']):
                db.execute('INSERT INTO allocation VALUES(?,?,?,?,?)', (oid, lid, state['lots'][lid]['product'], q, i))
        db.executemany('INSERT INTO movement VALUES(?,?,?,?)', [(i, m['lot'], m['quantity'], m['order']) for i, m in enumerate(state['movements'])])


def load(db):
    state = {'suppliers': [r[0] for r in db.execute('SELECT id FROM supplier ORDER BY rowid')],
             'customers': [r[0] for r in db.execute('SELECT id FROM customer ORDER BY rowid')],
             'products': {}, 'lots': {}, 'orders': {}, 'movements': []}
    for p, name, pack, price in db.execute('SELECT * FROM product ORDER BY rowid'):
        state['products'][p] = dict(name=name, pack=pack, price=price)
    for lid, supplier, product, q, expires, passport, blocked, reserved in db.execute('SELECT * FROM lot_balance ORDER BY id'):
        state['lots'][lid] = dict(supplier=supplier, product=product, quantity=q, expires=expires, passport=passport, blocked=bool(blocked), reserved=reserved)
    for oid, customer, delivery, status, total in db.execute('SELECT * FROM sale_order ORDER BY rowid'):
        lines = list(db.execute('SELECT product,quantity,price FROM order_line WHERE order_id=? ORDER BY position', (oid,)))
        plan = list(db.execute('SELECT lot,quantity FROM allocation WHERE order_id=? ORDER BY position', (oid,)))
        state['orders'][oid] = dict(customer=customer, delivery=delivery, status=status, total=total,
                                   items={p:q for p,q,_ in lines}, prices={p:c for p,_,c in lines}, plan=plan)
    state['movements'] = [dict(lot=l, quantity=q, order=o) for l,q,o in db.execute('SELECT lot,quantity,order_id FROM movement ORDER BY id')]
    check_invariants(state)
    return state


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Использование: python3 src/storage.py NEW_FILE.sqlite')
    target = Path(sys.argv[1])
    with target.open('xb'):
        pass
    db = connect(target)
    initialize(db)
    s = new_state()
    receive(s, 'L1', 'S1', 'P1', 100, '2027-03-01', 'Q1')
    receive(s, 'L2', 'S2', 'P1', 80, '2027-01-31', 'Q2')
    receive(s, 'L3', 'S1', 'P2', 50, '2027-06-30', 'Q3')
    reserve_order(s, 'O1', 'C1', {'P1':120}, '2027-01-20')
    ship_order(s, 'O1', '2027-01-19')
    save(db, s)
    restored = load(db)
    print('Снимок восстановлен:', restored == s)
    print('Остатки:', list(db.execute('SELECT id,quantity,reserved FROM lot_balance ORDER BY id')))
    print('foreign_key_check:', list(db.execute('PRAGMA foreign_key_check')))
    print('integrity_check:', db.execute('PRAGMA integrity_check').fetchone()[0])
    db.close()
