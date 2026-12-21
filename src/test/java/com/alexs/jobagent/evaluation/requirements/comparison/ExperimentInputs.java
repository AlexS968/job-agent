package com.alexs.jobagent.evaluation.requirements.comparison;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

final class ExperimentInputs {
    private ExperimentInputs(){}
    static PrivateGoldReplay.Dataset synthetic(Path root)throws Exception{
        var shortCase=new ModelComparisonRunner().load(root).stream().filter(c->c.id().equals("mandatory")&&c.population().equals("SYNTHETIC_EXAMPLE")).findFirst().orElseThrow();
        if(!shortCase.fixture().source().text().equals("C++ required"))throw new IOException("SHORT_FIXTURE_CHANGED");
        byte[] longBytes=Files.readAllBytes(root.resolve("src/test/resources/requirements/synthetic-long-v1.json"));
        var longCase=new PrivateGoldReplay().load(longBytes,false).cases().getFirst();
        String combined=ExperimentFiles.sha(ExperimentFiles.canonical(List.of(ExperimentFiles.sha(Files.readAllBytes(root.resolve(ModelComparisonRunner.EXAMPLE))),ExperimentFiles.sha(longBytes))));
        return new PrivateGoldReplay.Dataset(combined,List.of(shortCase,longCase));
    }
    static PrivateGoldReplay.Dataset privateInput(Path path,String hash)throws IOException{return new PrivateGoldReplay().load(ExperimentFiles.readInput(path,hash),true);}
    static void ownerGate(PrivateGoldReplay.Dataset dataset,Path receipt,String receiptSha)throws IOException {
        var review=JSON.readTree(ExperimentFiles.readInput(receipt,receiptSha));
        if(!dataset.sha256().equals(review.path("datasetSha256").asText())||!ExperimentFiles.sha(ModelProtocol.PROMPT.getBytes(java.nio.charset.StandardCharsets.UTF_8)).equals(review.path("promptSha256").asText())||!review.path("transmissionApproved").isBoolean()||!review.path("transmissionApproved").asBoolean()||!"APPROVED".equals(review.path("status").asText()))throw new IOException("OWNER_GATE_REQUIRED");
        var replay=new PrivateGoldReplay().replay(dataset);if(!replay.aggregate().usableThresholdMet())throw new IOException("GOLD_REPLAY_THRESHOLD");
        var actual=new TreeSet<String>();for(var discrepancy:replay.reconciliation())actual.add(dataset.cases().get(discrepancy.caseNumber()-1).id());
        var reviewed=new TreeSet<String>();var ids=review.path("reconciledCaseIds");if(!ids.isArray())throw new IOException("OWNER_RECONCILIATION_REQUIRED");for(var id:ids)if(!id.isString()||!reviewed.add(id.asText()))throw new IOException("OWNER_RECONCILIATION_REQUIRED");
        if(!actual.equals(reviewed))throw new IOException("OWNER_RECONCILIATION_REQUIRED");
    }
}
