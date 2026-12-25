package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Group;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Position;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Term;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.regex.Pattern;

/** Source-local interpretation for advisory projections only. The vocabulary never determines cue scope. */
final class AdvisoryImportance {
    record Result(Strength strength, String origin, boolean negated, String interpretation) {}
    private record Cue(int start, int end, String kind) {}
    private static final String REQUIRED = "zwingend erforderlich|required|must|mandatory|erforderlich|vorausgesetzt";
    private static final String PREFERRED = "preferred|optional|a plus|bonus|advantageous|desirable|welcome|ein plus|"
        + "vorteilhaft|gerne|erwünscht|ideally|preferably|nice[- ]to[- ]have|idealerweise|vorzugsweise|wünschenswert|von vorteil";
    private static final String NEGATED = "isn't required|not (?:strictly |necessarily )?required|no longer required|"
        + "not a must|not mandatory|kein muss|nicht (?:unbedingt |zwingend )?erforderlich|nicht zwingend|"
        + "nicht notwendig|unerwünscht|not (?:preferred|preferably|ideally|nice[- ]to[- ]have)|"
        + "nicht (?:erwünscht|idealerweise|vorzugsweise|wünschenswert)";
    private static final Pattern CUES = Pattern.compile("(?iu)\\b(?:(?<negative>"+NEGATED+")|(?<required>"
        +REQUIRED+")|(?<preferred>"+PREFERRED+"))\\b");
    private static final Pattern APPLICABLE = Pattern.compile("(?iu)\\b(?:experience|knowledge|skills|proficiency|"
        +"familiarity|understanding|kenntnisse|erfahrung|know-how|you have|du bringst|sie verfügen)\\b");
    private static final Pattern LINK = Pattern.compile("(?iu)\\s*+(?:,|,?\\s*+(?:and|und|or|oder|bzw\\.|beziehungsweise))\\s*+");
    private static final Pattern OPEN = Pattern.compile("(?iu)(?:(?:^|\\s)(?:and|und|or|oder|bzw\\.|beziehungsweise)|,)\\s*+$");
    private static final Pattern TAIL = Pattern.compile("(?iu)^\\s*+(?:and\\b|und\\b|or\\b|oder\\b|bzw\\.|beziehungsweise\\b|,)");
    private static final Pattern HEAD = Pattern.compile("(?iu)(?:\\s*+(?:experience|knowledge|skills|kenntnisse|erfahrung|"
        +"is|are|ist|sind|a|ein|v?[0-9]{1,3}(?:\\.[0-9]{1,3}){0,2})\\b)*+\\s*+");
    private static final Pattern NEGATIVE_PREFIX = Pattern.compile("(?iu)\\b(?:no (?:prior )?|keine? )\\s*+$");
    private static final Pattern NEGATIVE_CONTEXT = Pattern.compile("(?iu)\\b(?:no|keine?|not|nicht|without|ohne|neither|nor|weder)\\b");
    private static final Pattern TITLE = Pattern.compile("[\\p{L}\\p{M}][\\p{L}\\p{M}\\p{N}'’ &/()?!-]{0,119}");
    private static final Pattern OTHER = Pattern.compile("(?iu)^\\s*(?:tech(?:nology)? stack|tasks|responsibilities|aufgaben|"
        +"benefits|about us|wir bieten|we offer|über uns)\\s*:?\\s*$");
    private static final Pattern BREAK = Pattern.compile("(?iu)[;\\n\\r•!?]|(?<!bzw)\\.(?=\\s|$)");
    private static final Pattern PREFERENCE_BREAK = Pattern.compile("(?iu),\\s*+(?=\\b(?:ideally|preferably|nice[- ]to[- ]have|"
        +"idealerweise|vorzugsweise|wünschenswert)\\b)");

    private final String text;
    private final List<Position> positions;
    AdvisoryImportance(String text,List<Group> groups) {
        this.text=text;
        positions=groups.stream().flatMap(g->g.terms().stream()).map(AdvisoryImportance::position)
            .distinct().sorted(Comparator.comparingInt(Position::start)).toList();
    }

    private static Position position(Term term) {
        var quote=term.evidence();
        var span=AdvisoryContract.anchor(quote.text(),term.name()).span();
        return new Position(quote.start()+span.start(),quote.start()+span.end());
    }

    private record Scope(Position body, Strength label, int hintStart) {}

    private Strength inlineLabel(int start,int colon) {
        String prefix=text.substring(start,colon).strip();
        var section=RequirementLexicons.section(prefix);
        if(section!=Strength.UNKNOWN)return section;
        return switch(prefix.toLowerCase(java.util.Locale.ROOT)) {
            case "required","mandatory","erforderlich" -> Strength.REQUIRED;
            case "optional","erwünscht" -> Strength.PREFERRED;
            default -> Strength.UNKNOWN;
        };
    }

    private Scope scope(Position term) {
        int start=0,end=text.length();
        var breaks=BREAK.matcher(text);
        while(breaks.find()) {
            if(breaks.end()<=term.start())start=breaks.end();
            else if(breaks.start()>=term.end()) {
                end=breaks.start();
                break;
            }
        }
        var transitions=PREFERENCE_BREAK.matcher(text).region(start,end);
        while(transitions.find()) {
            if(transitions.end()<=term.start())start=transitions.end();
            else if(transitions.start()>=term.end()) {
                end=transitions.start();
                break;
            }
        }
        int hintStart=start;
        int colon=text.indexOf(':',start);
        var label=colon>=start&&colon<term.start()?inlineLabel(start,colon):Strength.UNKNOWN;
        if(label!=Strength.UNKNOWN)start=colon+1;

        // Cues cannot span a comma. Scan each segment once, even in a long flat list.
        int segment=start;
        for(int i=start;i<end;i++) {
            if(text.charAt(i)!=','||i>=term.start()&&i<term.end())continue;
            boolean modified=CUES.matcher(text).region(segment,i).find();
            segment=i+1;
            if(!modified)continue;
            if(i<term.start()) {
                start=i+1;
                hintStart=start;
            }
            else {
                end=i;
                break;
            }
        }
        return new Scope(new Position(start,end),label,hintStart);
    }

    private boolean connected(Position left,Position right) {
        return left.end()<=right.start()&&LINK.matcher(text).region(left.end(),right.start()).matches();
    }

    private Position coordination(Position term,Position scope) {
        int first=positions.indexOf(term),last=first;
        while(first>0&&positions.get(first-1).start()>=scope.start()
            &&connected(positions.get(first-1),positions.get(first)))first--;
        while(last+1<positions.size()&&positions.get(last+1).end()<=scope.end()
            &&connected(positions.get(last),positions.get(last+1)))last++;
        return new Position(positions.get(first).start(),positions.get(last).end());
    }

    private List<Cue> cues(Position scope) {
        var found=new ArrayList<Cue>();
        var matcher=CUES.matcher(text).region(scope.start(),scope.end());
        while(matcher.find()) {
            int start=matcher.start(),end=matcher.end();
            if(positions.stream().anyMatch(p->p.start()<end&&p.end()>start))continue;
            String kind=matcher.group("negative")!=null?"negative":matcher.group("required")!=null?"required":"preferred";
            found.add(new Cue(start,end,kind));
        }
        return found;
    }

    private static boolean adjacent(String gap) {
        return HEAD.matcher(AdvisoryContract.VERSION_RANGE.matcher(gap).replaceAll(" ")).matches();
    }

    private boolean binds(Cue cue,Position span,Position scope,List<Cue> cues) {
        if(cue.end()<=span.start()) {
            String gap=text.substring(cue.end(),span.start());
            return adjacent(gap)&&!TAIL.matcher(text).region(span.end(),scope.end()).find();
        }
        if(cue.start()<span.end()||OPEN.matcher(text).region(scope.start(),span.start()).find())return false;
        int from=span.end();
        for(var prior:cues) {
            if(prior.start()<from||prior.end()>cue.start())continue;
            if(!adjacent(text.substring(from,prior.start())))return false;
            from=prior.end();
            if(text.regionMatches(true,from," and ",0,5))from+=5;
            else if(text.regionMatches(true,from," und ",0,5))from+=5;
        }
        return adjacent(text.substring(from,cue.start()));
    }

    Result interpret(Term term) {
        var position=position(term);
        var local=scope(position);
        var scope=local.body();
        var span=coordination(position,scope);
        var cues=cues(scope);
        boolean required=false,preferred=false;
        for(var cue:cues) {
            if(!binds(cue,span,scope,cues))continue;
            if(cue.kind().equals("negative"))return unknown("NEGATED");
            if(cue.kind().equals("required"))required=true;
            else preferred=true;
        }
        String before=text.substring(scope.start(),span.start());
        if(NEGATIVE_PREFIX.matcher(before).find())return unknown("NEGATED");
        var hint=term.strengthEvidence();
        if(required&&preferred||hint!=null&&(hint.start()<local.hintStart()||hint.end()>scope.end()))return unknown("CONFLICT");
        String clause=text.substring(scope.start(),scope.end());
        if(NEGATIVE_CONTEXT.matcher(clause).find())return unknown("SCOPE_UNRESOLVED");
        if(required||preferred)return definite(required?Strength.REQUIRED:Strength.PREFERRED,"EXPLICIT");
        if(!cues.isEmpty())return unknown("SCOPE_UNRESOLVED");
        if(local.label()!=Strength.UNKNOWN) {
            if(!before.isBlank()||TAIL.matcher(text).region(span.end(),scope.end()).find())
                return unknown("SCOPE_UNRESOLVED");
            return definite(local.label(),"EXPLICIT");
        }
        if(term.section()!=null&&activeSection(term)) {
            var inherited=RequirementLexicons.section(term.section().text());
            if(inherited!=Strength.UNKNOWN)return definite(inherited,"INHERITED");
        }
        if(!otherHeading(position)&&APPLICABLE.matcher(clause).find())return definite(Strength.PREFERRED,"DEFAULT");
        return unknown("DESCRIPTIVE");
    }

    private boolean activeSection(Term term) {
        var section=term.section();
        if(section.start()>0&&text.charAt(section.start()-1)!='\n')return false;
        if(section.end()>=text.length()||"\r\n".indexOf(text.charAt(section.end()))<0)return false;
        if(!text.substring(section.start(),section.end()).equals(section.text()))return false;
        int limit=position(term).start();
        int start=section.end();
        while(start<limit) {
            int end=text.indexOf('\n',start);
            if(end<0||end>=limit)break;
            String line=text.substring(start,end).strip();
            if(RequirementLexicons.explicitHeading(line)||titleBoundary(line,start,end))return false;
            start=end+1;
        }
        return true;
    }

    private boolean titleBoundary(String line,int start,int end) {
        // TITLE excludes inline labels. Only extracted spans can identify a skill line.
        return !RequirementLexicons.bullet(line)&&TITLE.matcher(line).matches()
            &&Character.isUpperCase(line.codePointAt(0))&&line.split(" +").length<=8
            &&positions.stream().noneMatch(p->p.start()<end&&p.end()>start);
    }

    private boolean otherHeading(Position term) {
        int end=text.lastIndexOf('\n',term.start());
        while(end>=0) {
            int start=text.lastIndexOf('\n',end-1)+1;
            String line=text.substring(start,end).strip();
            if(OTHER.matcher(line).matches())return true;
            if(RequirementLexicons.explicitHeading(line))return RequirementLexicons.section(line)==Strength.UNKNOWN;
            end=start-1;
        }
        return false;
    }

    private static Result definite(Strength strength,String origin) {
        return new Result(strength,origin,false,null);
    }

    private static Result unknown(String reason) {
        return new Result(Strength.UNKNOWN,null,reason.equals("NEGATED"),reason);
    }
}
