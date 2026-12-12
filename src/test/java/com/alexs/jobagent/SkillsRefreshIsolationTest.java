package com.alexs.jobagent;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import com.alexs.jobagent.skills.service.*;
import com.alexs.jobagent.skills.repository.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.dto.*;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.PlatformTransactionManager;
import tools.jackson.databind.json.JsonMapper;
class SkillsRefreshIsolationTest {
 @Test void activeScorePayloadFailureAdvancesOnlyThisBatchCursor() {
  var evidence=mock(SkillEvidenceRepository.class);
  var repo=mock(SkillComparisonRepository.class);
  var scoring=mock(com.alexs.jobagent.skills.service.SkillScoreRefresh.class);
  var dictionary=ProposedSkillDictionary.create();
  when(evidence.configuredDictionary()).thenReturn(dictionary.version());
  when(repo.scopes()).thenReturn(Collections.singletonList(new String[]{"owner","alex-de"}));
  when(scoring.active("owner")).thenReturn(true);
  when(scoring.next(eq("owner"),eq("alex-de"),any(),any())).thenAnswer(call->{
   call.<java.util.function.LongConsumer>getArgument(2).accept(10L);
   call.<java.util.Set<Long>>getArgument(3).add(10L);
   throw new IllegalStateException("synthetic malformed payload");
  }).thenAnswer(call->{
   call.<java.util.function.LongConsumer>getArgument(2).accept(11L);
   call.<java.util.Set<Long>>getArgument(3).add(11L);
   return new com.alexs.jobagent.skills.service.SkillScoreRefresh.Step(11L,true);
  }).thenReturn(null);
  var service=new SkillsRefreshService(evidence,repo,dictionary,Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),scoring);
  var outcome=service.refreshUntil(Instant.now().plusSeconds(5));
  assertEquals(1,outcome.failed());
  assertEquals(1,outcome.comparisonsSaved());
  verify(scoring).progress("owner","alex-de",10L);
  verify(scoring,never()).progress("owner","alex-de",11L);
 }
 @Test void emptyActiveSelectionTerminatesWithoutRecordingProgress() {
  var evidence=mock(SkillEvidenceRepository.class);
  var repo=mock(SkillComparisonRepository.class);
  var scoring=mock(SkillScoreRefresh.class);
  var dictionary=ProposedSkillDictionary.create();
  when(evidence.configuredDictionary()).thenReturn(dictionary.version());
  when(repo.scopes()).thenReturn(Collections.singletonList(new String[]{"owner","alex-de"}));
  when(scoring.active("owner")).thenReturn(true);
  var service=new SkillsRefreshService(evidence,repo,dictionary,Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),scoring);
  var outcome=service.refreshUntil(Instant.now().plusSeconds(5));
  assertEquals(0,outcome.failed());assertEquals(0,outcome.comparisonsSaved());
  verify(scoring,times(1)).next(eq("owner"),eq("alex-de"),any(),any());
  verify(scoring,never()).progress(anyString(),anyString(),anyLong());
  verify(repo,never()).inventory(anyString());
 }
 @Test void badScopeDoesNotPreventTheNextScopeAndRemainsRecoverable() {
  var evidence=mock(SkillEvidenceRepository.class);var repo=mock(SkillComparisonRepository.class);
  var dictionary=ProposedSkillDictionary.create();when(evidence.configuredDictionary()).thenReturn(dictionary.version());
  when(repo.scopes()).thenReturn(List.of(new String[]{"bad","alex-de"},new String[]{"good","alex-at"}));
  when(repo.inventory("bad")).thenThrow(new IllegalStateException("private payload must not be logged"));
  when(repo.inventory("good")).thenReturn(new InventoryDTO("synthetic",Map.of()));
  var service=new SkillsRefreshService(evidence,repo,dictionary,Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),mock(com.alexs.jobagent.skills.service.SkillScoreRefresh.class));
  assertEquals(1,service.refreshUntil(Instant.now().plusSeconds(5)).failed());verify(repo).inventory("good");
  reset(repo);when(repo.scopes()).thenReturn(Collections.singletonList(new String[]{"bad","alex-de"}));
  when(repo.inventory("bad")).thenReturn(new InventoryDTO("synthetic",Map.of()));
  assertEquals(0,service.refreshUntil(Instant.now().plusSeconds(5)).failed());verify(repo).inventory("bad");
 }
 @Test void malformedComparisonPayloadDoesNotBlockTheNextSource() {
  var e=mock(SkillEvidenceRepository.class);var r=mock(SkillComparisonRepository.class);var d=ProposedSkillDictionary.create();when(e.configuredDictionary()).thenReturn(d.version());
  when(r.scopes()).thenReturn(Collections.singletonList(new String[]{"owner","alex-de"}));
  when(r.inventory("owner")).thenReturn(new InventoryDTO("synthetic",Map.of()));
  var source=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO("2","revision","Required skills: Java");
  String doc=new JsonMapper().writeValueAsString(new com.alexs.jobagent.evaluation.requirements.service.DictionaryRequirementScanner(d).scan(source));
  var bad=new com.alexs.jobagent.skills.dto.SkillComparisonWorkDTO("owner","alex-de",1,"revision","Required skills: Java","invalid private JSON");
  var good=new com.alexs.jobagent.skills.dto.SkillComparisonWorkDTO("owner","alex-de",2,"revision",source.text(),doc);
  when(r.next(anyString(),anyString(),anyLong(),anyString(),anyString(),anyString(),anyString(),anyString())).thenReturn(bad,good,null);
  when(r.save(any(),anyString(),anyString(),anyString(),anyString(),anyString(),anyString())).thenReturn(1);
  var result=new SkillsRefreshService(e,r,d,Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),mock(com.alexs.jobagent.skills.service.SkillScoreRefresh.class)).refreshUntil(Instant.now().plusSeconds(5));
  assertEquals(1,result.failed());assertEquals(1,result.comparisonsSaved());verify(r).save(eq(good),anyString(),anyString(),anyString(),anyString(),anyString(),anyString());
 }
 @Test void expiredAbsoluteDeadlineDoesNotReadConfigScopesOrInventory() {
  var e=mock(SkillEvidenceRepository.class);var r=mock(SkillComparisonRepository.class);
  var s=new SkillsRefreshService(e,r,ProposedSkillDictionary.create(),Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),mock(com.alexs.jobagent.skills.service.SkillScoreRefresh.class));
  assertTrue(s.refreshUntil(Instant.EPOCH).budgetReached());verifyNoInteractions(e,r);
 }
 @Test void failureDiagnosticsDoNotContainTheRejectedPayloadOrExceptionText() {
  var e=mock(SkillEvidenceRepository.class);var r=mock(SkillComparisonRepository.class);var d=ProposedSkillDictionary.create();when(e.configuredDictionary()).thenReturn(d.version());
  when(r.scopes()).thenThrow(new IllegalStateException("synthetic-private-payload"));
  var logger=(ch.qos.logback.classic.Logger)org.slf4j.LoggerFactory.getLogger(SkillsRefreshService.class);
  var appender=new ch.qos.logback.core.read.ListAppender<ch.qos.logback.classic.spi.ILoggingEvent>();appender.start();logger.addAppender(appender);
  try {
   new SkillsRefreshService(e,r,d,Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),mock(com.alexs.jobagent.skills.service.SkillScoreRefresh.class)).refreshUntil(Instant.now().plusSeconds(5));
   assertTrue(appender.list.stream().anyMatch(event->event.getFormattedMessage().equals("SKILLS_SCOPE_READ_DEFERRED")));
   assertTrue(appender.list.stream().noneMatch(event->event.getFormattedMessage().contains("synthetic-private-payload")||event.getThrowableProxy()!=null));
  } finally {logger.detachAppender(appender);appender.stop();}
 }
 @Test void scopeReadAndCancellationAreDistinct() {
  var e=mock(SkillEvidenceRepository.class);var r=mock(SkillComparisonRepository.class);var d=ProposedSkillDictionary.create();when(e.configuredDictionary()).thenReturn(d.version());
  var s=new SkillsRefreshService(e,r,d,Clock.systemUTC(),new JsonMapper(),mock(PlatformTransactionManager.class),mock(com.alexs.jobagent.skills.service.SkillScoreRefresh.class));
  when(r.scopes()).thenThrow(new IllegalStateException("synthetic"));assertEquals(1,s.refreshUntil(Instant.now().plusSeconds(5)).failed());
  doThrow(new java.util.concurrent.CancellationException("synthetic")).when(r).scopes();assertThrows(java.util.concurrent.CancellationException.class,()->s.refreshUntil(Instant.now().plusSeconds(5)));
 }
}
