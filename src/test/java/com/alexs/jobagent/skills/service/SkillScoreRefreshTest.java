package com.alexs.jobagent.skills.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import com.alexs.jobagent.evaluation.requirements.model.*;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.jdbc.core.*;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

class SkillScoreRefreshTest {
    private static final JsonMapper JSON = new JsonMapper();
    private static final Clock CLOCK = Clock.fixed(Instant.parse("2026-12-12T12:00:00Z"),ZoneOffset.UTC);
    private static final String JAVA = "78efb7c7-e1dd-4cfe-ae1f-a886914b2138";
    private static final String KOTLIN = "11d5d296-c2b7-4e20-9ee8-0581ed930420";
    private static final String CERTIFICATE = "e485c275-ff4d-4b92-b3d7-9794afd5b6f8";
    private static final String EDUCATION = "00000000-0000-0000-0000-000000000001";
    private static final String ENGLISH = "0580cb3d-91cb-46c3-985b-b319f5e952c5";
    private static final String TEAMWORK = "565e7ad4-1d06-41b5-b104-9ba3f0705fe9";

    /** Exercises the real next/load/assess/project/save path; only JDBC transport is synthetic.
     * Real SQL, roles and transactions remain covered by SkillsPipelineIT. */
    private static final class Fixture extends JdbcTemplate {
        String text = "Required skills: Java";
        final Map<String,String> owner = new LinkedHashMap<>(), classifications = new LinkedHashMap<>();
        final List<String> edits = new ArrayList<>();
        final List<String> queries = new ArrayList<>();
        boolean work = true, active = true, failInsert;
        int inserted = 1;
        Object[] saved;
        @Override public <T> T query(String sql, ResultSetExtractor<T> extractor, Object... args) {
            queries.add(sql);
            ResultSet rs = mock(ResultSet.class);
            try {
                when(rs.next()).thenReturn(work);
                when(rs.getLong(1)).thenReturn(7L); when(rs.getLong(7)).thenReturn(44L);
                when(rs.getString(2)).thenReturn("Synthetic role"); when(rs.getString(3)).thenReturn(text);
                when(rs.getString(4)).thenReturn("source-revision");
                when(rs.getString(5)).thenReturn("00000000-0000-0000-0000-000000000000");
                when(rs.getString(6)).thenReturn("dictionary-b-v1");
                return extractor.extractData(rs);
            } catch (SQLException failure) { throw new AssertionError(failure); }
        }
        @Override public void query(String sql, RowCallbackHandler handler, Object... args) {
            queries.add(sql);
            if (sql.contains("jsonb_strip_nulls")) {
                edits.forEach(edit -> row(handler, null, edit));
            } else {
                var rows = sql.contains("classification") ? classifications : owner;
                rows.forEach((id,value) -> row(handler,id,value));
            }
        }
        private void row(RowCallbackHandler handler, String id, String value) {
            ResultSet rs = mock(ResultSet.class);
            try {
                when(rs.getString(1)).thenReturn(id == null ? value : id);
                when(rs.getString(2)).thenReturn(value);
                handler.processRow(rs);
            } catch (SQLException failure) { throw new AssertionError(failure); }
        }
        @Override public <T> T queryForObject(String sql, Class<T> type, Object... args) {
            queries.add(sql);
            if (type == Boolean.class) { return type.cast(active); }
            return type.cast(sql.contains("skills_match_dependencies") ? "{\"policy\":\"skill-requirements-v2.2\",\"skills\":{}}" : "[]");
        }
        @Override public int update(String sql, Object... args) {
            queries.add(sql);
            if (sql.contains("INSERT INTO skill_match_calculations")) {
                saved = args;
                if (failInsert) { throw new DataAccessResourceFailureException("synthetic insert failure"); }
                return inserted;
            }
            return 1;
        }
        SkillDictionary dictionary() {
            var dictionary = ProposedSkillDictionary.create();
            var definitions = new ArrayList<>(dictionary.aliases().values().stream().distinct().map(dictionary::definition).toList());
            definitions.add(new SkillDictionary.DefinitionDTO(SkillId.parse(EDUCATION), Kind.EDUCATION,
                List.of("Bachelor","Master","Doctorate","Degree"),"synthetic-qualification"));
            return new SkillDictionary("synthetic",definitions,List.of());
        }
        SkillScoreRefresh service() { return new SkillScoreRefresh(this, JSON, dictionary(),CLOCK); }
        JsonNode run() {
            assertTrue(service().next("owner","alex-de",ignored -> {}).saved());
            return JSON.readTree((String)saved[9]);
        }
        JsonNode requirements() { return JSON.readTree((String)saved[7]); }
        void fact(String id, Object fact) {
            var payload = JSON.createObjectNode().putNull("level");
            payload.set("fact",JSON.valueToTree(fact)); owner.put(id,JSON.writeValueAsString(payload));
        }
        void level(String id, int value) { owner.put(id,"{\"level\":"+value+"}"); }
    }

    @Test void offlineComparisonReplaysActualRefreshGroupEligibilityAndCorrection() {
        var f = new Fixture();
        var replay = new com.alexs.jobagent.evaluation.requirements.comparison.SkillsReplay(f.dictionary());
        f.level(JAVA,0); f.level(KOTLIN,3);
        for(var text:List.of("Java required","Java preferred","Java or Kotlin required","Kotlin required")) {
            f.text=text;var actual=f.run();
            var owner=new LinkedHashMap<String,JsonNode>();f.owner.forEach((id,value)->owner.put(id,JSON.readTree(value)));
            var frozen=new com.alexs.jobagent.evaluation.requirements.comparison.SkillsReplay.Frozen("Synthetic role",text,owner,f.classifications,
                f.edits.stream().map(JSON::readTree).toList(),LocalDate.of(2026,12,12),com.alexs.jobagent.evaluation.requirements.comparison.SkillsReplay.Freshness.CURRENT);
            var result=replay.control(frozen);int blockers=0;
            for(var item:actual.path("items"))if(item.path("importance").asText().equals("REQUIRED")&&item.path("eligibility").asText().equals("BLOCKER"))blockers++;
            assertEquals(blockers,result.blockers(),text);
            assertEquals(actual.path("items").size(),result.calculation().items().size(),text);
            for(int i=0;i<actual.path("items").size();i++) {
                var expected=actual.path("items").get(i);var got=result.calculation().items().get(i);
                assertEquals(expected.path("importance").asText(),got.requirement().importance().name());
                assertEquals(expected.path("eligibility").isNull()?null:expected.path("eligibility").asText(),got.eligibility()==null?null:got.eligibility().name());
            }
        }
        f.text="Java required";f.edits.add("{\"alternative\":\""+JAVA+"\",\"importance\":\"PREFERRED\"}");
        var actual=f.run();var owner=new LinkedHashMap<String,JsonNode>();f.owner.forEach((id,value)->owner.put(id,JSON.readTree(value)));
        var frozen=new com.alexs.jobagent.evaluation.requirements.comparison.SkillsReplay.Frozen("Synthetic role",f.text,owner,f.classifications,
            f.edits.stream().map(JSON::readTree).toList(),LocalDate.of(2026,12,12),com.alexs.jobagent.evaluation.requirements.comparison.SkillsReplay.Freshness.CURRENT);
        assertEquals("PREFERRED",actual.at("/items/0/importance").asString());assertEquals(0,replay.control(frozen).blockers());
    }

    @Test void certificateExpiryBoundsAreRetainedWithoutInventingLevels() {
        var f = new Fixture(); f.text = "AWS Developer certificate required";
        f.fact(CERTIFICATE,Map.of("held",true,"expiry","2026-12-20"));
        assertEquals("MET",f.run().at("/items/0/eligibility").asString());
        assertEquals(LocalDate.of(2026,12,20),f.saved[11]);
        assertEquals("CERTIFICATE_HELD",f.run().at("/items/0/qualificationReasons/"+CERTIFICATE).asString());
        f.fact(CERTIFICATE,Map.of("held",true,"expiry","2026-12-10"));
        assertEquals("BLOCKER",f.run().at("/items/0/eligibility").asString());
        assertEquals(LocalDate.of(2026,12,11),f.saved[10]);assertNull(f.saved[11]);
        f.fact(CERTIFICATE,Map.of("held",false));
        assertEquals("CERTIFICATE_NOT_HELD",f.run().at("/items/0/qualificationReasons/"+CERTIFICATE).asString());
        f.owner.clear();
        assertEquals("UNKNOWN",f.run().at("/items/0/eligibility").asString());
        f.fact(CERTIFICATE,Map.of());
        assertEquals("CERTIFICATE_UNASSESSED",f.run().at("/items/0/qualificationReasons/"+CERTIFICATE).asString());
    }

    @Test void educationUsesTypeAcademicLevelAndFieldRatherThanNumericScores() {
        var f = new Fixture(); f.text = "Required: Bachelor in Computing";
        assertEquals("EDUCATION_TYPE_UNRESOLVED",f.run().at("/items/0/qualificationReasons/"+EDUCATION).asString());
        f.fact(EDUCATION,Map.of("type","ACADEMIC","level","MASTER","field","Computing"));
        assertEquals("MET",f.run().at("/items/0/eligibility").asString());
        f.fact(EDUCATION,Map.of("type","ACADEMIC","level","MASTER","field","Physics"));
        assertEquals("EDUCATION_FIELD_UNRESOLVED",f.run().at("/items/0/qualificationReasons/"+EDUCATION).asString());
        f.text="Master required"; f.fact(EDUCATION,Map.of("type","ACADEMIC","level","BACHELOR"));
        assertEquals("BLOCKER",f.run().at("/items/0/eligibility").asString());
        f.fact(EDUCATION,Map.of("type","VOCATIONAL"));
        assertEquals("UNKNOWN",f.run().at("/items/0/eligibility").asString());
        f.fact(EDUCATION,Map.of("type","ACADEMIC"));
        assertEquals("ACADEMIC_LEVEL_UNRESOLVED",f.run().at("/items/0/qualificationReasons/"+EDUCATION).asString());
        f.text="Degree required"; f.fact(EDUCATION,Map.of("type","ACADEMIC","level","MASTER"));
        assertEquals("EDUCATION_TYPE_UNRESOLVED",f.run().at("/items/0/qualificationReasons/"+EDUCATION).asString());
        f.fact(EDUCATION,"unstructured");
        assertEquals("UNKNOWN",f.run().at("/items/0/eligibility").asString());
    }

    @Test void languageEvidenceAndOwnerClassificationStaySeparateFromNumericLevels() {
        var f = new Fixture(); f.text="English C1 required";f.fact(ENGLISH,"B2");
        assertEquals("MINOR",f.run().at("/items/0/eligibility").asString());
        f.owner.clear();assertEquals("UNKNOWN",f.run().at("/items/0/eligibility").asString());
        f.text="Teamwork required";f.level(TEAMWORK,3);f.classifications.put(TEAMWORK,"SOFT");
        f.edits.add("{\"alternative\":\""+TEAMWORK+"\",\"importance\":\"REQUIRED\"}");
        assertEquals("PREFERRED",f.run().at("/items/0/importance").asString());
        assertFalse(f.requirements().at("/groups/0/alternatives/0/mandatoryAllowed").asBoolean());
    }

    @Test void accumulatedOverridesKeepFloorEvidenceAndSourceScopedDependencyIds() {
        var f = new Fixture();f.level(JAVA,2);f.text="Java good required";
        f.edits.add("{\"alternative\":\""+JAVA+"\",\"target\":4,\"recordedAt\":\"2026-12-11\"}");
        f.edits.add("{\"alternative\":\""+JAVA+"\",\"importance\":\"PREFERRED\",\"recordedAt\":\"2026-12-12\"}");
        var result=f.run();assertEquals("PREFERRED",result.at("/items/0/importance").asString());
        assertEquals(4,result.at("/items/0/alternatives/0/target").asInt());
        assertEquals(3,result.at("/items/0/alternatives/0/floor").asInt());
        assertEquals("explicit",result.at("/items/0/alternatives/0/floorSource").asString());
        assertEquals("2026-12-12",result.at("/items/0/overrides/0/recordedAt").asString());
        f.edits.add("{\"alternative\":\""+JAVA+"\",\"importance\":\"REQUIRED\"}");
        assertEquals("MINOR",f.run().at("/items/0/eligibility").asString());
        assertTrue(f.queries.stream().anyMatch(q->q.contains("skills_match_fence")));
        assertTrue(f.queries.stream().anyMatch(q->q.contains("sourceRevision")));
    }

    @Test void unknownAlternativesHaveGroupAwareEffectsAndUnresolvedTextKeepsEvidence() {
        var f=new Fixture();f.text="Java or Kotlin required";f.level(JAVA,3);
        assertEquals("GROUP_BLOCKER_RULED_OUT",f.run().at("/items/0/assessmentEffects/"+KOTLIN).asString());
        f.level(JAVA,0);assertEquals("BLOCKER_POSSIBLE",f.run().at("/items/0/assessmentEffects/"+KOTLIN).asString());
        f.text="Java or Kotlin preferred";
        assertEquals("PREFERRED_ONLY",f.run().at("/items/0/assessmentEffects/"+KOTLIN).asString());
        f.text="Java/Kotlin required";
        var unresolved=f.run();assertTrue(unresolved.get("additionalRequirementsUnknown").asBoolean());
        assertEquals(f.text,unresolved.at("/items/0/unresolved/text").asString());
    }

    @Test void selectedWorkClaimsItsSourceAndReportsTheSavedStep() {
        var f = new Fixture();
        var selected = new ArrayList<Long>();
        var attempted = new HashSet<Long>(Set.of(99L));
        var step = f.service().next("owner", "alex-de", selected::add, attempted);
        assertTrue(step.saved());
        assertEquals(7, step.cursor());
        assertEquals(List.of(7L), selected);
        assertEquals(Set.of(7L, 99L), attempted);
        assertEquals(7L, f.saved[2]);
    }

    @Test void emptySelectionDoesNotClaimAttemptOrSaveWork() {
        var f = new Fixture();
        f.work = false;
        var selected = new ArrayList<Long>();
        var attempted = new HashSet<Long>(Set.of(99L));
        var service = f.service();
        assertNull(service.next("owner", "alex-de", selected::add, attempted));
        assertTrue(selected.isEmpty());
        assertEquals(Set.of(99L), attempted);
        assertNull(f.saved);
        assertEquals(1, f.queries.size());
        assertNull(service.next("owner", "alex-de", selected::add));
        assertTrue(selected.isEmpty());
        assertEquals(2, f.queries.size());
    }

    @Test void freshnessRejectionAndWriteFailureNeverFabricateASavedCalculation() {
        var f=new Fixture();f.inserted=0;var attempted=new HashSet<Long>();var selected=new ArrayList<Long>();
        assertFalse(f.service().next("owner","alex-de",selected::add,attempted).saved());
        assertEquals(List.of(7L),selected);assertEquals(Set.of(7L),attempted);
        f.failInsert=true;
        var service=f.service();
        assertThrows(DataAccessResourceFailureException.class,()->service.next("owner","alex-de",selected::add,attempted));
        f.work=false;f.saved=null;
        assertNull(f.service().next("owner","alex-de",selected::add));assertNull(f.saved);
        f.active=false;assertFalse(f.service().active("owner"));f.active=true;assertTrue(f.service().active("owner"));
        f.service().progress("owner","alex-de",7);
        assertTrue(f.queries.getLast().contains("skill_match_refresh_progress"));
    }
}
