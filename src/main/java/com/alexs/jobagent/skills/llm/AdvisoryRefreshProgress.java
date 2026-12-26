package com.alexs.jobagent.skills.llm;

import java.sql.SQLException;
import java.sql.SQLTimeoutException;
import java.util.concurrent.CancellationException;
import java.util.regex.Pattern;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.QueryTimeoutException;
import org.springframework.transaction.TransactionException;
import org.springframework.transaction.TransactionTimedOutException;

/** Per-invocation only. Never include the cursor or exception text in telemetry. */
final class AdvisoryRefreshProgress {
    enum Stage { START, EXPIRE, SCREEN, ADMISSION, PROVIDER, DRAIN, LOCK, SELECT, DOCUMENT, PROJECT, WRITE, COMMIT, PENDING }
    private static final String UNKNOWN = "UNKNOWN";
    private static final Pattern SQL_STATE = Pattern.compile("[A-Z0-9]{5}");
    AdvisoryRepository.Cursor cursor = new AdvisoryRepository.Cursor(0, "", "");
    Stage stage = Stage.START;
    int completed;
    int failed;
    private int invalidDocuments;
    private Stage lastRejected;
    boolean drained;
    boolean deadline;
    Long providerPending;

    void rejected(boolean malformed) {
        failed++;
        if (malformed) invalidDocuments++;
        lastRejected = stage;
    }

    String diagnostic(RuntimeException error) {
        String state = UNKNOWN;
        boolean cancelled = Thread.currentThread().isInterrupted();
        boolean timeout = false;
        for (Throwable cause = error; cause != null; cause = cause.getCause()) {
            if (cause instanceof SQLException sql && sql.getSQLState() != null && SQL_STATE.matcher(sql.getSQLState()).matches()) {
                state = sql.getSQLState();
            }
            cancelled |= cause instanceof CancellationException || cause instanceof InterruptedException;
            timeout |= cause instanceof QueryTimeoutException || cause instanceof SQLTimeoutException
                || cause instanceof TransactionTimedOutException;
        }
        String pending = failed > 0 ? "YES" : remaining();
        return "stage=" + stage + " category=" + category(error, state, cancelled, timeout)
            + " sqlState=" + state + " completed=" + completed + " failed=" + failed
            + " lastRejected=" + lastRejected + " invalidDocuments=" + invalidDocuments + " invalidAnchors=" + (failed - invalidDocuments)
            + " comparisonsPending=" + pending + " providerPending=" + (providerPending == null ? UNKNOWN : providerPending)
            + " deadline=" + deadline + " cancelled=" + cancelled;
    }

    private String remaining() {
        return drained ? "NO" : UNKNOWN;
    }

    private static String category(RuntimeException error, String state, boolean cancelled, boolean timeout) {
        if (cancelled) return "CANCELLED";
        if (timeout) return "TIMEOUT";
        if ("57014".equals(state)) return "QUERY_CANCELLED";
        if ("42501".equals(state)) return "ACCESS_DENIED";
        if (state.startsWith("23")) return "INTEGRITY";
        if (error instanceof TransactionException) return "TRANSACTION";
        if (error instanceof DataAccessException || !UNKNOWN.equals(state)) return "DATABASE";
        if (error != null) return "INTERNAL";
        return "DEFERRED";
    }
}
