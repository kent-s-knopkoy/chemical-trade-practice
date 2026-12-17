package chemical;
import java.time.LocalDate;
import java.util.*;

/** Educational single-process chemical trade ledger. */
public final class Trade {
    private static final long LIMIT = 1_000_000_000L;
    static void positive(long n) { if(n<=0 || n>LIMIT) throw new IllegalArgumentException("quantity"); }
    static String id(String s) { if(s==null || !s.matches("[A-Za-z0-9_-]{1,40}")) throw new IllegalArgumentException("id"); return s; }
    static LocalDate day(String s) {
        if(s==null || !s.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")) throw new IllegalArgumentException("date");
        LocalDate d=LocalDate.parse(s); if(d.getYear()<1) throw new IllegalArgumentException("year"); return d;
    }
    public abstract static class Entity {
        private final String id;
        protected Entity(String id) { this.id=Trade.id(id); }
        public final String id() { return id; }
        public abstract String snapshot();
    }
    public static final class Lot extends Entity {
        private final String supplier, product, passport;
        private final LocalDate expires;
        private long quantity, reserved;
        private boolean blocked;
        Lot(String id,String supplier,String product,long q,String expires,String passport) {
            super(id); this.supplier=supplier;this.product=product;this.quantity=q;
            this.expires=day(expires);this.passport=Trade.id(passport);
        }
        @Override public String snapshot() { return "L:"+id()+":"+quantity+":"+reserved+":"+(blocked?1:0); }
    }
    public record Product(String name,long pack,long price) {}
    public record Allocation(String lot,long quantity) {}
    public record Offer(String supplier,long price,long stock,long minimum) {}
    public record OfferResult(long cost,String supplier) {}
    public enum Status { RESERVED, SHIPPED, CANCELLED }
    public static final class Order extends Entity {
        private final String customer;
        private final LocalDate delivery;
        private final Map<String,Long> items, prices;
        private final List<Allocation> plan;
        private final long total;
        private Status status=Status.RESERVED;
        Order(String id,String customer,String delivery,Map<String,Long> items,Map<String,Long> prices,List<Allocation> plan,long total) {
            super(id);this.customer=customer;this.delivery=day(delivery);
            this.items=Map.copyOf(items);this.prices=Map.copyOf(prices);this.plan=List.copyOf(plan);this.total=total;
        }
        @Override public String snapshot() {
            var j=new StringJoiner(","); for(var a:plan) j.add(a.lot()+"="+a.quantity());
            return "O:"+id()+":"+status+":"+total+":"+j;
        }
    }
    public interface AllocationPolicy {
        List<Allocation> plan(Collection<Lot> lots,String product,long quantity,LocalDate delivery);
    }
    public static final class FefoPolicy implements AllocationPolicy {
        @Override public List<Allocation> plan(Collection<Lot> lots,String product,long quantity,LocalDate delivery) {
            var candidates=new ArrayList<Lot>();
            for(var l:lots) if(l.product.equals(product) && !l.blocked && !l.passport.isEmpty()
                && !l.expires.isBefore(delivery) && l.quantity>l.reserved) candidates.add(l);
            candidates.sort(Comparator.comparing((Lot l)->l.expires).thenComparing(Lot::id));
            var plan=new ArrayList<Allocation>();long remaining=quantity;
            for(var l:candidates) {long q=Math.min(remaining,l.quantity-l.reserved);plan.add(new Allocation(l.id(),q));remaining-=q;if(remaining==0)return plan;}
            throw new IllegalArgumentException("shortage");
        }
    }
    public interface OfferPolicy { OfferResult choose(List<Offer> offers,long quantity,long pack); }
    public static final class LowestCostPolicy implements OfferPolicy {
        @Override public OfferResult choose(List<Offer> offers,long q,long pack) {
            positive(q);positive(pack);if(q%pack!=0) throw new IllegalArgumentException("pack");
            OfferResult best=null;
            for(var o:offers) {
                id(o.supplier());positive(o.price());positive(o.stock());positive(o.minimum());
                if(o.minimum()<=q && q<=o.stock()) {
                    var c=new OfferResult(Math.multiplyExact(o.price(),q),o.supplier());
                    if(best==null || c.cost()<best.cost() || (c.cost()==best.cost() && c.supplier().compareTo(best.supplier())<0)) best=c;
                }
            }
            if(best==null)throw new IllegalArgumentException("offer");return best;
        }
    }
    private record Movement(String lot,long quantity,String order) {}
    private final Set<String> suppliers=Set.of("S1","S2"), customers=Set.of("C1","C2");
    private final Map<String,Product> products=new LinkedHashMap<>();
    private final Map<String,Lot> lots=new LinkedHashMap<>();
    private final Map<String,Order> orders=new LinkedHashMap<>();
    private final List<Movement> movements=new ArrayList<>();
    private final AllocationPolicy allocation;
    public Trade(AllocationPolicy allocation) {
        this.allocation=Objects.requireNonNull(allocation);
        products.put("P1",new Product("Учебное сырьё А",10,15000));
        products.put("P2",new Product("Учебное сырьё Б",5,22000));
    }
    public void receive(String lid,String supplier,String product,long q,String expires,String passport) {
        id(lid);positive(q);day(expires);id(passport);
        if(lots.containsKey(lid)||!suppliers.contains(supplier))throw new IllegalArgumentException("supplier/lot");
        var p=products.get(product);if(p==null||q%p.pack()!=0)throw new IllegalArgumentException("product/pack");
        var l=new Lot(lid,supplier,product,q,expires,passport);
        lots.put(lid,l);movements.add(new Movement(lid,q,null));
    }
    public List<Allocation> reserveOrder(String oid,String customer,Map<String,Long> items,String delivery) {
        id(oid);var d=day(delivery);
        if(orders.containsKey(oid)||!customers.contains(customer)||items==null||items.isEmpty())throw new IllegalArgumentException("order");
        var plan=new ArrayList<Allocation>();var prices=new LinkedHashMap<String,Long>();long total=0;
        for(var item:items.entrySet()) {
            var p=products.get(item.getKey());Long q=item.getValue();
            if(p==null||q==null)throw new IllegalArgumentException("product");positive(q);
            if(q%p.pack()!=0)throw new IllegalArgumentException("pack");
            plan.addAll(allocation.plan(Collections.unmodifiableCollection(lots.values()),item.getKey(),q,d));
            prices.put(item.getKey(),p.price());total=Math.addExact(total,Math.multiplyExact(q,p.price()));
        }
        var order=new Order(oid,customer,delivery,items,prices,plan,total);
        for(var a:plan)lots.get(a.lot()).reserved+=a.quantity();
        orders.put(oid,order);return List.copyOf(plan);
    }
    private Order active(String oid) {
        var o=orders.get(oid);if(o==null||o.status!=Status.RESERVED)throw new IllegalArgumentException("status");return o;
    }
    public void shipOrder(String oid,String shipped) {
        var o=active(oid);var d=day(shipped);
        if(d.isAfter(o.delivery))throw new IllegalArgumentException("late");
        for(var a:o.plan) {var l=lots.get(a.lot());if(l.blocked||l.passport.isEmpty()||l.expires.isBefore(d)||l.quantity<a.quantity()||l.reserved<a.quantity())throw new IllegalArgumentException("lot");}
        for(var a:o.plan) {var l=lots.get(a.lot());l.quantity-=a.quantity();l.reserved-=a.quantity();movements.add(new Movement(l.id(),-a.quantity(),oid));}
        o.status=Status.SHIPPED;
    }
    public void cancelOrder(String oid) {var o=active(oid);for(var a:o.plan)lots.get(a.lot()).reserved-=a.quantity();o.status=Status.CANCELLED;}
    public void block(String lid,boolean blocked) {var l=lots.get(lid);if(l==null)throw new IllegalArgumentException("lot");l.blocked=blocked;}
    public String snapshot() {
        var rows=new StringJoiner("|");new TreeMap<>(lots).values().forEach(l->rows.add(l.snapshot()));
        new TreeMap<>(orders).values().forEach(o->rows.add(o.snapshot()));
        var m=new StringJoiner(",");for(var e:movements)m.add(e.lot()+"="+e.quantity()+"="+(e.order()==null?"-":e.order()));
        rows.add("M:"+m);return rows.toString();
    }
}
