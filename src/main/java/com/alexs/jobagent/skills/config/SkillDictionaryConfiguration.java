package com.alexs.jobagent.skills.config;

import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import java.util.*;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** A reviewed file is the only dictionary installation input, never browser/source data. */
@Configuration
public class SkillDictionaryConfiguration {
    @Bean public SkillDictionary reviewedSkillDictionary() {
        try (var stream=getClass().getResourceAsStream("/requirements/dictionary-b-v1.json")) {
            return readDictionary(new JsonMapper().readTree(Objects.requireNonNull(stream)));
        } catch(java.io.IOException failure) { throw new IllegalStateException("DICTIONARY_RESOURCE_UNAVAILABLE"); }
    }
    public SkillDictionary readDictionary(JsonNode file) {
        var definitions=new LinkedHashMap<SkillId,SkillDictionary.DefinitionDTO>();
        var introduced=new HashSet<SkillId>();
        for(var event:file.path("lineage")) if(!event.path("action").asText().equals("ALIAS")) introduced.addAll(ids(event.path("to")));
        for(var entry:file.path("entries")) {
            var id=SkillId.parse(entry.path("id").asText());var aliases=new ArrayList<String>();
            for(var alias:entry.path("aliases")) aliases.add(alias.asText());
            for(var event:file.path("lineage")) if(event.path("action").asText().equals("ALIAS")&&ids(event.path("to")).contains(id)) aliases.remove(event.path("alias").asText());
            var definition=new SkillDictionary.DefinitionDTO(id,Kind.valueOf(entry.path("kind").asText()),aliases,entry.path("reviewReference").asText());
            if(definitions.putIfAbsent(id,definition)!=null) throw new IllegalArgumentException("DICTIONARY_ID_REUSE");
        }
        String initial=file.path("lineage").isEmpty()?file.path("version").asText():file.path("initialVersion").asText();
        var dictionary=new SkillDictionary(initial,definitions.values().stream().filter(d->!introduced.contains(d.id())).toList(),List.of());
        for(var event:file.path("lineage")) {
            var from=ids(event.path("from"));var to=ids(event.path("to"));String version=event.path("version").asText(),reference=event.path("reviewReference").asText();
            dictionary=switch(event.path("action").asText()) {
                case "ALIAS" -> {
                    if(from.size()!=1||!from.equals(to)) throw new IllegalArgumentException("DICTIONARY_ALIAS_LINEAGE_INVALID");
                    yield dictionary.alias(version,from.iterator().next(),event.path("alias").asText(),reference);
                }
                case "MERGE" -> {
                    if(to.size()!=1) throw new IllegalArgumentException("DICTIONARY_MERGE_LINEAGE_INVALID");
                    yield dictionary.merge(version,from,Objects.requireNonNull(definitions.get(to.iterator().next())),reference);
                }
                case "SPLIT" -> {
                    if(from.size()!=1) throw new IllegalArgumentException("DICTIONARY_SPLIT_LINEAGE_INVALID");
                    yield dictionary.split(version,from.iterator().next(),to.stream().sorted(Comparator.comparing(id->id.value().toString())).map(id->Objects.requireNonNull(definitions.get(id))).toList(),reference);
                }
                default -> throw new IllegalArgumentException("DICTIONARY_LINEAGE_ACTION_INVALID");
            };
        }
        if(!dictionary.version().equals(file.path("version").asText())) throw new IllegalArgumentException("DICTIONARY_FINAL_VERSION_MISMATCH");
        for(var entry:file.path("entries")) {
            var id=SkillId.parse(entry.path("id").asText());
            if(entry.path("active").asBoolean()!=dictionary.canonical(id).filter(id::equals).isPresent()) throw new IllegalArgumentException("DICTIONARY_ACTIVE_LINEAGE_MISMATCH");
        }
        return dictionary;
    }
    private static Set<SkillId> ids(JsonNode values) {
        if(!values.isArray()) throw new IllegalArgumentException("DICTIONARY_LINEAGE_IDS_REQUIRED");
        var result=new LinkedHashSet<SkillId>();for(var value:values) if(!result.add(SkillId.parse(value.asText()))) throw new IllegalArgumentException("DICTIONARY_LINEAGE_DUPLICATE_ID");
        return Set.copyOf(result);
    }
}
