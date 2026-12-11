package com.alexs.jobagent.source.service;
import static org.junit.jupiter.api.Assertions.*;
import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.service.SkillCaptureService;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import java.util.*;

/** Synthetic documented provider formats; not retained production payloads. */
class ProviderSkillsCaptureTest {
 private final JsonMapper json=new JsonMapper();
 private final SkillDictionary dictionary=ProposedSkillDictionary.create();
 private MatchResultDTO scan(String raw) {
  String text=SkillCaptureService.publicText(raw);
  var source=new SourceDTO("synthetic","revision",text);
  var doc=new DictionaryRequirementScanner(dictionary).scan(source);
  new RequirementContractValidator().validate(doc,source);
  return new RequirementMatcher(dictionary,RequirementsPolicy.approvedB()).match(doc,source,
   new InventoryDTO("synthetic",Map.of(dictionary.resolve("Java").orElseThrow(),CapabilityDTO.level(Level.GOOD))));
 }
 @Test void leverListsAndClosingAreNotOmittedWithOrWithoutIntroRequirements() {
  for(String intro:List.of("<p>Build services.</p>","<h3>Requirements:</h3><ul><li>Java</li></ul>")) {
   var payload=json.createObjectNode();payload.put("description",intro);
   payload.putArray("lists").addObject().put("text","Requirements").put("content","<li>Docker</li>");
   payload.put("additional","<h3>Preferred skills:</h3><ul><li>Go</li></ul>");
   String full=LeverSourceAdapter.skillsCaptureInput(payload,intro).content(),text=SkillCaptureService.publicText(full);
   assertTrue(text.contains("Requirements:"));assertTrue(text.contains("- Docker"));assertTrue(text.contains("- Go"));
   var result=scan(full);
   assertTrue(result.groups().stream().anyMatch(g->g.requirement() instanceof LeafDTO l&&l.name().equals("Docker")));
   assertTrue(result.summary().get(Strength.REQUIRED).get(MatchResultDTO.Outcome.NOT_ASSESSED)>0);
   assertFalse(result.groups().stream().allMatch(g->g.outcome()==MatchResultDTO.Outcome.COVERED));
  }
 }
 @Test void captureSeparationDoesNotAddHeadingNormalization() {
  var payload=json.createObjectNode().put("description","<p>Java</p>");
  payload.putArray("lists").addObject().put("text"," Requirements:").put("content","<li>Docker</li>");
  assertTrue(LeverSourceAdapter.skillsCaptureInput(payload,"<p>Java</p>").content().contains("<h3> Requirements:</h3>"));
 }
 @Test void supplementarySizeAndTypeFailuresHaveExplicitBoundedStates() {
  var payload=json.createObjectNode().put("description","Primary stays valid");
  payload.putArray("lists").addObject().put("text","Requirements").put("content","X".repeat(1_000_000));
  var oversized=LeverSourceAdapter.skillsCaptureInput(payload,"Primary stays valid");
  assertEquals(com.alexs.jobagent.source.dto.SkillsCaptureInputDTO.State.OVERSIZE,oversized.state());assertNull(oversized.content());
  payload.putArray("lists").addObject().put("text","Requirements").put("content",42);
  var unavailable=LeverSourceAdapter.skillsCaptureInput(payload,"Primary stays valid");
  assertEquals(com.alexs.jobagent.source.dto.SkillsCaptureInputDTO.State.UNAVAILABLE,unavailable.state());assertNull(unavailable.content());
 }
 @Test void greenhouseDecodesOneEnvelopePreservingHeadingsBulletsAndOffsets() {
  String encoded="&lt;h3&gt;Requirements:&lt;/h3&gt;&lt;ul&gt;&lt;li&gt;Java&lt;/li&gt;&lt;li&gt;Docker&lt;/li&gt;&lt;/ul&gt;";
  String decoded=GreenhouseSourceAdapter.decodedContent(encoded),text=SkillCaptureService.publicText(decoded);
  assertTrue(text.contains("Requirements:"));assertTrue(text.contains("- Docker"));assertFalse(text.contains("&lt;"));
  assertEquals(decoded,GreenhouseSourceAdapter.decodedContent(decoded));
  String literal="<p>Literal &lt;Java&gt; &amp; text</p>";
  assertEquals(literal,GreenhouseSourceAdapter.decodedContent(literal));
  assertTrue(SkillCaptureService.publicText(literal).contains("<Java> & text"));
  assertEquals("&lt;p&gt;literal",GreenhouseSourceAdapter.decodedContent("&amp;lt;p&amp;gt;literal"));
  assertEquals("C & C++",GreenhouseSourceAdapter.decodedContent("C &amp; C++"));
  var source=new SourceDTO("synthetic","revision",text);var document=new DictionaryRequirementScanner(dictionary).scan(source);
  new RequirementContractValidator().validate(document,source);
  assertEquals(2,document.groups().size());
 }
 @Test void linkedinPlainAndHimalayasHtmlKeepRequirements() {
  assertFalse(scan("Required skills: Java").groups().isEmpty());
  assertFalse(scan("<h3>Requirements:</h3><ul><li>Java</li></ul>").groups().isEmpty());
 }
}
