package com.alexs.jobagent.evaluation.requirements.service;

import java.text.BreakIterator;
import java.util.ArrayList;
import java.util.Locale;

/** NFC comparison by grapheme clusters, with every comparison index mapped to original text. */
final class NormalizedText {
    private final String comparison;
    private final int[] starts;
    private final int[] ends;
    NormalizedText(String source) {
        var iterator = BreakIterator.getCharacterInstance(Locale.ROOT); iterator.setText(source);
        var text = new StringBuilder(); var left = new ArrayList<Integer>(); var right = new ArrayList<Integer>();
        int start = iterator.first();
        for (int end = iterator.next(); end != BreakIterator.DONE; end = iterator.next()) {
            String normalized = java.text.Normalizer.normalize(source.substring(start, end), java.text.Normalizer.Form.NFC); text.append(normalized);
            int lowerLength = normalized.toLowerCase(Locale.ROOT).length();
            for (int i = 0; i < lowerLength; i++) { left.add(start); right.add(end); }
            start = end;
        }
        comparison = text.toString().toLowerCase(Locale.ROOT); starts = left.stream().mapToInt(Integer::intValue).toArray();
        ends = right.stream().mapToInt(Integer::intValue).toArray();
    }
    String comparison() { return comparison; }
    int start(int at) { return starts[at]; }
    int end(int at) { return ends[at - 1]; }
    private static boolean word(int cp) {
        int type = Character.getType(cp);
        return Character.isLetterOrDigit(cp) || type == Character.NON_SPACING_MARK || type == Character.COMBINING_SPACING_MARK
                || cp == '_' || cp == '+' || cp == '#';
    }
    boolean boundary(int start, int end) {
        return (start == 0 || !word(comparison.codePointBefore(start)))
                && (end == comparison.length() || !word(comparison.codePointAt(end)));
    }
}
