package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import com.alexs.jobagent.skills.scoring.ScoringRequirements;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator.State;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.time.Clock;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;

class AdvisoryMatchResolverTest {
    private static final String STATE = "matchState";
    private static final String NAME = "Fixture";
    private static final String ID = UUID.randomUUID().toString();
    private final JsonMapper json = new JsonMapper();

    private Map<String,Object> resolve(Kind kind, String payload, List<ScoringRequirements.Term> candidates) {
        var definition = new SkillDictionary.DefinitionDTO(SkillId.parse(ID),kind,List.of(NAME),"fixture");
        var dictionary = new SkillDictionary("test",List.of(definition),List.of());
        var scoring = new SkillScoreRefresh(null,json,dictionary,Clock.systemUTC());
        var resolver = new AdvisoryMatchResolver(scoring,dictionary,candidates);
        var term = new AdvisoryContract.Term(NAME,kind.name(),new QuoteDTO(0,7,NAME),null,null,List.of());
        var row = new LinkedHashMap<String,Object>();
        resolver.resolve(row,term,ID,json.readTree(payload));
        return row;
    }

    @Test void factsRetainTheirOwnUnits() {
        assertEquals(State.MET,resolve(Kind.LANGUAGE,"{\"fact\":\"C1\"}",List.of()).get(STATE));
        assertEquals(State.UNKNOWN,resolve(Kind.LANGUAGE,"{\"fact\":\"B2\"}",List.of()).get(STATE));
        assertEquals(State.BLOCKER,resolve(Kind.LANGUAGE,"{\"fact\":\"none\"}",List.of()).get(STATE));
        assertEquals(State.UNKNOWN,resolve(Kind.EDUCATION,"{\"level\":4}",List.of()).get(STATE));
        assertEquals(State.MET,resolve(Kind.CERTIFICATION,"{\"fact\":{\"held\":true}}",List.of()).get(STATE));
        var expired = resolve(Kind.CERTIFICATION,"{\"fact\":{\"held\":true,\"expiry\":\"2000-01-01\"}}",List.of());
        assertEquals(State.BLOCKER,expired.get(STATE));
    }

    @Test void overlappingRequirementKeepsItsOwnFloor() {
        var evidence = new ScoringRequirements.Evidence(0,7,NAME);
        var match = new ScoringRequirements.Term(ID,NAME,"TECHNOLOGY",4,4,"explicit","explicit",true,null,
            List.of(evidence),List.of());
        var row = resolve(Kind.TECHNOLOGY,"{\"level\":3}",List.of(match));
        assertEquals("DETERMINISTIC",row.get("matchOrigin"));
        assertEquals(4,row.get("target"));
        assertEquals(4,row.get("floor"));
        assertEquals(State.MINOR,row.get(STATE));
        var duplicate = resolve(Kind.TECHNOLOGY,"{\"level\":3}",List.of(match,match));
        assertEquals(State.UNKNOWN,duplicate.get(STATE));
        assertFalse(duplicate.containsKey("floor"));
    }

    @Test void serializedAssessmentRetainsLevelOrStructuredFact() {
        var numeric = resolve(Kind.TECHNOLOGY, "{\"level\":4,\"fact\":\"unused\"}", List.of());
        var certificate = resolve(Kind.CERTIFICATION, "{\"level\":null,\"fact\":{\"held\":true}}", List.of());
        assertEquals(4, json.valueToTree(numeric).path("assessment").asInt());
        assertEquals(json.readTree("{\"held\":true}"), json.valueToTree(certificate).path("assessment"));
    }
}
