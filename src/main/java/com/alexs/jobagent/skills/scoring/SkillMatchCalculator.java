package com.alexs.jobagent.skills.scoring;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import static com.alexs.jobagent.skills.scoring.SkillMatchPolicy.*;

/** Operates on one resolved assessment/requirement snapshot. Null fulfilment denotes missing evidence. */
public final class SkillMatchCalculator {
    public enum Importance { REQUIRED, PREFERRED, MENTIONED }
    public enum State { MET, MINOR, SEVERE, BLOCKER, UNKNOWN }
    public enum Section { FITS, INSUFFICIENT_DATA, SERIOUS_SHORTFALL, BLOCKERS }
    public record Alternative(String skill, Double fulfilment, State state) {
        public Alternative {
            Objects.requireNonNull(skill);
            Objects.requireNonNull(state);
            if ((state == State.UNKNOWN) != (fulfilment == null)
                    || fulfilment != null && (!Double.isFinite(fulfilment) || fulfilment < 0 || fulfilment > 1)) {
                throw new IllegalArgumentException("Invalid fulfilment");
            }
        }
        public static Alternative numeric(String skill, Integer level, int target, int floor) {
            if (target < 1 || target > 4 || floor < 1 || floor > 4 || level != null && (level < 0 || level > 4)) {
                throw new IllegalArgumentException("Invalid skill level or target");
            }
            if (level == null) return new Alternative(skill, null, State.UNKNOWN);
            State state;
            if (level == 0) state = State.BLOCKER;
            else if (floor - level >= 2) state = State.SEVERE;
            else if (floor > level) state = State.MINOR;
            else state = State.MET;
            return new Alternative(skill, SkillMatchPolicy.fulfilment(level, target), state);
        }
        public static Alternative qualification(String skill, Boolean met) {
            if (met == null) return new Alternative(skill, null, State.UNKNOWN);
            return new Alternative(skill, met ? 1d : 0d, met ? State.MET : State.BLOCKER);
        }
    }
    public record Requirement(Importance importance, boolean core, List<Alternative> alternatives) {
        public Requirement {
            Objects.requireNonNull(importance);
            alternatives = List.copyOf(alternatives);
            if (alternatives.isEmpty()) throw new IllegalArgumentException("Empty alternatives group");
        }
        double weight() {
            if (importance == Importance.MENTIONED) return MENTION_WEIGHT;
            return importance == Importance.REQUIRED && core ? CORE_WEIGHT : ORDINARY_WEIGHT;
        }
    }
    public record Item(Requirement requirement, Double fulfilment, State eligibility, Double points, Double loss) {}
    public record Result(String formulaVersion, Section section, State worstKnownRequired, boolean preliminary,
                         boolean noRequiredDetected, Double score, Double coverage, Double potential,
                         int satisfiedPreferred, List<Item> items) {}
    private record Group(State state, Double fulfilment) {}
    private static Group resolve(Requirement requirement) {
        State best = State.UNKNOWN;
        boolean unknown = false;
        double maximum = 0;
        for (var option : requirement.alternatives()) {
            if (option.state() == State.UNKNOWN) unknown = true;
            else {
                if (option.state().ordinal() < best.ordinal()) best = option.state();
                maximum = Math.max(maximum, option.fulfilment());
            }
        }
        if (best != State.MET && unknown) return new Group(State.UNKNOWN, null);
        return new Group(best, maximum);
    }
    private static final class Basket {
        double possible, assessed, earned;
        void add(double weight, Double fraction) {
            possible += weight;
            if (fraction != null) {
                assessed += weight;
                earned += weight * fraction;
            }
        }
    }
    private static Double score(double earned, double assessed, boolean hasRequired, Basket optional, double cap) {
        if (!hasRequired) return optional.assessed == 0 ? null : SCALE * optional.earned / optional.assessed;
        if (assessed == 0) return null;
        double fraction = earned / assessed;
        if (optional.assessed > 0) fraction = REQUIRED_SHARE * fraction + PREFERRED_SHARE * optional.earned / optional.assessed;
        return Math.min(cap, SCALE * fraction);
    }
    public Result calculate(List<Requirement> requirements) {
        Basket required = new Basket(), optional = new Basket();
        State worst = State.MET;
        int satisfied = 0;
        var groups = new ArrayList<Group>();
        for (var requirement : requirements) {
            Group group = resolve(requirement);
            groups.add(group);
            if (requirement.importance() == Importance.REQUIRED) {
                required.add(requirement.weight(), group.fulfilment());
                if (group.state() != State.UNKNOWN && group.state().ordinal() > worst.ordinal()) worst = group.state();
            } else {
                optional.add(requirement.weight(), group.fulfilment());
                if (requirement.importance() == Importance.PREFERRED && Double.valueOf(1).equals(group.fulfilment())) satisfied++;
            }
        }
        boolean hasRequired = required.possible > 0;
        double missing = required.possible - required.assessed;
        double cap = switch (worst) { case BLOCKER -> BLOCKER_CAP; case SEVERE -> SEVERE_CAP; default -> SCALE; };
        Double score = score(required.earned, required.assessed, hasRequired, optional, cap);
        Double potential = missing == 0 ? null : score(required.earned + missing, required.possible, true, optional, cap);
        Double coverage = hasRequired ? required.assessed / required.possible : null;
        Section section;
        if (worst == State.BLOCKER) section = Section.BLOCKERS;
        else if (worst == State.SEVERE) section = Section.SERIOUS_SHORTFALL;
        else if (score == null || coverage == null || coverage < MIN_COVERAGE) section = Section.INSUFFICIENT_DATA;
        else section = Section.FITS;
        var items = new ArrayList<Item>();
        for (int index = 0; index < requirements.size(); index++) {
            var requirement = requirements.get(index);
            var group = groups.get(index);
            boolean isRequired = requirement.importance() == Importance.REQUIRED;
            double share = 1;
            if (hasRequired && optional.assessed > 0) share = isRequired ? REQUIRED_SHARE : PREFERRED_SHARE;
            var basket = isRequired ? required : optional;
            Double points = group.fulfilment() == null ? null : SCALE * share * requirement.weight() / basket.assessed * group.fulfilment();
            Double loss = points == null ? null : SCALE * share * requirement.weight() / basket.assessed - points;
            items.add(new Item(requirement, group.fulfilment(), isRequired ? group.state() : null, points, loss));
        }
        return new Result(VERSION, section, worst, missing > 0, !hasRequired, score, coverage, potential, satisfied, List.copyOf(items));
    }
}
