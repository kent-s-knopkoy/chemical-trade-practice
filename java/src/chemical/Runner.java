package chemical;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public final class Runner {
    private Runner() {}
    public static void main(String[] args) throws Exception {
        if(args.length!=1)throw new IllegalArgumentException("TSV path required");
        var trade=new Trade(new Trade.FefoPolicy());
        for(String line:Files.readAllLines(Path.of(args[0]),StandardCharsets.UTF_8)) {
            if(line.isBlank()||line.startsWith("#"))continue;
            String result="OK";var v=line.split("\t",-1);String before=trade.snapshot();
            try {
                switch(v[0]) {
                    case "RESET" -> trade=new Trade(new Trade.FefoPolicy());
                    case "RECEIVE" -> trade.receive(v[1],v[2],v[3],Long.parseLong(v[4]),v[5],v[6]);
                    case "RESERVE" -> {
                        var items=new LinkedHashMap<String,Long>();
                        if(!v[4].isEmpty())for(String item:v[4].split(",")) {
                            var p=item.split(":");if(items.put(p[0],Long.parseLong(p[1]))!=null)throw new IllegalArgumentException("duplicate line");
                        }
                        trade.reserveOrder(v[1],v[2],items,v[3]);
                    }
                    case "SHIP" -> trade.shipOrder(v[1],v[2]);
                    case "CANCEL" -> trade.cancelOrder(v[1]);
                    case "BLOCK" -> {if(!v[2].equals("0")&&!v[2].equals("1"))throw new IllegalArgumentException("boolean");trade.block(v[1],v[2].equals("1"));}
                    case "OFFER" -> {
                        var offers=new ArrayList<Trade.Offer>();
                        for(String item:v[3].split(",")){var p=item.split(":");offers.add(new Trade.Offer(p[0],Long.parseLong(p[1]),Long.parseLong(p[2]),Long.parseLong(p[3])));}
                        var r=new Trade.LowestCostPolicy().choose(offers,Long.parseLong(v[1]),Long.parseLong(v[2]));result="OFFER:"+r.cost()+":"+r.supplier();
                    }
                    default -> throw new IllegalArgumentException("operation");
                }
            } catch(IllegalArgumentException|IndexOutOfBoundsException|java.time.DateTimeException e) {
                result="ERROR";if(!before.equals(trade.snapshot()))throw new IllegalStateException("Non-atomic rejection",e);
            }
            System.out.println(result+"\t"+trade.snapshot());
        }
    }
}
