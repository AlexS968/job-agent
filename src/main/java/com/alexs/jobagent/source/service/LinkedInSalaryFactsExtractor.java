package com.alexs.jobagent.source.service;

import java.math.BigDecimal;
import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import org.jsoup.Jsoup;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Deterministic source claims only: no FX, annualisation or profile assumptions. */
@Component
public class LinkedInSalaryFactsExtractor {
    public static final String INPUT_VERSION = "linkedin-posting-content-v2";
    public static final String VERSION = "linkedin-salary-facts-v2";
    private static final String SALARY = "salary";
    private static final String BASE_PAY = "base pay";
    private static final String GRUNDGEHALT = "grundgehalt";
    private static final String UNCONFIRMED = "UNCONFIRMED";
    private static final String EVIDENCE = "evidence";
    private static final String STATED = "STATED";
    private static final String BASE = "BASE";
    private static final String YEAR = "year";
    private static final String MONTH = "month";
    private static final String HOUR = "hour";
    private static final String WEEK = "week";
    private static final int HUMAN_CASE = Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE | Pattern.UNICODE_CHARACTER_CLASS;
    // Digits and ISO currency codes remain ASCII; human words use Unicode-aware boundaries/case.
    private static final String NUMBER = "(?:\\d{1,3}(?:[., ]\\d{3})+|\\d+)(?:[.,]\\d{1,2})?k?";
    private static final String CURRENCY_CODES = "(?:USD|EUR|GBP|CHF|CAD|AUD|US\\$|[€£$])";
    private static final Pattern NUMBERS = Pattern.compile("(?<![\\p{L}\\d])(" + NUMBER + ")", Pattern.CASE_INSENSITIVE);
    private static final Pattern NUMBER_PREFIX = Pattern.compile(NUMBER, Pattern.CASE_INSENSITIVE);
    private static final Pattern HORIZONTAL_SPACE = Pattern.compile("\\h*");
    private static final Pattern CURRENCY = Pattern.compile("(?<![\\p{L}\\p{M}])" + CURRENCY_CODES + "(?![\\p{L}\\p{M}])", Pattern.CASE_INSENSITIVE);
    private static final Pattern CURRENCY_PREFIX = Pattern.compile(CURRENCY_CODES, Pattern.CASE_INSENSITIVE);
    private static final Pattern CURRENCY_SUFFIX = Pattern.compile(CURRENCY_CODES + "\\h*$", Pattern.CASE_INSENSITIVE);
    private static final Pattern RANGE_JOIN = Pattern.compile("\\h*(?:[-–—]|to|bis)\\h*", HUMAN_CASE);
    private static final Pattern START_QUALIFIER = Pattern.compile("(?:from|up to|at least|ab|bis zu|mindestens)\\h+", HUMAN_CASE);
    private static final Pattern SLASH_PERIOD = Pattern.compile("/(?:year|yr|month|mo|hour|hr|week)\\b", HUMAN_CASE);
    private static final Pattern ON_TARGET = Pattern.compile("\\bon.target earnings\\b", HUMAN_CASE);
    private static final Pattern HEADING_SUFFIX = Pattern.compile("\\h*:$");
    private static final List<String> CONTEXT_WORDS = List.of(SALARY, "compensation", BASE_PAY, "pay range",
            "hourly rate", "gehalt", "vergütung", "jahresgehalt", GRUNDGEHALT, "basisgehalt", "ote");
    private static final List<String> PERIOD_WORDS = List.of("annually", "annual", "yearly", "per year", "a year",
            "jährlich", "pro jahr", "monthly", "per month", "monatlich", "hourly", "per hour", "an hour",
            "pro stunde", "weekly", "per week");
    private static final List<String> HEADINGS = List.of(SALARY, "compensation", BASE_PAY, "gehalt", "vergütung", GRUNDGEHALT);
    private static final List<String> CONTINUATIONS = List.of("annually", "annual", "yearly", "per year", "jährlich",
            "pro jahr", "per month", "monatlich", "per hour", "pro stunde");
    private static final List<String> LOWER_BOUNDS = List.of("from", "at least", "ab", "mindestens");
    private static final List<String> BASE_TERMS = List.of("base salary", BASE_PAY, GRUNDGEHALT, "basisgehalt");
    private final JsonMapper json;

    public LinkedInSalaryFactsExtractor(JsonMapper json) { this.json = json; }

    public JsonNode extract(String rawPayload) {
        String description = json.readTree(rawPayload).path("description").asText("");
        description = description.substring(0, Math.min(description.length(), 100_000));
        var result = new Claims();
        for (String line : logicalLines(description)) result.accept(line);
        return json.valueToTree(result.facts());
    }

    private static List<String> logicalLines(String description) {
        String plain = Jsoup.parse(description.replace("\n", "<br>"))
                .select("body").html().replaceAll("(?i)<(?:br\\s*/?|/p|/div|/li)>", "\n");
        var pending = new ArrayDeque<String>();
        for (String markup : plain.split("\\R|(?<=[.!?])\\h+(?=\\p{Lu})")) {
            String line = Jsoup.parse(markup).text().strip();
            if (!line.isEmpty()) pending.addLast(line);
        }
        var lines = new ArrayList<String>();
        while (!pending.isEmpty()) {
            String line = pending.removeFirst();
            if (!pending.isEmpty() && isHeading(line)) line += " " + pending.removeFirst();
            if (!pending.isEmpty() && equalsAny(comparison(pending.getFirst()), CONTINUATIONS)
                    && periods(comparison(line)).isEmpty()) line += " " + pending.removeFirst();
            lines.add(line);
        }
        return lines;
    }

    // NFC is only a comparison view. Retain the original source fragment in evidence.
    // Avoid CANON_EQ's matching-time alternative expansion on bounded, untrusted descriptions.
    private static String comparison(String text) { return Normalizer.normalize(text, Normalizer.Form.NFC); }

    private static boolean isHeading(String line) {
        String text = comparison(line);
        var suffix = HEADING_SUFFIX.matcher(text);
        if (!suffix.find()) return false;
        String heading = text.substring(0, suffix.start());
        if (heading.regionMatches(true, 0, "base ", 0, 5)) heading = heading.substring(5);
        return equalsAny(heading, HEADINGS);
    }

    private static boolean equalsAny(String text, List<String> words) {
        return words.stream().anyMatch(text::equalsIgnoreCase);
    }

    private static boolean containsAnyWord(String text, List<String> words) {
        return words.stream().anyMatch(word -> containsWord(text, word));
    }

    private static boolean containsWord(String text, String word) {
        for (int start = 0; start <= text.length() - word.length(); start++) {
            int end = start + word.length();
            if (text.regionMatches(true, start, word, 0, word.length())
                    && leftBoundary(text, start) && rightBoundary(text, end)) return true;
        }
        return false;
    }

    private static boolean leftBoundary(String text, int start) {
        return start == 0 || !wordCodePoint(text.codePointBefore(start));
    }

    private static boolean rightBoundary(String text, int end) {
        return end == text.length() || !wordCodePoint(text.codePointAt(end));
    }

    private static boolean wordCodePoint(int value) {
        int type = Character.getType(value);
        return Character.isLetterOrDigit(value) || type == Character.NON_SPACING_MARK
                || type == Character.COMBINING_SPACING_MARK || type == Character.ENCLOSING_MARK
                || type == Character.CONNECTOR_PUNCTUATION;
    }

    private static Set<String> periods(String text) {
        var result = new LinkedHashSet<String>();
        for (String word : PERIOD_WORDS) {
            if (containsWord(text, word)) result.add(period(word));
        }
        var matches = SLASH_PERIOD.matcher(text);
        while (matches.find()) result.add(period(matches.group()));
        return result;
    }

    private static Set<String> currencies(String line) {
        var result = new LinkedHashSet<String>();
        var matches = CURRENCY.matcher(line);
        while (matches.find()) result.add(currency(matches.group()));
        if (result.size() == 2 && result.contains(UNCONFIRMED)
                && result.stream().anyMatch(code -> Set.of("USD", "CAD", "AUD").contains(code))) result.remove(UNCONFIRMED);
        return result;
    }

    private static boolean salaryLine(String line, Set<String> periods) {
        if (containsAnyWord(line, CONTEXT_WORDS) || ON_TARGET.matcher(line).find()) return true;
        var qualifier = START_QUALIFIER.matcher(line);
        String rest = qualifier.lookingAt() ? line.substring(qualifier.end()) : line;
        return !periods.isEmpty() && CURRENCY_PREFIX.matcher(rest).lookingAt();
    }

    private static NumberRange numbers(String line) {
        var matches = NUMBERS.matcher(line);
        var first = nextRange(line, matches);
        if (first == null) return null;
        matches.region(first.end(), line.length());
        return new NumberRange(first.low(), first.high(), first.start(), nextRange(line, matches) != null);
    }

    private static ParsedRange nextRange(String line, java.util.regex.Matcher matches) {
        while (matches.find()) {
            var range = rangeAt(line, matches);
            if (range != null) return range;
        }
        return null;
    }

    private static ParsedRange rangeAt(String line, java.util.regex.Matcher low) {
        var separator = RANGE_JOIN.matcher(line).region(low.end(), line.length());
        if (separator.lookingAt()) {
            int highStart = afterRangeCurrency(line, separator.end());
            var high = NUMBER_PREFIX.matcher(line).region(highStart, line.length());
            if (high.lookingAt() && numberBoundary(line, high.end()))
                return new ParsedRange(low.group(1), high.group(), low.start(), high.end());
        }
        if (numberBoundary(line, low.end())) return new ParsedRange(low.group(1), null, low.start(), low.end());
        return null;
    }

    private static int afterRangeCurrency(String line, int start) {
        var currency = CURRENCY_PREFIX.matcher(line).region(start, line.length());
        int end = currency.lookingAt() ? currency.end() : start;
        var space = HORIZONTAL_SPACE.matcher(line).region(end, line.length());
        space.lookingAt();
        return space.end();
    }

    private static boolean numberBoundary(String line, int end) {
        if (end == line.length()) return true;
        int value = line.codePointAt(end);
        return !Character.isLetter(value) && (value < '0' || value > '9');
    }

    private static boolean lowerBound(String prefix) {
        var currency = CURRENCY_SUFFIX.matcher(prefix);
        String qualifier = currency.find() ? prefix.substring(0, currency.start()) : prefix;
        String text = comparison(qualifier.stripTrailing());
        return LOWER_BOUNDS.stream().anyMatch(word -> text.length() >= word.length()
                && text.regionMatches(true, text.length() - word.length(), word, 0, word.length())
                && leftBoundary(text, text.length() - word.length()));
    }

    private static Map<String, Object> claim(String original, String search, Set<String> currencies, Set<String> periods) {
        var range = numbers(original);
        if (range == null || range.extra() || currencies.size() != 1 || currencies.contains(UNCONFIRMED)
                || periods.size() != 1 || containsAnyWord(search, List.of("up to", "bis zu", "ote"))
                || ON_TARGET.matcher(search).find()) return null;
        BigDecimal min = amount(range.low());
        BigDecimal max = amount(range.high() == null ? range.low() : range.high());
        if (min == null || max == null || min.signum() <= 0 || min.compareTo(max) > 0) return null;
        var result = new LinkedHashMap<String, Object>();
        result.put("minSalary", min);
        result.put("maxSalary", max);
        result.put("currency", currencies.iterator().next());
        result.put("period", periods.iterator().next());
        if (range.high() == null && lowerBound(original.substring(0, range.start()))) result.put("qualifier", "AT_LEAST");
        if (containsAnyWord(search, BASE_TERMS)) result.put("basis", BASE);
        return result;
    }

    private final class Claims {
        private final Map<String, Map<String, Object>> claims = new LinkedHashMap<>();
        private final List<String> evidence = new ArrayList<>();
        private boolean ambiguous;

        private void accept(String line) {
            String search = comparison(line);
            Set<String> periods = periods(search);
            if (!salaryLine(search, periods)) return;
            if (evidence.size() < 4) evidence.add(clip(line, 320));
            var claim = claim(line, search, currencies(line), periods);
            if (claim == null) {
                ambiguous = true;
            } else {
                String identity = json.writeValueAsString(claim);
                claim.put(EVIDENCE, clip(line, 320));
                claims.putIfAbsent(identity, claim);
            }
        }

        private String status() {
            if (evidence.isEmpty()) return "ABSENT";
            if (ambiguous) return "AMBIGUOUS";
            if (claims.size() > 1) return "CONFLICTING";
            return STATED;
        }

        private Map<String, Object> salary(String status) {
            if (claims.size() == 1) {
                var claim = claims.values().iterator().next();
                if (STATED.equals(status) || BASE.equals(claim.get("basis"))) {
                    var result = new LinkedHashMap<>(claim);
                    if (!STATED.equals(status)) result.put(EVIDENCE, String.join(" | ", evidence));
                    return result;
                }
            }
            return evidence.isEmpty() ? null : Map.of(EVIDENCE, String.join(" | ", evidence));
        }

        private Map<String, Object> facts() {
            var result = new LinkedHashMap<String, Object>();
            result.put("version", VERSION);
            result.put("sourceField", "description");
            String status = status();
            result.put("salaryStatus", status);
            var salary = salary(status);
            if (salary != null) result.put(SALARY, salary);
            return result;
        }
    }

    private record ParsedRange(String low, String high, int start, int end) { }

    private record NumberRange(String low, String high, int start, boolean extra) { }

    private static String currency(String text) {
        return switch (text.toUpperCase(Locale.ROOT)) {
            case "US$" -> "USD";
            case "€" -> "EUR";
            case "£" -> "GBP";
            case "$" -> UNCONFIRMED;
            default -> text.toUpperCase(Locale.ROOT);
        };
    }

    private static String period(String text) {
        text = text.toLowerCase(Locale.ROOT);
        if (text.contains(HOUR) || text.contains("stunde") || text.equals("/hr")) return HOUR;
        if (text.contains(MONTH) || text.contains("monat") || text.equals("/mo")) return MONTH;
        if (text.contains(WEEK)) return WEEK;
        return YEAR;
    }

    private static BigDecimal amount(String text) {
        try {
            boolean thousands = text.toLowerCase(Locale.ROOT).endsWith("k");
            String value = text.replaceAll("[kK]$", "").replace("\u00a0", "").replace(" ", "");
            if (value.matches("\\d{1,3}(?:[.,]\\d{3})+")) value = value.replace(",", "").replace(".", "");
            else if (value.contains(",") && value.contains(".")) {
                if (value.lastIndexOf(',') > value.lastIndexOf('.')) value = value.replace(".", "").replace(',', '.');
                else value = value.replace(",", "");
            } else value = value.replace(',', '.');
            BigDecimal result = new BigDecimal(value);
            if (thousands) result = result.multiply(BigDecimal.valueOf(1000));
            return result.precision() > 16 ? null : result.stripTrailingZeros();
        } catch (NumberFormatException invalid) { return null; }
    }

    private static String clip(String line, int limit) {
        if (line.length() <= limit) return line;
        int space = line.lastIndexOf(' ', limit);
        return line.substring(0, space > 0 ? space : limit) + "…";
    }
}
