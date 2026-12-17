"""Учебный учёт оптовой торговли. Масса — целые кг, цены — коп./кг."""
from datetime import date
import re

LIMIT = 1_000_000_000


def positive(value):
    if type(value) is not int or not 0 < value <= LIMIT:
        raise ValueError('Ожидается целое число от 1 до 10^9')
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', value):
        raise ValueError('Некорректный идентификатор')
    return value


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('Нужна дата YYYY-MM-DD')
    return date.fromisoformat(value)


def new_state():
    return {'suppliers': ['S1', 'S2'], 'customers': ['C1', 'C2'],
            'products': {'P1': {'name': 'Учебное сырьё А', 'pack': 10, 'price': 15000},
                         'P2': {'name': 'Учебное сырьё Б', 'pack': 5, 'price': 22000}},
            'lots': {}, 'orders': {}, 'movements': []}


def choose_offer(offers, quantity, pack):
    """Минимальная закупочная стоимость среди допустимых предложений."""
    positive(quantity)
    positive(pack)
    if quantity % pack:
        raise ValueError('Количество не кратно упаковке')
    best = None
    for offer in offers:
        identifier(offer['supplier'])
        positive(offer['price'])
        positive(offer['stock'])
        positive(offer['minimum'])
        if offer['minimum'] <= quantity <= offer['stock']:
            candidate = (offer['price'] * quantity, offer['supplier'])
            if best is None or candidate < best:
                best = candidate
    if best is None:
        raise ValueError('Нет подходящего предложения')
    return best


def receive(state, lot_id, supplier, product, quantity, expires, passport):
    identifier(lot_id)
    positive(quantity)
    day(expires)
    identifier(passport)
    if lot_id in state['lots'] or supplier not in state['suppliers']:
        raise ValueError('Повторная партия или неизвестный поставщик')
    if product not in state['products'] or quantity % state['products'][product]['pack']:
        raise ValueError('Неизвестный товар или нарушена кратность')
    state['lots'][lot_id] = {'supplier': supplier, 'product': product,
                            'quantity': quantity, 'reserved': 0,
                            'expires': expires, 'passport': passport, 'blocked': False}
    state['movements'].append({'lot': lot_id, 'quantity': quantity, 'order': None})


def fefo_plan(state, product, quantity, delivery):
    """Дата доставки включена в допустимый срок. План не меняет состояние."""
    positive(quantity)
    day(delivery)
    if product not in state['products'] or quantity % state['products'][product]['pack']:
        raise ValueError('Неизвестный товар или нарушена кратность')
    candidates = [(lid, lot) for lid, lot in state['lots'].items()
                  if lot['product'] == product and not lot['blocked']
                  and lot['expires'] >= delivery and lot['passport']
                  and lot['quantity'] > lot['reserved']]
    candidates.sort(key=lambda pair: (pair[1]['expires'], pair[0]))
    remaining, plan = quantity, []
    for lid, lot in candidates:
        take = min(remaining, lot['quantity'] - lot['reserved'])
        plan.append((lid, take))
        remaining -= take
        if not remaining:
            return plan
    raise ValueError('Недостаточно пригодного сырья')


def reserve_order(state, order_id, customer, items, delivery):
    identifier(order_id)
    day(delivery)
    if order_id in state['orders'] or customer not in state['customers']:
        raise ValueError('Повторный заказ или неизвестный покупатель')
    if not isinstance(items, dict) or not items:
        raise ValueError('Пустой заказ')
    plan, prices, total = [], {}, 0
    for product, quantity in items.items():
        plan.extend(fefo_plan(state, product, quantity, delivery))
        prices[product] = state['products'][product]['price']
        total += quantity * prices[product]
    # Каждая строка имеет уникальный товар: планы не пересекаются.
    for lid, quantity in plan:
        state['lots'][lid]['reserved'] += quantity
    state['orders'][order_id] = {'customer': customer, 'items': dict(items),
        'prices': prices, 'delivery': delivery, 'status': 'RESERVED',
        'plan': plan, 'total': total}
    return list(plan)


def active_order(state, order_id):
    order = state['orders'].get(order_id)
    if order is None or order['status'] != 'RESERVED':
        raise ValueError('Нужен заказ в состоянии RESERVED')
    return order


def ship_order(state, order_id, shipped):
    order = active_order(state, order_id)
    if day(shipped) > day(order['delivery']):
        raise ValueError('Просроченная доставка требует нового заказа')
    for lid, quantity in order['plan']:
        lot = state['lots'][lid]
        if (lot['blocked'] or not lot['passport'] or lot['expires'] < shipped
                or lot['quantity'] < quantity or lot['reserved'] < quantity):
            raise ValueError('Партия недоступна к отгрузке')
    for lid, quantity in order['plan']:
        lot = state['lots'][lid]
        lot['quantity'] -= quantity
        lot['reserved'] -= quantity
        state['movements'].append({'lot': lid, 'quantity': -quantity, 'order': order_id})
    order['status'] = 'SHIPPED'


def cancel_order(state, order_id):
    order = active_order(state, order_id)
    for lid, quantity in order['plan']:
        state['lots'][lid]['reserved'] -= quantity
    order['status'] = 'CANCELLED'


def set_blocked(state, lot_id, blocked):
    if lot_id not in state['lots'] or type(blocked) is not bool:
        raise ValueError('Некорректная блокировка')
    state['lots'][lot_id]['blocked'] = blocked


def snapshot(state):
    """Канонический формат для независимого сравнения Python и Java."""
    rows = []
    for lid, lot in sorted(state['lots'].items()):
        rows.append(f"L:{lid}:{lot['quantity']}:{lot['reserved']}:{int(lot['blocked'])}")
    for oid, order in sorted(state['orders'].items()):
        plan = ','.join(f'{lid}={q}' for lid, q in order['plan'])
        rows.append(f"O:{oid}:{order['status']}:{order['total']}:{plan}")
    rows.append('M:' + ','.join(f"{m['lot']}={m['quantity']}={m['order'] or '-'}" for m in state['movements']))
    return '|'.join(rows)


def check_invariants(state):
    """Явные исключения работают и при python -O."""
    def require(condition):
        if not condition:
            raise ValueError('Нарушена целостность состояния')
    for lid, lot in state['lots'].items():
        identifier(lid)
        positive(lot['quantity']) if lot['quantity'] else None
        day(lot['expires'])
        identifier(lot['passport'])
        require(lot['supplier'] in state['suppliers'] and lot['product'] in state['products'])
        require(type(lot['blocked']) is bool)
        require(type(lot['quantity']) is int and type(lot['reserved']) is int)
        require(0 <= lot['reserved'] <= lot['quantity'] <= LIMIT)
        require(lot['quantity'] % state['products'][lot['product']]['pack'] == 0)
        active = sum(q for o in state['orders'].values() if o['status'] == 'RESERVED'
                     for l, q in o['plan'] if l == lid)
        require(active == lot['reserved'])
        require(sum(m['quantity'] for m in state['movements'] if m['lot'] == lid) == lot['quantity'])
    for oid, order in state['orders'].items():
        identifier(oid)
        day(order['delivery'])
        require(order['customer'] in state['customers'])
        require(order['status'] in {'RESERVED', 'SHIPPED', 'CANCELLED'})
        require(bool(order['items']) and len({l for l, _ in order['plan']}) == len(order['plan']))
        require(order['total'] == sum(q * order['prices'][p] for p, q in order['items'].items()))
        for p, q in order['items'].items():
            positive(q)
            positive(order['prices'][p])
            require(p in state['products'] and q % state['products'][p]['pack'] == 0)
            require(sum(n for lid, n in order['plan'] if state['lots'][lid]['product'] == p) == q)
        for lid, q in order['plan']:
            positive(q)
            require(lid in state['lots'] and state['lots'][lid]['product'] in order['items'])
            require(state['lots'][lid]['expires'] >= order['delivery'])
    for movement in state['movements']:
        require(movement['lot'] in state['lots'] and type(movement['quantity']) is int)
        if movement['order'] is None:
            require(movement['quantity'] > 0)
        else:
            require(movement['quantity'] < 0 and movement['order'] in state['orders'])
    for lid in state['lots']:
        require(sum(m['order'] is None for m in state['movements'] if m['lot'] == lid) == 1)
    for oid, order in state['orders'].items():
        expected = {lid: -q for lid, q in order['plan']} if order['status'] == 'SHIPPED' else {}
        actual = {}
        for m in state['movements']:
            if m['order'] == oid:
                actual[m['lot']] = actual.get(m['lot'], 0) + m['quantity']
        require(actual == expected)
