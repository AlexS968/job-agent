package com.alexs.jobagent.skills.scoring;

import static com.alexs.jobagent.skills.scoring.SkillMatchCalculator.*;
import static com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance.*;
import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;

class SkillMatchCalculatorTest {
    private static Requirement item(Importance importance, boolean core, String name, Integer level) {
        return new Requirement(importance, core, List.of(Alternative.numeric(name,level,3,2)));
    }
    private static Requirement core(Integer level) { return item(REQUIRED,true,"Java",level); }
    private static Requirement required(String name,Integer level) { return item(REQUIRED,false,name,level); }
    private static Requirement preferred(String name,Integer level) { return item(PREFERRED,false,name,level); }
    private static Result result(Requirement... items) { return new SkillMatchCalculator().calculate(List.of(items)); }
    private static void score(double expected, Result actual) { assertEquals(expected,actual.score(),1e-6); }
    @Test void explicitFloorSurvivesYearsAndMentionDeduplication() {
        var extractor=new ScoringRequirements(com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary.create());
        var document=extractor.extract("", "Requirements: Java (good), 5+ years\nDuties: Java",java.util.Map.of());
        var javaTerm=document.groups().getFirst().alternatives().getFirst();
        assertEquals(4,javaTerm.target());
        assertEquals(3,javaTerm.floor());
        assertEquals("explicit",javaTerm.floorSource());
        assertEquals(State.MINOR,Alternative.numeric(javaTerm.id(),2,javaTerm.target(),javaTerm.floor()).state());
        var expert=extractor.extract("","Java expert required",java.util.Map.of()).groups().getFirst().alternatives().getFirst();
        assertEquals(State.SEVERE,Alternative.numeric(expert.id(),2,expert.target(),expert.floor()).state());
    }

    @Test void overlappingPreferredGroupDoesNotEraseIndependentMandatoryFact() {
        var extractor=new ScoringRequirements(com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary.create());
        var snapshot=extractor.extract("","Java required; Java or Kotlin preferred",java.util.Map.of());
        assertEquals(1,snapshot.groups().size());
        assertEquals(REQUIRED,snapshot.groups().getFirst().importance());
        assertFalse(snapshot.unresolved().isEmpty());
    }

    @Test void t1BlockerAndT2PreferredBasket() {
        var blocked=result(core(0),required("Docker",4),required("Kubernetes",4));
        score(25,blocked); assertEquals(Section.BLOCKERS,blocked.section());
        for (int i=0;i<3;i++) {
            var r=result(core(3),required("SQL",4),preferred("Kubernetes",List.of(0,2,4).get(i)));
            score(List.of(80d,92.5,100d).get(i),r);
            assertEquals(Section.FITS,r.section());
        }
    }
    @Test void t3MinorAndSevereFloor() {
        var rest=List.of(required("Spring",3),required("SQL",4),required("Git",4));
        var minor=result(core(1),rest.get(0),rest.get(1),rest.get(2));
        score(70,minor); assertEquals(State.MINOR,minor.worstKnownRequired());
        var severe=new Requirement(REQUIRED,true,List.of(Alternative.numeric("Java",1,3,3)));
        var capped=result(severe,rest.get(0),rest.get(1),rest.get(2));
        score(60,capped); assertEquals(Section.SERIOUS_SHORTFALL,capped.section());
    }
    @Test void t4UnknownAndT5Alternatives() {
        var sql=required("SQL",3); var docker=required("Docker",2);
        var unknown=result(core(3),required("Kafka",null),sql,docker);
        score(90.625,unknown); assertEquals(.8,unknown.coverage(),1e-6);
        assertTrue(unknown.preliminary()); assertEquals(92.5,unknown.potential(),1e-6);
        for (Integer level : java.util.Arrays.asList(3,0,null)) {
            var group=new Requirement(REQUIRED,true,List.of(Alternative.numeric("Java",0,3,2),Alternative.numeric("Kotlin",level,3,2)));
            var r=result(group,sql,docker);
            if(level==null) assertEquals(State.UNKNOWN,r.items().getFirst().eligibility());
            else if(level==0) assertEquals(Section.BLOCKERS,r.section());
            else { score(90.625,r); assertEquals(State.MET,r.items().getFirst().eligibility()); }
        }
    }
    @Test void t6ExpertAndT7PreferredWeight() {
        for(int level : List.of(2,3)) {
            var expert=new Requirement(REQUIRED,true,List.of(Alternative.numeric("Java",level,4,4)));
            score(level==2?60:80.625,result(expert,required("SQL",4),required("Docker",2)));
        }
        var many=new java.util.ArrayList<Requirement>(); many.add(core(2));
        IntStream.range(0,10).forEach(i->many.add(preferred("P"+i,4)));
        score(70,new SkillMatchCalculator().calculate(many)); score(62.5,result(core(2)));
    }
    @Test void t8MentionT11UnassessedAndEmptyBaskets() {
        var r=result(core(3),required("SQL",3),item(MENTIONED,false,"Terraform",0));
        score(80,r); assertNull(r.items().getLast().eligibility());
        var unknown=result(preferred("Terraform",null)); assertNull(unknown.score());
        assertNull(unknown.coverage()); assertNull(unknown.potential());
        assertTrue(unknown.noRequiredDetected()); assertEquals(Section.INSUFFICIENT_DATA,unknown.section());
        var onlyPreferred=result(preferred("Terraform",4)); score(100,onlyPreferred); assertNull(onlyPreferred.potential());
    }
    @Test void t12AllUnknownT13KnownBlockerAndT14Years() {
        var unknown=result(core(null),required("SQL",null)); assertNull(unknown.score());
        assertEquals(100d,unknown.potential()); assertEquals(Section.INSUFFICIENT_DATA,unknown.section());
        var blocker=result(core(0),required("Kafka",null)); assertEquals(Section.BLOCKERS,blocker.section());
        assertTrue(blocker.preliminary()); assertEquals(25d,blocker.potential());
        var java=Alternative.numeric("Java",3,SkillMatchPolicy.yearsTarget(5),SkillMatchPolicy.DEFAULT_FLOOR);
        assertEquals(.8,java.fulfilment(),1e-6); assertEquals(State.MET,java.state());
        assertEquals(List.of(1,2,2,3,3,4),List.of(.5,1d,2d,3d,4d,5d).stream().map(SkillMatchPolicy::yearsTarget).toList());
    }
    @Test void t9DeduplicationT10UnclearAndOverlappingOrEvidence() {
        var dictionary=com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary.create();
        var extractor=new ScoringRequirements(dictionary);
        var snapshot=extractor.extract("", "Requirements:\nDocker\nDuties:\nDocker",java.util.Map.of());
        assertEquals(1,snapshot.groups().size());var docker=snapshot.groups().getFirst();
        assertEquals(REQUIRED,docker.importance());assertEquals(2,docker.alternatives().getFirst().evidence().size());
        var unclear=extractor.extract("","Java",java.util.Map.of()).groups().getFirst();
        assertEquals(PREFERRED,unclear.importance());assertTrue(unclear.importanceUncertain());
        var alternatives=extractor.extract("","Java or Kotlin required; Java preferred",java.util.Map.of());
        assertTrue(alternatives.unresolved().isEmpty());assertEquals(1,alternatives.groups().size());
        assertEquals(REQUIRED,alternatives.groups().getFirst().importance());
        assertEquals(2,alternatives.groups().getFirst().alternatives().size());
        assertEquals(2,alternatives.groups().getFirst().alternatives().getFirst().evidence().size());
        assertFalse(extractor.extract("","Java/Kotlin",java.util.Map.of()).unresolved().isEmpty());
    }
    @Test void specialistsUseSeparateFactsAndExpiry() {
        var date=java.time.LocalDate.of(2026,1,1);
        assertEquals(true,QualificationEvidence.certificate(true,date,date).met());
        assertEquals(false,QualificationEvidence.certificate(true,date,date.plusDays(1)).met());
        assertNull(QualificationEvidence.certificate(null,null,date).met());
        var bachelor=new QualificationEvidence.Education("ACADEMIC",QualificationEvidence.AcademicLevel.BACHELOR,"Computing");
        var master=new QualificationEvidence.Education("ACADEMIC",QualificationEvidence.AcademicLevel.MASTER,"Computing");
        assertEquals(true,QualificationEvidence.education(bachelor,master).met());
        assertEquals(false,QualificationEvidence.education(master,bachelor).met());
        assertNull(QualificationEvidence.education(bachelor,new QualificationEvidence.Education("VOCATIONAL",null,"Computing")).met());
        assertNull(QualificationEvidence.education(bachelor,new QualificationEvidence.Education("ACADEMIC",QualificationEvidence.AcademicLevel.MASTER,"IT")).met());
        assertEquals(4,ScoringRequirements.languageLevel("native"));assertEquals(1,ScoringRequirements.languageLevel("A2"));
    }
}
