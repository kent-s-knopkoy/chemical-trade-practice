PRAGMA foreign_keys=ON;
CREATE TABLE supplier(id TEXT PRIMARY KEY CHECK(length(id)>0)) STRICT;
CREATE TABLE customer(id TEXT PRIMARY KEY CHECK(length(id)>0)) STRICT;
CREATE TABLE product(id TEXT PRIMARY KEY, name TEXT NOT NULL, pack INTEGER NOT NULL CHECK(pack>0), price INTEGER NOT NULL CHECK(price>0)) STRICT;
CREATE TABLE lot(id TEXT PRIMARY KEY, supplier TEXT NOT NULL REFERENCES supplier(id), product TEXT NOT NULL REFERENCES product(id),
 quantity INTEGER NOT NULL CHECK(quantity BETWEEN 0 AND 1000000000), expires TEXT NOT NULL CHECK(length(expires)=10 AND date(expires)=expires),
 passport TEXT NOT NULL CHECK(length(passport)>0), blocked INTEGER NOT NULL CHECK(blocked IN(0,1)), UNIQUE(id,product)) STRICT;
CREATE TABLE sale_order(id TEXT PRIMARY KEY, customer TEXT NOT NULL REFERENCES customer(id), delivery TEXT NOT NULL CHECK(length(delivery)=10 AND date(delivery)=delivery),
 status TEXT NOT NULL CHECK(status IN('RESERVED','SHIPPED','CANCELLED')), total INTEGER NOT NULL CHECK(total>0)) STRICT;
CREATE TABLE order_line(order_id TEXT NOT NULL REFERENCES sale_order(id), product TEXT NOT NULL REFERENCES product(id),
 quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 1000000000), price INTEGER NOT NULL CHECK(price>0), position INTEGER NOT NULL CHECK(position>=0),
 PRIMARY KEY(order_id,product), UNIQUE(order_id,position)) STRICT;
CREATE TABLE allocation(order_id TEXT NOT NULL, lot TEXT NOT NULL, product TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0), position INTEGER NOT NULL CHECK(position>=0),
 PRIMARY KEY(order_id,lot), UNIQUE(order_id,position), FOREIGN KEY(order_id,product) REFERENCES order_line(order_id,product), FOREIGN KEY(lot,product) REFERENCES lot(id,product)) STRICT;
CREATE TABLE movement(id INTEGER PRIMARY KEY, lot TEXT NOT NULL REFERENCES lot(id), quantity INTEGER NOT NULL,
 order_id TEXT REFERENCES sale_order(id), CHECK((order_id IS NULL AND quantity>0) OR (order_id IS NOT NULL AND quantity<0))) STRICT;
CREATE INDEX lot_fefo ON lot(product,blocked,expires,id);
CREATE VIEW lot_balance AS SELECT l.*,COALESCE((SELECT SUM(a.quantity) FROM allocation a JOIN sale_order o ON o.id=a.order_id WHERE a.lot=l.id AND o.status='RESERVED'),0) reserved FROM lot l;
CREATE TRIGGER lot_pack_insert BEFORE INSERT ON lot WHEN NEW.quantity % (SELECT pack FROM product WHERE id=NEW.product) != 0 BEGIN SELECT RAISE(ABORT,'pack'); END;
CREATE TRIGGER lot_pack_update BEFORE UPDATE OF quantity,product ON lot WHEN NEW.quantity % (SELECT pack FROM product WHERE id=NEW.product) != 0 BEGIN SELECT RAISE(ABORT,'pack'); END;
