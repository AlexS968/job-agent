package com.alexs.jobagent.evaluation.requirements.comparison;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.util.*;
import tools.jackson.databind.JsonNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

/** The one experiment ledger. Each create-only reservation survives failed and uncertain calls. */
final class ExperimentBudget {
    static final int MAX_ATTEMPTS=110;
    static final BigDecimal MAX_USD=new BigDecimal("1.00"), PREPARATION_CEILING=new BigDecimal("0.05");
    record Reservation(String key,String phase,String requestSha256,BigDecimal reservedUsd) {}
    record Totals(int attempts,BigDecimal reservedUsd,int mainAttempts,int extraAttempts,BigDecimal preparationReservedUsd) {}
    private final Path directory;
    ExperimentBudget(Path path)throws IOException {directory=ExperimentFiles.privateDirectory(path);}
    void initializePrior(Path evidence,String expectedSha)throws IOException {
        // Only the already verified live smoke is imported, and only once. No model call is made.
        byte[] bytes=Files.readAllBytes(evidence);if(!ExperimentFiles.sha(bytes).equals(expectedSha))throw new IOException("PRIOR_SMOKE_DIGEST");var report=JSON.readTree(bytes);
        var candidates=new ArrayList<JsonNode>();for(var row:report.path("results"))if("ANTHROPIC".equals(row.path("provider").asText()))candidates.add(row);
        if(candidates.size()!=1 || candidates.getFirst().path("budget").path("attempts").asInt()!=1 || !"SYNTHETIC_ONLY_LIVE_SMOKE".equals(report.path("scope").asText()))throw new IOException("PRIOR_SMOKE_EVIDENCE");
        BigDecimal amount=new BigDecimal(candidates.getFirst().path("budget").path("reservedUsd").asText());
        if(amount.compareTo(LiveModelTransport.RESERVED)!=0)throw new IOException("PRIOR_SMOKE_RESERVATION");
        var prior=new Reservation("prior-smoke","PRIOR",ExperimentFiles.sha(bytes),amount);
        try(var channel=lock();var ignored=channel.lock()) {
            var path=reservationPath(prior.key());
            if(Files.exists(path,LinkOption.NOFOLLOW_LINKS)) {
                if(!read(path).equals(prior))throw new IOException("PRIOR_SMOKE_CHANGED");
            } else {if(!entries().isEmpty())throw new IOException("PRIOR_SMOKE_MISSING");ExperimentFiles.write(path,JSON.writeValueAsBytes(prior));}
        }
    }
    boolean reserve(String key,String phase,String requestSha,BigDecimal amount)throws IOException {
        if(!key.matches("[a-z0-9-]{1,120}") || !Set.of("PREPARATION","MAIN").contains(phase) || !requestSha.matches("[a-f0-9]{64}") || amount.signum()<=0)throw new IOException("RESERVATION_INVALID");
        var reservation=new Reservation(key,phase,requestSha,amount);
        try(var channel=lock();var ignored=channel.lock()) {
            var entries=entries(); if(entries.stream().noneMatch(r->r.key().equals("prior-smoke")&&r.phase().equals("PRIOR")))throw new IOException("PRIOR_SMOKE_MISSING");
            var path=reservationPath(key);
            if(Files.exists(path,LinkOption.NOFOLLOW_LINKS)) {
                if(!read(path).equals(reservation))throw new IOException("RESERVATION_CONFLICT"); return false;
            }
            var totals=totals(entries);
            if(totals.attempts()>=MAX_ATTEMPTS || totals.reservedUsd().add(amount).compareTo(MAX_USD)>0 ||
               phase.equals("MAIN")&&totals.mainAttempts()>=90 || !phase.equals("MAIN")&&totals.extraAttempts()>=20 ||
               phase.equals("PREPARATION")&&(entries.stream().filter(r->r.phase().equals("PREPARATION")).count()>=2 || totals.preparationReservedUsd().add(amount).compareTo(PREPARATION_CEILING)>0))throw new IOException("EXPERIMENT_BUDGET_EXHAUSTED");
            ExperimentFiles.write(path,JSON.writeValueAsBytes(reservation));return true;
        }
    }
    void checkMainPlan(List<Reservation> planned)throws IOException {
        try(var channel=lock();var ignored=channel.lock()) {
            var current=entries();var totals=totals(current);
            if(current.stream().noneMatch(r->r.key().equals("prior-smoke")&&r.phase().equals("PRIOR")))throw new IOException("PRIOR_SMOKE_MISSING");
            var indexed=new HashMap<String,Reservation>();current.forEach(r->indexed.put(r.key(),r));
            int missing=0;BigDecimal usd=BigDecimal.ZERO;
            for(var item:planned){var found=indexed.get(item.key());if(found==null){missing++;usd=usd.add(item.reservedUsd());}else if(!found.equals(item))throw new IOException("RESERVATION_CONFLICT");}
            if(planned.size()!=90||totals.attempts()+missing>MAX_ATTEMPTS||totals.mainAttempts()+missing>90||totals.reservedUsd().add(usd).compareTo(MAX_USD)>0)throw new IOException("EXPERIMENT_BUDGET_EXHAUSTED");
        }
    }
    Totals totals()throws IOException {try(var channel=lock();var ignored=channel.lock()){return totals(entries());}}
    private Totals totals(List<Reservation> entries) {
        BigDecimal total=BigDecimal.ZERO,prep=BigDecimal.ZERO;int main=0;
        for(var entry:entries){total=total.add(entry.reservedUsd());if(entry.phase().equals("MAIN"))main++;if(entry.phase().equals("PREPARATION"))prep=prep.add(entry.reservedUsd());}
        return new Totals(entries.size(),total,main,entries.size()-main,prep);
    }
    private FileChannel lock()throws IOException {return FileChannel.open(directory.resolve("ledger.lock"),Set.of(StandardOpenOption.CREATE,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS),java.nio.file.attribute.PosixFilePermissions.asFileAttribute(java.nio.file.attribute.PosixFilePermissions.fromString("rw-------")));}
    private Path reservationPath(String key){return directory.resolve(key+".reservation.json");}
    private List<Reservation> entries()throws IOException {
        var entries=new ArrayList<Reservation>();try(var files=Files.list(directory)) {for(var file:files.filter(p->p.getFileName().toString().endsWith(".reservation.json")).toList())entries.add(read(file));}return entries;
    }
    private Reservation read(Path path)throws IOException {
        try{
            if(!Files.isRegularFile(path,LinkOption.NOFOLLOW_LINKS)||Files.size(path)>4096)throw new IOException("LEDGER_INVALID");
            var r=JSON.readValue(Files.readAllBytes(path),Reservation.class);
            if(!path.getFileName().toString().equals(r.key()+".reservation.json")||!Set.of("PRIOR","PREPARATION","MAIN").contains(r.phase())||!r.requestSha256().matches("[a-f0-9]{64}")||r.reservedUsd().signum()<=0)throw new IOException("LEDGER_INVALID");return r;
        }catch(RuntimeException invalid){throw new IOException("LEDGER_INVALID");}
    }
}
