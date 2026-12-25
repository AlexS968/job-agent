package com.alexs.jobagent.evaluation.requirements.comparison;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Instant;
import java.util.*;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;
import static com.alexs.jobagent.evaluation.requirements.comparison.LiveModelTransport.*;

/** A single synthetic case and one invocation per provider. No private input path. */
final class LiveModelSmoke {
    record ProviderResult(String provider, String status, Receipt transport, ModelComparisonRunner.Row evaluation,
                          Map<String,Object> budget, RunningModel runningModel) {}
    record Report(String scope, String vacancy, String sourceSha256, String promptSha256, String schemaSha256,
                  LocalModel installed, String localMetadataStatus, List<ProviderResult> results, boolean passed) {}
    static Report run(Path root,Path output,Exchange exchange,java.util.function.Supplier<String> key) throws IOException {
        Path directory=privateDirectory(output);
        var runner=new ModelComparisonRunner(); ModelComparisonRunner.Case item;
        try {
            item=runner.load(root).stream().filter(c->c.id().equals("mandatory") && c.population().equals("SYNTHETIC_EXAMPLE")).findFirst().orElseThrow();
            if(!"C++ required".equals(item.fixture().source().text()) || item.gold()!=ModelComparisonRunner.Gold.EXCLUDE)throw new IOException("SMOKE_FIXTURE_CHANGED");
        } catch(Exception failure){throw new IOException("SMOKE_FIXTURE_UNAVAILABLE");}
        var source=item.fixture().source();
        // Durable create-only reservation. An interrupted or failed run is never replayed into this directory.
        write(directory.resolve("reservation.json"),JSON.writeValueAsBytes(Map.of("scope","SYNTHETIC_ONLY","created",Instant.now().toString(),"sourceSha256",source.digest(),
            "anthropicAttempts",1,"ollamaAttempts",1,"reservedUsd",RESERVED,"ceilingUsd",SMOKE_CEILING,"retries",0)));
        LocalModel installed=null; String metadataStatus="OK"; var results=new ArrayList<ProviderResult>();
        try {installed=inspectLocal(exchange);}
        catch(TransportFailure failure){metadataStatus=failure.code;}
        catch(InterruptedException failure){Thread.currentThread().interrupt();metadataStatus="INTERRUPTED";}
        catch(IOException|RuntimeException failure){metadataStatus="OLLAMA_METADATA_IO";}
        if(installed!=null)results.add(invoke(runner,item,localPin(installed),exchange,()->null,directory,installed));
        else results.add(new ProviderResult("OLLAMA","SKIPPED_METADATA",null,null,Map.of(),null));
        if(!Thread.currentThread().isInterrupted())results.add(invoke(runner,item,cloudPin(),exchange,key,directory,null));
        else results.add(new ProviderResult("ANTHROPIC","SKIPPED_INTERRUPTED",null,null,Map.of(),null));
        boolean passed=results.stream().allMatch(r->r.status().equals("PASS"));
        var report=new Report("SYNTHETIC_ONLY_LIVE_SMOKE",item.id(),source.digest(),sha(PROMPT),sha(SCHEMA_TEXT),installed,metadataStatus,List.copyOf(results),passed);
        write(directory.resolve("smoke-report.json"),JSON.writeValueAsBytes(report));
        return report;
    }
    private static ProviderResult invoke(ModelComparisonRunner runner,ModelComparisonRunner.Case item,Pin pin,Exchange exchange,
                                         java.util.function.Supplier<String> key,Path directory,LocalModel installed) throws IOException {
        var budget=new Budget(1,(long)INPUT_LIMIT+OUTPUT_LIMIT,pin.provider()==Provider.ANTHROPIC?SMOKE_CEILING:java.math.BigDecimal.ZERO);
        var transport=new LiveModelTransport(pin,exchange,key);
        var row=runner.transportTrial(item,pin,budget,transport,1);
        var receipt=transport.receipt(); var response=transport.rawResponse();
        if(response!=null)write(directory.resolve(pin.provider().name().toLowerCase(Locale.ROOT)+"-response.json"),response);
        String status="PASS"; RunningModel running=null;
        if(receipt==null || !"OK".equals(receipt.transportCode()) || receipt.inputTokens()==null || receipt.outputTokens()==null)status="TRANSPORT_FAILED";
        else if(!"NONE".equals(row.outcome()) || !"COMPLETE".equals(row.extractionStatus()) || row.quoteIssues().total()!=0)status="VALIDATION_FAILED";
        else if(row.visibility()!=SkillsReplay.Decision.EXCLUDE || row.raw().counts().getOrDefault("requiredCorrect",0L)!=1L)status="EVALUATION_MISMATCH";
        if(installed!=null && receipt!=null && Integer.valueOf(200).equals(receipt.httpStatus())) {
            try {
                running=inspectRunning(exchange,installed);
                if(running.context()==null)status="OLLAMA_CONTEXT_UNVERIFIED";
            } catch(TransportFailure failure){status=failure.code;}
            catch(InterruptedException failure){Thread.currentThread().interrupt();status="INTERRUPTED";}
            catch(IOException|RuntimeException failure){status="OLLAMA_RUNNING_IO";}
        }
        var result=new ProviderResult(pin.provider().name(),status,receipt,row,budget.receipt(),running);
        write(directory.resolve(pin.provider().name().toLowerCase(Locale.ROOT)+"-receipt.json"),JSON.writeValueAsBytes(result));
        return result;
    }
    private static String sha(String value){
        try {return HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(value.getBytes(java.nio.charset.StandardCharsets.UTF_8)));}
        catch(Exception impossible){throw new IllegalStateException("SHA256_UNAVAILABLE");}
    }
    private static Path privateDirectory(Path path) throws IOException {
        if(!path.isAbsolute())throw new IOException("SMOKE_OUTPUT_INVALID");
        Path actual=path.toRealPath();
        for(Path candidate:List.of(path.normalize(),actual))for(Path parent=candidate;parent!=null;parent=parent.getParent())
            if(Files.exists(parent.resolve(".git"),LinkOption.NOFOLLOW_LINKS))throw new IOException("SMOKE_OUTPUT_INVALID");
        if(!Files.isDirectory(actual) || !Files.getPosixFilePermissions(actual).equals(PosixFilePermissions.fromString("rwx------")))throw new IOException("SMOKE_OUTPUT_INVALID");
        // A fresh directory is required; any evidence from an earlier attempt blocks reuse.
        try(var files=Files.list(actual)){if(files.findAny().isPresent())throw new IOException("SMOKE_OUTPUT_NOT_EMPTY");}
        return actual;
    }
    private static void write(Path path,byte[] content) throws IOException {
        try(var channel=FileChannel.open(path,Set.of(StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")))) {
            var bytes=ByteBuffer.wrap(content);while(bytes.hasRemaining())channel.write(bytes);channel.force(true);
        }
    }
}
