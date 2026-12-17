import sys
import unittest
import sqlite3
import subprocess
import shutil
from pathlib import Path
from copy import deepcopy
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from trade import *
from storage import connect, initialize, save, load
from runner import run


def base():
    s=new_state()
    receive(s,'L1','S1','P1',100,'2027-03-01','Q1')
    receive(s,'L2','S2','P1',80,'2027-01-31','Q2')
    receive(s,'L3','S1','P2',50,'2027-06-30','Q3')
    return s


class BusinessTests(unittest.TestCase):
    def setUp(self): self.s=base()
    def rejected(self, fn, *args):
        before=deepcopy(self.s)
        with self.assertRaises(ValueError): fn(self.s,*args)
        self.assertEqual(self.s,before)
    def test_reference_fefo(self):
        self.assertEqual(reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20'),[('L2',80),('L1',40)])
        self.assertEqual(self.s['orders']['O1']['total'],1800000)
        ship_order(self.s,'O1','2027-01-19')
        self.assertEqual([self.s['lots'][l]['quantity'] for l in ['L1','L2','L3']],[60,0,50])
        check_invariants(self.s)
    def test_exact_expiry_is_eligible(self): self.assertEqual(fefo_plan(self.s,'P1',80,'2027-01-31'),[('L2',80)])
    def test_expired_excluded(self): self.assertEqual(fefo_plan(self.s,'P1',100,'2027-02-01'),[('L1',100)])
    def test_blocked_excluded(self):
        set_blocked(self.s,'L2',True)
        self.assertEqual(fefo_plan(self.s,'P1',100,'2027-01-20'),[('L1',100)])
    def test_tie_by_id(self):
        receive(self.s,'L0','S1','P1',10,'2027-01-31','Q0')
        self.assertEqual(fefo_plan(self.s,'P1',20,'2027-01-20'),[('L0',10),('L2',10)])
    def test_shortage_atomic(self): self.rejected(reserve_order,'O1','C1',{'P1':190},'2027-01-20')
    def test_multiline_atomic(self): self.rejected(reserve_order,'O1','C1',{'P1':120,'P2':55},'2027-01-20')
    def test_no_double_reserve(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20')
        self.rejected(reserve_order,'O2','C2',{'P1':70},'2027-01-20')
    def test_duplicate_order(self):
        reserve_order(self.s,'O1','C1',{'P1':10},'2027-01-20')
        self.rejected(reserve_order,'O1','C1',{'P1':10},'2027-01-20')
    def test_duplicate_lot(self): self.rejected(receive,'L1','S1','P1',10,'2027-01-31','Q1')
    def test_invalid_quantity_types(self):
        for q in [0,-10,True,10.0,1000000001]: self.rejected(reserve_order,'O1','C1',{'P1':q},'2027-01-20')
    def test_pack_multiple(self): self.rejected(reserve_order,'O1','C1',{'P1':15},'2027-01-20')
    def test_receive_pack(self): self.rejected(receive,'L4','S1','P1',15,'2027-01-31','Q4')
    def test_missing_passport(self): self.rejected(receive,'L4','S1','P1',10,'2027-01-31','')
    def test_bad_date(self):
        for d in ['2027-02-30','20270120','0000-01-01',None]:self.rejected(reserve_order,'O1','C1',{'P1':10},d)
    def test_unknown_customer(self): self.rejected(reserve_order,'O1','X',{'P1':10},'2027-01-20')
    def test_unknown_supplier(self): self.rejected(receive,'L4','X','P1',10,'2027-01-31','Q4')
    def test_unknown_product(self): self.rejected(reserve_order,'O1','C1',{'X':10},'2027-01-20')
    def test_empty_order(self): self.rejected(reserve_order,'O1','C1',{},'2027-01-20')
    def test_cancel_releases(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20');cancel_order(self.s,'O1')
        self.assertEqual(self.s['lots']['L2']['reserved'],0);self.assertEqual(len(self.s['movements']),3);check_invariants(self.s)
    def test_repeat_ship(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20');ship_order(self.s,'O1','2027-01-19')
        self.rejected(ship_order,'O1','2027-01-19')
    def test_cancel_after_ship(self):
        reserve_order(self.s,'O1','C1',{'P1':10},'2027-01-20');ship_order(self.s,'O1','2027-01-19');self.rejected(cancel_order,'O1')
    def test_block_after_reserve_atomic(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20');set_blocked(self.s,'L1',True)
        self.rejected(ship_order,'O1','2027-01-19')
    def test_late_ship(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20');self.rejected(ship_order,'O1','2027-01-21')
    def test_price_snapshot(self):
        reserve_order(self.s,'O1','C1',{'P1':10},'2027-01-20');self.s['products']['P1']['price']=16000
        self.assertEqual(self.s['orders']['O1']['total'],150000);check_invariants(self.s)
    def test_offer_cost_and_tie(self):
        offers=[dict(supplier='S2',price=100,stock=100,minimum=10),dict(supplier='S1',price=100,stock=100,minimum=10)]
        self.assertEqual(choose_offer(offers,50,10),(5000,'S1'))
    def test_offer_constraints(self):
        offers=[dict(supplier='S1',price=1,stock=20,minimum=10),dict(supplier='S2',price=100,stock=100,minimum=10)]
        self.assertEqual(choose_offer(offers,50,10),(5000,'S2'))
        with self.assertRaises(ValueError):choose_offer([],50,10)
    def test_invariant_detects_corruption(self):
        self.s['lots']['L1']['quantity']=90
        with self.assertRaises(ValueError):check_invariants(self.s)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db=connect();initialize(self.db);self.s=base();save(self.db,self.s)
    def tearDown(self): self.db.close()
    def test_roundtrip(self): self.assertEqual(load(self.db),self.s)
    def test_reserved_roundtrip(self):
        reserve_order(self.s,'O1','C1',{'P1':120,'P2':5},'2027-01-20');save(self.db,self.s);self.assertEqual(load(self.db),self.s)
    def test_shipped_roundtrip(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20');ship_order(self.s,'O1','2027-01-19');save(self.db,self.s);self.assertEqual(load(self.db),self.s)
    def test_cancelled_roundtrip(self):
        reserve_order(self.s,'O1','C1',{'P1':120},'2027-01-20');cancel_order(self.s,'O1');save(self.db,self.s);self.assertEqual(load(self.db),self.s)
    def test_foreign_key(self):
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE lot SET supplier='X' WHERE id='L1'")
    def test_negative_quantity(self):
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE lot SET quantity=-10 WHERE id='L1'")
    def test_strict_quantity(self):
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE lot SET quantity='oops' WHERE id='L1'")
    def test_sql_pack(self):
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE lot SET quantity=15 WHERE id='L1'")
    def test_save_rollback(self):
        # Вход проходит контроль предметных правил, но нарушает SQL CHECK.
        bad=deepcopy(self.s);bad['products']['P2']['price']=0
        with self.assertRaises(sqlite3.IntegrityError): save(self.db,bad)
        self.assertEqual(load(self.db),self.s)
    def test_reject_invalid_snapshot(self):
        self.s['lots']['L1']['reserved']=10
        with self.assertRaises(ValueError):save(self.db,self.s)
        self.assertEqual(load(self.db),base())
    def test_sql_integrity(self):
        self.assertEqual(list(self.db.execute('PRAGMA foreign_key_check')),[])
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
    def test_wrong_product_allocation(self):
        reserve_order(self.s,'O1','C1',{'P1':10},'2027-01-20');save(self.db,self.s)
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("UPDATE allocation SET lot='L3' WHERE order_id='O1'")


class CrossLanguageTests(unittest.TestCase):
    def test_shared_scenarios(self):
        # JDK обязателен: отсутствие компилятора — ошибка, а не пропуск.
        build=ROOT/'build';build.mkdir(exist_ok=True)
        subprocess.run(['javac','-Xlint:all','-d',str(build),*map(str,(ROOT/'java/src/chemical').glob('*.java'))],check=True,capture_output=True,text=True)
        path=ROOT/'data/scenarios.tsv'
        py=run(path)
        ja=subprocess.run(['java','-cp',str(build),'chemical.Runner',str(path)],check=True,capture_output=True,text=True).stdout.splitlines()
        self.assertEqual(py,ja)
        (ROOT/'docs/protocols/python_states.txt').write_text('\n'.join(py)+'\n')
        (ROOT/'docs/protocols/java_states.txt').write_text('\n'.join(ja)+'\n')
        print(f'Compared {len(py)} operation snapshots; Python = Java')
    def test_demo_independent_oracle(self):
        result=run(ROOT/'data/demo.tsv')[-1]
        self.assertIn('L:L1:60:0:0|L:L2:0:0:0|L:L3:50:0:0',result)
        self.assertIn('O:O1:SHIPPED:1800000:L2=80,L1=40',result)


if __name__=='__main__':unittest.main()
