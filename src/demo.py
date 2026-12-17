"""Контрольный пример. Запуск из корня: python3 src/demo.py."""
from trade import *

state = new_state()
receive(state, 'L1', 'S1', 'P1', 100, '2027-03-01', 'Q1')
receive(state, 'L2', 'S2', 'P1', 80, '2027-01-31', 'Q2')
receive(state, 'L3', 'S1', 'P2', 50, '2027-06-30', 'Q3')
print('План FEFO:', reserve_order(state, 'O1', 'C1', {'P1': 120}, '2027-01-20'))
print('Сумма, коп.:', state['orders']['O1']['total'])
ship_order(state, 'O1', '2027-01-19')
check_invariants(state)
print('Остатки, кг:', {lid: lot['quantity'] for lid, lot in state['lots'].items()})
print('Заказ:', state['orders']['O1']['status'])
print('Контроль целостности: OK')
print(snapshot(state))
