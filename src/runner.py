"""Единый TSV-контракт; после каждой команды печатается состояние."""
import sys
from pathlib import Path
from trade import *


def run(path):
    state = new_state()
    rows = []
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        v = line.split('\t')
        result, before = 'OK', snapshot(state)
        try:
            if v[0] == 'RESET':
                state = new_state()
            elif v[0] == 'RECEIVE':
                receive(state, v[1], v[2], v[3], int(v[4]), v[5], v[6])
            elif v[0] == 'RESERVE':
                items = {}
                for item in v[4].split(',') if v[4] else []:
                    p, q = item.split(':')
                    if p in items:
                        raise ValueError('Повторная строка')
                    items[p] = int(q)
                reserve_order(state, v[1], v[2], items, v[3])
            elif v[0] == 'SHIP':
                ship_order(state, v[1], v[2])
            elif v[0] == 'CANCEL':
                cancel_order(state, v[1])
            elif v[0] == 'BLOCK':
                if v[2] not in {'0', '1'}:
                    raise ValueError('Неверный признак')
                set_blocked(state, v[1], v[2] == '1')
            elif v[0] == 'OFFER':
                offers = []
                for item in v[3].split(','):
                    s, price, stock, minimum = item.split(':')
                    offers.append(dict(supplier=s, price=int(price), stock=int(stock), minimum=int(minimum)))
                cost, supplier = choose_offer(offers, int(v[1]), int(v[2]))
                result = f'OFFER:{cost}:{supplier}'
            else:
                raise ValueError('Неизвестная команда')
        except (ValueError, IndexError):
            result = 'ERROR'
            if before != snapshot(state):
                raise RuntimeError('Отказ изменил состояние')
        check_invariants(state)
        rows.append(result + '\t' + snapshot(state))
    return rows


if __name__ == '__main__':
    print('\n'.join(run(sys.argv[1])))
