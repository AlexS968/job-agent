package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO;
import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import java.util.Arrays;

import static com.alexs.jobagent.skills.llm.AdvisoryContract.ContractFailure;

/** Canonical indices refer back to original UTF-16 code units, never to normalized storage. */
final class AdvisoryEvidence {
    private final String source;
    private final String masked;
    private final Index index;

    AdvisoryEvidence(String source) {
        this.source = source;
        masked = AdvisoryPrivacy.mask(source);
        index = canonical(masked);
    }

    private static final class Index {
        private final String text;
        private final int[] offsets;

        private Index(String text, int[] positions) {
            this.text = text;
            this.offsets = Arrays.copyOf(positions, text.length());
        }

        private int position(int originalOffset) {
            return Arrays.binarySearch(offsets, originalOffset);
        }

        QuoteDTO original(String source, int start, int length) {
            int from = offsets[start];
            int to = offsets[start + length - 1] + 1;
            return new QuoteDTO(from, to, source.substring(from, to));
        }
    }

    private static Index canonical(String value) {
        var text = new StringBuilder(value.length());
        var offsets = new int[value.length()];
        for (int i = 0; i < value.length(); i++) {
            char ch = value.charAt(i);
            if (ch != 0xAD) {
                offsets[text.length()] = i;
                text.append(equivalent(ch));
            }
        }
        return new Index(text.toString(), offsets);
    }

    private static char equivalent(char ch) {
        return switch (ch) {
            case 0xA0, 0x2007, 0x2009, 0x202F -> ' ';
            case 0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212 -> '-';
            case 0x2018, 0x2019, 0x201A, 0x201B -> 39;
            case 0x201C, 0x201D, 0x201E, 0x201F -> '"';
            default -> ch;
        };
    }

    QuoteDTO quote(String value) {
        requireText(value, RequirementsPolicy.MAX_QUOTE);
        String key = canonical(value).text;
        int at = unique(index.text, key);
        var original = index.original(source, at, key.length());
        requireText(original.text(), RequirementsPolicy.MAX_QUOTE);
        if (!masked.regionMatches(original.start(), original.text(), 0, original.text().length())) {
            throw new ContractFailure("QUOTE_MASKED");
        }
        return original;
    }

    private static void requireText(String value, int limit) {
        if (value.isBlank() || value.length() > limit || value.codePoints().anyMatch(AdvisoryEvidence::surrogate)) {
            throw new ContractFailure("QUOTE_BOUND");
        }
    }

    private static boolean surrogate(int cp) {
        return cp >= Character.MIN_SURROGATE && cp <= Character.MAX_SURROGATE;
    }

    private static int unique(String text, String key) {
        if (key.isBlank()) throw new ContractFailure("QUOTE_BOUND");
        int at = text.indexOf(key);
        if (at < 0) throw new ContractFailure("QUOTE_NOT_EXACT");
        if (text.indexOf(key, at + 1) >= 0) throw new ContractFailure("QUOTE_AMBIGUOUS");
        return at;
    }

    static QuoteDTO cue(QuoteDTO evidence, String cue) {
        if (cue == null || cue.isBlank() || cue.length() > RequirementsPolicy.MAX_QUOTE) return null;
        var local = canonical(evidence.text());
        String key = canonical(cue).text;
        if (key.isBlank()) return null;
        int at = local.text.indexOf(key);
        if (at < 0 || local.text.indexOf(key, at + 1) >= 0) return null;
        var original = local.original(evidence.text(), at, key.length());
        return new QuoteDTO(original.start() + evidence.start(), original.end() + evidence.start(), original.text());
    }

    static boolean validName(String value) {
        return value != null && !value.isBlank() && value.length() <= 80 && value.equals(value.strip())
            && value.codePoints().noneMatch(cp -> Character.isISOControl(cp) || surrogate(cp));
    }

    // Decoder only: evidence must come from quote() on this instance. Its UTF-16 boundaries
    // map to this exact masked source. Stored offsets require independent substring validation.
    QuoteDTO occurrence(QuoteDTO evidence, String name) {
        String key = canonical(name).text;
        if (!validName(name) || !validName(key)) throw new ContractFailure("NAME_INVALID");
        int start = index.position(evidence.start());
        int end = index.position(evidence.end() - 1) + 1;
        String slice = index.text.substring(start, end);
        int found = -1;
        for (int i = slice.indexOf(key); i >= 0; i = slice.indexOf(key, i + 1)) {
            if (bounded(index.text, start + i, start + i + key.length())) {
                if (found >= 0) throw new ContractFailure("TERM_AMBIGUOUS");
                found = start + i;
            }
        }
        if (found < 0) throw new ContractFailure(slice.contains(key) ? "TERM_BOUNDARY" : "TERM_NOT_IN_QUOTE");
        var result = index.original(source, found, key.length());
        if (!validName(result.text())) throw new ContractFailure("NAME_INVALID");
        return result;
    }

    private static boolean bounded(String text, int from, int to) {
        if (from > 0 && word(text.codePointBefore(from))) return false;
        if (to < text.length() && word(text.codePointAt(to))) return false;
        if (from > 0 && text.charAt(from - 1) == '.') return false;
        return to + 1 >= text.length() || text.charAt(to) != '.' || !word(text.codePointAt(to + 1));
    }

    private static boolean word(int cp) {
        return Character.isLetterOrDigit(cp) || Character.getType(cp) == Character.NON_SPACING_MARK
            || Character.getType(cp) == Character.COMBINING_SPACING_MARK || "_+#".indexOf(cp) >= 0;
    }
}
