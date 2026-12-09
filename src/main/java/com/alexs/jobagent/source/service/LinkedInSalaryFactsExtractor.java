package com.alexs.jobagent.source.service;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Map;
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
    private static final String NUMBER = "(?:\\d{1,3}(?:[., \\u00a0]\\d{3})+(?:[.,]\\d{1,2})?|\\d+(?:[.,]\\d{1,2})?)[kK]?";
    private static final Pattern AMOUNTS = Pattern.compile("(?<![\\p{L}\\d])(" + NUMBER + ")(?:\\h*(?:[-–—]|to|bis)\\h*(?:USD|EUR|GBP|CHF|CAD|AUD|US\\$|€|£|\\$)?\\h*(" + NUMBER + "))?(?![\\p{L}\\d])", Pattern.CASE_INSENSITIVE);
    private static final Pattern CURRENCY = Pattern.compile("(?<![A-Za-z])(?:USD|EUR|GBP|CHF|CAD|AUD|US\\$|€|£|\\$)(?![A-Za-z])", Pattern.CASE_INSENSITIVE);
    private static final Pattern CONTEXT = Pattern.compile("(?i)\\b(?:salary|compensation|base pay|pay range|hourly rate|Gehalt|Vergütung|Jahresgehalt|Grundgehalt|Basisgehalt|OTE|on.target earnings)\\b");
    private static final Pattern PERIOD = Pattern.compile("(?i)\\b(annually|annual|yearly|per year|a year|jährlich|pro jahr|monthly|per month|monatlich|hourly|per hour|an hour|pro stunde|weekly|per week)\\b|/(year|yr|month|mo|hour|hr|week)\\b");
    private final JsonMapper json;

    public LinkedInSalaryFactsExtractor(JsonMapper json) { this.json = json; }

    public JsonNode extract(String rawPayload) {
        JsonNode raw = json.readTree(rawPayload);
        String description = raw.path("description").asText("");
        // Bound inspection independently of upstream limits; never parse arbitrary provider fields.
        description = description.substring(0, Math.min(description.length(), 100_000));
        String plain = Jsoup.parse(description.replace("\n", "<br>"))
                .select("body").html().replaceAll("(?i)<(?:br\\s*/?|/p|/div|/li)>", "\n");
        var claims = new LinkedHashMap<String, Map<String, Object>>();
        var evidence = new ArrayList<String>();
        boolean ambiguous = false;
        var lines = new ArrayList<String>();
        for (String markup : plain.split("\\R|(?<=[.!?])\\h+(?=[A-ZÄÖÜ])")) {
            String text = Jsoup.parse(markup).text().strip();
            if (!text.isEmpty()) lines.add(text);
        }
        for (int index=0; index<lines.size(); index++) {
            String line=lines.get(index);
            if (line.matches("(?i)(?:base )?(?:salary|compensation|base pay|Gehalt|Vergütung|Grundgehalt)\\h*:") && index+1<lines.size())
                line += " " + lines.get(++index);
            if (!PERIOD.matcher(line).find() && index+1<lines.size()
                    && lines.get(index+1).matches("(?i)(?:annually|annual|yearly|per year|jährlich|pro jahr|per month|monatlich|per hour|pro stunde)"))
                line += " " + lines.get(++index);
            if (line.isEmpty()) continue;
            var currencyMatch = CURRENCY.matcher(line);
            var currencies = new LinkedHashSet<String>();
            while (currencyMatch.find()) currencies.add(currency(currencyMatch.group()));
            if (currencies.size() == 2 && currencies.contains("UNCONFIRMED")
                    && currencies.stream().anyMatch(c -> c.equals("USD") || c.equals("CAD") || c.equals("AUD"))) currencies.remove("UNCONFIRMED");
            var periodMatch = PERIOD.matcher(line);
            var periods = new LinkedHashSet<String>();
            while (periodMatch.find()) periods.add(period(periodMatch.group()));
            boolean context = CONTEXT.matcher(line).find();
            // A standalone currency/amount/period line is also a source salary claim.
            if (!context && !(line.matches("(?i)^(?:(?:from|up to|at least|ab|bis zu|mindestens)\\h+)?(?:USD|EUR|GBP|CHF|CAD|AUD|US\\$|€|£|\\$).*" ) && !periods.isEmpty())) continue;
            if (evidence.size() < 4) evidence.add(clip(line, 320));
            var amounts = AMOUNTS.matcher(line);
            if (!amounts.find()) { ambiguous = true; continue; }
            int amountStart=amounts.start();
            String low = amounts.group(1), high = amounts.group(2);
            boolean extra = amounts.find();
            if (currencies.size() != 1 || currencies.contains("UNCONFIRMED") || periods.size() != 1
                    || extra || line.matches("(?is).*\\b(?:up to|bis zu|OTE|on.target earnings)\\b.*")) {
                ambiguous = true; continue;
            }
            BigDecimal min = amount(low), max = amount(high == null ? low : high);
            if (min == null || max == null || min.signum() <= 0 || min.compareTo(max) > 0) {
                ambiguous = true; continue;
            }
            var claim = new LinkedHashMap<String, Object>();
            claim.put("minSalary", min); claim.put("maxSalary", max);
            claim.put("currency", currencies.iterator().next()); claim.put("period", periods.iterator().next());
            if (high == null && Pattern.compile("(?i)\\b(?:from|at least|ab|mindestens)\\h*(?:USD|EUR|GBP|CHF|CAD|AUD|US\\$|€|£|\\$)?\\h*$")
                    .matcher(line.substring(0,amountStart)).find()) claim.put("qualifier", "AT_LEAST");
            if (Pattern.compile("(?i)\\b(?:base salary|base pay|Grundgehalt|Basisgehalt)\\b").matcher(line).find()) claim.put("basis", "BASE");
            String identity = json.writeValueAsString(claim);
            claim.put("evidence", clip(line, 320));
            claims.putIfAbsent(identity, claim);
        }
        var facts = new LinkedHashMap<String, Object>();
        facts.put("version", VERSION); facts.put("sourceField", "description");
        String status = evidence.isEmpty() ? "ABSENT" : ambiguous ? "AMBIGUOUS" : claims.size() > 1 ? "CONFLICTING" : "STATED";
        facts.put("salaryStatus", status);
        if (claims.size() == 1 && ("STATED".equals(status) || "BASE".equals(claims.values().iterator().next().get("basis")))) {
            var salary=new LinkedHashMap<>(claims.values().iterator().next());
            if (!"STATED".equals(status)) salary.put("evidence",String.join(" | ",evidence));
            facts.put("salary",salary);
        }
        else if (!evidence.isEmpty()) facts.put("salary", Map.of("evidence", String.join(" | ", evidence)));
        return json.valueToTree(facts);
    }

    private static String currency(String text) {
        return switch (text.toUpperCase(Locale.ROOT)) {
            case "US$" -> "USD"; case "€" -> "EUR"; case "£" -> "GBP";
            case "$" -> "UNCONFIRMED"; default -> text.toUpperCase(Locale.ROOT);
        };
    }
    private static String period(String text) {
        text = text.toLowerCase(Locale.ROOT);
        if (text.contains("hour") || text.contains("stunde") || text.equals("/hr")) return "hour";
        if (text.contains("month") || text.contains("monat") || text.equals("/mo")) return "month";
        if (text.contains("week")) return "week";
        return "year";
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
