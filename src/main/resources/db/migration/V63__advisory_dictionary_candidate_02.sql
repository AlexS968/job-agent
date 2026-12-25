-- One-time owner-reviewed exception to source-backed admission. Flyway executes this block atomically.
-- baseForms counts the uninterrupted prefix of original V50 forms, including the primary name.
DO $seed$
DECLARE
 candidate jsonb := $dictionary$
[
  {"id":"78efb7c7-e1dd-4cfe-ae1f-a886914b2138","name":"Java","kind":"TECHNOLOGY","aliases":["Java"],"baseForms":1},
  {"id":"5fc4283e-f67a-4134-bb02-7809393442fb","name":"JavaScript","kind":"TECHNOLOGY","aliases":["JavaScript"],"baseForms":1},
  {"id":"11d5d296-c2b7-4e20-9ee8-0581ed930420","name":"Kotlin","kind":"TECHNOLOGY","aliases":["Kotlin"],"baseForms":1},
  {"id":"79450b9b-d157-46f5-80a5-faa913798458","name":"Go","kind":"TECHNOLOGY","aliases":["Go","Golang"],"baseForms":2},
  {"id":"a327f0f8-5f6b-486a-8f8a-0706f557707e","name":"C","kind":"TECHNOLOGY","aliases":["C"],"baseForms":1},
  {"id":"8b88cf4b-d8af-4f08-a828-01611591b657","name":"C++","kind":"TECHNOLOGY","aliases":["C++"],"baseForms":1},
  {"id":"93e22f34-0cb0-4261-a8d7-f5632b18afd3","name":"R","kind":"TECHNOLOGY","aliases":["R"],"baseForms":1},
  {"id":"9d2d096e-2f5e-4730-b76f-998b6079657a","name":"Python","kind":"TECHNOLOGY","aliases":["Python"],"baseForms":0},
  {"id":"bf705f7f-2e4a-4068-ae23-309543b805df","name":"TypeScript","kind":"TECHNOLOGY","aliases":["TypeScript"],"baseForms":0},
  {"id":"ae6300f3-03f4-4c58-a6cd-085160e1084d","name":"SQL","kind":"TECHNOLOGY","aliases":["SQL","Structured Query Language"],"baseForms":1},
  {"id":"691924e4-afb1-4434-8f36-84685ed73d31","name":"Spring","kind":"TECHNOLOGY","aliases":["Spring","Spring framework"],"baseForms":2},
  {"id":"04f1940e-78e4-4d34-8888-432be29db129","name":"Spring Boot","kind":"TECHNOLOGY","aliases":["Spring Boot","Spring-Boot","SpringBoot"],"baseForms":2},
  {"id":"502388bd-38ab-463e-81b8-0881207a6f7a","name":"Spring Batch","kind":"TECHNOLOGY","aliases":["Spring Batch"],"baseForms":0},
  {"id":"5f2bde76-f709-4b0b-8af5-db44866f5fec","name":"Spring AI","kind":"TECHNOLOGY","aliases":["Spring AI"],"baseForms":0},
  {"id":"a6daabf8-92bb-4d3b-b2fe-80cf85af8e94","name":"Jakarta EE","kind":"TECHNOLOGY","aliases":["Jakarta EE","Jakarta Enterprise Edition","Java EE","JEE","Java Enterprise Edition","J2EE","Java 2 Enterprise Edition"],"baseForms":0},
  {"id":"3f2915ef-791c-47b1-a5d9-9655fd40815d","name":"MicroProfile","kind":"TECHNOLOGY","aliases":["MicroProfile","Eclipse MicroProfile"],"baseForms":0},
  {"id":"80bc6db5-2608-46fb-8436-a07bf22372ec","name":"Quarkus","kind":"TECHNOLOGY","aliases":["Quarkus"],"baseForms":0},
  {"id":"4cd66da7-2adf-4bd5-81d0-6341586b1807","name":"JPA","kind":"TECHNOLOGY","aliases":["JPA","Java Persistence API","Jakarta Persistence"],"baseForms":0},
  {"id":"92b40fa9-17df-4738-93dd-a0be4dcee5b7","name":"Hibernate","kind":"TECHNOLOGY","aliases":["Hibernate","Hibernate ORM"],"baseForms":0},
  {"id":"8288e3e2-53c0-42ed-a2d0-05a547b2f1d1","name":"Flyway","kind":"TECHNOLOGY","aliases":["Flyway"],"baseForms":0},
  {"id":"efbeb16d-fd0a-4d2a-b0b3-428e02bef05a","name":"Liquibase","kind":"TECHNOLOGY","aliases":["Liquibase"],"baseForms":0},
  {"id":"2d380f32-baba-4f58-9566-a3cee9330af2","name":"PostgreSQL","kind":"TECHNOLOGY","aliases":["PostgreSQL","Postgres"],"baseForms":0},
  {"id":"4f9ba3c5-e947-4b68-b292-0167073d85a3","name":"Redis","kind":"TECHNOLOGY","aliases":["Redis"],"baseForms":0},
  {"id":"6e1a89c1-d9b3-40c5-a729-801da2e98a56","name":"pgvector","kind":"TECHNOLOGY","aliases":["pgvector"],"baseForms":0},
  {"id":"e5e8a9c5-f725-426d-b503-9a6280a29e08","name":"Databases","kind":"COMPETENCY","aliases":["Databases","Database technologies","Datenbanken","Datenbanktechnologien"],"baseForms":0},
  {"id":"2e3ebfe3-3d0f-40d7-a633-8e14685a2f79","name":"Relational databases","kind":"COMPETENCY","aliases":["Relational databases","Relational DB","Relational database","Relationale Datenbanken","relationalen Datenbanken","Relational database management systems","RDBMS","Relationale Datenbankmanagementsysteme"],"baseForms":0},
  {"id":"a9124f8e-4457-406f-8b6e-5666576f6e15","name":"NoSQL","kind":"COMPETENCY","aliases":["NoSQL","NoSQL databases","NoSQL database","NoSQL-Datenbanken","NoSQL Datenbanken"],"baseForms":0},
  {"id":"da882ca1-6e97-4176-9c33-9e68159da7fc","name":"REST APIs","kind":"TECHNOLOGY","aliases":["REST APIs","REST","REST API","RESTful API","RESTful APIs","REST-APIs","REST-Schnittstellen","REST-Schnittstelle"],"baseForms":0},
  {"id":"9ab79ae9-2e73-451e-9b19-ad92ee694315","name":"OpenAPI","kind":"TECHNOLOGY","aliases":["OpenAPI","OpenAPI Specification"],"baseForms":0},
  {"id":"9e0ede99-de05-4c6a-8663-51c5b43e61c3","name":"REST API design","kind":"COMPETENCY","aliases":["REST API design","RESTful API design","Design von REST APIs"],"baseForms":0},
  {"id":"3e7fccf7-1072-461b-aa9c-c6682bc312d7","name":"REST API development","kind":"COMPETENCY","aliases":["REST API development","REST service development","REST API-Entwicklung","Entwicklung von REST-Services"],"baseForms":0},
  {"id":"69a2d7ae-d2fe-4561-85c6-bf51fe7b3b76","name":"Message brokers","kind":"COMPETENCY","aliases":["Message brokers","Message broker","Message-Broker","Message Brokern"],"baseForms":0},
  {"id":"bd7ecb6a-0559-48db-b1bf-e8b0a06dc7df","name":"IBM MQ","kind":"TECHNOLOGY","aliases":["IBM MQ","WebSphere MQ","IBM WebSphere MQ","MQSeries"],"baseForms":0},
  {"id":"7c54b543-96a1-4c0d-993f-70b80b689771","name":"JMS","kind":"TECHNOLOGY","aliases":["JMS","Java Message Service","Jakarta Messaging"],"baseForms":0},
  {"id":"89ba923f-a707-4e53-8556-3abfba848f4f","name":"RabbitMQ","kind":"TECHNOLOGY","aliases":["RabbitMQ"],"baseForms":0},
  {"id":"5bf91c1b-531c-41fd-a706-4983b1a13027","name":"Apache Kafka","kind":"TECHNOLOGY","aliases":["Apache Kafka","Kafka"],"baseForms":0},
  {"id":"69fe4955-0eef-4ac2-a47a-61476a6973a0","name":"Camunda","kind":"TECHNOLOGY","aliases":["Camunda"],"baseForms":0},
  {"id":"d1f20ba7-3ce9-4428-b6aa-cacb0e650502","name":"BPMN","kind":"TECHNOLOGY","aliases":["BPMN","Business Process Model and Notation"],"baseForms":0},
  {"id":"5a29504b-4854-4ef8-b67c-3db3f96eaa2b","name":"Software architecture","kind":"COMPETENCY","aliases":["Software architecture","Softwarearchitektur","Softwarearchitekturen"],"baseForms":0},
  {"id":"07b44540-8133-4e6f-98ed-dce8a33abf72","name":"Software engineering","kind":"COMPETENCY","aliases":["Software engineering","Softwaretechnik"],"baseForms":0},
  {"id":"877398a9-b978-467e-9da8-6b1864f748c5","name":"Backend development","kind":"COMPETENCY","aliases":["Backend development","Backend application development","Back-end development","Backend-Entwicklung"],"baseForms":0},
  {"id":"9385dc20-7864-47d7-a21e-a94deeef328e","name":"Distributed systems","kind":"COMPETENCY","aliases":["Distributed systems","Verteilte Systeme"],"baseForms":0},
  {"id":"1226385c-d591-40ca-87e5-fb6397c52992","name":"Microservices","kind":"COMPETENCY","aliases":["Microservices","Microservice","Microservice architecture","Microservices architecture","Microservice-based architecture","Microservice-Architektur","Microservices-Architekturen","Microservice-Architekturen"],"baseForms":0},
  {"id":"77f8328d-b8cd-4cfd-8890-0d2df4289d41","name":"Event-driven architecture","kind":"COMPETENCY","aliases":["Event-driven architecture","Event driven architecture","Event-driven architectures","Ereignisgesteuerte Architektur","Eventgetriebene Architekturen","Eventgetriebenen Architekturen"],"baseForms":0},
  {"id":"0afde292-f143-4c8c-8cf3-6667d16c0a59","name":"Domain-driven design","kind":"COMPETENCY","aliases":["Domain-driven design","Domain driven design","Domänengetriebenes Design"],"baseForms":0},
  {"id":"e80d30c7-8515-4f44-99d9-ef2fa18ecc19","name":"Cloud platforms","kind":"COMPETENCY","aliases":["Cloud platforms","Cloud computing platforms","Cloud-Plattformen"],"baseForms":0},
  {"id":"bd804fbb-c2fb-43ac-b20b-13d36b75a6fe","name":"Amazon Web Services","kind":"TECHNOLOGY","aliases":["Amazon Web Services","AWS"],"baseForms":0},
  {"id":"a1257050-b344-4a1c-b2f9-ba568421b80c","name":"Microsoft Azure","kind":"TECHNOLOGY","aliases":["Microsoft Azure","Azure","Azure Cloud"],"baseForms":0},
  {"id":"651cd6fa-4951-4558-88b5-4d92d00f859e","name":"Amazon S3","kind":"TECHNOLOGY","aliases":["Amazon S3","AWS S3"],"baseForms":0},
  {"id":"0dbb3b50-28c7-4cb6-9ef2-25768f9d14ef","name":"Docker","kind":"TECHNOLOGY","aliases":["Docker"],"baseForms":1},
  {"id":"ae0c1427-3ef9-4084-8027-b1c10750c3d1","name":"Kubernetes","kind":"TECHNOLOGY","aliases":["Kubernetes","K8s"],"baseForms":0},
  {"id":"87c40b14-eb71-43b7-a2c1-3aadbc8b08b4","name":"OpenShift","kind":"TECHNOLOGY","aliases":["OpenShift","Red Hat OpenShift"],"baseForms":0},
  {"id":"5335cd78-cd23-4231-b65e-9a03cab0fc23","name":"Terraform","kind":"TECHNOLOGY","aliases":["Terraform","HashiCorp Terraform"],"baseForms":0},
  {"id":"e62a9e9b-0d6c-41cf-9df1-962e1841ec11","name":"Git","kind":"TECHNOLOGY","aliases":["Git"],"baseForms":0},
  {"id":"5ca46a24-26fb-49a6-99e7-9ab0b11f3c40","name":"GitHub Actions","kind":"TECHNOLOGY","aliases":["GitHub Actions"],"baseForms":0},
  {"id":"216b237d-2e90-4e45-9928-660815ad8947","name":"Jenkins","kind":"TECHNOLOGY","aliases":["Jenkins"],"baseForms":0},
  {"id":"c3f88023-1e6e-4e83-8bb7-b07506c5e3e8","name":"Apache Maven","kind":"TECHNOLOGY","aliases":["Apache Maven","Maven"],"baseForms":0},
  {"id":"e7ff7c20-03a3-483d-951d-03e8027ec65d","name":"SonarQube","kind":"TECHNOLOGY","aliases":["SonarQube"],"baseForms":0},
  {"id":"0e1b1062-bbbd-4727-8542-f21749cd5d52","name":"DevOps","kind":"COMPETENCY","aliases":["DevOps"],"baseForms":0},
  {"id":"6a94df0f-4ab7-4cbb-8746-3d10155e3200","name":"CI/CD","kind":"COMPETENCY","aliases":["CI/CD","CI/CD pipelines","CI/CD workflows","CI/CD-Prozesse"],"baseForms":0},
  {"id":"bbbb0707-1713-49e8-b718-0d51102894a7","name":"Continuous delivery","kind":"COMPETENCY","aliases":["Continuous delivery","Kontinuierliche Auslieferung"],"baseForms":0},
  {"id":"f7bdb4cd-cd11-4d12-893c-c7ba40075042","name":"Infrastructure as code","kind":"COMPETENCY","aliases":["Infrastructure as code","IaC","Infrastructure as Code (IaC)","Infrastruktur als Code"],"baseForms":0},
  {"id":"ca4980fa-6a6d-4687-8f62-98acac2fa29a","name":"Containers","kind":"COMPETENCY","aliases":["Containers","Container technologies","Container-Technologien"],"baseForms":0},
  {"id":"35bee86c-3c02-4b7e-afb5-282e035dabf8","name":"Test-driven development","kind":"COMPETENCY","aliases":["Test-driven development","Test driven development","Testgetriebene Entwicklung","Testgetriebener Entwicklung"],"baseForms":0},
  {"id":"f6fcb093-eea1-4d7e-bdfa-4dee8e9d3844","name":"JUnit","kind":"TECHNOLOGY","aliases":["JUnit"],"baseForms":0},
  {"id":"aa52119f-7dbc-4a6c-9a41-fcaef114dcaa","name":"OAuth 2.0","kind":"TECHNOLOGY","aliases":["OAuth 2.0","OAuth2","OAuth 2","OAuth2.0"],"baseForms":0},
  {"id":"9efaea1e-f9ef-4ea8-b910-4eb0cc422d0b","name":"OpenID Connect","kind":"TECHNOLOGY","aliases":["OpenID Connect","OIDC"],"baseForms":0},
  {"id":"dbedbf00-d390-46a9-b549-fdaf28217b2b","name":"Secure software development","kind":"COMPETENCY","aliases":["Secure software development","Sichere Softwareentwicklung","Sicherer Softwareentwicklung"],"baseForms":0},
  {"id":"c237229a-1cde-4123-afba-45ccd2b28d8d","name":"OpenTelemetry","kind":"TECHNOLOGY","aliases":["OpenTelemetry","OTel"],"baseForms":0},
  {"id":"e4050794-6cb1-43d0-98bf-4cf2d5268527","name":"Prometheus","kind":"TECHNOLOGY","aliases":["Prometheus"],"baseForms":0},
  {"id":"049eebb9-c149-47ac-b13c-387817a297ee","name":"Grafana","kind":"TECHNOLOGY","aliases":["Grafana"],"baseForms":0},
  {"id":"82e01b9f-9662-4f4a-913f-74690c2d2368","name":"Observability","kind":"COMPETENCY","aliases":["Observability","Beobachtbarkeit"],"baseForms":0},
  {"id":"755f5c62-8657-4e79-b995-bf45e7a4bd0d","name":"React","kind":"TECHNOLOGY","aliases":["React","React.js","ReactJS"],"baseForms":0},
  {"id":"24bd1fd5-25c8-4a29-a8f7-b2704f51d73e","name":"Angular","kind":"TECHNOLOGY","aliases":["Angular"],"baseForms":0},
  {"id":"8e35c6a1-6825-434c-b48e-f70c2c71f2f6","name":"Vue.js","kind":"TECHNOLOGY","aliases":["Vue.js","Vue","VueJS"],"baseForms":0},
  {"id":"f57788e4-45e8-4792-a8e2-1650a3f60dd0","name":"Full-stack development","kind":"COMPETENCY","aliases":["Full-stack development","Fullstack development","Full-stack application development","Fullstack-Entwicklung"],"baseForms":0},
  {"id":"e849c43e-1abd-4d47-93c1-355c899e6caa","name":"Ollama","kind":"TECHNOLOGY","aliases":["Ollama"],"baseForms":0},
  {"id":"eabe02a8-cc24-4f73-9169-99ad0a76e3ba","name":"Claude API","kind":"TECHNOLOGY","aliases":["Claude API","Anthropic Claude API"],"baseForms":0},
  {"id":"c743ee58-eb72-4e0a-8356-30f386d8830d","name":"OpenAI API","kind":"TECHNOLOGY","aliases":["OpenAI API"],"baseForms":0},
  {"id":"95473d87-e7ba-4345-adb8-df78bd5db092","name":"Structured output","kind":"COMPETENCY","aliases":["Structured output","Structured outputs","Strukturierte Modellausgaben"],"baseForms":0},
  {"id":"d7c72c0c-5a37-4d11-bd6b-52c2b96ea08c","name":"Retrieval-augmented generation","kind":"COMPETENCY","aliases":["Retrieval-augmented generation","Retrieval augmented generation"],"baseForms":0},
  {"id":"28edc515-c25b-428a-9dbd-7281acfeb653","name":"Agile software development","kind":"COMPETENCY","aliases":["Agile software development","Agile Softwareentwicklung","Agilen Softwareentwicklung","Agiler Software-Entwicklung","Agile methodologies","Agile methods","Agile Entwicklungsmethoden"],"baseForms":0},
  {"id":"6e32e10a-bed5-4401-a734-6227089714d0","name":"Scrum","kind":"COMPETENCY","aliases":["Scrum"],"baseForms":0},
  {"id":"cd7b9159-0094-4f31-b0c1-2b813b8abacd","name":"Clean code","kind":"COMPETENCY","aliases":["Clean code","Clean-code","Clean code development"],"baseForms":0},
  {"id":"9c579dbe-e555-4496-a85f-bbd6edb2c736","name":"Code review","kind":"COMPETENCY","aliases":["Code review","Code reviews","Code-review","Codeüberprüfung","Code-Reviews"],"baseForms":0},
  {"id":"ac308d89-d515-48b5-84f9-22623f04b5c4","name":"Mentoring","kind":"COMPETENCY","aliases":["Mentoring"],"baseForms":0},
  {"id":"565e7ad4-1d06-41b5-b104-9ba3f0705fe9","name":"Teamwork","kind":"COMPETENCY","aliases":["Teamwork","Teamfähigkeit"],"baseForms":2},
  {"id":"95b62357-f06a-49e7-9ec2-a961cb160c5b","name":"Independent work","kind":"COMPETENCY","aliases":["Independent work","Working independently","Eigenständiges Arbeiten","Eigenständige Arbeitsweise"],"baseForms":0},
  {"id":"23b9f20e-af18-468b-91d8-e91bdd3daf83","name":"Jira","kind":"TECHNOLOGY","aliases":["Jira","Atlassian Jira"],"baseForms":0},
  {"id":"54d00fb5-35db-4da6-ad84-cf87dcedfa97","name":"Banking","kind":"COMPETENCY","aliases":["Banking","Bankwesen","Bankenumfeld"],"baseForms":0},
  {"id":"01a6cec0-8236-4530-93bb-1a7f6b971a1e","name":"Insurance domain","kind":"COMPETENCY","aliases":["Insurance domain","Insurance domain experience","Erfahrung in der Versicherungsbranche","Versicherungsbranche","Versicherungswesen"],"baseForms":0},
  {"id":"f23bf204-521c-42ea-8ac0-61a1ee5c137e","name":"German","kind":"LANGUAGE","aliases":["German","German language","Deutsch","Deutschkenntnisse","Deutsche Sprache"],"baseForms":0},
  {"id":"0580cb3d-91cb-46c3-985b-b319f5e952c5","name":"English","kind":"LANGUAGE","aliases":["English","Englisch","English language","Englischkenntnisse","Englische Sprache"],"baseForms":2},
  {"id":"e485c275-ff4d-4b92-b3d7-9794afd5b6f8","name":"AWS Developer certificate","kind":"CERTIFICATION","aliases":["AWS Developer certificate","AWS Certified Developer – Associate"],"baseForms":1},
  {"id":"acff1a02-0116-48d7-b956-dcb183c1e425","name":"Oracle Certified Professional Java SE 8","kind":"CERTIFICATION","aliases":["Oracle Certified Professional Java SE 8","Oracle Certified Professional, Java SE 8 Programmer"],"baseForms":0},
  {"id":"f1265528-a6ca-4fe7-aedf-cde8e4cd8e3a","name":"Spring Certified Professional","kind":"CERTIFICATION","aliases":["Spring Certified Professional","VMware Certified Spring Professional"],"baseForms":0}
]
$dictionary$;
 previous_revision uuid;
 next_revision uuid := gen_random_uuid();
 version_name text := 'llm-dictionary-' || next_revision::text;
 baseline jsonb;
 entries jsonb;
 initial_entries jsonb;
 expected_aliases jsonb;
 snapshot jsonb;
 changed integer;
BEGIN
 PERFORM pg_advisory_xact_lock(61003001);
 SELECT dictionary_revision INTO STRICT previous_revision
 FROM public.skill_llm_settings WHERE singleton FOR UPDATE;

 -- V61 generates the initial revision locally. Any supported change of that revision
 -- also records a version and an ACCEPT or LINK. A scoped REJECT can leave it unchanged.
 IF (SELECT dictionary_version FROM public.skills_config WHERE singleton) IS DISTINCT FROM 'dictionary-b-v1'
    OR (SELECT count(*) FROM public.skill_dictionary_versions) <> 1
    OR EXISTS (SELECT FROM public.skill_llm_dictionary_events
               WHERE revision <> previous_revision OR request#>>'{payload,decision}' IS DISTINCT FROM 'REJECT')
    OR EXISTS (SELECT FROM public.skill_llm_comparisons WHERE dictionary_revision <> previous_revision)
 THEN RAISE EXCEPTION 'V63_UNEXPECTED_REVISION'; END IF;
 SELECT payload INTO STRICT baseline FROM public.skill_dictionary_versions WHERE version='dictionary-b-v1';

 IF jsonb_array_length(candidate) <> 96 OR jsonb_array_length(candidate) > 256
    OR (SELECT count(DISTINCT id) FROM jsonb_to_recordset(candidate) AS s(id uuid)) <> 96
    OR EXISTS (SELECT FROM jsonb_to_recordset(candidate) AS s(id uuid,name text,kind text,aliases jsonb,"baseForms" integer)
        WHERE name IS NULL OR kind IS NULL OR kind NOT IN ('TECHNOLOGY','COMPETENCY','CERTIFICATION','LANGUAGE','EDUCATION')
           OR jsonb_typeof(aliases) IS DISTINCT FROM 'array' OR jsonb_array_length(aliases) NOT BETWEEN 1 AND 16
           OR aliases->>0 IS DISTINCT FROM name OR "baseForms" IS NULL OR "baseForms" NOT BETWEEN 0 AND jsonb_array_length(aliases))
 THEN RAISE EXCEPTION 'V63_INVALID_DICTIONARY'; END IF;

 SELECT jsonb_agg((item-'baseForms')||'{"active":true}'::jsonb ORDER BY item->>'id')
 INTO entries FROM jsonb_array_elements(candidate) AS item;
 SELECT jsonb_agg((item-'baseForms')||jsonb_build_object('active',true,'aliases',(
     SELECT jsonb_agg(form ORDER BY ordinal)
     FROM jsonb_array_elements(item->'aliases') WITH ORDINALITY AS a(form,ordinal)
     WHERE ordinal <= (item->>'baseForms')::integer)) ORDER BY item->>'id')
 INTO initial_entries FROM jsonb_array_elements(candidate) AS item WHERE (item->>'baseForms')::integer > 0;
 IF jsonb_array_length(initial_entries) <> 14
    OR (SELECT sum(jsonb_array_length(item->'aliases')) FROM jsonb_array_elements(initial_entries) item) <> 19
    OR baseline->>'version' IS DISTINCT FROM 'dictionary-b-v1' OR baseline->'lineage' IS DISTINCT FROM '[]'::jsonb
    OR initial_entries IS DISTINCT FROM (
       SELECT jsonb_agg(item-'reviewReference' ORDER BY item->>'id') FROM jsonb_array_elements(baseline->'entries') item)
    OR initial_entries IS DISTINCT FROM (
       SELECT jsonb_agg(to_jsonb(d)-ARRAY['lineage','created_version'] ORDER BY d.id::text) FROM public.skill_dictionary d)
    OR EXISTS (SELECT FROM public.skill_dictionary WHERE created_version <> 'dictionary-b-v1' OR lineage <> '[]'::jsonb)
 THEN RAISE EXCEPTION 'V63_UNEXPECTED_BASELINE'; END IF;

 -- Compare the entire original alias store, including spelling and target UUID.
 IF EXISTS (
    SELECT FROM (SELECT public.skill_llm_normalize(a.form) AS name_key,a.form AS canonical_name,
                        (item->>'id')::uuid AS skill_id
                 FROM jsonb_array_elements(initial_entries) item
                 CROSS JOIN LATERAL jsonb_array_elements_text(item->'aliases') a(form)) expected
    FULL JOIN public.skill_llm_aliases actual USING(name_key,canonical_name,skill_id)
    WHERE expected.name_key IS NULL OR actual.name_key IS NULL)
 THEN RAISE EXCEPTION 'V63_UNEXPECTED_ALIASES'; END IF;

 SELECT jsonb_agg(jsonb_build_object('name_key',public.skill_llm_normalize(form),'canonical_name',form,
                                    'skill_id',item->>'id') ORDER BY public.skill_llm_normalize(form) COLLATE "C")
 INTO expected_aliases FROM jsonb_array_elements(entries) item
 CROSS JOIN LATERAL jsonb_array_elements_text(item->'aliases') a(form);
 IF jsonb_array_length(expected_aliases) <> 245
    OR (SELECT count(DISTINCT name_key) FROM jsonb_to_recordset(expected_aliases) a(name_key text)) <> 245
    OR EXISTS (SELECT FROM jsonb_to_recordset(expected_aliases) a(name_key text,canonical_name text)
               WHERE length(name_key) NOT BETWEEN 1 AND 80 OR length(canonical_name) NOT BETWEEN 1 AND 80
                  OR canonical_name <> btrim(canonical_name))
 THEN RAISE EXCEPTION 'V63_INVALID_FORMS'; END IF;

 -- Check exact keys and V61's technology suffix fallback for all owner namespaces.
 IF EXISTS (
    SELECT FROM public.skill_llm_rejections r
    JOIN jsonb_to_recordset(expected_aliases) a(name_key text,skill_id uuid)
      ON r.name_key=a.name_key OR a.name_key=regexp_replace(r.name_key,
           ' +(?:v(?:ersion)? *)?[0-9]{1,3}(?:\.[0-9]{1,3}){0,2}\+?(?: +(?:years?|jahre[n]?))?$','')
    JOIN jsonb_to_recordset(entries) s(id uuid,kind text) ON s.id=a.skill_id
    WHERE r.name_key=a.name_key OR s.kind='TECHNOLOGY')
 THEN RAISE EXCEPTION 'V63_REJECTED_NAME'; END IF;

 snapshot := jsonb_build_object('version',version_name,'previousRevision',previous_revision,
                                'action','BULK_SEED','reviewReference','phase10-3-candidate-02','entries',entries);
 INSERT INTO public.skill_dictionary_versions(version,payload) VALUES(version_name,snapshot);
 INSERT INTO public.skill_dictionary(id,name,kind,aliases,active,created_version)
 SELECT id,name,kind,aliases,true,version_name
 FROM jsonb_to_recordset(candidate) AS s(id uuid,name text,kind text,aliases jsonb,"baseForms" integer)
 WHERE "baseForms"=0;
 GET DIAGNOSTICS changed = ROW_COUNT;
 IF changed <> 82 THEN RAISE EXCEPTION 'V63_INSERT_COUNT'; END IF;

 UPDATE public.skill_dictionary d SET aliases=s.aliases
 FROM jsonb_to_recordset(entries) AS s(id uuid,aliases jsonb)
 WHERE d.id=s.id AND d.aliases IS DISTINCT FROM s.aliases;
 INSERT INTO public.skill_llm_aliases(name_key,canonical_name,skill_id)
 SELECT a.name_key,a.canonical_name,a.skill_id
 FROM jsonb_to_recordset(expected_aliases) AS a(name_key text,canonical_name text,skill_id uuid)
 WHERE NOT EXISTS (SELECT FROM public.skill_llm_aliases old WHERE old.name_key=a.name_key);
 GET DIAGNOSTICS changed = ROW_COUNT;
 IF changed <> 226 THEN RAISE EXCEPTION 'V63_ALIAS_COUNT'; END IF;

 IF snapshot IS DISTINCT FROM (SELECT payload FROM public.skill_dictionary_versions WHERE version=version_name)
    OR entries IS DISTINCT FROM (
       SELECT jsonb_agg(to_jsonb(d)-ARRAY['lineage','created_version'] ORDER BY d.id::text) FROM public.skill_dictionary d)
    OR expected_aliases IS DISTINCT FROM (
       SELECT jsonb_agg(to_jsonb(a) ORDER BY a.name_key COLLATE "C") FROM public.skill_llm_aliases a)
    OR EXISTS (SELECT FROM public.skill_dictionary WHERE created_version=version_name AND lineage <> '[]'::jsonb)
    OR EXISTS (SELECT FROM public.skill_llm_aliases a
               WHERE public.skill_llm_resolve(a.canonical_name) IS DISTINCT FROM a.skill_id)
 THEN RAISE EXCEPTION 'V63_INCONSISTENT_SNAPSHOT'; END IF;

 UPDATE public.skill_llm_settings SET dictionary_revision=next_revision
 WHERE singleton AND dictionary_revision=previous_revision;
 IF NOT FOUND THEN RAISE EXCEPTION 'V63_REVISION_CONFLICT'; END IF;
END $seed$;
