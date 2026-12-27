package com.alexs.jobagent.skills.llm;

import com.google.i18n.phonenumbers.PhoneNumberUtil;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

/** Redact whole UTF-16 spans, including both halves of any supplementary character. */
final class AdvisoryPrivacy {
    private static final Pattern CONTACT = Pattern.compile(
        "(?iu)\\b(?:contact person|ansprechpartner\\w*|ansprechperson\\w*|recruiting contact)\\b|\\b(?:kontakt|contact|recruiter):");
    private static final Pattern RESPONSIBILITY = Pattern.compile(
        "(?iu)\\b(?:du bist|sie sind|du fungierst als)\\h++(?:\\p{L}{1,30}+\\h++){0,2}$");
    // Match U with diaeresis as one code point or two, in place. Both callers use Unicode case folding.
    private static final String U_UMLAUT = "(?:\\x{00FC}|u\\x{0308})";
    private static final Pattern INTRODUCTION = Pattern.compile(
        "(?iu)\\b(?:f" + U_UMLAUT + "r (?:fachliche |allgemeine )?fragen\\b|bei fragen wende dich an|bei fragen wenden sie sich an|bitte wenden sie sich an|"
        + "for questions contact|please contact|reach out to)\\b");
    private static final Pattern CONTACT_END = Pattern.compile("(?iu)[;|•]|[!?]|(?<!\\bdr)(?<!\\bprof)(?<!\\b\\p{L})\\.(?=\\h|$)");
    private static final Pattern PHONE_LABEL = Pattern.compile(
        "(?iu)\\b(?:tel\\.?|telefon|phone|mobil|fon)\\h*+[:=]?\\h*+\\(?\\+?\\d[\\d ()/.-]{4,24}\\d\\b");
    private static final PhoneNumberUtil NUMBERS = PhoneNumberUtil.getInstance();
    private static final Pattern HEADING = Pattern.compile(
        "(?iu)(?:(?:your|dein|ihr) )?(?:contact(?: person| details)?|recruiter|kontakt|ansprechperson|ansprechpartner)(?:in)?[ :]*");
    private static final Pattern POSTCODE_CITY = Pattern.compile(
        "(?:[A-Z]{1,2}-)?\\d{4,5} +\\p{Lu}[\\p{L} .-]{1,65}");
    private static final Pattern ADDRESS_WITH_CITY = Pattern.compile(
        ".{1,80}, +\\d{4,5} +\\p{Lu}[\\p{L} .-]{1,45}");
    private static final Pattern US_ADDRESS = Pattern.compile(
        "(?iu).{1,100}\\b(?:street|avenue|road|lane|boulevard|drive)\\b.{0,80}\\d{5}(?:-\\d{4})?");
    private static final Pattern STREET = Pattern.compile(
        "(?iu).{1,70}(?:strasse|straße|str\\.|platz|weg|allee|gasse) +\\d{1,4}[a-z]?");
    private static final Pattern PERSON = Pattern.compile(
        "(?:\\p{Lu}[\\p{L}.'-]{1,30} ){1,3}\\p{Lu}[\\p{L}.'-]{1,30}");
    private static final Pattern RECRUITMENT = Pattern.compile(
        "(?iu)\\b(?:recruiter|recruiting|talent acquisition|personalabteilung|recruitment manager|hr business partner|"
        + "people (?:business partner|partner|recruiter|operations manager)|personalreferent(?:in|/in)?)\\b");
    private static final Pattern SECTION = Pattern.compile(
        "(?iu).{0,55}\\b(?:skills|requirements|qualifications|experience|anforderungen|profil|kenntnisse|erfahrung|"
        + "technologies|tech stack|benefits|aufgaben)\\b.*");
    private static final Pattern IMPORTANCE = Pattern.compile(
        "(?iu).{0,55}\\b(?:required|preferred|optional|erforderlich|erw" + U_UMLAUT + "nscht)\\b.*");
    private static final Pattern LINES = Pattern.compile("[^\\r\\n]++");
    private static final Pattern[] CONTACT_START = {CONTACT, INTRODUCTION};
    private static final Pattern SIGNATURE = Pattern.compile(
        "(?:\\p{Lu}[\\p{L}.'-]{1,30}+\\h++){1,3}\\p{Lu}[\\p{L}.'-]{0,30}+");
    private static final Pattern TECHNICAL_PREFIX = Pattern.compile(
        "(?iu)\\b(?:java|kotlin|spring|microsoft|azure|amazon|cloud|software|engineering|development|technical|"
        + "technology|qualification|qualifikationen|kompetenzen|expertise|programming|developer|backend|data)\\b");
    private static final Pattern EMAIL = Pattern.compile("(?i)(?<![A-Z0-9._%+-])[A-Z0-9._%+-]++@[A-Z0-9.-]++");
    private static final Pattern TECH_NUMBER = Pattern.compile(
        "(?iu)\\b(?:ISO|IEC|DIN|RFC|version|salary|gehalt|EUR|USD|Java|Python)\\h*+[:#-]?\\h*+$");
    private static final Pattern[] INLINE = {
        PHONE_LABEL, EMAIL,
        Pattern.compile("(?i)(?:https?://|www\\.)\\S+")
    };

    private AdvisoryPrivacy() {}

    static String mask(String source) {
        var out = new StringBuilder(source);
        var phoneLines = maskPhones(source, out);
        int previous = -1;
        int previousEnd = -1;
        var lines = LINES.matcher(source);
        while (lines.find()) {
            String line = lines.group().strip();
            if (HEADING.matcher(line).matches()) {
                blank(out, lines.start(), source.length());
                break;
            }
            if (!line.isEmpty()) {
                if (previous >= 0 && standaloneContact(line, phoneLines, lines.start() + lines.group().indexOf(line))) {
                    maskSignature(source, out, previous, previousEnd);
                }
                if (address(line) || recruiter(line)) {
                    maskPreviousName(source, out, previous);
                    blank(out, lines.start(), lines.end());
                }
                maskContacts(lines.group(), lines.start(), out);
                previous = lines.start();
                previousEnd = lines.end();
            }
        }
        maskInline(source, out);
        return out.toString();
    }

    private static void maskInline(String source, StringBuilder out) {
        for (var pattern : INLINE) {
            var match = pattern.matcher(source);
            while (match.find()) blank(out, match.start(), match.end());
        }
    }

    // With no country hint, try both supported national plans. Each also parses +country numbers.
    private static Set<Integer> maskPhones(String source, StringBuilder out) {
        var starts = new HashSet<Integer>();
        for (String region : new String[]{"DE", "AT"}) {
            for (var number : NUMBERS.findNumbers(source, region, PhoneNumberUtil.Leniency.VALID, 256)) {
                if (!TECH_NUMBER.matcher(source).region(Math.max(0, number.start() - 40), number.start()).find()) {
                    blank(out, number.start(), number.end());
                    starts.add(number.start());
                }
            }
        }
        return starts;
    }

    private static boolean standaloneContact(String line, Set<Integer> phones, int start) {
        if (line.length() > 320) return false;
        if (EMAIL.matcher(line).matches() || PHONE_LABEL.matcher(line).matches()) return true;
        return phones.contains(start) && line.matches("[+0-9() ./-]++");
    }

    // Only the last nonblank line before a contact-only line can be a signature.
    private static void maskSignature(String source, StringBuilder out, int start, int end) {
        String line = source.substring(start, end).strip();
        if (line.length() <= 132 && SIGNATURE.matcher(line).matches()
                && !isSection(line) && !TECHNICAL_PREFIX.matcher(line).lookingAt()) {
            blank(out, start, end);
        }
    }

    private static void maskContacts(String line, int offset, StringBuilder out) {
        var end = CONTACT_END.matcher(line);
        for (Pattern pattern : CONTACT_START) {
            var match = pattern.matcher(line);
            int from = 0;
            while (match.find(from)) {
                from = match.end();
                int start = Math.max(0, match.start() - 96);
                if (pattern == CONTACT && RESPONSIBILITY.matcher(line).region(start, match.start()).find()) continue;
                from = end.find(from) ? end.start() : line.length();
                int begin = pattern == CONTACT ? contactStart(line, match.start()) : match.start();
                blank(out, offset + begin, offset + from);
            }
        }
    }

    private static int contactStart(String line, int label) {
        // A recruiter name can precede the title. Preserve a distinct technical clause.
        int start = label;
        while (start > 0 && label - start < 120 && ";|•.!?".indexOf(line.charAt(start - 1)) < 0) start--;
        String prefix = line.substring(start, label).strip();
        if (prefix.isEmpty() || isSection(prefix)) return label;
        return PERSON.matcher(prefix).lookingAt() ? start : label;
    }

    private static boolean isSection(String line) {
        return SECTION.matcher(line).matches() || IMPORTANCE.matcher(line).matches();
    }

    private static boolean recruiter(String line) {
        return line.length() <= 80 && RECRUITMENT.matcher(line).find() && !isSection(line);
    }

    private static boolean address(String line) {
        if (STREET.matcher(line).matches()) return true;
        boolean postal = POSTCODE_CITY.matcher(line).matches() || ADDRESS_WITH_CITY.matcher(line).matches()
            || US_ADDRESS.matcher(line).matches();
        return postal && !isSection(line);
    }

    private static void maskPreviousName(String text, StringBuilder out, int start) {
        if (start < 0) return;
        int end = start;
        while (end < text.length() && text.charAt(end) != '\n' && text.charAt(end) != '\r') end++;
        String line = text.substring(start, end).strip();
        if (PERSON.matcher(line).matches() && !isSection(line)) blank(out, start, end);
    }

    private static void blank(StringBuilder out, int start, int end) {
        for (int i = start; i < end; i++) {
            if (out.charAt(i) != '\r' && out.charAt(i) != '\n') out.setCharAt(i, ' ');
        }
    }
}
