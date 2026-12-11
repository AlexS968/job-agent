package com.alexs.jobagent.evaluation.requirements.model;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import java.util.List;

/** Small synthetic A dictionary; neither a production enrollment nor an approved owner inventory. */
public final class ProposedSkillDictionary {
    private ProposedSkillDictionary() { }
    public static SkillDictionary create() {
        return new SkillDictionary("dictionary-proposal-v1", List.of(
                definition("78efb7c7-e1dd-4cfe-ae1f-a886914b2138", Kind.TECHNOLOGY, List.of("Java")),
                definition("5fc4283e-f67a-4134-bb02-7809393442fb", Kind.TECHNOLOGY, List.of("JavaScript")),
                definition("691924e4-afb1-4434-8f36-84685ed73d31", Kind.TECHNOLOGY, List.of("Spring", "Spring framework")),
                definition("04f1940e-78e4-4d34-8888-432be29db129", Kind.TECHNOLOGY, List.of("Spring Boot", "Spring-Boot")),
                definition("79450b9b-d157-46f5-80a5-faa913798458", Kind.TECHNOLOGY, List.of("Go", "Golang")),
                definition("93e22f34-0cb0-4261-a8d7-f5632b18afd3", Kind.TECHNOLOGY, List.of("R")),
                definition("a327f0f8-5f6b-486a-8f8a-0706f557707e", Kind.TECHNOLOGY, List.of("C")),
                definition("8b88cf4b-d8af-4f08-a828-01611591b657", Kind.TECHNOLOGY, List.of("C++")),
                definition("11d5d296-c2b7-4e20-9ee8-0581ed930420", Kind.TECHNOLOGY, List.of("Kotlin")),
                definition("ae6300f3-03f4-4c58-a6cd-085160e1084d", Kind.TECHNOLOGY, List.of("SQL")),
                definition("0dbb3b50-28c7-4cb6-9ef2-25768f9d14ef", Kind.TECHNOLOGY, List.of("Docker")),
                definition("0580cb3d-91cb-46c3-985b-b319f5e952c5", Kind.LANGUAGE, List.of("English", "Englisch")),
                definition("565e7ad4-1d06-41b5-b104-9ba3f0705fe9", Kind.COMPETENCY, List.of("Teamwork", "Teamfähigkeit")),
                definition("e78ae3b6-6a73-466d-afa2-6682ac81e1f0", Kind.TECHNOLOGY, List.of("Café")),
                definition("e485c275-ff4d-4b92-b3d7-9794afd5b6f8", Kind.CERTIFICATION, List.of("AWS Developer certificate"))), List.of());
    }
    private static SkillDictionary.DefinitionDTO definition(String id, Kind kind, List<String> aliases) {
        return new SkillDictionary.DefinitionDTO(SkillId.parse(id), kind, aliases, "phase10-3-A-proposal");
    }
}
