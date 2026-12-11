package com.alexs.jobagent.evaluation.requirements;
import static org.junit.jupiter.api.Assertions.*;
import static com.alexs.jobagent.evaluation.requirements.ContractFixtures.*;
import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import java.util.*;
import org.junit.jupiter.api.Test;
class NegatedCoverageTest {
 @Test void standaloneNegationRetainsEvidenceWithoutCoveragePartition() {
  for(String text:List.of("Java is not required","Java ist nicht erforderlich")) {
   var src=source(text);var result=new RequirementMatcher(dictionary(),RequirementsPolicy.approvedB()).match(doc(src,leaf(src,"Java")),src,new InventoryDTO("synthetic",Map.of()));
   assertTrue(result.groups().getFirst().displayOnly());assertEquals("NEGATED_REQUIREMENT",result.groups().getFirst().reason());
   assertEquals(0,result.summary().values().stream().flatMap(c->c.values().stream()).mapToInt(Integer::intValue).sum());
   assertEquals(text,((LeafDTO)result.groups().getFirst().requirement()).evidence().text());
  }
 }
 @Test void mixedAndExcludesNegatedChildButRetainsGenuineUnknownRequirement() {
  var src=source("Java required; Docker not required");
  var java=new LeafDTO(Kind.TECHNOLOGY,"Java",quote(src.text(),"Java required"),null,null,List.of(),true);
  var docker=new LeafDTO(Kind.TECHNOLOGY,"Docker",quote(src.text(),"Docker not required"),null,null,List.of(),true);
  var group=new GroupDTO(Operator.AND,List.of(java,docker),true);
  var result=new RequirementMatcher(dictionary(),RequirementsPolicy.approvedB()).match(doc(src,group),src,inventory(dictionary(),"Java",InventoryDTO.Level.GOOD));
  assertEquals(MatchResultDTO.Outcome.COVERED,result.groups().getFirst().outcome());
  assertTrue(result.groups().getFirst().children().get(1).displayOnly());
  var unknown=source("Requirements:\n- Java");
  var doc=new DictionaryRequirementScanner(dictionary()).scan(unknown);
  assertFalse(new RequirementMatcher(dictionary(),RequirementsPolicy.approvedB()).match(doc,unknown,new InventoryDTO("synthetic",Map.of())).groups().getFirst().displayOnly());
 }
}
