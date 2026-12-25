package com.alexs.jobagent.source.service;

import com.alexs.jobagent.source.config.LinkedInEnrichmentConfig;
import com.alexs.jobagent.source.dto.EnrichmentItemDTO;
import com.alexs.jobagent.source.dto.LinkedInPostingDTO;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity.WorkEntity;
import com.alexs.jobagent.source.exception.LinkedInEnrichmentException;
import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.regex.Pattern;
import org.jsoup.Jsoup;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Component
public class BrightDataLinkedInAdapter implements LinkedInPostingGateway {
    private static final String REVIEW = "REVIEW";
    private static final String ERROR_CODE = "error_code";
    public static final String DATASET = "gd_lpfll7v5hcqtkxl6l";
    public static final String INPUT_VERSION = "linkedin-posting-content-v1";
    private static final Pattern JOB_PATH = Pattern.compile("/(?:comm/)?jobs/view/(?:[^/]*-)?(\\d{4,32})/?");
    private final LinkedInEnrichmentConfig config;
    private final BoundedSourceHttpTransport transport;
    private final JsonMapper json;
    private final URI base;

    @Autowired
    public BrightDataLinkedInAdapter(LinkedInEnrichmentConfig config, BoundedSourceHttpTransport transport, JsonMapper json) {
        this(config, transport, json, URI.create("https://api.brightdata.com"));
    }

    // Package-private loopback endpoint for HTTP boundary tests, never an application setting.
    BrightDataLinkedInAdapter(LinkedInEnrichmentConfig config, BoundedSourceHttpTransport transport, JsonMapper json, URI base) {
        this.config = config;
        this.transport = transport;
        this.json = json;
        this.base = base;
    }

    public static String canonicalUrl(String id) {
        if (id == null || !id.matches("\\d{4,32}")) {
            throw new IllegalArgumentException("Invalid public LinkedIn posting identity");
        }
        return "https://www.linkedin.com/jobs/view/" + id + "/";
    }

    public static String postingId(String value) {
        try {
            URI uri = URI.create(value);
            String host = uri.getHost();
            if (!"https".equalsIgnoreCase(uri.getScheme()) || host == null
                    || !host.toLowerCase(Locale.ROOT).matches("(?:(?:www|[a-z]{2,3})\\.)?linkedin\\.com")
                    || uri.getUserInfo() != null || uri.getPort() != -1) {
                throw invalid();
            }
            var match = JOB_PATH.matcher(uri.getPath());
            if (!match.matches()) {
                throw invalid();
            }
            return match.group(1);
        } catch (IllegalArgumentException invalidUri) {
            throw invalid();
        }
    }

    @Override
    public String submit(List<WorkEntity> items, Duration remaining) {
        if (items.isEmpty() || items.size() > LinkedInEnrichmentConfig.MAX_POSTINGS) {
            throw invalid();
        }
        var input = items.stream().map(item -> {
            if (!canonicalUrl(item.jobId()).equals(item.url())) {
                throw invalid();
            }
            return Map.of("url", item.url());
        }).toList();
        var response = request("/datasets/v3/trigger?dataset_id=" + DATASET + "&include_errors=true&notify=false",
                json.writeValueAsString(Map.of("input", input, "limit_per_input", 1)), remaining);
        return snapshot(field(parse(response), "snapshot_id", 128, true));
    }

    @Override
    public String progress(String snapshotId, Duration remaining) {
        JsonNode value = parse(request("/datasets/v3/progress/" + snapshot(snapshotId), null, remaining));
        if (!snapshotId.equals(field(value, "snapshot_id", 128, true))
                || !DATASET.equals(field(value, "dataset_id", 80, true))) {
            throw invalid();
        }
        String status = field(value, "status", 24, true);
        if (!Set.of("starting", "running", "ready", "failed", "canceled").contains(status)) {
            throw invalid();
        }
        return status;
    }

    @Override
    public com.alexs.jobagent.source.dto.EnrichmentDownloadDTO download(String snapshotId, List<WorkEntity> items, Duration remaining) {
        JsonNode rows = parse(request("/datasets/v3/snapshot/" + snapshot(snapshotId) + "?format=json", null, remaining));
        if (!rows.isArray() || rows.size() > LinkedInEnrichmentConfig.MAX_POSTINGS * 2) {
            throw invalid();
        }
        Map<String, WorkEntity> expected = new LinkedHashMap<>();
        items.forEach(item -> expected.put(item.jobId(), item));
        Map<String, EnrichmentItemDTO> results = new LinkedHashMap<>();
        for (JsonNode row : rows) {
            String id = identity(row, expected);
            EnrichmentItemDTO result;
            try {
                result = decode(id, row);
            } catch (LinkedInEnrichmentException malformed) {
                result = new EnrichmentItemDTO(id, REVIEW, "MALFORMED_RECORD", null);
            }
            EnrichmentItemDTO previous = results.putIfAbsent(id, result);
            if (previous != null && !previous.equals(result)) {
                results.put(id, new EnrichmentItemDTO(id, REVIEW, "CONFLICTING_DUPLICATES", null));
            }
        }
        var itemsByIdentity = expected.keySet().stream().map(id -> results.getOrDefault(id,
                new EnrichmentItemDTO(id, "UNAVAILABLE", "MISSING_RESULT", null))).toList();
        int errors=0;
        for (JsonNode row:rows) {
            if (row.path(ERROR_CODE).isTextual() && !row.path(ERROR_CODE).asText().isBlank()) { errors++; }
        }
        return new com.alexs.jobagent.source.dto.EnrichmentDownloadDTO(itemsByIdentity,rows.size(),errors);
    }

    private String identity(JsonNode row, Map<String, WorkEntity> expected) {
        if (!row.isObject()) {
            throw invalid();
        }
        JsonNode job = row.path("job_posting_id");
        String id = job.isTextual() || job.isIntegralNumber() ? job.asText() : null;
        JsonNode input = row.path("input");
        if (!input.isMissingNode() && !input.isNull() && !input.isObject()) {
            throw invalid();
        }
        String inputUrl = field(input, "url", 2048, input.isObject());
        if (id == null && inputUrl != null) {
            id = postingId(inputUrl);
        }
        if (!expected.containsKey(id) || (inputUrl != null && !inputUrl.equals(expected.get(id).url()))) {
            throw invalid();
        }
        String returned = field(row, "url", 2048, false);
        if (returned != null && !id.equals(postingId(returned))) {
            throw invalid();
        }
        if (row.path(ERROR_CODE).isMissingNode() && (!job.isTextual() && !job.isIntegralNumber())) {
            throw invalid();
        }
        return id;
    }

    private EnrichmentItemDTO decode(String id, JsonNode row) {
        String error = field(row, ERROR_CODE, 100, false);
        if (error != null) {
            return switch (error) {
                case "dead_page" -> new EnrichmentItemDTO(id, "UNAVAILABLE", "PROVIDER_UNAVAILABLE", null);
                case "bucket_rate_limit", "global_rate_limit" -> new EnrichmentItemDTO(id, "RETRYABLE_FAILURE", "PROVIDER_THROTTLED", null);
                default -> new EnrichmentItemDTO(id, REVIEW, "PROVIDER_RECORD_ERROR", null);
            };
        }
        String title = Jsoup.parse(field(row, "job_title", 255, true)).text();
        if (title.isBlank()) { throw invalid(); }
        String plain = cleanDescription(row.path("job_description_formatted"), 200_000);
        String descriptionSource = "FORMATTED_DESCRIPTION";
        if (plain == null) {
            plain = cleanDescription(row.path("job_summary"), 100_000);
            descriptionSource = "SUMMARY_FALLBACK";
        }
        if (plain == null) { throw invalid(); }
        String location = field(row, "job_location", 255, false);
        String relative = field(row, "job_posted_time", 120, false);
        String reportedDate = field(row, "job_posted_date", 120, false);
        JsonNode availability = row.path("application_availability");
        if (!availability.isMissingNode() && !availability.isNull() && !availability.isBoolean()) {
            throw invalid();
        }
        String precision = "UNKNOWN";
        if (relative != null) {
            precision = "RELATIVE_DERIVED";
        } else if (reportedDate != null) {
            precision = "PROVIDER_REPORTED_UNVERIFIED";
        }
        LinkedInPostingDTO posting = new LinkedInPostingDTO(id, title, field(row, "company_name", 255, false),
                location, plain, safeApplication(field(row, "apply_link", 2048, false)),
                timestamp(field(row, "timestamp", 120, false)), reportedDate, relative,
                precision,
                arrangement(location), availability.isBoolean() ? availability.asBoolean() : null, descriptionSource,
                structuredCapture(row.path(descriptionSource.equals("FORMATTED_DESCRIPTION") ? "job_description_formatted" : "job_summary")));
        return new EnrichmentItemDTO(id, "ACQUIRED", null, posting);
    }

    static com.alexs.jobagent.source.dto.SkillsCaptureInputDTO structuredCapture(JsonNode description) {
        if(!description.isTextual())return com.alexs.jobagent.source.dto.SkillsCaptureInputDTO.unavailable();
        String raw=description.asString();
        if(raw.length()>200_000)return com.alexs.jobagent.source.dto.SkillsCaptureInputDTO.oversized();
        if(!raw.matches("(?is).*<[a-z][a-z0-9]*(?:[ >\\t\\r\\n/]).*"))return com.alexs.jobagent.source.dto.SkillsCaptureInputDTO.content(raw);
        var document=Jsoup.parse(raw);
        document.select("script,style,noscript,template").remove();
        return com.alexs.jobagent.source.dto.SkillsCaptureInputDTO.content(document.body().html());
    }

    private static String cleanDescription(JsonNode value, int rawLimit) {
        if (!value.isTextual() || value.asText().length() > rawLimit) { return null; }
        var document = Jsoup.parse(value.asText());
        document.select("script,style,noscript,template").remove();
        String plain = document.text().strip();
        return plain.isBlank() || plain.length() > 100_000 ? null : plain;
    }

    @Override
    public void verifyInputs(String snapshotId, List<WorkEntity> items, Duration remaining) {
        String csv = request("/datasets/v3/snapshot/" + snapshot(snapshotId) + "/input", null, remaining);
        List<String> urls = new ArrayList<>();
        String[] lines = csv.strip().split("\\r?\\n", -1);
        if (lines.length < 2 || !"url".equals(unquote(lines[0]).replace("\uFEFF", "")) || lines.length > 11) {
            throw invalid();
        }
        for (int i = 1; i < lines.length; i++) {
            urls.add(unquote(lines[i]));
        }
        if (urls.size() != items.size() || urls.stream().distinct().count() != urls.size()
                || !Set.copyOf(urls).equals(Set.copyOf(items.stream().map(WorkEntity::url).toList()))) {
            throw invalid();
        }
    }

    private static String unquote(String value) {
        return value.startsWith("\"") && value.endsWith("\"")
                ? value.substring(1, value.length() - 1).replace("\"\"", "\"") : value;
    }

    private String request(String path, String body, Duration remaining) {
        try {
            Duration timeout = remaining.compareTo(Duration.ofSeconds(8)) < 0 ? remaining : Duration.ofSeconds(8);
            if (timeout.isNegative() || timeout.isZero() || Thread.currentThread().isInterrupted()) {
                throw new LinkedInEnrichmentException("INTERRUPTED_OR_DEADLINE", 0);
            }
            var response = body == null ? transport.getAuthorized(base.resolve(path), config.token(), timeout)
                    : transport.postJson(base.resolve(path), config.token(), body, timeout);
            if (response.status() != 200 && response.status() != 202) {
                throw new LinkedInEnrichmentException("PROVIDER_HTTP_FAILURE", response.status());
            }
            return new String(response.body(), StandardCharsets.UTF_8);
        } catch (IOException failure) {
            throw new LinkedInEnrichmentException("PROVIDER_TRANSPORT_FAILURE", 0);
        }
    }

    private JsonNode parse(String value) {
        try {
            JsonNode parsed = json.readTree(value);
            if (parsed == null) {
                throw invalid();
            }
            return parsed;
        } catch (RuntimeException malformed) {
            throw invalid();
        }
    }

    private static String field(JsonNode value, String name, int maximum, boolean required) {
        JsonNode node = value.path(name);
        if (!required && (node.isMissingNode() || node.isNull() || node.isTextual() && node.asText().isBlank())) {
            return null;
        }
        if (!node.isTextual() || node.asText().isBlank() || node.asText().length() > maximum) {
            throw invalid();
        }
        return node.asText().strip();
    }

    private static String snapshot(String id) {
        if (id == null || !id.matches("s(d)?_[A-Za-z0-9_-]{1,110}")) {
            throw invalid();
        }
        return id;
    }

    private static Instant timestamp(String value) {
        try {
            return value == null ? null : Instant.parse(value);
        } catch (RuntimeException invalidDate) {
            return null;
        }
    }

    private static String arrangement(String location) {
        String value = Objects.toString(location, "").toLowerCase(Locale.ROOT);
        var match = Pattern.compile("(?:^|\\()(remote|hybrid|on[- ]?site)(?:\\)|$)").matcher(value);
        return match.find() ? match.group(1).replace("-", "").replace(" ", "").toUpperCase(Locale.ROOT) : "UNKNOWN";
    }

    private static String safeApplication(String value) {
        if (value == null) {
            return null;
        }
        try {
            URI uri = URI.create(value);
            String host = Objects.toString(uri.getHost(), "").toLowerCase(Locale.ROOT);
            return "https".equalsIgnoreCase(uri.getScheme()) && validApplicationHost(host)
                    && !host.endsWith(".local") && !host.endsWith(".internal")
                    && !host.endsWith(".localhost") && uri.getUserInfo() == null && uri.getPort() == -1
                    && value.chars().noneMatch(c -> c < 32) ? value : null;
        } catch (IllegalArgumentException invalidUrl) {
            return null;
        }
    }

    private static boolean validApplicationHost(String host) {
        boolean dot = false;
        boolean label = false;
        boolean numeric = true;
        for (int i=0; i<host.length(); i++) {
            char c=host.charAt(i);
            if (c=='.') {
                if (!label) { return false; }
                dot=true;
                label=false;
            } else if (c>='a' && c<='z' || c>='0' && c<='9' || c=='-') {
                label=true;
                numeric &= c>='0' && c<='9';
            } else { return false; }
        }
        return dot && label && !numeric;
    }

    private static LinkedInEnrichmentException invalid() {
        return new LinkedInEnrichmentException("INVALID_PROVIDER_IDENTITY_OR_RESPONSE", 0);
    }
}
